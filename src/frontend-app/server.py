"""Frontend server and fixed-destination search/readiness proxy."""
import json
import mimetypes
import os
import re
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen
from urllib.parse import urlsplit, urlunsplit

PUBLIC = Path(__file__).parent
ASSETS = {'/': 'index.html', '/index.html': 'index.html', '/style.css': 'src/style.css',
          '/app.js': 'src/app.js', '/api.mjs': 'src/api.mjs', '/mock.mjs': 'src/mock.mjs',
          '/shortlist.mjs': 'src/shortlist.mjs'}
ASSETS['/metadata.mjs'] = 'src/metadata.mjs'
MAX_REQUEST = 16_384
MAX_RESPONSE = 2_000_000
MAX_STATUS_RESPONSE = 16_384


def endpoint_url(value, name):
    """Reject ambiguous configuration before accepting traffic."""
    try:
        parsed = urlsplit(value)
        valid = (parsed.scheme in ('http', 'https') and parsed.hostname
                 and parsed.username is None and parsed.password is None
                 and not parsed.query and not parsed.fragment
                 and not any(character.isspace() for character in value))
        parsed.port  # Validate a malformed/out-of-range port as well.
    except ValueError:
        valid = False
    if not valid:
        raise ValueError(f'{name} must be an absolute HTTP(S) URL without credentials, query or fragment')
    return value


