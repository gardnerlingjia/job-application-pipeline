"""Evidence-grounded delivery. No model calls, no legacy assessment mutations."""
from __future__ import annotations

from datetime import UTC, datetime, timedelta
import re

from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

from src.career_intelligence.competency_qualification import digest, qualify_vacancy
from src.career_intelligence.detail_sections import captured_sections
from src.career_intelligence.delivery_assessment import assess_delivery, POLICY_VERSION


def recommend(row, qualification, candidate=None):
    if candidate is not None:
        return calibrated_recommendation(row, qualification, candidate)
    q = qualification
    professional = [m for m in q['competency_evidence']
                    if m['evidence_status'] == 'cv_verified_professional']
    conflicts = list(q['mismatch_evidence'])
    if q['location']['status'] == 'confirmed_incompatible':
        conflicts.extend(q['location']['missing'])
    if row.get('detail_status') == 'expired':
        conflicts.append('The captured source explicitly gives an elapsed closing date.')
        outcome = 'Not suitable'
    elif q['status'] == 'CONFIRMED_MISMATCH' or not q['opportunity_review']['discovery_eligible']:
        outcome = 'Not suitable'
    elif row.get('detail_status') != 'substantive':
        outcome = 'Insufficient evidence'
    elif q['competency_status'] == 'STRONG_TRANSFERABLE_FIT' and len(professional) >= 3:
        outcome = 'Consider applying'
    elif len(professional) >= 2 and q['competency_status'] in {'POSSIBLE_FIT', 'STRONG_TRANSFERABLE_FIT'}:
        outcome = 'Investigate'
    else:
        outcome = 'Insufficient evidence'
    uncertainties = list(q['missing_requirements'])
    sections = captured_sections(row.get('description', ''))
    required = sections['required']
    requirements = [line.strip() for line in required.splitlines() if len(line.strip()) > 20]
    # A matched broad competency does not establish every specialist requirement.
    if requirements and outcome == 'Consider applying':
        outcome = 'Investigate'
    if requirements:
        uncertainties.append('Listed requirements need explicit verification; broad competency matches do not establish specialist proficiency.')
    elif outcome == 'Consider applying':
        outcome = 'Investigate'
        uncertainties.append('Mandatory requirements were not reliably separated; verify them on the source page.')
    if q['opportunity_review']['dimensions']['company_outlook']['status'] == 'UNKNOWN':
        uncertainties.append('Employer financial outlook and investment are unverified.')
    if q['specialist_gaps'] or q['domain_requirements']:
        if outcome == 'Consider applying':
            outcome = 'Investigate'
    return {'outcome': outcome, 'matches': professional,
            'requirements_to_verify': requirements,
            'supplementary': q['supplementary_competency_evidence'],
            'china_europe': q['china_europe'],
            'gaps': q['specialist_gaps'], 'domain_requirements': q['domain_requirements'],
            'conflicts': conflicts, 'uncertainties': list(dict.fromkeys(uncertainties)),
            'location': q['location'], 'conditions': q['employment_conditions'],
            'next_action': {'Consider applying': 'Review the original vacancy and decide whether to prepare an application.',
                            'Investigate': 'Check the listed requirements and clarify unresolved conditions.',
                            'Insufficient evidence': 'Read the original vacancy; assessment evidence is incomplete.',
                            'Not suitable': 'Review the confirmed incompatibility before deciding.'}[outcome]}


