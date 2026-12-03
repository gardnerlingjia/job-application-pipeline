"""Bounded public-page enrichment with append-only local evidence."""
from __future__ import annotations

from datetime import UTC, datetime, timedelta
import html
import ipaddress
import json
import re
import socket
import time
from urllib.parse import urljoin, urlsplit

from html.parser import HTMLParser
import requests
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

from src.career_intelligence.competency_qualification import digest
from src.career_intelligence.market_intelligence import observation_description

PLAUSIBLE = re.compile(r'programm|program|projekt|project|product|produkt|transformation|'
                       r'improvement|verbesserung|enablement|automation|automatisierung|'
                       r'genai|generative|learning|china|international', re.I)


class DetailBudget:
    def __init__(self, maximum=50, transport=None):
        self.maximum = maximum
        self.calls = 0
        self.session = transport or requests.Session()
        if transport is None:
            self.session.trust_env = False

    def get(self, url):
        for redirect in range(4):
            parsed = urlsplit(url)
            if parsed.scheme != 'https' or parsed.username or parsed.password or parsed.port not in (None, 443):
                raise ValueError('Only public HTTPS vacancy pages are permitted')
            addresses = socket.getaddrinfo(parsed.hostname, 443, type=socket.SOCK_STREAM)
            if not addresses or any(not ipaddress.ip_address(a[4][0]).is_global for a in addresses):
                raise ValueError('Non-public destination blocked')
            response = None
            for attempt in range(2):
                if self.calls >= self.maximum:
                    raise RuntimeError('Detail request budget exhausted')
                self.calls += 1
                response = self.session.get(url, timeout=20, allow_redirects=False,
                    headers={'User-Agent': 'CareerIntelligence/3.4 public vacancy review'}, stream=True)
                if response.status_code in (429, 500, 502, 503, 504) and attempt == 0:
                    response.close()
                    time.sleep(1)
                    continue
                break
            if response.status_code in (301, 302, 303, 307, 308):
                url = urljoin(url, response.headers['Location'])
                response.close()
                continue
            response.raise_for_status()
            chunks, length = [], 0
            for chunk in response.iter_content(65536):
                length += len(chunk)
                if length > 2_000_000:
                    response.close()
                    raise ValueError('Oversized detail page')
                chunks.append(chunk)
            encoding = response.encoding or 'utf-8'
            response.close()
            return url, b''.join(chunks).decode(encoding, errors='replace')
        raise ValueError('Redirect limit exceeded')


def text(value):
    return re.sub(r'<[^>]+>', '\n', html.unescape(str(value or ''))).strip()


def tokens(value):
    return set(re.findall(r'[\wäöüß]{3,}', str(value).casefold())) - {
        'gmbh', 'company', 'group', 'div', 'the', 'und', 'der', 'die', 'das', 'mwd'}


def posting_objects(value):
    if isinstance(value, list):
        for item in value:
            yield from posting_objects(item)
    elif isinstance(value, dict):
        types = value.get('@type', [])
        if types == 'JobPosting' or (isinstance(types, list) and 'JobPosting' in types):
            yield value
        yield from posting_objects(value.get('@graph', []))


class StructuredScripts(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=False)
        self.active = False
        self.current = []
        self.scripts = []

    def handle_starttag(self, tag, attrs):
        if tag == 'script' and dict(attrs).get('type') == 'application/ld+json':
            self.active = True
            self.current = []

    def handle_data(self, data):
        if self.active:
            self.current.append(data)

    def handle_endtag(self, tag):
        if tag == 'script' and self.active:
            self.scripts.append(''.join(self.current))
            self.active = False


