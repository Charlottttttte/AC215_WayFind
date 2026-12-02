"""Incompatible artifacts, inference failures and stale indexes for the native JSON ranker.

Rule under test: when a configured model cannot be trusted, the API says so (503) and
never quietly serves the untrained embedding baseline in its place. Liveness stays up so
the container is not restarted in a loop over a configuration problem.
"""
import json
from dataclasses import replace

import numpy as np
import pytest
from fastapi.testclient import TestClient

from wayfind_retrieval import index as index_module
from wayfind_retrieval.api import create_app
from wayfind_retrieval.data import Course
from wayfind_retrieval.embeddings import HashingEmbedder
from wayfind_retrieval.index import ACTIVE, MANIFEST, is_current, read_manifest
from wayfind_retrieval.ranker import BASE_FEATURES, LinearRanker, RankedHit
from wayfind_retrieval.search import Hit


def native_model(built, **overrides):
    manifest = read_manifest(built.index_dir)
    fields = {"feature_names": list(BASE_FEATURES), "mean": [0.] * 5, "std": [1.] * 5, "weights": [1., 0., 0., 0., 0.],
                  "embedding_model": HashingEmbedder().name, "dataset_version": "fixture-labels-v1",
                  "metadata": {"course_dataset_version": manifest["dataset_version"],
                            "course_dataset_sha256": manifest["dataset_sha256"],
                            "candidate_k": 20, "min_score": built.min_score}}
    return LinearRanker(**{**fields, **overrides})


@pytest.fixture
def serving(built, tmp_path):
    model_dir = tmp_path / "ranker"
    native_model(built).save(model_dir)
    # A directory is accepted and resolves to ranker.json inside it.
    return replace(built, ranker_path=model_dir, ranker_required=True)


def assert_unavailable(settings):
    with TestClient(create_app(settings, build_index=False)) as client:
        assert client.get("/healthz").status_code == 200
        status = client.get("/api/status")
        assert status.status_code == 503 and status.json()["ranker_status"] == "unavailable"
        search = client.post("/api/search", json={"query": "statistics"})
        assert search.status_code == 503 and search.json()["code"] == "RANKER_UNAVAILABLE"
        assert "results" not in search.json()


def test_directory_artifact_path_serves_the_model(serving):
    with TestClient(create_app(serving, build_index=False)) as client:
        assert client.get("/api/status").json()["ranker_status"] == "ready"
        assert client.post("/api/search", json={"query": "statistics"}).json()["ranking_mode"] == "reranked"


# --- incompatible or unusable artifacts: refuse at startup ----------------------------------

@pytest.mark.parametrize("overrides", [
    {"embedding_model": "all-MiniLM-L6-v2 (onnx)"},             # trained on other embeddings
    {"dataset_version": ""},                                     # label version unknown
    {"feature_names": ["chunk_cos", "title_cos", "doc_cos", "lex_title", "bm25"]},  # other code version
])
def test_incompatible_model_is_refused(built, tmp_path, overrides):
    path = native_model(built, **overrides).save(tmp_path / "bad")
    assert_unavailable(replace(built, ranker_path=path, ranker_required=True))


