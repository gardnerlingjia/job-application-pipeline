"""Deterministic responsibility/requirement assessment for the isolated delivery path.

No company names, vacancy identifiers, model calls or inferred candidate credentials.
Every positive functional/requirement finding cites approved fact keys and job text.
"""
from __future__ import annotations

import re

from src.career_intelligence.detail_sections import captured_sections
from src.career_intelligence.practical_constraints import travel_context, travel_percentages

POLICY_VERSION = 'delivery-2026-12-03-v35-critical-1'

# Responsibilities, not titles. Each facet maps to independently approved professional evidence.
FACETS = {
    'delivery': (r'projekt|programm|program\b|delivery|rollout|go.live|release|umsetzung|einführ|implement',
                 {'technical_program_leadership', 'product_delivery', 'program_governance'}),
    'governance': (r'risik|risk|meilenstein|milestone|abhängig|dependenc|budget|governance|portfolio',
                   {'program_governance', 'technical_program_leadership'}),
    'requirements': (r'anforder|requirements|fachbereiche|stakeholder|funktionsübergreifend|business.{0,30}techn|fachlich.{0,30}techn|workshop',
                     {'technical_business_translation', 'product_delivery'}),
    'transformation': (r'transformat|change|veränder|prozessmanagement|prozessdokument|process management|prozess.{0,25}(optim|harmon|verbesser)|process.{0,25}(improv|optim)|digitalisier',
                       {'transformation_execution', 'process_quality_management'}),
    'product': (r'roadmap|produktvision|product vision|backlog|user stor|produktentwicklung|product development|produktbereich',
                {'product_delivery', 'technical_program_leadership'}),
    'international_business': (r'market entry|markteintritt|marktstrategie|business development|geschäftsentwicklung|partnerschaft|partnership|expansion',
                               {'market_strategy_execution', 'international_business_development', 'market_entry_expansion', 'technology_partnerships'}),
    'quality': (r'qualitätsmanagement|quality management|qualitätssicherung|quality assurance|iso 9000|korrekturmaßnahmen|corrective action',
                {'process_quality_management', 'product_delivery'}),
    'enablement': (r'schulung|training|befähig|enablement|moderation|vermitteln',
                   {'technical_business_translation', 'transformation_execution'}),
}
FAMILIES = {
    'programme_delivery': {'delivery', 'governance', 'requirements'},
    'transformation_implementation': {'transformation', 'requirements', 'delivery'},
    'technical_product': {'product', 'requirements', 'delivery'},
    'international_business': {'international_business', 'requirements', 'governance'},
    'process_quality': {'quality', 'transformation', 'governance'},
    'enablement': {'enablement', 'requirements', 'transformation'},
}
# Explicit specialist requirements stay unresolved unless separately approved evidence exists.
# Broad PM evidence never resolves these. These are capabilities, not industry vetoes.
SPECIALISTS = {
    'cloud_infrastructure': r'cloud.architekt|cloud.architect|sovereign.cloud|rechenzentrum|rechenzentrums|data.cent(?:er|re)|it.infrastruktur|it infrastructure|finanzdienstleister|regulatorisch.{0,45}finanz',
    'crm_operations': r'crm.{0,35}(operations|kampagn|campaign)|(?:campaign|kampagn).{0,55}(built|sent|versend|erstellt)|(?:salesforce|dynamics 365|power platform)',
    'materials_processing': r'laminier|laminat|ultraschall|ultrasonic|folien|mikroelektron|microelectronic',
    'facilities_design': r'facilities|industrial buildings|laboratories|hvac|structural|fire protection|calculations|revit|navisworks|\bbim\b|\btga\b',
    'commercial_imaging': r'retouch|photoshop|commercial photography|photo production|lighting|styling',
    'planning_permitting': r'bauleitplan|genehmigungsrecht|planungsrecht|flächensicherung|bimschg',
    'clinical_practice': r'berufserfahrung im gesundheitswesen|klinisch.{0,50}(anforder|prozess)|stationär.{0,30}versorgung|integration von ki.lösungen in klinische',
    'production_ai': r'berufserfahrung.{0,70}(?:ki.|genai|automatisierung)|(?:production|produktiv\w*).{0,60}(?:ai|ki|llm|system)|(?:ai|ki|llm|automatisierungs|automatisierungs|automatisierung).{0,70}(?:production|produktivbetrieb)|(?:enterprise|live business).{0,30}(?:automations?|operations)|productive systems',
    'specialist_engineering': r'transformatoren|schaltanlagen|schutztechnik|stationsleittechnik|programmier. und analyse.sprachen|programmiersprachen|deep learning|maschinelles lernen|spec.driven|agentische.{0,30}coding|software.architekt|cloud engineer|catia|enovia|3dexperience|lastfluss|redispatch|engpassmanagement|r[ií]b i[tT]wo|sps.program|fundiert.{0,35}(?:azure|windows server)|active directory|causal inference|a/b testing|databricks|uipath|process mining|celonis|langgraph|langchain',
    'specialist_tenure': r'(?:[4-9]|five|eight)\+? (?:years|jahre).{0,100}(?:software develop|recommendation|personalization|retouch)|leading global management consulting firm|manufacturing networks|factory network|fertigungsnetz',
    'recruiting_operations': r'recruiting.prozess|betriebsratsanhörung|bewerbermanagementsystem',
    'people_management': r'disziplinar|disciplinary|hiring|recruit engineers|people leadership|performance (?:reviews|management)|personalverantwort|mitarbeitergespräch|lead.{0,50}develop.{0,40}(?:teams|employees)',
    'domain_practice': r'pharmakant|chemikant|produktionsfachkraft|arzneimittelherstellung|produktionsanlagen|wissenschaftliche publikation|public health|versorgungsforschung|manufacturing environments|shopfloor|six sigma|sap s/4hana|sap ariba|versicherungskernsystem|systemarchitekturen in versicherungen|life.sciences.industrie|pharma.{0,35}(?:erfahrung|experience)|hr.themen|personalwirtschaftlich|aufenthalts.{0,15}arbeitsrecht|berufsanerkennungsverfahren|epc.verträg|inspektions.{0,20}testplän|inspection.{0,20}test plan|turnkey|erp.anbietern|datenmigration|fördermittel|chemieingenieur|chemisches fachwissen',
}
OPTIONAL = r'idealerweise|ideally|preferred|wünschenswert|von vorteil|a plus|kein muss|nice.to.have|gerne auch|vorzugsweise|an advantage|ein plus|optional|not required|nicht erforderlich'


