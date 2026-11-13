"""Real JSON loader + Reranker invocation. Synthetic weights, offline embedder.

The actual Vertex artifact and real MiniLM are additionally checked in Docker.
"""
import hashlib
import json
from dataclasses import replace

import pytest
from fastapi.testclient import TestClient

from wayfind_retrieval.api import create_app
from wayfind_retrieval.embeddings import HashingEmbedder
from wayfind_retrieval.ranker import BASE_FEATURES, LinearRanker, Reranker
from wayfind_retrieval.index import read_manifest


@pytest.fixture
def trained(built, tmp_path):
    manifest = read_manifest(built.index_dir)
    model = LinearRanker(list(BASE_FEATURES), [0.] * 5, [1.] * 5,
                         [0., -1., 0., 0., 0.], HashingEmbedder().name, "fixture-labels-v1",
                         {"course_dataset_version": manifest["dataset_version"],
                          "course_dataset_sha256": manifest["dataset_sha256"],
                          "candidate_k": 20, "min_score": built.min_score})
    path = model.save(tmp_path / "ranker")
    return replace(built, ranker_path=path, ranker_required=True), model


def test_actual_loader_once_and_reranker_invocation_preserve_context(trained, monkeypatch):
    settings, model = trained
    loads, calls = [], []
    original_load, original_rank = Reranker.from_path.__func__, Reranker.rerank

    def load(cls, *args, **kwargs):
        loads.append(1)
        return original_load(cls, *args, **kwargs)

    def rank(self, query, hits, top_k=None):
        calls.append((len(hits), top_k))
        return original_rank(self, query, hits, top_k)

    monkeypatch.setattr(Reranker, "from_path", classmethod(load))
    monkeypatch.setattr(Reranker, "rerank", rank)
    with TestClient(create_app(settings, build_index=False)) as client:
        retriever = client.app.state.retriever
        original = retriever.search("bayesian statistics", 20)
        for _ in range(2):
            r = client.post("/api/search", json={"query": "bayesian statistics", "top_k": 2})
            assert r.status_code == 200
            body = r.json()
            assert len(body["results"]) == 2
            assert body["results"][0]["course_id"] != original[0].course.course_id
            assert body["model_version"] == body["ranker_version"] == model.model_version
            assert body["ranker_training_data_version"] == "fixture-labels-v1"
            assert body["ranker_artifact_sha256"] == hashlib.sha256(settings.ranker_path.read_bytes()).hexdigest()
            by_id = {h.course.course_id: h for h in original}
            for row in body["results"]:
                hit = by_id[row["course_id"]]
                assert row["source_urls"] == hit.course.source_urls
                assert row["context"] == hit.context
                assert row["score"] == round(hit.score, 4)
            assert client.get("/api/status").json()["model_version"] == model.model_version
        assert len(loads) == 1 and len(calls) == 2


@pytest.mark.parametrize("field,value", [
    ("course_dataset_version", "wrong"), ("course_dataset_sha256", "0" * 64),
    ("candidate_k", 50), ("min_score", .99),
])
def test_native_model_mismatch_is_503_with_no_fallback(trained, field, value):
    settings, _ = trained
    artifact = json.loads(settings.ranker_path.read_text())
    artifact["metadata"][field] = value
    settings.ranker_path.write_text(json.dumps(artifact))
    with TestClient(create_app(settings, build_index=False)) as client:
        assert client.get("/healthz").status_code == 200
        assert client.get("/api/status").status_code == 503
        assert client.post("/api/search", json={"query": "statistics"}).json()["code"] == "RANKER_UNAVAILABLE"


def test_native_prediction_failure_and_empty_results(trained, monkeypatch):
    settings, model = trained
    with TestClient(create_app(settings, build_index=False)) as client:
        ranker = client.app.state.ranker
        def fail(*args, **kwargs):
            raise RuntimeError("private background /private/artifact")
        monkeypatch.setattr(ranker.model, "rerank", fail)
        r = client.post("/api/search", json={"query": "private background"})
        assert r.status_code == 503 and "private" not in r.text
    with TestClient(create_app(settings, build_index=False)) as client:
        monkeypatch.setattr(client.app.state.retriever, "search", lambda *args: [])
        body = client.post("/api/search", json={"query": "unrepresented topic"}).json()
        assert body["results"] == [] and body["model_version"] == model.model_version


def test_nonfinite_native_parameters_fail_readiness(trained):
    settings, _ = trained
    artifact = json.loads(settings.ranker_path.read_text())
    artifact["weights"][0] = float("nan")
    settings.ranker_path.write_text(json.dumps(artifact))
    with TestClient(create_app(settings, build_index=False)) as client:
        assert client.get("/api/status").status_code == 503
