"""Captured public regression cases plus adversarial, employer-independent checks."""
import json
from pathlib import Path

import pytest

from src.career_intelligence.delivery_assessment import assess_delivery, FACETS
from src.career_intelligence.opportunity_delivery import recommend, ranking_key
from src.career_intelligence.detail_sections import captured_sections
from src.career_intelligence.discovery_v3 import build_query_plan, _load, V34_CONFIG
from tests.career_intelligence.test_remediation_delivery import qualification

PRIVATE_CASES = Path('.runtime/acceptance/final_matching_cases.json')
if not PRIVATE_CASES.exists():
    pytest.skip('Private acceptance snapshot is not published', allow_module_level=True)
CASES = {r['vacancy_id']: r for r in json.loads(PRIVATE_CASES.read_text())}


def candidate():
    # Synthetic capability evidence. Actual approved evidence is evaluated separately
    # in the private preview report, never embedded in public test fixtures.
    tags = sorted(set().union(*(tags for _, tags in FACETS.values())))
    return {'verified_professional_facts': [{'fact_key': 'test.professional',
        'statement': 'Approved lateral technical delivery and transformation examples.',
        'capability_tags': tags}], 'approved_education_facts': [{'fact_key': 'test.degree',
        'statement': 'Industrial engineering degree'}],
        'candidate_context': {'languages': {'text': 'German near-native; English fluent'}}}


@pytest.mark.parametrize('identifier', [787,210,51,4])
def test_recovery_is_responsibility_grounded(identifier):
    r = recommend(CASES[identifier], qualification(), candidate())
    assert r['outcome'] in {'Investigate', 'Consider applying'}
    assert r['functional_fit']['status'] == 'strong_transferable'
    assert r['evidence_completeness']['requirements_separated']
    assert not r['domain_fit']['required_specialisms']
    assert all(m['candidate_fact_keys'] and m['job_evidence'] for m in r['matches'])


@pytest.mark.parametrize('identifier,specialism', [(202,'crm_operations'),(2,'materials_processing'),(854,'facilities_design'),(359,'commercial_imaging')])
def test_specialist_requirements_are_not_satisfied_by_generic_delivery(identifier,specialism):
    r = recommend(CASES[identifier], qualification(), candidate())
    assert r['outcome'] != 'Consider applying'
    assert specialism in r['domain_fit']['required_specialisms']
    assert all(req['status'] != 'matched' for req in r['mandatory_requirements'] if req['specialisms'])
    assert r['ranking']['functional_priority'] < 3


def test_lateral_authority_is_supported_without_inventing_people_management():
    r = recommend(CASES[787], qualification(), candidate())
    assert r['outcome'] == 'Consider applying'
    assert not r['leadership']['mandatory_people_management']
    assert any('Weisungsbefugnis' in e for e in r['leadership']['ownership_evidence'])
    assert any('IPMA' in e for e in r['preferred_qualifications'])
    assert not any('IPMA' in e['text'] for e in r['mandatory_requirements'])
    assert recommend(CASES[854], qualification(), candidate())['leadership']['mandatory_people_management']


def test_unknown_industry_and_title_do_not_change_evidence_assessment():
    original = recommend(CASES[787], qualification(), candidate())
    altered = recommend({**CASES[787], 'company':'Unseen employer', 'title':'Implementation Specialist'}, qualification(), candidate())
    assert altered == original
    assert ranking_key({**original, 'title':'Head', 'vacancy_id':1}) == ranking_key({**original, 'title':'Specialist', 'vacancy_id':1})


def test_confirmed_specialist_gap_overrides_even_strong_functional_fit():
    r = recommend({**CASES[787], 'review_confirmed_requirement_gap':'Required licence confirmed absent'}, qualification(), candidate())
    assert r['outcome'] == 'Not suitable'


def test_insufficient_evidence_is_not_a_competency_threshold():
    row = {'description':'Your tasks\nDevelop optical circuits and laboratory apparatus.\nRequirements\nOptics PhD required.', 'detail_status':'substantive'}
    assert recommend(row, qualification(), candidate())['outcome'] != 'Insufficient evidence'
    assert recommend({**row,'detail_status':'failed'}, qualification(), candidate())['outcome'] == 'Insufficient evidence'
    assert recommend(row, qualification(), {})['outcome'] == 'Insufficient evidence'


def test_bilingual_preferred_and_required_headings_and_wrapping():
    s = captured_sections("What you’ll do\nLead implementation.\nWhat you’ll bring\nDelivery experience.\nPreferred qualifications\nSector knowledge.\nBenefits\nA good pension.")
    assert 'Delivery experience' in s['required']
    assert 'pension' not in s['required']
    s = captured_sections(CASES[193]['description'])
    assert 'Muss-Anforderungen' not in s['required']
    assert 'Kann-Anforderungen' not in s['required']
    assert s['preferred']


def test_conflicting_base_does_not_get_berlin_pass():
    r = assess_delivery(CASES[1], candidate())
    assert r['practical']['location_conflict']


def test_four_round_cycle_executes_every_configured_query_with_unchanged_allocation():
    c = _load(V34_CONFIG)
    observed = {k:set() for k in c['profiles']}
    for round_number in range(4):
        plan = build_query_plan(c,offset=round_number)
        assert len(plan)==40
        assert [sum(p[0]==k for p in plan) for k in ['A','B','C']] == [20,14,6]
        for k,term,place in plan:
            observed[k].add((term,place))
    for k,terms in c['profiles'].items():
        assert observed[k] == {(term,place) for term in terms for place in ['Berlin','Deutschland']}
    assert c['request_budget']['max_requests_per_run']==120
    assert any('Programme Director'==t for t in c['profiles']['A'])
    assert any('Leitung KI-Transformation'==t for t in c['profiles']['B'])


def test_compound_qualification_does_not_pass_on_degree_alone():
    from src.career_intelligence.delivery_assessment import requirement_assessment
    r = requirement_assessment('Abgeschlossenes Studium und Fachkenntnisse in SAP S/4HANA Sourcing & Procurement erforderlich.',candidate())
    assert r['status']=='unresolved'


def test_truncated_content_is_insufficient_even_with_generic_fit():
    row = {**CASES[787], 'description': CASES[787]['description']+' Lesen Sie die vollständige Jobbeschreibung auf der Seite des Partners.'}
    assert recommend(row,qualification(),candidate())['outcome']=='Insufficient evidence'


def test_travel_quantity_must_belong_to_travel_not_remote_percentage():
    from src.career_intelligence.delivery_assessment import practical_assessment
    a = practical_assessment({'locations':['Berlin']}, '100% remote. Willing to travel to project sites.', '')
    assert a['travel_percent'] is None
    a = practical_assessment({'locations':['Berlin']}, 'Travel: approximately 30%.', '')
    assert a['travel_percent']==30
    a = practical_assessment({'locations':['Berlin']}, 'No travel required.', '')
    assert not a['travel_evidence']


def test_concatenated_and_german_question_headings():
    s=captured_sections('Verantwortlichkeiten und AufgabenDu implementierst Lösungen.\nDein ProfilWir erwarten API-Entwicklung.\nBenefits\n30 Tage Urlaub.')
    assert 'implementierst' in s['duties']
    assert 'API-Entwicklung' in s['required']
    s=captured_sections('Was tragen Sie bei?\nTechnische Projektabwicklung.\nWas bringen Sie mit?\nFundierte Kenntnisse der Schutztechnik.\nWas bieten wir Ihnen?\nMobiles Arbeiten.')
    assert 'Schutztechnik' in s['required']
    assert 'Mobiles Arbeiten' not in s['required']