def clauses(text):
    # Avoid splitting e.g. / z. B.; keep quotes traceable to captured source text.
    return [x.strip(' \t-*•') for x in re.split(r'\n+|;|(?<!\b[A-Za-zÄÖÜäöü]\.)(?<!bzw\.)(?<=[.!?])\s+(?!etc\.)', text)
            if len(x.strip()) > 12]


def hit(pattern, text):
    return bool(re.search(pattern, text, re.I))


def fact_refs(candidate, tags):
    return [f for f in candidate.get('verified_professional_facts', [])
            if set(f.get('capability_tags', [])) & set(tags)]


def practical_assessment(row, description, required_text):
    places = row.get('locations') or [row.get('location_text', '')]
    location = ' · '.join(places)
    berlin = hit(r'\bberlin\b', location)
    remote = hit(r'100\s*%.{0,20}remote.{0,40}(?:deutschland|germany)|remote innerhalb deutschlands|deutschlandweit.{0,15}(?:remote|homeoffice)', description)
    # Named job base in body is independent of the provider's geographic metadata.
    body_bases = re.findall(r'(?:am standort|standort\s*:|based in)\s+([^\n.!;]{2,65})', description, re.I)
    conflict = berlin and any(hit(r'\b(?:AMB|Amberg|München|Munich|Hamburg|Krefeld|Stuttgart)\b', b)
                              and not hit(r'berlin|oder|or\b', b) for b in body_bases)
    travel = [c for c in clauses(description) if hit(r'\btravel\b|reisebereitschaft|reisetätig|dienstreis|travel to|willing to travel|reisen|travel internationally|travel globally|reis\w* national', c)]
    travel = [c for c in travel if not hit(OPTIONAL + r'|no travel|travel (?:is )?not required|keine reise|nicht erforderlich', c)]
    attached_quantities = [q for t in travel for q in travel_percentages(travel_context(t.lower()))]
    percentages = [int(n) for q in attached_quantities for n in re.findall(r'(\d{1,3})\s*%', q)]
    percent = max(percentages) if percentages else None
    constraints = [c for c in clauses(description) if hit(r'wochenstunden|hours per week|tage.{0,20}(?:büro|office)|days.{0,25}office|mobile.{0,15}arbeit|mobiles arbeiten|hybrid|befristet|\d[.,]\d{3}\s*€|grünheide|remote', c)]
    return {'berlin_supported': berlin or remote, 'location_conflict': conflict,
            'body_base_evidence': body_bases, 'advertised_location': location,
            'travel_evidence': travel, 'travel_percent': percent,
            'travel_quantity_evidence': attached_quantities,
            'travel_status': 'quantified' if percent is not None else 'required_frequency_unknown' if travel else 'not_stated',
            'conditions': constraints[:8],
            'uncertainties': (['Provider location and description workplace conflict; confirm the actual base.'] if conflict else [])
                + ([] if berlin or remote else ['Berlin-compatible employment is not established.'])
                + (['Confirm destinations, overnight stays and travel frequency.'] if travel and percent is None else [])}


