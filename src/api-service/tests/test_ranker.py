import json

import numpy as np
import pytest

from wayfind_retrieval.embeddings import HashingEmbedder
from wayfind_retrieval.ranker import (
    BASE_FEATURES,
    LinearRanker,
    RankerLoadError,
    Reranker,
    feature_names,
    overlap,
    tokens,
)
from wayfind_retrieval.search import Retriever


def model(weights, embedder_name="hashing-256", names=None):
    names = names or list(BASE_FEATURES)
    return LinearRanker(names, [0.0] * len(names), [1.0] * len(names), weights, embedder_name, "labels-test")


@pytest.fixture
def retriever(built, embedder):
    return Retriever(built.index_dir, embedder, min_score=-1.0)


def test_tokens_drop_stopwords_and_plural_s():
    assert tokens("I want to learn Bayesian models") == {"bayesian", "model"}
    assert overlap({"bayesian", "model"}, "Bayesian Statistics") == 0.5
    assert overlap(set(), "anything") == 0.0


def test_feature_names():
    assert feature_names("base", 8) == BASE_FEATURES
    assert len(feature_names("interaction", 8)) == len(BASE_FEATURES) + 8
    with pytest.raises(ValueError):
        feature_names("deep", 8)


def test_save_load_round_trip_keeps_version(tmp_path):
    original = model([1.0, 0.5, 0.0, 0.0, 0.2])
    path = original.save(tmp_path / "model")
    loaded = LinearRanker.load(tmp_path / "model")
    assert loaded == original
    assert loaded.model_version == original.model_version == json.loads(path.read_text())["model_version"]
    assert loaded.model_version.startswith("linear-labels-test-")


@pytest.mark.parametrize("corrupt", [
    lambda d: d.update(format="pickle"),
    lambda d: d.update(weights=[1.0]),
    lambda d: d.update(std=[0.0] * 5),
    lambda d: d.pop("mean"),
    lambda d: d["weights"].__setitem__(0, 9.0),  # edited weights no longer match model_version
])
def test_load_rejects_bad_artifacts(tmp_path, corrupt):
    path = model([1.0, 0.0, 0.0, 0.0, 0.0]).save(tmp_path)
    data = json.loads(path.read_text())
    corrupt(data)
    path.write_text(json.dumps(data))
    with pytest.raises(RankerLoadError):
        LinearRanker.load(path)


def test_load_missing_file_is_explicit(tmp_path):
    with pytest.raises(RankerLoadError, match="Cannot read"):
        LinearRanker.load(tmp_path / "nope.json")


def test_reranker_rejects_other_embedder(retriever, embedder):
    with pytest.raises(RankerLoadError, match="trained with"):
        Reranker(model([1, 0, 0, 0, 0], embedder_name="all-MiniLM-L6-v2 (onnx)"), embedder, retriever.courses)


def test_reranker_rejects_unknown_feature_names(retriever, embedder):
    with pytest.raises(RankerLoadError, match="feature names"):
        Reranker(model([1, 0, 0, 0, 0], names=["a", "b", "c", "d", "e"]), embedder, retriever.courses)


def test_chunk_only_model_reproduces_retrieval_order(retriever, embedder):
    hits = retriever.search("bayesian inference with priors", 4)
    reranker = Reranker(model([1.0, 0.0, 0.0, 0.0, 0.0]), embedder, retriever.courses)
    ranked = reranker.rerank("bayesian inference with priors", hits)
    assert [r.hit.course.course_id for r in ranked] == [h.course.course_id for h in hits]
    assert [r.ranker_score for r in ranked] == sorted((r.ranker_score for r in ranked), reverse=True)


def test_rerank_reorders_and_truncates(retriever, embedder):
    hits = retriever.search("bayesian statistics", 4)
    assert hits[0].course.course_id == "TEST 101"
    # Negative weight on title similarity pushes the best title match down.
    reranker = Reranker(model([0.0, -1.0, 0.0, 0.0, 0.0]), embedder, retriever.courses)
    ranked = reranker.rerank("bayesian statistics", hits, top_k=2)
    assert len(ranked) == 2
    assert "TEST 101" not in [r.hit.course.course_id for r in ranked]


def test_rerank_empty_candidates(retriever, embedder):
    reranker = Reranker(model([1.0, 0.0, 0.0, 0.0, 0.0]), embedder, retriever.courses)
    assert reranker.rerank("anything", []) == []
    assert reranker.features("anything", []).shape == (0, len(BASE_FEATURES))


def test_interaction_features_width(retriever):
    embedder = HashingEmbedder()
    names = feature_names("interaction", embedder.dimensions)
    ranker = LinearRanker(names, [0.0] * len(names), [1.0] * len(names), [0.0] * len(names), embedder.name, "v")
    reranker = Reranker(ranker, embedder, retriever.courses)
    rows = reranker.features("transformers", retriever.search("transformers", 3))
    assert rows.shape == (3, len(names))
    assert np.isfinite(rows).all()