def extract_posting(page, row):
    # Existing SmartRecruiters adapter exposes public detail JSON, not an HTML page.
    if page.lstrip().startswith('{') and row.get('source_key', '').startswith('smartrecruiters:'):
        data = json.loads(page)
        if str(data.get('id')) != str(row.get('source_job_id')):
            return {'status': 'identity_conflict', 'description': '',
                    'evidence': {'reason': 'Provider job ID does not match'}}
        sections = (data.get('jobAd') or {}).get('sections', {})
        description = '\n'.join(str(part.get('text', '')) for part in sections.values()
                                if isinstance(part, dict))
        post = {'@type': 'JobPosting', 'title': data.get('name'),
                'hiringOrganization': data.get('company'), 'description': description}
        page = '<script type="application/ld+json">' + json.dumps(post) + '</script>'
    parser = StructuredScripts()
    parser.feed(page)
    postings = []
    for script in parser.scripts:
        try:
            postings.extend(posting_objects(json.loads(script)))
        except (ValueError, TypeError):
            continue
    title_tokens = tokens(row['title'])
    company_tokens = tokens(row['company_name'])
    for post in postings:
        title = text(post.get('title'))
        employer = (post.get('hiringOrganization') or {}).get('name', '')
        title_overlap = len(title_tokens & tokens(title)) / max(1, len(title_tokens))
        if title_overlap < .65 or not company_tokens & tokens(employer):
            continue
        valid_through = post.get('validThrough')
        if valid_through:
            try:
                until = datetime.fromisoformat(valid_through.replace('Z', '+00:00'))
                if until.tzinfo is None:
                    until = until.replace(tzinfo=UTC)
                if until < datetime.now(UTC):
                    return {'status': 'expired', 'description': text(post.get('description')),
                            'evidence': {'reason': 'Source closing date elapsed', 'valid_through': valid_through}}
            except (ValueError, AttributeError):
                pass
        description = text(post.get('description'))
        if len(description) < 400:
            return {'status': 'insufficient', 'description': description,
                    'evidence': {'reason': 'Structured description lacks substantive content'}}
        duty = re.search(r'aufgaben|responsibilit|duties|you will|rolle|role|verantwort|gestalt|lead', description, re.I)
        requirements = re.search(r'profil|qualif|require|bring|erfahrung|kenntnis|skills|experience', description, re.I)
        if not duty or not requirements:
            return {'status': 'insufficient', 'description': description,
                    'evidence': {'reason': 'Duties and requirements not both evidenced'}}
        # A software title must not be silently assessed against an unrelated process role.
        if 'software' in title.casefold() and not re.search(r'software|digital|application|anwendung', description, re.I):
            return {'status': 'identity_conflict', 'description': description,
                    'evidence': {'reason': 'Software title conflicts with description content'}}
        return {'status': 'substantive', 'description': description,
                'evidence': {'title': title, 'employer': employer, 'identity_check': 'title_employer',
                             'employment_type': post.get('employmentType'),
                             'job_location': post.get('jobLocation'),
                             'valid_through': post.get('validThrough'),
                             'original_url': post.get('url'), 'extractor_version': 'jsonld-v1'}}
    return {'status': 'identity_unverified', 'description': '',
            'evidence': {'reason': 'No matching structured JobPosting; manual source review required'}}


def select_candidates(rows, limit=20):
    viable = [r for r in rows if r.get('lifecycle_status') != 'removed'
              and not re.fullmatch(r'CARIAD(?: SE)?', r['company_name'], re.I)]
    viable.sort(key=lambda r: (bool(r.get('recently_assessed')),
                              not any('berlin' in x.casefold() for x in r.get('locations', [])),
                              r['vacancy_id']))
    plausible = [r for r in viable if PLAUSIBLE.search(r['title'])]
    other = [r for r in viable if not PLAUSIBLE.search(r['title'])]
    # Round-robin query families prevents one broad search or late employer board
    # from occupying every enrichment slot.
    groups = {}
    for row in plausible:
        groups.setdefault(row.get('query_text') or row.get('source_key'), []).append(row)
    ordered = []
    while any(groups.values()):
        for group in groups.values():
            if group:
                ordered.append(group.pop(0))
    return (ordered[:max(1, int(limit * .8))] + other[:limit // 5] +
            ordered[max(1, int(limit * .8)):])[:limit]


def enrich(conn, row, budget, now=None):
    now = now or datetime.now(UTC)
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute("""SELECT * FROM career_detail_observations WHERE vacancy_id=%s
            AND status='substantive' ORDER BY id DESC LIMIT 1""", (row['vacancy_id'],))
        cached = cur.fetchone()
    changed = row.get('source_updated_at')
    if cached and cached['observed_at'] > now - timedelta(days=7) and (
            not changed or changed <= cached['observed_at']):
        return cached, True
    url = row.get('source_url') or ''
    if row.get('source_key') == 'bundesagentur_fuer_arbeit':
        url = 'https://www.arbeitsagentur.de/jobsuche/jobdetail/' + row['source_job_id']
    try:
        existing, origin = observation_description(row)
        if len(existing) >= 400 and row.get('source_key', '').startswith(('greenhouse:', 'smartrecruiters:')):
            result = {'status': 'substantive', 'description': text(existing),
                      'evidence': {'extractor_version': 'stored-provider-v1'}}
            url = origin or url
        else:
            url, page = budget.get(url)
            result = extract_posting(page, row)
    except (requests.RequestException, ValueError, RuntimeError, OSError) as exc:
        result = {'status': 'failed', 'description': '',
                  'evidence': {'reason': str(exc)[:300], 'error_type': type(exc).__name__}}
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute('''INSERT INTO career_detail_observations
            (vacancy_id,status,source_url,description,content_hash,evidence)
            VALUES (%s,%s,%s,%s,%s,%s) RETURNING *''',
            (row['vacancy_id'], result['status'], url, result['description'],
             digest(result['description']), Jsonb(result['evidence'])))
        record = cur.fetchone()
    # Keep historical successful evidence, but do not disguise a failed refresh as a new success.
    return record, False