@pytest.mark.parametrize("damage", [
    lambda text: text[: len(text) // 2],                             # truncated upload
    lambda text: text.replace('"metadata"', '"meta"'),               # compatibility block missing
    lambda text: text.replace('"weights": [', '"weights": [1.0, '),  # edited weights
    lambda text: text + " " * 1_000_001,                             # over the size limit
])
def test_damaged_artifact_is_refused(serving, damage):
    path = serving.ranker_path / "ranker.json"
    path.write_text(damage(path.read_text()))
    assert_unavailable(serving)


def test_missing_artifact_is_refused(serving):
    assert_unavailable(replace(serving, ranker_path=serving.ranker_path / "nope.json"))


def test_model_trained_on_another_catalog_is_refused_after_catalog_update(serving, tmp_path):
    """The case John's MS4 dataset work can trigger: new catalog, old model."""
    changed = tmp_path / "new-catalog.csv"
    changed.write_text(serving.data_path.read_text().replace("Bayesian", "Frequentist"))
    updated = replace(serving, data_path=changed, index_dir=tmp_path / "new-index")
    index_module.build_index(updated, HashingEmbedder())
    assert_unavailable(updated)


# --- failures while answering a query: 503, no partial or baseline results ------------------

def failing_search(serving, monkeypatch, patch):
    with TestClient(create_app(serving, build_index=False)) as client:
        patch(client.app.state, monkeypatch)
        response = client.post("/api/search", json={"query": "private interest text"})
    assert response.status_code == 503
    assert response.json()["code"] == "RANKER_PREDICTION_FAILED"
    assert "private" not in response.text and "results" not in response.json()


def test_candidate_unknown_to_the_model_fails_cleanly(serving, monkeypatch):
    stranger = Hit(Course("GHOST 1", "Ghost", "Not in the index.", "", "Not in the index."), .9, "x", "GHOST 1#0")

    def patch(state, mp):
        real = state.retriever.search
        mp.setattr(state.retriever, "search", lambda q, k: [stranger, *real(q, k)])
    failing_search(serving, monkeypatch, patch)


def test_query_embedding_failure_inside_the_ranker_fails_cleanly(serving, monkeypatch):
    def patch(state, mp):
        hits = state.retriever.search("statistics", 20)
        mp.setattr(state.retriever, "search", lambda q, k: hits)
        mp.setattr(state.ranker.model.extractor.embedder, "embed", lambda texts: 1 / 0)
    failing_search(serving, monkeypatch, patch)


def test_non_finite_model_scores_fail_cleanly(serving, monkeypatch):
    def patch(state, mp):
        mp.setattr(state.ranker.model.model, "score", lambda features: np.full(len(features), np.nan))
    failing_search(serving, monkeypatch, patch)


def test_model_returning_a_candidate_twice_fails_cleanly(serving, monkeypatch):
    def patch(state, mp):
        mp.setattr(state.ranker.model, "rerank",
                   lambda q, hits, k: [RankedHit(hits[0], 1.0)] * min(k, len(hits)))
    failing_search(serving, monkeypatch, patch)


def test_empty_candidate_pool_returns_empty_results_with_model_identity(serving, monkeypatch):
    with TestClient(create_app(serving, build_index=False)) as client:
        monkeypatch.setattr(client.app.state.retriever, "search", lambda *a: [])
        body = client.post("/api/search", json={"query": "underwater basket weaving"}).json()
    assert body["results"] == [] and body["ranking_mode"] == "reranked"
    assert body["model_version"] and body["ranker_artifact_sha256"]


def test_retrieval_failure_with_a_ranker_is_503(serving, monkeypatch):
    with TestClient(create_app(serving, build_index=False)) as client:
        monkeypatch.setattr(client.app.state.retriever, "search", lambda *a: 1 / 0)
        response = client.post("/api/search", json={"query": "statistics"})
    assert response.status_code == 503 and response.json() == {"error": "Search service unavailable"}


# --- stale indexes ---------------------------------------------------------------------------

def test_index_is_rebuilt_when_chunking_code_changes(built, embedder, monkeypatch):
    assert is_current(built, embedder)
    original = index_module.chunk_courses

    def changed_chunker(courses, max_words):
        first, *rest = original(courses, max_words)
        return [replace(first, body=first.body.upper()), *rest]
    monkeypatch.setattr(index_module, "chunk_courses", changed_chunker)
    assert not is_current(built, embedder)


def test_index_without_a_chunk_fingerprint_is_rebuilt(built, embedder):
    path = built.index_dir / ACTIVE / MANIFEST
    manifest = json.loads(path.read_text())
    del manifest["chunks_sha256"]
    path.write_text(json.dumps(manifest))
    assert not is_current(built, embedder)
