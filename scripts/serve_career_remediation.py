"""Loopback-only preview of the existing Control Center; isolated review actions."""
from __future__ import annotations

import json
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

import psycopg

from scripts.run_career_remediation import preview_database
from src.career_intelligence.opportunity_delivery import load_shortlist, record_action

ROOT = Path(__file__).resolve().parents[1]
PORT = 8782


class Handler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(ROOT/'frontend/control-center/dist'), **kwargs)

    def send_json(self, data, status=200):
        body = json.dumps(data, default=str).encode()
        self.send_response(status)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Cache-Control', 'no-store')
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):  # noqa: N802
        if self.headers.get('Host') not in {f'127.0.0.1:{PORT}', f'localhost:{PORT}'}:
            self.send_json({'error': 'Invalid host'}, 403)
            return
        path = urlsplit(self.path).path
        if path in {'/api/v1/product-v1', '/api/v1/career-intelligence/shortlist'}:
            try:
                with psycopg.connect(**preview_database(),
                        options='-c default_transaction_read_only=on') as conn:
                    shortlist = load_shortlist(conn)
                if path.endswith('shortlist'):
                    self.send_json(shortlist)
                else:
                    payload = {'summary': {}, 'job_readiness': [], 'top_jobs': [],
                               'source_connector_overview': {'sources': [], 'summary': {}},
                               'career_intelligence': {'available': True, 'records': [],
                                   'shortlist': shortlist}, 'operator_blockers': []}
                    payload['preview'] = {'isolated': True, 'production_writes': False}
                    self.send_json(payload)
            except Exception as exc:
                self.send_json({'error': str(exc)}, 503)
        elif path.startswith('/api/'):
            self.send_json({'error': 'This operation is unavailable in the isolated preview'}, 404)
        else:
            super().do_GET()

    def do_POST(self):  # noqa: N802
        if (self.path != '/api/v1/career-intelligence/shortlist/actions' or
            self.headers.get('Host') not in {f'127.0.0.1:{PORT}', f'localhost:{PORT}'} or
            self.headers.get('Origin') not in {f'http://127.0.0.1:{PORT}', f'http://localhost:{PORT}'}):
            self.send_json({'error': 'Only same-origin isolated shortlist actions are allowed'}, 403)
            return
        try:
            length = int(self.headers.get('Content-Length', 0))
            if not 0 < length < 1024:
                raise ValueError('Invalid request length')
            data = json.loads(self.rfile.read(length))
            if set(data) != {'review_id', 'action'} or type(data['review_id']) is not int:
                raise ValueError('Invalid action request')
            with psycopg.connect(**preview_database()) as conn:
                record_action(conn, data['review_id'], data['action'])
            self.send_json({'status': 'saved', 'scope': 'isolated_preview'})
        except (ValueError, KeyError) as exc:
            self.send_json({'error': str(exc)}, 400)


if __name__ == '__main__':
    preview_database()
    print(f'Isolated Control Center: http://127.0.0.1:{PORT}', flush=True)
    ThreadingHTTPServer(('127.0.0.1', PORT), Handler).serve_forever()
