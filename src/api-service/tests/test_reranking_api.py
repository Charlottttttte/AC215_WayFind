"""Exercise the actual adapter-loading and scoring path with a synthetic fixture."""
import hashlib
import importlib.util
import json
import socket
import threading
import time
from contextlib import contextmanager
from dataclasses import replace
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from wayfind_retrieval.api import create_app
from wayfind_retrieval.data import load_dataset
from wayfind_retrieval.embeddings import HashingEmbedder
from wayfind_retrieval.reranking import RankerLoadError, load_ranker


def import_file(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@contextmanager
def running_api(app):
    import uvicorn
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    sock.listen()
    port = sock.getsockname()[1]
    server = uvicorn.Server(uvicorn.Config(app, log_level="error", access_log=False))
    thread = threading.Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
    thread.start()
    try:
        deadline = time.monotonic() + 10
        while not server.started:
            if not thread.is_alive() or time.monotonic() > deadline:
                raise RuntimeError("Test API did not start")
            time.sleep(0.01)
        yield f"http://127.0.0.1:{port}"
    finally:
        server.should_exit = True
        thread.join(timeout=10)
        sock.close()


@pytest.fixture
def configured(settings, monkeypatch, tmp_path):
    monkeypatch.syspath_prepend(str(Path(__file__).parent / "fixtures"))
    import scoring_adapter

    monkeypatch.setattr(scoring_adapter, "loads", [])
    monkeypatch.setattr(scoring_adapter, "calls", [])
    monkeypatch.setattr(scoring_adapter, "fail_predictions", False)
    monkeypatch.setattr(scoring_adapter, "override_scores", None)
    model_dir = tmp_path / "model"
    model_dir.mkdir()
    weights = json.dumps({"TEST 101": 1.0, "TEST 202": 2.0, "TEST 303": 3.0, "TEST 404": 4.0})
    (model_dir / "scores.json").write_text(weights)
    manifest = {"schema_version": 1, "ranker_version": "fixture-ranker-v1",
                "training_data_version": "synthetic-labels-v1",
                "course_dataset_version": load_dataset(settings.data_path).version,
                "embedding_model": HashingEmbedder().name,
                "files": {"scores.json": hashlib.sha256(weights.encode()).hexdigest()}}
    (model_dir / "ranker-manifest.json").write_text(json.dumps(manifest))
    return replace(settings, min_score=-1.0, ranker_path=model_dir,
                   ranker_factory="scoring_adapter:load_model", ranker_required=True), scoring_adapter


def rewrite_manifest(settings, **updates):
    path = settings.ranker_path / "ranker-manifest.json"
    data = json.loads(path.read_text())
    data.update(updates)
    path.write_text(json.dumps(data))


def test_loaded_once_and_invoked_before_top_k_with_original_sources(configured):
    settings, adapter = configured
    with TestClient(create_app(settings)) as client:
        retriever = client.app.state.retriever
        original = {h.course.course_id: h for h in retriever.search("Bayesian inference", 50)}
        assert retriever.search("Bayesian inference", 1)[0].course.course_id != "TEST 404"
        for _ in range(2):
            response = client.post("/search", json={"query": "Bayesian inference", "top_k": 2},
                                   headers={"X-Request-ID": "meeting-smoke-01"})
            assert response.status_code == 200
            assert response.headers["X-Request-ID"] == "meeting-smoke-01"
            body = response.json()
            assert body["ranking_mode"] == "reranked"
            assert body["ranker_version"] == "fixture-ranker-v1"
            assert body["ranker_training_data_version"] == "synthetic-labels-v1"
            assert len(body["ranker_artifact_sha256"]) == 64
            assert [c["course_id"] for c in body["results"]] == ["TEST 404", "TEST 303"]
            for course in body["results"]:
                hit = original[course["course_id"]]
                assert course["source_urls"] == hit.course.source_urls
                assert course["context"] == hit.context
                assert course["score"] == round(hit.score, 4)
                assert course["ranker_score"] in {3.0, 4.0}
        assert len(adapter.loads) == 1
        assert len(adapter.calls) == 2
        assert all(len(ids) == 4 for _, ids in adapter.calls)
        assert client.get("/health").json()["ranker_version"] == body["ranker_version"]


def test_reranked_empty_results_keep_versions_without_scoring(configured, monkeypatch):
    settings, adapter = configured
    with TestClient(create_app(settings)) as client:
        monkeypatch.setattr(client.app.state.retriever, "search", lambda *a: [])
        body = client.post("/search", json={"query": "unrepresented topic"}).json()
        assert body["results"] == []
        assert body["ranker_version"] == "fixture-ranker-v1"
        assert body["ranking_mode"] == "reranked"
        assert adapter.calls == []


@pytest.mark.parametrize("scores", [[1.0], [float("nan")] * 4, [float("inf")] * 4, [True] * 4, ["0.5"] * 4])
def test_bad_prediction_batches_fail_without_baseline_fallback(configured, monkeypatch, scores):
    settings, adapter = configured
    monkeypatch.setattr(adapter, "override_scores", scores)
    with TestClient(create_app(settings)) as client:
        response = client.post("/search", json={"query": "course"})
        assert response.status_code == 503
        assert response.json()["code"] == "RANKER_PREDICTION_FAILED"
        assert "results" not in response.json()


def test_prediction_exception_is_explicit_and_private(configured, monkeypatch, caplog):
    settings, adapter = configured
    monkeypatch.setattr(adapter, "fail_predictions", True)
    caplog.set_level("INFO", logger="wayfind.api")
    with TestClient(create_app(settings)) as client:
        response = client.post("/search", json={"query": "private student medical background"})
        assert response.status_code == 503
        assert response.json()["code"] == "RANKER_PREDICTION_FAILED"
        assert "private student" not in response.text + caplog.text


def test_missing_artifact_fails_readiness_and_search_but_not_liveness(settings, tmp_path):
    settings = replace(settings, ranker_path=tmp_path / "missing", ranker_factory="absent:load", ranker_required=True)
    with TestClient(create_app(settings)) as client:
        assert client.get("/live").status_code == 200
        health = client.get("/health")
        assert health.status_code == 503
        assert health.json()["ranker_status"] == "unavailable"
        response = client.post("/search", json={"query": "course"})
        assert response.status_code == 503
        assert response.json()["code"] == "RANKER_UNAVAILABLE"


def test_required_ranker_without_configuration_never_serves_baseline(settings):
    with TestClient(create_app(replace(settings, ranker_required=True))) as client:
        assert client.get("/health").status_code == 503
        assert client.post("/search", json={"query": "course"}).status_code == 503


@pytest.mark.parametrize("update", [
    {"course_dataset_version": "wrong-data"}, {"embedding_model": "wrong-model"},
    {"schema_version": 2}, {"ranker_version": ""}, {"training_data_version": None},
    {"files": {}}, {"files": {"scores.json": "0" * 64}},
    {"files": {"../outside.json": "0" * 64}},
])
def test_manifest_mismatch_never_loads_adapter(configured, update):
    settings, adapter = configured
    rewrite_manifest(settings, **update)
    with TestClient(create_app(settings)) as client:
        assert client.get("/health").status_code == 503
        assert adapter.loads == []


def test_missing_factory_and_missing_score_method_fail_readiness(configured, monkeypatch):
    settings, adapter = configured
    for factory in ["nonexistent", "not_installed:load", "scoring_adapter:missing"]:
        with TestClient(create_app(replace(settings, ranker_factory=factory))) as client:
            assert client.get("/health").status_code == 503
    monkeypatch.setattr(adapter, "load_model", lambda **kwargs: object())
    with TestClient(create_app(settings)) as client:
        assert client.get("/health").status_code == 503


def test_equal_scores_preserve_retrieval_order(configured, monkeypatch):
    settings, adapter = configured
    monkeypatch.setattr(adapter, "override_scores", [0.5] * 4)
    with TestClient(create_app(settings)) as client:
        expected = client.app.state.retriever.search("course", 50)[:2]
        body = client.post("/search", json={"query": "course", "top_k": 2}).json()
        assert [c["course_id"] for c in body["results"]] == [h.course.course_id for h in expected]


def test_success_log_correlates_model_and_request_without_query(configured, caplog):
    settings, _ = configured
    caplog.set_level("INFO", logger="wayfind.api")
    with TestClient(create_app(settings)) as client:
        client.post("/search", json={"query": "private interests"}, headers={"X-Request-ID": "evidence-123"})
        records = [json.loads(r.message) for r in caplog.records if r.name == "wayfind.api"]
        record = next(r for r in records if r["event"] == "search")
        assert record["request_id"] == "evidence-123"
        assert record["ranker_version"] == "fixture-ranker-v1"
        assert record["dataset_version"] == client.get("/health").json()["dataset_version"]
        assert record["candidate_count"] == 4
        assert "private interests" not in caplog.text


def test_settings_require_valid_candidate_pool(settings):
    with pytest.raises(ValueError, match="RERANK_CANDIDATES"):
        replace(settings, rerank_candidates=0)


def test_tampered_artifact_is_rejected_before_factory(configured):
    settings, adapter = configured
    (settings.ranker_path / "scores.json").write_text("{}")
    with pytest.raises(RankerLoadError, match="checksum"):
        load_ranker(settings.ranker_path, settings.ranker_factory,
                    dataset_version=load_dataset(settings.data_path).version, embedder=HashingEmbedder())
    assert adapter.loads == []


def test_real_frontend_proxy_preserves_model_metadata_request_id_and_failures(configured, monkeypatch):
    from urllib.error import HTTPError
    from urllib.request import Request, urlopen

    settings, adapter = configured
    frontend = import_file("frontend_proxy", Path(__file__).resolve().parents[2] / "frontend-app/server.py")
    with running_api(create_app(settings)) as api_url:
        proxy = frontend.make_server("127.0.0.1", 0, api_url + "/api/search")
        thread = threading.Thread(target=proxy.serve_forever, daemon=True)
        thread.start()
        try:
            req = Request(f"http://127.0.0.1:{proxy.server_port}/api/search",
                          data=json.dumps({"query": "Bayesian inference", "top_k": 2}).encode(),
                          headers={"Content-Type": "application/json", "X-Request-ID": "proxy-evidence-1"})
            with urlopen(req, timeout=10) as response:
                body = json.load(response)
                assert response.headers["X-Request-ID"] == "proxy-evidence-1"
                assert body["ranker_version"] == "fixture-ranker-v1"
                assert [r["course_id"] for r in body["results"]] == ["TEST 404", "TEST 303"]
                assert all(r["source_urls"] for r in body["results"])
            monkeypatch.setattr(adapter, "fail_predictions", True)
            with pytest.raises(HTTPError) as error:
                urlopen(req, timeout=10)
            assert error.value.code == 503
            assert json.load(error.value) == {"code": "RANKER_PREDICTION_FAILED", "error": "Ranker prediction failed"}
        finally:
            proxy.shutdown()
            proxy.server_close()
            thread.join(timeout=5)


def test_smoke_check_requires_real_model_and_expected_version(configured, monkeypatch):
    settings, _ = configured
    smoke = import_file("smoke_reranker", Path(__file__).resolve().parents[1] / "scripts/smoke_reranker.py")
    # Scoring remains synthetic; only the reported embedding identity is replaced
    # to exercise the real HTTP smoke checker. This is not MiniLM/model evidence.
    from wayfind_retrieval.embeddings import make_embedder
    fixture_embedder = make_embedder("hashing")
    fixture_embedder.name = "all-MiniLM-L6-v2 (onnx)"
    monkeypatch.setattr("wayfind_retrieval.api.make_embedder", lambda name: fixture_embedder)
    # Keep the missing-description course out of this smoke's first three.
    weights = json.dumps({"TEST 101": 1.0, "TEST 202": 2.0, "TEST 303": 3.0, "TEST 404": -1.0})
    (settings.ranker_path / "scores.json").write_text(weights)
    rewrite_manifest(settings, embedding_model=fixture_embedder.name,
                     files={"scores.json": hashlib.sha256(weights.encode()).hexdigest()})
    with running_api(create_app(settings)) as api_url:
        report = smoke.check(api_url, expected_ranker_version="fixture-ranker-v1")
        assert report["success"] is True
        assert report["invalid_input_status"] == 422
        assert report["request_id"] == report["response_request_id"]
        wrong = smoke.check(api_url, expected_ranker_version="not-the-loaded-model")
        assert wrong["success"] is False and "version" in wrong["error"]


def test_smoke_refuses_external_http_before_making_requests(configured):
    smoke = import_file("smoke_reranker", Path(__file__).resolve().parents[1] / "scripts/smoke_reranker.py")
    report = smoke.check("http://example.com", token="secret", expected_ranker_version="v1")
    assert not report["success"]
    assert "HTTPS" in report["error"]
    assert "secret" not in json.dumps(report)
