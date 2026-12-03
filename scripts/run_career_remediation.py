"""Isolated end-to-end preview; refuses production database and external models."""
from __future__ import annotations

import argparse
from collections import Counter
from datetime import UTC, datetime
import json
import os
from pathlib import Path
import time

import psycopg
from psycopg.types.json import Jsonb
from psycopg.rows import dict_row

from src.config import get_database_config
from src.career_intelligence.daily import DailyRunLock
from src.career_intelligence.discovery_v3 import run, V34_CONFIG, V34_EMPLOYERS
from src.career_intelligence.market_intelligence import load_inventory_rows
from src.career_intelligence.competency_qualification import load_strategy, load_candidate_evidence
from src.career_intelligence.vacancy_details import DetailBudget, select_candidates, enrich
from src.career_intelligence.opportunity_delivery import save_review, load_shortlist


def preview_database():
    config = get_database_config()
    if config['dbname'] != 'career_remediation_preview':
        raise ValueError('This preview may only use career_remediation_preview')
    return config


def production_database():
    if os.environ.get('CAREER_INTELLIGENCE_STRATEGY') != 'v3.5':
        raise ValueError('Production delivery requires explicit V3.5 activation')
    config = get_database_config()
    if config['dbname'] == 'career_remediation_preview':
        raise ValueError('Production activation cannot target the preview database')
    return config


def recover_interrupted_runs(conn):
    conn.execute("UPDATE career_delivery_runs SET completed_at=now(), payload=payload || '{\"status\":\"interrupted\",\"recovery\":\"Retained committed observations; next run retries the unfinished rotation round.\"}'::jsonb WHERE completed_at IS NULL")


def main(argv=None, *, production=False):
    parser = argparse.ArgumentParser()
    parser.add_argument('--skip-discovery', action='store_true')
    parser.add_argument('--limit', type=int, default=20)
    parser.add_argument('--offset', type=int, default=None, help='Explicit diagnostic round override; normally persistently advanced.')
    args = parser.parse_args(argv)
    if not 1 <= args.limit <= 40:
        parser.error('limit must be 1..40')
    os.umask(0o077)
    output = Path('.runtime/career_intelligence/operations/v35' if production else '.runtime/remediation')
    output.mkdir(parents=True, exist_ok=True)
    started = time.monotonic()
    strategy = load_strategy()
    candidate = load_candidate_evidence(strategy)
    if not candidate['verified_professional_facts']:
        raise ValueError('Approved professional evidence required')
    with DailyRunLock(output/'run.lock'), psycopg.connect(**production_database() if production else preview_database()) as conn:
        conn.execute(Path('db/migrations/115_career_opportunity_delivery.sql').read_text())
        recover_interrupted_runs(conn)
        run_id = conn.execute('INSERT INTO career_delivery_runs DEFAULT VALUES RETURNING id').fetchone()[0]
        conn.commit()
        report = {'started_at': datetime.now(UTC).isoformat(), 'status': 'running',
                  'release': 'v3.5' if production else 'preview', 'paid_api_cost_usd': 0, 'external_candidate_transmissions': 0,
                  'semantic_status': 'disabled; deterministic only; experiment complete'}
        try:
            if not args.skip_discovery:
                previous_round = conn.execute("SELECT max((payload->>'rotation_round')::int) FROM career_delivery_runs WHERE payload ? 'rotation_round' AND payload->>'status' IN ('succeeded','degraded')").fetchone()[0]
                round_number = args.offset if args.offset is not None else (previous_round + 1 if previous_round is not None else 0)
                report['rotation_round'] = round_number
                discovery = run(config_path=V34_CONFIG, employers_path=V34_EMPLOYERS,
                                results_dir=output, database=conn, query_offset=round_number)
                report['discovery'] = discovery
                conn.commit()
            rows = load_inventory_rows(conn)
            recent = {r[0] for r in conn.execute('''SELECT DISTINCT vacancy_id
                FROM career_opportunity_reviews WHERE created_at > now() - interval '7 days' ''')}
            for row in rows:
                row['recently_assessed'] = row['vacancy_id'] in recent
            selected = select_candidates(rows, args.limit)
            budget = DetailBudget(50)
            counts, outcomes = Counter(), Counter()
            results = []
            for row in selected:
                detail, cached = enrich(conn, row, budget)
                counts[detail['status']] += 1
                result, changed = save_review(conn, row, detail, strategy, candidate)
                outcomes[result['outcome']] += 1
                results.append({'vacancy_id': row['vacancy_id'], 'source_job_id': row['source_job_id'],
                                'title': row['title'], 'company': row['company_name'],
                                'detail_status': detail['status'], 'cached': cached,
                                'outcome': result['outcome'], 'new_review_revision': changed})
                conn.commit()
            # Refresh derived judgments for all retained detail evidence after policy
            # changes; never overwrite source observations or user decisions.
            with conn.cursor(row_factory=dict_row) as cur:
                cur.execute('SELECT DISTINCT ON (vacancy_id) * FROM career_detail_observations ORDER BY vacancy_id,id DESC')
                details = {d['vacancy_id']: d for d in cur.fetchall()}
            for row in rows:
                if row['vacancy_id'] in details:
                    save_review(conn, row, details[row['vacancy_id']], strategy, candidate)
            conn.commit()
            failed_sources = any(r.get('status') not in {'succeeded', 'scheduled_skip'} for r in
                                 report.get('discovery', {}).get('runs', []))
            report.update(status='degraded' if failed_sources or counts['substantive'] < len(selected)
                          else 'succeeded', selected=len(selected), enrichment=dict(counts),
                          enrichment_success_rate=counts['substantive']/len(selected) if selected else None,
                          detail_http_requests=budget.calls, outcomes=dict(outcomes), results=results,
                          runtime_seconds=round(time.monotonic()-started, 2))
        except Exception as exc:
            conn.rollback()
            report.update(status='failed', error=f'{type(exc).__name__}: {exc}')
        conn.execute('UPDATE career_delivery_runs SET completed_at=now(),payload=%s WHERE id=%s',
                     (Jsonb(report), run_id))
        conn.commit()
        (output/'latest.json').write_text(json.dumps(report, indent=2, default=str))
        (output/'shortlist.json').write_text(json.dumps(load_shortlist(conn), indent=2, default=str))
        print(json.dumps({k:v for k,v in report.items() if k not in {'results','discovery'}}))
    return int(report['status'] != 'succeeded')


if __name__ == '__main__':
    raise SystemExit(main())