def requirement_assessment(text, candidate):
    """Resolve only explicit approved evidence; unknown specialisms never become matches."""
    tags = set()
    specialty = [key for key, pattern in SPECIALISTS.items() if hit(pattern, text)]
    status, basis, refs = 'unresolved', 'No specific approved evidence establishes this requirement.', []
    if specialty:
        basis = 'Specialist evidence required: ' + ', '.join(specialty) + '; broad delivery experience is not a substitute.'
    elif hit(r'studium|degree|hochschul|bachelor|master', text) and hit(r'berufserfahrung|years.{0,30}experience|professional experience|work experience', text):
        basis = 'Compound education and experience requirement: the degree does not establish the additional required tenure or specialist practice; verify each part.'
    elif hit(r'sap s/4|sap ariba|fachkenntnisse|certifi|zertifiz|promotion|doctorate|phd', text):
        basis = 'A specific qualification or practice is stated; degree or generic delivery evidence alone cannot resolve the full requirement.'
    elif hit(r'\b(?:studium|hochschulstudium|degree|bachelor|master|ausbildung)\b', text):
        education = candidate.get('approved_education_facts', [])
        generic = hit(r'hochschulabschluss|wirtschaft|bwl|business|industrial|ingenieurwissenschaft|engineering|abgeschlossen.{0,20}studium|hochschulstudium', text)
        restricted = hit(r'maschinenbau|mechatronik|chemie|physik|material|werkstoff|kunststoff|verfahrenstechnik|elektrotechnik|humanmedizin', text)
        if education and generic and not restricted:
            refs = education
            status, basis = 'matched', 'Approved industrial/business engineering and MBA education supports the stated field/comparable route; employer equivalence remains subject to confirmation.'
        else:
            basis = 'Verify whether the approved qualification meets the stated specialist field/equivalence.'
    elif hit(r'reisebereitschaft|reisetätig|reisen|travel', text):
        basis = 'Confirm willingness, frequency and destinations against the approved working preferences.'
    elif hit(r'\b(?:deutsch\w*|german|englisch\w*|english)\b', text):
        language = candidate.get('candidate_context', {}).get('languages', {})
        if language and not hit(r'c2|english.{0,25}c1|englisch.{0,35}c1|deutsch.{0,15}englisch.{0,25}c1|verhandlungssicher.{0,20}englisch|englisch verhandlungssicher', text):
            status, basis = 'matched', 'Approved CV: German near-native; English fluent. Proficiency evidence, not a certificate.'
            refs = [{'fact_key': 'candidate_context.languages', 'statement': language.get('text', '')}]
        else:
            basis = 'Confirm the specified language level; fluent does not establish a formal C1/C2 level.'
    elif hit(r'servicenow|workday|sap\b|knowledge management|operating models|use.case|data science|jira|confluence|power bi|power query|excel|sharepoint|bewerbermanagement|ats\b|führerschein|polarion|azure devops|cloud.native|microservices|event.driven|hypercare|sql|vba|code|\bpython\b|ki.gestützt|ki.tools|ai.tools|genai|generativ|llm|rag\b', text):
        basis = 'Validate the named tool/technical practice and its required professional context; portfolio familiarity alone does not establish it.'
    else:
        if hit(r'projekt|programm|program|project|agil|scrum|delivery|governance|risiko|risk|budget|meilenstein', text):
            tags |= {'technical_program_leadership', 'program_governance', 'product_delivery'}
        if hit(r'prozessmanagement|prozess.{0,35}(analys|optim)|process.{0,35}(analys|improv)|change|transformat', text):
            tags |= {'process_quality_management', 'transformation_execution'}
        if hit(r'kommunikation|communication|moderation|präsentation|presentation|konflikt|stakeholder|interdisziplin|teamfähig|teamgeist|partner|zusammenarbeit|anforderung|requirements', text):
            tags |= {'technical_business_translation', 'executive_stakeholder_management', 'cross_functional_execution', 'stakeholder_coordination'}
        if hit(r'interkultur|international|kultur', text):
            tags |= {'international_cross_border'}
        if hit(r'analytisch|strategisch|strukturier|eigenständig|selbstständig|selbständig|eigeninitiative|organisations|lösungsorient|organisationstalent|organisation|überzeugung|lern|neugier|motivation', text):
            tags |= {'market_strategy_execution', 'program_governance', 'market_entry_expansion', 'technical_business_translation'}
        refs = fact_refs(candidate, tags)
        # Do not silently convert years of a different specialism or managerial scale.
        if refs and not hit(r'\d+\s*(?:jahre|years)|years of|fünf|five|organisationsweit|enterprise.wide|unternehmensweit|vertrags|contract|recruit|personalwesen|marktkennt|industry experience', text):
            status, basis = 'matched', 'Approved professional examples support this transferable requirement; no specialist tenure or authority inferred.'
        elif refs:
            basis = 'Related professional evidence exists; exact tenure, scope or contractual responsibility needs verification.'
    return {'text': text, 'status': status, 'basis': basis, 'specialisms': specialty,
            'candidate_fact_keys': [f['fact_key'] for f in refs],
            'candidate_evidence': [f.get('statement', '') for f in refs]}


