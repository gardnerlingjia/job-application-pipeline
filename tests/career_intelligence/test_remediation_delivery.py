import copy
import json

import pytest

from src.career_intelligence.vacancy_details import extract_posting, select_candidates
from src.career_intelligence.local_semantic import assess_local, validate_result
from src.career_intelligence.opportunity_delivery import recommend, meaningful_fingerprint
from src.career_intelligence.discovery_v3 import build_query_plan, _load, V34_CONFIG
from src.career_intelligence.detail_sections import captured_sections


def qualification():
    return {'competency_evidence': [
        {'competency': key, 'evidence_status': 'cv_verified_professional'}
        for key in ['technical_program_leadership', 'product_delivery', 'program_governance']],
        'mismatch_evidence': [], 'status': 'POSSIBLE_FIT',
        'competency_status': 'STRONG_TRANSFERABLE_FIT',
        'location': {'status': 'unknown_requires_clarification', 'missing': ['Travel unknown']},
        'opportunity_review': {'discovery_eligible': True,
            'dimensions': {'company_outlook': {'status': 'UNKNOWN'}}},
        'missing_requirements': ['Travel unknown'], 'specialist_gaps': [],
        'domain_requirements': [], 'supplementary_competency_evidence': [],
        'china_europe': {}, 'employment_conditions': {}}


def test_unknown_conditions_remain_actionable_but_are_not_confirmed():
    q = qualification()
    result = recommend({'detail_status': 'substantive',
                        'description': 'Your tasks\nLead delivery.\nRequirements\nProject experience required.'}, q)
    assert result['outcome'] == 'Investigate'
    assert 'Travel unknown' in result['uncertainties']
    assert result['requirements_to_verify']


def test_confirmed_conflict_cannot_be_overridden_by_matches():
    q = qualification()
    q['status'] = 'CONFIRMED_MISMATCH'
    q['mismatch_evidence'] = ['Mandatory relocation']
    assert recommend({'detail_status': 'substantive'}, q)['outcome'] == 'Not suitable'


def test_missing_detail_never_becomes_a_fit_from_title():
    assert recommend({'detail_status': 'failed'}, qualification())['outcome'] == 'Insufficient evidence'


def test_semantic_disabled_does_not_invoke_network(monkeypatch):
    monkeypatch.setattr('requests.Session', lambda: pytest.fail('network must not be used'))
    assert assess_local({}, {}, enabled=False)['status'] == 'disabled'


@pytest.mark.parametrize('bad_quote,bad_fact', [(True, False), (False, True)])
def test_semantic_hallucinated_references_fail_closed(bad_quote, bad_fact):
    packet = {'description': 'Lead international delivery programs.', 'candidate_facts': [{'id': 'cv.1'}]}
    result = {'fit': 'plausible', 'matches': [{'competency': 'leadership',
        'job_quote': 'Invented production ML experience' if bad_quote else packet['description'],
        'candidate_fact_ids': ['invented' if bad_fact else 'cv.1'], 'relationship': 'transferable'}],
        'gaps': [], 'uncertainties': []}
    with pytest.raises(ValueError):
        validate_result(result, packet)


def page(description, title='Product Manager', company='Example AG', **extra):
    return '<script type="application/ld+json">'+json.dumps({
        '@type': 'JobPosting', 'title': title, 'hiringOrganization': {'name': company},
        'description': description, **extra})+'</script>'


def test_content_identity_conflict_is_not_success():
    row = {'title': 'Produktmanager Software Solutions', 'company_name': 'KORSCH AG'}
    description = 'Ihre Aufgaben\nVerantwortung für pharmazeutische Prozessanlagen.\nIhr Profil\nGMP Kenntnisse erforderlich.\n'*8
    result = extract_posting(page(description, row['title'], row['company_name']), row)
    assert result['status'] == 'identity_conflict'


def test_matching_source_but_missing_description_not_substantive():
    assert extract_posting(page('Apply now'), {'title': 'Product Manager', 'company_name': 'Example AG'})['status'] == 'insufficient'


