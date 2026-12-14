"""Real local HTTP tests for the frontend boundary; no model/network download."""
import importlib.util
import json
import threading
import unittest
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import Request, urlopen

spec = importlib.util.spec_from_file_location("wayfind_frontend_proxy", Path(__file__).parents[1] / "server.py")
frontend = importlib.util.module_from_spec(spec)
spec.loader.exec_module(frontend)


@contextmanager
def running(server):
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_port}"
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)


class Upstream(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_POST(self):
        self.server.requests.append((dict(self.headers), json.loads(self.rfile.read(int(self.headers["Content-Length"])))))
        status, raw = self.server.reply
        self.send_response(status)
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self):
        self.server.status_requests.append((self.path, dict(self.headers)))
        status, raw = self.server.status_reply
        self.send_response(status)
        self.end_headers()
        self.wfile.write(raw)


class ProxyTests(unittest.TestCase):
    def setUp(self):
        self.upstream = ThreadingHTTPServer(("127.0.0.1", 0), Upstream)
        self.upstream.requests = []
        self.upstream.status_requests = []
        self.ready = {"status": "ok", "dataset_version": "synthetic-proxy-fixture", "courses": 3, "chunks": 3,
                      "ranker_status": "ready", "ranking_mode": "reranked", "model_version": "synthetic-v1"}
        self.upstream.status_reply = (200, json.dumps(self.ready).encode())
        self.upstream.reply = (200, b'{"results":[],"dataset_version":"synthetic-proxy-fixture"}')
        self.upstream_context = running(self.upstream)
        url = self.upstream_context.__enter__()
        self.front = frontend.make_server(port=0, search_api_url=url + "/api/search")
        self.front_context = running(self.front)
        self.url = self.front_context.__enter__()

    def tearDown(self):
        self.front_context.__exit__(None, None, None)
        self.upstream_context.__exit__(None, None, None)

    def post(self, payload, *, raw=None, headers=None):
        request = Request(self.url + "/api/search", data=raw if raw is not None else json.dumps(payload).encode(),
                          headers={"Content-Type": "application/json", **(headers or {})})
        try:
            response = urlopen(request)
        except HTTPError as error:
            response = error
        with response:
            return response.status, json.loads(response.read()), response.headers

    def get(self, path, headers=None):
        try:
            response = urlopen(Request(self.url + path, headers=headers or {}))
        except HTTPError as error:
            response = error
        with response:
            return response.status, json.loads(response.read()), response.headers

    def test_readiness_checks_backend_and_recovers_without_restarting_frontend(self):
        self.assertEqual(self.get('/readyz')[0], 200)
        self.upstream.status_reply = (503, b'{"error":"private model path"}')
        self.assertEqual(self.get('/healthz')[0], 200)
        status, body, _ = self.get('/readyz')
        self.assertEqual(status, 503)
        self.assertEqual(body['code'], 'BACKEND_NOT_READY')
        self.assertNotIn('private model path', json.dumps(body))
        self.upstream.status_reply = (200, json.dumps(self.ready).encode())
        self.assertEqual(self.get('/readyz')[0], 200)

    def test_public_status_is_allowlisted_and_does_not_forward_browser_credentials(self):
        self.upstream.status_reply = (200, json.dumps({**self.ready, 'internal_path': '/private/model',
                                                     'token': 'synthetic-private-value'}).encode())
        status, body, headers = self.get('/api/status', {'X-Request-ID': 'ms5-readiness',
                                                       'Authorization': 'Bearer synthetic-browser-value'})
        self.assertEqual(status, 200)
        self.assertEqual(body['model_version'], 'synthetic-v1')
        self.assertNotIn('token', body)
        self.assertNotIn('internal_path', body)
        self.assertEqual(headers['X-Request-ID'], 'ms5-readiness')
        path, forwarded = self.upstream.status_requests[0]
        self.assertEqual(path, '/api/status')
        self.assertEqual(forwarded['X-Request-Id'], 'ms5-readiness')
        self.assertNotIn('Authorization', forwarded)

    def test_incomplete_or_malformed_status_cannot_mark_frontend_ready(self):
        for body in [[], {}, {**self.ready, 'status': 'unavailable'}, {**self.ready, 'courses': 0},
                     {**self.ready, 'chunks': True}, {**self.ready, 'ranker_status': 'unavailable'},
                     {**self.ready, 'dataset_version': ''}]:
            self.upstream.status_reply = (200, json.dumps(body).encode())
            self.assertEqual(self.get('/readyz')[0], 503)
        for raw in [b'{', b'x' * (frontend.MAX_STATUS_RESPONSE + 1)]:
            self.upstream.status_reply = (200, raw)
            self.assertEqual(self.get('/api/status')[0], 503)

    def test_status_timeout_remains_generic(self):
        with patch.object(frontend, 'urlopen', side_effect=TimeoutError('private network details')):
            status, body, headers = self.get('/readyz', {'X-Request-ID': 'bad id!'})
        self.assertEqual(status, 503)
        self.assertNotIn('private network details', json.dumps(body))
        self.assertRegex(headers['X-Request-ID'], r'^[a-f0-9]{32}$')

    def test_operator_can_configure_status_path_but_browser_cannot_override_it(self):
        self.front.status_api_url = f'http://127.0.0.1:{self.upstream.server_port}/v2/status'
        self.assertEqual(self.get('/api/status?url=https://example.invalid')[0], 200)
        self.assertEqual(self.upstream.status_requests[0][0], '/v2/status')

    def test_invalid_endpoint_configuration_fails_before_server_binds(self):
        for value in ['file:///tmp/model', 'http://', 'http://user:secret@localhost/api/search',
                      'http://localhost:bad/api/search', 'http://localhost:99999/api/search',
                      'http://localhost/api/search?token=secret', 'http://localhost/api/search#fragment',
                      'http://local host/api/search', 'http://@localhost/api/search']:
            with self.subTest(value=value):
                with self.assertRaises(ValueError):
                    frontend.make_server(port=0, search_api_url=value)
        with self.assertRaises(ValueError):
            frontend.make_server(port=0, status_api_url='https://user:secret@example.org/api/status')

    def test_success_forwards_only_contract_fields_and_request_id(self):
        status, body, headers = self.post({"query": "finance", "top_k": 3}, headers={
            "X-Request-ID": "ms4-proxy-success", "Authorization": "Bearer synthetic-test-placeholder"})
        self.assertEqual(status, 200)
        self.assertEqual(body["results"], [])
        self.assertEqual(headers["X-Request-ID"], "ms4-proxy-success")
        upstream_headers, payload = self.upstream.requests[0]
        self.assertEqual(payload, {"query": "finance", "top_k": 3})
        self.assertNotIn("Authorization", upstream_headers)
        self.assertEqual(upstream_headers["X-Request-Id"], "ms4-proxy-success")

    def test_invalid_requests_are_rejected_before_forwarding(self):
        for payload in [[], None, {"query": " "}, {"query": "x" * 4001}, {"query": True},
                        {"query": "test", "top_k": True}, {"query": "test", "top_k": "5"},
                        {"query": "test", "top_k": 21}, {"query": "test", "approval_status": "approved"}]:
            with self.subTest(payload_type=type(payload).__name__):
                self.assertEqual(self.post(payload)[0], 422)
        self.assertEqual(self.upstream.requests, [])

    def test_wire_format_and_size_limits(self):
        self.assertEqual(self.post({}, raw=b'{"query":')[0], 400)
        self.assertEqual(self.post({}, raw=b"x" * (frontend.MAX_REQUEST + 1))[0], 413)
        self.assertEqual(self.post({"query": "valid"}, headers={"Content-Type": "text/plain"})[0], 415)
        self.assertEqual(self.upstream.requests, [])

    def test_model_errors_are_explicit_and_arbitrary_upstream_details_are_private(self):
        for code in ["RANKER_UNAVAILABLE", "RANKER_PREDICTION_FAILED"]:
            self.upstream.reply = (503, json.dumps({"code": code, "error": "private traceback"}).encode())
            status, body, _ = self.post({"query": "test"})
            self.assertEqual(status, 503)
            self.assertEqual(body["code"], code)
            self.assertNotIn("private traceback", json.dumps(body))
        self.upstream.reply = (500, b'{"error":"private traceback"}')
        status, body, _ = self.post({"query": "test"})
        self.assertEqual(status, 502)
        self.assertNotIn("private traceback", json.dumps(body))

    def test_upstream_validation_remains_422_without_echoing_profile(self):
        self.upstream.reply = (422, b'{"detail":[{"input":"private profile"}]}')
        status, body, _ = self.post({"query": "test"})
        self.assertEqual(status, 422)
        self.assertNotIn("private profile", json.dumps(body))

    def test_bad_response_is_a_visible_failure(self):
        for raw in [b"{", b'[]', b'{"results":{}}', b"x" * (frontend.MAX_RESPONSE + 1)]:
            self.upstream.reply = (200, raw)
            self.assertEqual(self.post({"query": "test"})[0], 502)

    def test_timeout_is_generic_and_invalid_request_id_is_replaced(self):
        with patch.object(frontend, "urlopen", side_effect=TimeoutError("private timeout details")):
            status, body, headers = self.post({"query": "test"}, headers={"X-Request-ID": "bad id!"})
        self.assertEqual(status, 503)
        self.assertNotIn("private timeout", json.dumps(body))
        self.assertRegex(headers["X-Request-ID"], r"^[a-f0-9]{32}$")

    def test_public_assets_and_health_do_not_expose_source_or_configuration(self):
        for path in ["/health", "/metadata.mjs"]:
            with urlopen(self.url + path) as response:
                self.assertEqual(response.status, 200)
                self.assertEqual(response.headers["X-Content-Type-Options"], "nosniff")
        for path in ["/server.py", "/.env", "/tests/test_proxy.py"]:
            with self.assertRaises(HTTPError) as error:
                urlopen(self.url + path)
            self.assertEqual(error.exception.code, 404)


if __name__ == "__main__":
    unittest.main()