def calibrated_recommendation(row, q, candidate):
    a = assess_delivery(row, candidate)
    requirements = a['mandatory_requirements']
    unresolved = [r for r in requirements if r['status'] == 'unresolved']
    conflicts = list(q['mismatch_evidence'])
    if row.get('review_confirmed_requirement_gap'):
        conflicts.append(row['review_confirmed_requirement_gap'])
    hard = (q['status'] == 'CONFIRMED_MISMATCH' or
            not q['opportunity_review']['discovery_eligible'] or bool(conflicts))
    insufficient = (row.get('detail_status') != 'substantive' or
                    not a['evidence_completeness']['approved_professional_evidence'] or
                    not a['evidence_completeness']['requirements_separated'] or
                    a['evidence_completeness']['truncated_content'])
    if hard or row.get('detail_status') == 'expired':
        outcome = 'Not suitable'
    elif insufficient:
        outcome = 'Insufficient evidence'
    elif (a['functional_fit']['status'] == 'strong_transferable' and requirements
          and not unresolved and not a['specialist_duties']
          and a['leadership']['implementation_evidence']
          and not a['leadership']['administrative_dominance_evidence']
          and a['practical']['berlin_supported'] and not a['practical']['location_conflict']):
        outcome = 'Consider applying'
    elif a['functional_fit']['status'] == 'limited_transferable' and not a['functional_fit']['evidence']:
        outcome = 'Not suitable'
        conflicts.append('Captured responsibilities do not establish functional alignment with the approved professional evidence; this is a role-scope assessment, not proof of missing skills.')
    else:
        outcome = 'Investigate'
    uncertainties = a['practical']['uncertainties'] + [r['text'] for r in unresolved]
    if not requirements:
        uncertainties.insert(0, 'Mandatory requirements are not reliably separated in captured evidence; read the source.')
    uncertainties.append('Employer outlook, actual decision rights and independent working time require clarification.')
    if outcome == 'Consider applying':
        next_action = 'Review the source and decide whether to prepare an application; confirm practical arrangements with the employer.'
    elif insufficient:
        next_action = 'Resolve missing or conflicting source/candidate evidence before assessing suitability.'
    elif a['practical']['location_conflict']:
        next_action = 'Resolve the conflicting workplace information before investing in an application.'
    elif a['domain_fit']['required_specialisms']:
        next_action = 'First verify specialist evidence: ' + ', '.join(a['domain_fit']['required_specialisms']) + '. Generic leadership cannot replace it.'
    elif outcome == 'Not suitable':
        next_action = 'Review the stated role-scope or confirmed incompatibility; do not prioritise on title alone.'
    elif unresolved:
        next_action = 'Clarify the first unresolved requirement: ' + unresolved[0]['text']
    else:
        next_action = 'Clarify responsibility scope and practical arrangements, then decide whether to apply.'
    location = dict(q['location'])
    location['status'] = 'conflicting_workplace_evidence' if a['practical']['location_conflict'] else location['status']
    location['travel_evidence'] = a['practical']['travel_evidence']
    location['travel_status'] = a['practical']['travel_status']
    return {**a, 'outcome': outcome, 'matches': a['functional_fit']['evidence'],
            'requirements_to_verify': [r['text'] for r in unresolved],
            'supplementary': q['supplementary_competency_evidence'], 'china_europe': q['china_europe'],
            'gaps': [{'reason': r['basis'], 'text': r['text']} for r in requirements if r['status'] != 'matched'],
            'domain_requirements': [], 'conflicts': conflicts, 'uncertainties': uncertainties,
            'location': location, 'conditions': {'evidence': [{'text': t} for t in a['practical']['conditions']]},
            'next_action': next_action, 'policy_version': POLICY_VERSION}


def ranking_key(item):
    r = item.get('ranking', {})
    p = item.get('practical', {})
    # No seniority/title/company bonus and no penalty for necessary collaboration.
    return (item['outcome'] != 'Consider applying', item.get('stale', False),
            p.get('location_conflict', False), not p.get('berlin_supported', True),
            -r.get('functional_priority', 0), r.get('administrative_dominance', False),
            not r.get('implementation_supported', False),
            not r.get('requirements_separated', False),
            r.get('specialist_requirement_count', 0),
            r.get('unresolved_requirement_count', 0),
            item.get('first_seen_at', ''), item.get('vacancy_id', 0))


def meaningful_fingerprint(row, result, candidate_hash, strategy_hash):
    # Provider timestamps, freshness checks and whitespace never create a new opportunity.
    sections = captured_sections(row.get('description', ''))
    normalized = {key: re.sub(r'\s+', ' ', sections[key]).strip()
                  for key in ('duties', 'required', 'preferred', 'unstructured')}
    return digest({'description': normalized, 'locations': row.get('locations'),
                   'title': row.get('title'), 'outcome': result['outcome'],
                   'candidate': candidate_hash, 'strategy': strategy_hash,
                   'conditions': result['conditions'], 'location': result['location'],
                   'policy_version': POLICY_VERSION, 'assessment': {k: result.get(k) for k in ('functional_fit', 'mandatory_requirements', 'leadership', 'practical')}})


