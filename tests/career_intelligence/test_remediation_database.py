"""Opt-in transaction-rolled-back integration against the dedicated preview DB."""
import os

import psycopg
import pytest
from psycopg.types.json import Jsonb

from scripts.run_career_remediation import preview_database
from src.career_intelligence.opportunity_delivery import load_shortlist, record_action

pytestmark = pytest.mark.skipif(os.getenv('RUN_REMEDIATION_DB_TESTS') != '1',
                                reason='isolated integration opt-in')


def test_review_dismissal_survives_material_revision_and_preserves_history():
    with psycopg.connect(**preview_database()) as conn:
        before = conn.execute('SELECT count(*) FROM career_discovery_observations').fetchone()[0]
        vid = conn.execute('''INSERT INTO career_discovery_vacancies(canonical_key,company_name,title)
            VALUES ('test:rollback-only','Test employer','Test delivery lead') RETURNING id''').fetchone()[0]
        payload = {'outcome': 'Investigate', 'company': 'Test employer', 'title': 'Test delivery lead',
                   'detail_observed_at': '2026-12-01T10:00:00+00:00', 'matches': [],
                   'gaps': [], 'domain_requirements': [],
                   'qualification': {'title_gate': {'reason': 'RELEVANT_ROLE'},
                                     'competency_status': 'POSSIBLE_FIT'}}
        rid = conn.execute('''INSERT INTO career_opportunity_reviews(vacancy_id,fingerprint,payload)
            VALUES (%s,'test-a',%s) RETURNING id''', (vid, Jsonb(payload))).fetchone()[0]
        assert any(r['review_id'] == rid for r in load_shortlist(conn)['items'])
        record_action(conn, rid, 'dismissed')
        newer = conn.execute('''INSERT INTO career_opportunity_reviews(vacancy_id,fingerprint,payload)
            VALUES (%s,'test-b',%s) RETURNING id''', (vid, Jsonb(payload))).fetchone()[0]
        assert not any(r['review_id'] in {rid, newer} for r in load_shortlist(conn)['items'])
        assert conn.execute('SELECT count(*) FROM career_discovery_observations').fetchone()[0] == before
        conn.rollback()


def test_unknown_review_and_action_are_rejected():
    with psycopg.connect(**preview_database()) as conn:
        with pytest.raises(ValueError):
            record_action(conn, -1, 'applied')
        with pytest.raises(ValueError):
            record_action(conn, 1, 'erase_history')
        conn.rollback()