class Handler(BaseHTTPRequestHandler):
    # A fixed allowlist serves public assets only (never configuration/source/tests).
    def reply(self, status, body, content_type='application/json'):
        self.send_response(status)
        self.send_header('Content-Type', content_type)
        self.send_header('Content-Length', str(len(body)))
        if getattr(self, 'request_id', None):
            self.send_header('X-Request-ID', self.request_id)
        self.send_header('Cache-Control', 'no-store')
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.send_header('Content-Security-Policy', "default-src 'self'; script-src 'self'; style-src 'self'; connect-src 'self'; base-uri 'none'; frame-ancestors 'none'")
        self.end_headers()
        self.wfile.write(body)

    def error(self, status, message):
        self.reply(status, json.dumps({'error': message}).encode())

    def correlate(self):
        supplied = self.headers.get('X-Request-ID', '')
        self.request_id = supplied if re.fullmatch(r'[A-Za-z0-9_-]{1,64}', supplied) else uuid.uuid4().hex

    def backend_status(self, readiness=False):
        # These are fixed operator-configured destinations, never browser input.
        request = Request(self.server.status_api_url, headers={
            'Accept': 'application/json', 'X-Request-ID': self.request_id})
        try:
            with urlopen(request, timeout=2) as response:
                raw = response.read(MAX_STATUS_RESPONSE + 1)
                if len(raw) > MAX_STATUS_RESPONSE:
                    raise ValueError('oversized status')
                body = json.loads(raw)
            if (not isinstance(body, dict) or body.get('status') != 'ok'
                    or body.get('ranker_status') not in ('ready', 'disabled')
                    or any(type(body.get(key)) is not int or body[key] <= 0 for key in ('courses', 'chunks'))
                    or not isinstance(body.get('dataset_version'), str) or not body['dataset_version']):
                raise ValueError('backend is not ready')
            if readiness:
                return self.reply(200, b'{"status":"ok","component":"frontend","backend":"ready"}')
            # Status is public release metadata. Never expose arbitrary upstream keys.
            public = {key: body[key] for key in ('status', 'courses', 'chunks')}
            for key in ('dataset_version', 'embedding_model', 'ranker_status', 'ranking_mode',
                        'ranker_version', 'model_version', 'ranker_training_data_version', 'ranker_artifact_sha256'):
                if isinstance(body.get(key), str) or body.get(key) is None:
                    public[key] = body.get(key)
            self.reply(200, json.dumps(public).encode())
        except (ValueError, UnicodeDecodeError, URLError, OSError):
            self.reply(503, b'{"status":"unavailable","code":"BACKEND_NOT_READY","error":"Search service is not ready"}')

    def do_GET(self):
        path = self.path.split('?', 1)[0]
        if path in ('/health', '/healthz'):
            return self.reply(200, b'{"status":"ok","component":"frontend"}')
        if path in ('/readyz', '/api/status'):
            self.correlate()
            return self.backend_status(readiness=path == '/readyz')
        asset = ASSETS.get(path)
        if not asset:
            return self.error(404, 'Not found')
        content_type = 'text/javascript' if asset.endswith(('.js', '.mjs')) else mimetypes.guess_type(asset)[0]
        self.reply(200, (PUBLIC / asset).read_bytes(), content_type + '; charset=utf-8')

    def do_POST(self):
        self.correlate()
        if self.path not in ('/api/search', '/search'):
            return self.error(404, 'Not found')
        if self.headers.get_content_type() != 'application/json':
            return self.error(415, 'Expected application/json')
        try:
            length = int(self.headers.get('Content-Length', '0'))
        except ValueError:
            return self.error(400, 'Invalid content length')
        if not 0 < length <= MAX_REQUEST:
            return self.error(413, 'Invalid request size')
        try:
            data = json.loads(self.rfile.read(length))
        except (ValueError, UnicodeDecodeError):
            return self.error(400, 'Invalid JSON')
        if (not isinstance(data, dict) or set(data) - {'query', 'top_k'}
                or not isinstance(data.get('query'), str) or not data['query'].strip()
                or len(data['query']) > 4000):
            return self.error(422, 'Only query (1–4000 characters) and optional top_k are accepted')
        top_k = data.get('top_k', 5)
        if type(top_k) is not int or not 1 <= top_k <= 20:
            return self.error(422, 'top_k must be an integer from 1 to 20')
        # Only configuration chooses the upstream; browser input cannot choose a URL.
        url = getattr(self.server, 'search_api_url', os.getenv('SEARCH_API_URL', ''))
        if not url:
            return self.reply(503, b'{"code":"SEARCH_NOT_CONFIGURED","error":"Live search is not connected yet"}')
        from urllib.parse import urlparse
        if urlparse(url).scheme not in ('http', 'https'):
            return self.error(503, 'Search service is not configured correctly')
        request = Request(url, data=json.dumps({'query': data['query'], 'top_k': top_k}).encode(),
                          headers={'Content-Type': 'application/json', 'Accept': 'application/json',
                                   'X-Request-ID': self.request_id}, method='POST')
        try:
            with urlopen(request, timeout=12) as response:
                raw = response.read(MAX_RESPONSE + 1)
                if len(raw) > MAX_RESPONSE:
                    return self.error(502, 'Search response is too large')
                parsed = json.loads(raw)
                if not isinstance(parsed, dict) or not isinstance(parsed.get('results'), list):
                    return self.error(502, 'Invalid search response')
                self.reply(200, json.dumps(parsed).encode())
        except HTTPError as exc:
            # Preserve only known public error codes, never arbitrary upstream
            # exception text. Model failures must not look like valid baseline results.
            try:
                problem = json.loads(exc.read(8192))
            except (ValueError, UnicodeDecodeError):
                problem = {}
            messages = {'RANKER_UNAVAILABLE': 'Configured ranker is unavailable',
                        'RANKER_PREDICTION_FAILED': 'Ranker prediction failed'}
            code = problem.get('code') if isinstance(problem, dict) else None
            if exc.code == 422:
                return self.error(422, 'Search request was rejected; check query and top_k')
            if code in messages:
                return self.reply(503, json.dumps({'code': code, 'error': messages[code]}).encode())
            self.error(503 if exc.code in (429, 503) else 502, 'Search service rejected the request')
        except (TimeoutError, URLError, OSError):
            self.error(503, 'Search service unavailable')
        except (ValueError, UnicodeDecodeError):
            self.error(502, 'Search service returned invalid JSON')


def make_server(host='127.0.0.1', port=8080, search_api_url='http://127.0.0.1:8000/api/search', status_api_url=None):
    endpoint_url(search_api_url, 'SEARCH_API_URL')
    parsed = urlsplit(search_api_url)
    status_api_url = status_api_url or urlunsplit((parsed.scheme, parsed.netloc, '/api/status', '', ''))
    endpoint_url(status_api_url, 'SEARCH_STATUS_URL')
    server = ThreadingHTTPServer((host, port), Handler)
    server.search_api_url = search_api_url
    server.status_api_url = status_api_url
    return server


if __name__ == '__main__':
    host = os.getenv('HOST', '127.0.0.1')
    port = int(os.getenv('PORT', '8080'))
    server = make_server(host, port, os.getenv('SEARCH_API_URL', 'http://127.0.0.1:8000/api/search'),
                         os.getenv('SEARCH_STATUS_URL') or None)
    print(f'WayFind frontend: http://{host}:{server.server_port}', flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