def save_review(conn, row, detail, config, candidate):
    evidence_row = {**row, 'description': detail['description'],
                    'description_source': detail['source_url'],
                    'detail_status': detail['status'],
                    'parsed_sections': captured_sections(detail['description'])}
    q = qualify_vacancy(evidence_row, config=config, candidate=candidate)
    result = recommend(evidence_row, q, candidate)
    fingerprint = meaningful_fingerprint(evidence_row, result, candidate['evidence_sha256'],
                                         config['config_sha256'])
    payload = {**result, 'vacancy_id': row['vacancy_id'], 'title': row['title'],
               'company': row['company_name'], 'source_url': detail['source_url'],
               'source_job_id': row.get('source_job_id'),
               'first_seen_at': str(row.get('first_seen_at', '')),
               'detail_observed_at': str(detail['observed_at']),
               'evidence_status': detail['status'], 'qualification': q,
               'assessment_method': 'deterministic', 'fingerprint': fingerprint}
    previous = conn.execute('''SELECT fingerprint FROM career_opportunity_reviews
        WHERE vacancy_id=%s ORDER BY id DESC LIMIT 1''', (row['vacancy_id'],)).fetchone()
    if previous and previous[0] == fingerprint:
        return result, False
    found = conn.execute('''INSERT INTO career_opportunity_reviews
        (vacancy_id,detail_id,fingerprint,payload) VALUES (%s,%s,%s,%s)
        RETURNING id''',
        (row['vacancy_id'], detail['id'], fingerprint, Jsonb(payload))).fetchone()
    return result, bool(found)


def load_shortlist(conn):
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute('''SELECT DISTINCT ON (r.vacancy_id) r.*, v.lifecycle_status,
          (SELECT a.action FROM career_opportunity_actions a
           WHERE a.review_id=r.id ORDER BY a.id DESC LIMIT 1) AS action,
          EXISTS(SELECT 1 FROM career_opportunity_actions a
            JOIN career_opportunity_reviews prior ON prior.id=a.review_id
            WHERE prior.vacancy_id=r.vacancy_id AND a.action IN ('dismissed','applied')) AS closed
          FROM career_opportunity_reviews r JOIN career_discovery_vacancies v
          ON v.id=r.vacancy_id ORDER BY r.vacancy_id,r.id DESC''')
        rows = cur.fetchall()
        cur.execute('SELECT * FROM career_delivery_runs ORDER BY id DESC LIMIT 1')
        run = cur.fetchone()
        cur.execute('''SELECT DISTINCT ON (r.vacancy_id) a.action, a.created_at, r.id,
            r.payload->>'title' AS title, r.payload->>'company' AS company,
            r.payload->>'source_url' AS source_url
            FROM career_opportunity_actions a JOIN career_opportunity_reviews r ON r.id=a.review_id
            ORDER BY r.vacancy_id,a.id DESC''')
        history = cur.fetchall()
    items = []
    for r in rows:
        p = r['payload']
        if (r['lifecycle_status'] == 'removed' or r['closed'] or r['action']
                or p['outcome'] not in {'Consider applying', 'Investigate'}):
            continue
        items.append({**p, 'review_id': r['id'], 'review_created_at': str(r['created_at']),
                      'delivery_label': 'New to review queue',
                      'stale': datetime.fromisoformat(p['detail_observed_at']) <
                               datetime.now(UTC) - timedelta(days=7)})
    items.sort(key=ranking_key)
    status = run['payload'] if run else {'status': 'not_run'}
    return {'schema_version': 'career.shortlist.v1', 'items': items,
            'review_history': history,
            'default_limit': 5, 'run': status,
            'empty_reason': ('No unreviewed actionable opportunities in assessed records.'
                             if status.get('status') == 'succeeded' else
                             'Retrieval or assessment incomplete; no-opportunity conclusion unavailable.'),
            'generated_at': datetime.now(UTC).isoformat(), 'paid_api_cost_usd': 0}


def record_action(conn, review_id, action):
    if action not in {'reviewed', 'investigating', 'dismissed', 'applied'}:
        raise ValueError('Unknown review action')
    if not conn.execute('SELECT 1 FROM career_opportunity_reviews WHERE id=%s',
                        (review_id,)).fetchone():
        raise ValueError('Unknown review')
    conn.execute('INSERT INTO career_opportunity_actions(review_id,action) VALUES (%s,%s)',
                 (review_id, action))