def assess_delivery(row, candidate):
    text = row.get('description') or ''
    sec = captured_sections(text)
    duty_clauses = clauses(sec['duties'])
    # Unstructured content is retained but never enough to prove a strong recommendation.
    role_clauses = duty_clauses or clauses(sec['unstructured'])
    facets = []
    for key, (pattern, tags) in FACETS.items():
        quotes = [c for c in role_clauses if hit(pattern, c)]
        facts = fact_refs(candidate, tags)
        if quotes and facts:
            facets.append({'competency': key, 'job_evidence': [{'text': c} for c in quotes[:2]],
                           'candidate_evidence': [f['statement'] for f in facts],
                           'candidate_fact_keys': [f['fact_key'] for f in facts],
                           'evidence_status': 'cv_verified_professional', 'transferable': True})
    keys = {f['competency'] for f in facets}
    family = max(FAMILIES, key=lambda k: len(keys & FAMILIES[k]))
    family_coverage = len(keys & FAMILIES[family]) / len(FAMILIES[family])
    # Count distinct responsibility facets, not generic matched words or title seniority.
    functional = 'strong_transferable' if family_coverage == 1 and duty_clauses else 'plausible_transferable' if family_coverage >= 2/3 else 'limited_transferable'
    mandatory, preferred = [], []
    for c in clauses(sec['required']):
        # Parenthetic preferences must not consume the mandatory clause after them.
        for optional_part in re.findall(r'\([^()]*\)', c):
            if hit(OPTIONAL, optional_part):
                preferred.append(optional_part)
                c = c.replace(optional_part, '')
        optional = re.search(OPTIONAL, c, re.I)
        if optional and optional.start() < 15:
            preferred.append(c)
            continue
        if optional and re.search(r'(?:ist|sind|are|is)\s*$', c[:optional.start()], re.I):
            preferred.append(c)
            continue
        if optional:
            # Keep the mandatory prefix while moving only the qualified suffix.
            prefix, suffix = c[:optional.start()].rstrip(' ,;:'), c[optional.start():]
            preferred.append(suffix)
            if len(prefix) > 20:
                mandatory.append(prefix)
        else:
            mandatory.append(c)
    preferred.extend(clauses(sec['preferred']))
    # Explicit mandatory text in malformed/unstructured headings is not discarded.
    for c in clauses(sec['unstructured']):
        if hit(r'must.have|muss.anforder|mandatory|required|voraussetzung', c) and c not in mandatory:
            mandatory.append(c)
    requirements = [requirement_assessment(c, candidate) for c in mandatory]
    confirmed = row.get('review_confirmed_requirement_gap')
    if confirmed:
        requirements.append({'text': confirmed, 'status': 'confirmed_gap', 'basis': 'Explicit reviewed requirement gap.', 'specialisms': [], 'candidate_fact_keys': [], 'candidate_evidence': []})
    unresolved = [r for r in requirements if r['status'] != 'matched']
    specialist = sorted({s for r in unresolved for s in r['specialisms']})
    specialist_duties = [k for k, pattern in SPECIALISTS.items()
                         if k != 'people_management' and any(hit(pattern, c) for c in role_clauses)]
    ownership = [c for c in role_clauses if hit(r'verantwort|own|accountab|entscheid|decision|weisungsbefug|priorisier|gestalt|lead|leit\w*', c)]
    implementation = [c for c in role_clauses if hit(r'umsetz|implement|rollout|go.live|release|einführ|deploy|build|entwick|abnahme|deliver', c)]
    administrative = [c for c in role_clauses if hit(r'(?:hauptsächlich|primarily|predominantly|überwiegend).{0,80}(?:report|administrat|meeting|koordination)|reine bestandsverwaltung', c)]
    people = [r['text'] for r in requirements if 'people_management' in r['specialisms']]
    leadership_facts = fact_refs(candidate, {'cross_functional_execution', 'technical_program_leadership', 'market_strategy_execution', 'market_entry_expansion', 'transformation_execution'})
    practical = practical_assessment(row, text, sec['required'])
    evidence = {'vacancy_content': row.get('detail_status', 'unknown'),
                'responsibilities_separated': bool(duty_clauses),
                'requirements_separated': bool(requirements),
                'approved_professional_evidence': bool(candidate.get('verified_professional_facts')),
                'truncated_content': hit(r'lesen sie die vollständige jobbeschreibung|read the full job description|description truncated', text)}
    strong = functional == 'strong_transferable' and not specialist and not specialist_duties
    # Industry novelty is never a veto. Domain practice is kept distinct from functional transfer.
    domain = {'status': 'specific_practice_unresolved' if specialist else 'no_confirmed_domain_barrier',
              'required_specialisms': specialist,
              'note': 'No industry experience inferred; preferred domain knowledge is not a mandatory gap.'}
    priority = (3 if strong else 2 if functional != 'limited_transferable' and not specialist else 1)
    return {'functional_fit': {'status': functional, 'role_family': family, 'evidence': facets,
                               'responsibility_coverage': family_coverage},
            'domain_fit': domain, 'mandatory_requirements': requirements,
            'preferred_qualifications': preferred, 'evidence_completeness': evidence,
            'specialist_duties': specialist_duties,
            'leadership': {'ownership_evidence': ownership[:3], 'implementation_evidence': implementation[:3],
                           'mandatory_people_management': people,
                           'candidate_scope': 'Lateral technical delivery, international coordination, transformation work packages and entrepreneurial market development; no disciplinary management inferred.',
                           'candidate_fact_keys': [f['fact_key'] for f in leadership_facts],
                           'administrative_dominance_evidence': administrative,
                           'independent_time': 'Unknown; confirm meeting load and protected individual working time.',
                           'team_size': 'Not established', 'decision_authority': 'Responsibility signals; verify actual decision rights.'},
            'practical': practical,
            'ranking': {'functional_priority': priority,
                        'specialist_requirement_count': len(specialist),
                        'unresolved_requirement_count': len(unresolved),
                        'implementation_supported': bool(implementation),
                        'administrative_dominance': bool(administrative),
                        'requirements_separated': bool(requirements),
                        'requirements_matched': sum(r['status'] == 'matched' for r in requirements)}}
