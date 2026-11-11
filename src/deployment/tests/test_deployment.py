"""Offline checks of failure paths; these do not simulate actual Google Cloud."""
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

DEPLOY = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("smoke", DEPLOY / "smoke_test.py")
smoke = importlib.util.module_from_spec(spec)
spec.loader.exec_module(smoke)


@pytest.fixture
def endpoint():
    state = {"model": "all-MiniLM-L6-v2 (onnx)", "sources": ["https://example.org/course"], "version": "sha256-test", "invalid": 422}
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass
        def do_GET(self):
            self.send(200, {"status": "ok", "courses": 36, "dataset_version": "sha256-test", "embedding_model": state["model"]})
        def do_POST(self):
            body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            if not body["query"].strip():
                self.send(state["invalid"], {"detail": "blank"})
            else:
                self.send(200, {"dataset_version": state["version"], "embedding_model": state["model"], "results": [{"course_id": "TEST", "source_urls": state["sources"]}]})
        def send(self, status, body):
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(json.dumps(body).encode())
    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    yield f"http://127.0.0.1:{server.server_port}", state
    server.shutdown()
    server.server_close()
    thread.join()


def test_smoke_accepts_valid_contract(endpoint):
    url, _ = endpoint
    assert smoke.check(url)["invalid_input_status"] == 422


@pytest.mark.parametrize("key,value", [("model", "hashing-256"), ("sources", []), ("version", "wrong"), ("invalid", 200)])
def test_smoke_rejects_broken_contract(endpoint, key, value):
    url, state = endpoint
    state[key] = value
    with pytest.raises(RuntimeError):
        smoke.check(url)


def test_bootstrap_stops_before_mutations_without_billing(tmp_path):
    fake = tmp_path / "gcloud"
    calls = tmp_path / "calls"
    fake.write_text('#!/usr/bin/env bash\nprintf "%s\\n" "$*" >> "$CALLS"\nif [[ "$1 $2" == "projects describe" ]]; then echo test-project; elif [[ "$1 $2" == "billing projects" ]]; then echo False; else exit 99; fi\n')
    fake.chmod(0o755)
    env = dict(os.environ, PROJECT_ID="test-project", CALLS=str(calls), PATH=str(tmp_path)+os.pathsep+os.environ["PATH"])
    result = subprocess.run(["bash", str(DEPLOY / "bootstrap.sh")], env=env, capture_output=True, text=True)
    assert result.returncode == 2
    assert "Link billing" in result.stderr
    assert len(calls.read_text().splitlines()) == 2


def test_missing_project_stops_before_cloud_commands(tmp_path):
    env = dict(os.environ)
    env.pop("PROJECT_ID", None)
    result = subprocess.run(["bash", str(DEPLOY / "bootstrap.sh")], env=env, capture_output=True, text=True)
    assert result.returncode != 0
    assert "Set PROJECT_ID" in result.stderr