def test_wrong_employer_and_expired_postings_are_not_current_evidence():
    row = {'title': 'Product Manager', 'company_name': 'Another AG'}
    assert extract_posting(page('Your tasks and requirements'*40), row)['status'] == 'identity_unverified'
    row['company_name'] = 'Example AG'
    assert extract_posting(page('Your tasks and requirements'*40, validThrough='2020-01-01'), row)['status'] == 'expired'


def test_query_allocation_and_generality():
    plan = build_query_plan(_load(V34_CONFIG))
    assert [sum(p[0] == k for p in plan) for k in ['A', 'B', 'C']] == [20, 14, 6]
    assert not any('529960' in term or 'ChatGPT Enterprise' in term or 'Logging & Notifications' in term
                   for _, term, _ in plan)


def test_candidate_selection_does_not_require_title_gate_and_spreads_queries():
    rows = [{'vacancy_id': n, 'title': 'Product Lead', 'company_name': 'Example',
             'locations': ['Berlin'], 'query_text': str(n % 3)} for n in range(10)]
    selected = select_candidates(rows, 5)
    assert len({r['query_text'] for r in selected[:3]}) == 3


def test_provider_timestamp_and_whitespace_do_not_represent_change():
    row = {'title': 'Lead', 'description': 'Your tasks\nLead delivery.', 'locations': ['Berlin']}
    result = {'outcome': 'Investigate', 'conditions': {}, 'location': {}}
    before = meaningful_fingerprint(row, result, 'candidate', 'strategy')
    changed = copy.deepcopy(row)
    changed.update(description='Your tasks\nLead   delivery.', source_updated_at='2030-01-01')
    assert meaningful_fingerprint(changed, result, 'candidate', 'strategy') == before
    changed['description'] = 'Your tasks\nLead delivery and manage suppliers.'
    assert meaningful_fingerprint(changed, result, 'candidate', 'strategy') != before


def test_heading_words_inside_sentences_do_not_change_evidence_scope():
    sections = captured_sections('Ihre Aufgaben\nErfüllen Sie die Anforderungen unserer Kunden.\n'
                                 'Ihr Profil\nErfahrung mit Planung erforderlich.\n'
                                 'Wir bieten Ihnen\nFlexible Arbeitszeiten.')
    assert 'Anforderungen unserer Kunden' in sections['duties']
    assert sections['required'] == 'Erfahrung mit Planung erforderlich.'
    assert 'Flexible' not in sections['role']


def test_new_detail_sections_support_existing_qualification_contract():
    from src.career_intelligence.competency_qualification import load_strategy, load_candidate_evidence, qualify_vacancy
    config = load_strategy()
    candidate = load_candidate_evidence(config)
    description = 'Your tasks\nLead technical programs and manage delivery milestones.\nYour profile\nProject management experience.'
    row = {'title': 'Program Manager', 'company_name': 'Test employer', 'description': description,
           'parsed_sections': captured_sections(description), 'locations': ['Berlin']}
    result = qualify_vacancy(row, config=config, candidate=candidate)
    assert result['candidate_evidence_sha256'] == candidate['evidence_sha256']


def test_inline_german_requirements_and_optional_blocks_are_separate():
    sections = captured_sections('So überzeugst du uns: - Ausbildung: Ingenieurstudium erforderlich.\n'
                                 'Meine Kompetenzen\nSoftwareentwicklung für technische Anwendungen.\n'
                                 'Kein Muss, aber von Vorteil\nBereitschaft für Rufbereitschaft.\n'
                                 'Flexikompass - so flexibel ist dieser Job\n37 Wochenstunden.')
    assert 'Ingenieurstudium' in sections['required']
    assert 'Softwareentwicklung' in sections['required']
    assert 'Rufbereitschaft' not in sections['required']
    assert 'Rufbereitschaft' in sections['preferred']
    assert '37 Wochenstunden' not in sections['role']
