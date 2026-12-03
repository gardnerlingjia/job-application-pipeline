"""Production boundary and rollback-database acceptance; no paid or live providers."""
import os
from pathlib import Path

import psycopg
import pytest
from psycopg.types.json import Jsonb

from scripts.run_career_remediation import production_database, preview_database
from src.career_intelligence.opportunity_delivery import load_shortlist, record_action
from src.career_intelligence.discovery_v3 import build_query_plan, _load, V34_CONFIG


def test_production_requires_explicit_activation(monkeypatch):
    monkeypatch.delenv('CAREER_INTELLIGENCE_STRATEGY',raising=False)
    with pytest.raises(ValueError):
        production_database()


def test_preview_and_production_boundaries_are_separate(monkeypatch):
    monkeypatch.setenv('CAREER_INTELLIGENCE_STRATEGY','v3.5')
    monkeypatch.setattr('scripts.run_career_remediation.get_database_config',lambda:{'dbname':'career_remediation_preview'})
    with pytest.raises(ValueError):
        production_database()
    assert preview_database()['dbname']=='career_remediation_preview'


def test_complete_rotation_and_fixed_budget():
    config=_load(V34_CONFIG)
    seen={k:set() for k in config['profiles']}
    for round_number in range(4):
        plan=build_query_plan(config,offset=round_number)
        assert [sum(p[0]==k for p in plan) for k in ['A','B','C']]==[20,14,6]
        for k,term,location in plan:
            seen[k].add((term,location))
    for k,terms in config['profiles'].items():
        assert seen[k]=={(term,loc) for term in terms for loc in ['Berlin','Deutschland']}
    assert config['request_budget']['max_requests_per_run']==120


@pytest.mark.skipif(os.getenv('RUN_V35_DB_TESTS')!='1',reason='restore-only DB opt-in')
def test_persistent_actions_and_idempotent_migration(monkeypatch):
    monkeypatch.setenv('CAREER_INTELLIGENCE_STRATEGY','v3.5')
    config=production_database()
    assert config['dbname']=='career_v35_restore_check', 'Never run destructive fixtures on production'
    with psycopg.connect(**config) as c:
        count=c.execute('SELECT count(*) FROM career_discovery_observations').fetchone()[0]
        migration=Path('db/migrations/115_career_opportunity_delivery.sql').read_text()
        c.execute(migration)
        c.execute(migration)
        vid=c.execute("INSERT INTO career_discovery_vacancies(canonical_key,company_name,title) VALUES ('v35:test-rollback','Fixture','Programme delivery') RETURNING id").fetchone()[0]
        p={'outcome':'Investigate','detail_observed_at':'2026-12-02T00:00:00+00:00','title':'Fixture','company':'Fixture'}
        rid=c.execute("INSERT INTO career_opportunity_reviews(vacancy_id,fingerprint,payload) VALUES (%s,'stable',%s) RETURNING id",(vid,Jsonb(p))).fetchone()[0]
        assert any(i['review_id']==rid for i in load_shortlist(c)['items'])
        record_action(c,rid,'reviewed')
        assert not any(i['review_id']==rid for i in load_shortlist(c)['items'])
        assert any(i['id']==rid for i in load_shortlist(c)['review_history'])
        record_action(c,rid,'dismissed')
        newer=c.execute("INSERT INTO career_opportunity_reviews(vacancy_id,fingerprint,payload) VALUES (%s,'changed',%s) RETURNING id",(vid,Jsonb(p))).fetchone()[0]
        assert not any(i['review_id']==newer for i in load_shortlist(c)['items'])
        assert c.execute('SELECT count(*) FROM career_discovery_observations').fetchone()[0]==count
        c.rollback()


def test_models_not_invoked_by_delivery():
    code=Path('scripts/run_career_remediation.py').read_text()
    assert 'assess_local(' not in code
    assert 'disabled; deterministic only' in code
    assert "IN ('succeeded','degraded')" in code


@pytest.mark.skipif(os.getenv('RUN_V35_DB_TESTS')!='1',reason='restore-only DB opt-in')
def test_interrupted_run_is_preserved_and_excluded_from_rotation(monkeypatch):
    from scripts.run_career_remediation import recover_interrupted_runs
    monkeypatch.setenv('CAREER_INTELLIGENCE_STRATEGY','v3.5')
    config=production_database()
    assert config['dbname']=='career_v35_restore_check'
    with psycopg.connect(**config) as c:
        count=c.execute('SELECT count(*) FROM career_discovery_observations').fetchone()[0]
        run=c.execute("INSERT INTO career_delivery_runs(payload) VALUES (%s) RETURNING id",(Jsonb({'status':'running','rotation_round':999}),)).fetchone()[0]
        recover_interrupted_runs(c)
        status,finished=c.execute("SELECT payload->>'status',completed_at FROM career_delivery_runs WHERE id=%s",(run,)).fetchone()
        assert status=='interrupted' and finished
        maximum=c.execute("SELECT max((payload->>'rotation_round')::int) FROM career_delivery_runs WHERE payload ? 'rotation_round' AND payload->>'status' IN ('succeeded','degraded')").fetchone()[0]
        assert maximum != 999
        assert c.execute('SELECT count(*) FROM career_discovery_observations').fetchone()[0]==count
        c.rollback()


def test_degree_and_generic_delivery_cannot_mask_mandatory_specialist_practice():
    from src.career_intelligence.delivery_assessment import requirement_assessment
    evidence={'approved_education_facts':[{'fact_key':'test.degree','statement':'Engineering degree'}],
              'verified_professional_facts':[{'fact_key':'test.pm','statement':'General delivery evidence',
                 'capability_tags':['technical_program_leadership','program_governance']}]}
    for requirement in [
        'Engineering degree and five years of professional experience in data center transformation.',
        'Abgeschlossenes Studium sowie mehr als 5 Jahre relevante Berufserfahrung im Bereich Cloud-Transformation und IT-Infrastruktur.',
        'Fundierte Kenntnisse in Cloud-Architekturen und Erfahrung in Team- und Projektführung.',
        'Business degree and professional experience in an additional specialist field.',
    ]:
        result=requirement_assessment(requirement,evidence)
        assert result['status']=='unresolved'


def test_v35_primary_payload_does_not_recompute_legacy_market(monkeypatch):
    from scripts import run_product_v1_control_center as server
    from tests.test_product_v1_career_intelligence_control_center import _EmptyConnection
    monkeypatch.setenv('CAREER_INTELLIGENCE_STRATEGY','v3.5')
    monkeypatch.setattr(server._base,'load_product_v1_payload',lambda:{'summary':{},'job_readiness':[],'top_jobs':[]})
    monkeypatch.setattr(server.psycopg,'connect',lambda **kwargs:_EmptyConnection())
    monkeypatch.setattr(server,'_merge_demo_origin_projection',lambda payload:payload)
    monkeypatch.setattr(server,'load_career_intelligence_control_center',lambda payload:{'available':True,'records':[]})
    monkeypatch.setattr(server,'merge_career_intelligence_payload',lambda payload,career:{**payload,'career_intelligence':career})
    monkeypatch.setattr(server,'load_shortlist',lambda conn:{'items':[{'review_id':7}]})
    monkeypatch.setattr(server,'load_monitoring_summary',lambda conn:pytest.fail('Legacy aggregation must not block V3.5 delivery'))
    monkeypatch.setattr(server,'load_market_intelligence',lambda conn:pytest.fail('Use the separate market API'))
    result=server.load_product_v1_payload()
    assert result['career_intelligence']['shortlist']['items']==[{'review_id':7}]
    assert 'V3.5' in result['release']


def test_production_review_endpoint_rejects_foreign_origin_without_writes(monkeypatch):
    from scripts import run_product_v1_control_center as server
    from tests.test_product_v1_career_intelligence_control_center import _handler
    monkeypatch.setenv('CAREER_INTELLIGENCE_STRATEGY','v3.5')
    monkeypatch.setattr(server.psycopg,'connect',lambda **kwargs:pytest.fail('No database write permitted'))
    handler,responses=_handler('/api/v1/career-intelligence/shortlist/actions',{'review_id':1,'action':'applied'})
    handler.headers.update({'Host':'127.0.0.1:8781','Origin':'https://untrusted.example'})
    handler.do_POST()
    assert responses[0][1]==400
