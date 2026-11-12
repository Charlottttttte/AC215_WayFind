"""Learned reranker over frozen embeddings (MS3).

Retrieval (``search.Retriever``) proposes candidate courses by embedding similarity. This
module rescores those candidates with a small linear model trained on John's relevance
labels (``src/model-training``). The embedding model stays frozen: we only learn how to
weigh a handful of similarity signals, which is what ~200 judged labels can support.

Training and serving both call :func:`Reranker.features`, so the features a model was
trained on are computed by exactly the same code at query time (no train/serve skew).

Artifact format: one JSON file (``ranker.json``) holding feature names, standardization
statistics, weights and version metadata. JSON instead of pickle so the file is
human-readable, diffable, and safe to load.
"""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

from .data import Course
from .embeddings import Embedder
from .search import Hit

ARTIFACT_FORMAT = "wayfind-linear-ranker/v1"
MODEL_FILE = "ranker.json"

# Cheap, explainable signals. "chunk_cos" is the MS2 baseline score itself, so a model that
# puts all weight on it reproduces the baseline ranking exactly.
BASE_FEATURES = ["chunk_cos", "title_cos", "doc_cos", "lex_title", "lex_doc"]
INTERACTION_PREFIX = "qd_"  # elementwise query x course-document embedding product

TOKEN = re.compile(r"[a-z0-9]+")
STOPWORDS = frozenset(
    "a an and are as at be by can course courses class classes do for from how i in into is it learn "
    "me my of on or study that the this to want what where which who with".split()
)


class RankerLoadError(RuntimeError):
    """The model artifact is missing, malformed, or incompatible with the running embedder."""


def tokens(text: str) -> set[str]:
    """Content words, with a plural 's' stripped so "models" matches "model"."""
    words = (w[:-1] if len(w) > 3 and w.endswith("s") else w for w in TOKEN.findall(text.lower()))
    return {w for w in words if w not in STOPWORDS and len(w) > 1}


def overlap(query_tokens: set[str], text: str) -> float:
    """Fraction of the query's content words that appear in ``text``."""
    if not query_tokens:
        return 0.0
    return len(query_tokens & tokens(text)) / len(query_tokens)


def unit(vectors: list[list[float]]) -> np.ndarray:
    matrix = np.asarray(vectors, dtype=np.float64)
    norms = np.linalg.norm(matrix, axis=1, keepdims=True)
    return matrix / np.where(norms == 0, 1.0, norms)


def document_text(course: Course) -> str:
    return f"{course.title}. {course.summary}"


def feature_names(feature_set: str, dimensions: int) -> list[str]:
    if feature_set == "base":
        return list(BASE_FEATURES)
    if feature_set == "interaction":
        return BASE_FEATURES + [f"{INTERACTION_PREFIX}{i}" for i in range(dimensions)]
    raise ValueError(f"Unknown feature set {feature_set!r}; use 'base' or 'interaction'")


@dataclass
class LinearRanker:
    """score(x) = ((x - mean) / std) . weights. Higher is more relevant."""

    feature_names: list[str]
    mean: list[float]
    std: list[float]
    weights: list[float]
    embedding_model: str
    dataset_version: str  # label dataset the model was trained on
    metadata: dict = field(default_factory=dict)

    @property
    def model_version(self) -> str:
        """Content hash: two artifacts with the same version have identical behaviour."""
        payload = json.dumps([self.feature_names, self.mean, self.std, self.weights, self.embedding_model])
        return f"linear-{self.dataset_version}-{hashlib.sha256(payload.encode()).hexdigest()[:10]}"

    def score(self, features: np.ndarray) -> np.ndarray:
        standardized = (features - np.asarray(self.mean)) / np.asarray(self.std)
        return standardized @ np.asarray(self.weights)

    def to_json(self) -> dict:
        return {
            "format": ARTIFACT_FORMAT,
            "model_version": self.model_version,
            "embedding_model": self.embedding_model,
            "dataset_version": self.dataset_version,
            "feature_names": self.feature_names,
            "mean": self.mean,
            "std": self.std,
            "weights": self.weights,
            "metadata": self.metadata,
        }

    def save(self, directory: Path) -> Path:
        directory.mkdir(parents=True, exist_ok=True)
        path = directory / MODEL_FILE
        path.write_text(json.dumps(self.to_json(), indent=2) + "\n")
        return path

    @classmethod
    def load(cls, path: Path) -> LinearRanker:
        path = path / MODEL_FILE if path.is_dir() else path
        try:
            data = json.loads(path.read_text())
        except (OSError, ValueError) as error:
            raise RankerLoadError(f"Cannot read ranker artifact {path}: {error}") from error
        if data.get("format") != ARTIFACT_FORMAT:
            raise RankerLoadError(f"{path}: expected format {ARTIFACT_FORMAT!r}, got {data.get('format')!r}")
        try:
            model = cls(
                feature_names=list(data["feature_names"]),
                mean=[float(v) for v in data["mean"]],
                std=[float(v) for v in data["std"]],
                weights=[float(v) for v in data["weights"]],
                embedding_model=data["embedding_model"],
                dataset_version=data["dataset_version"],
                metadata=data.get("metadata", {}),
            )
        except (KeyError, TypeError, ValueError) as error:
            raise RankerLoadError(f"{path}: malformed ranker artifact ({error})") from error
        sizes = {len(model.feature_names), len(model.mean), len(model.std), len(model.weights)}
        if len(sizes) != 1 or any(s <= 0 for s in model.std):
            raise RankerLoadError(f"{path}: feature, mean, std and weight vectors are inconsistent")
        if data.get("model_version") != model.model_version:
            raise RankerLoadError(f"{path}: model_version does not match the stored weights (file edited?)")
        return model


@dataclass
class RankedHit:
    hit: Hit  # the retrieval result; hit.score is still the baseline cosine similarity
    ranker_score: float


class FeatureExtractor:
    """Turn (query, retrieval hits) into feature rows. Shared by training and serving.

    Course title and document embeddings are computed once here, not per request.
    """

    def __init__(self, embedder: Embedder, courses: dict[str, Course], feature_set: str = "base") -> None:
        self.embedder = embedder
        self.feature_set = feature_set
        self._row = {course_id: i for i, course_id in enumerate(courses)}
        self._titles = unit(embedder.embed([c.title for c in courses.values()]))
        self._docs = unit(embedder.embed([document_text(c) for c in courses.values()]))
        self.names = feature_names(feature_set, self._docs.shape[1])

    def features(self, query: str, hits: list[Hit]) -> np.ndarray:
        """One row per hit, columns in ``self.names`` order."""
        if not hits:
            return np.zeros((0, len(self.names)))
        q = unit(self.embedder.embed([query]))[0]
        query_tokens = tokens(query)
        rows = []
        for hit in hits:
            i = self._row[hit.course.course_id]
            row = [
                hit.score,
                float(self._titles[i] @ q),
                float(self._docs[i] @ q),
                overlap(query_tokens, hit.course.title),
                overlap(query_tokens, document_text(hit.course)),
            ]
            if self.feature_set == "interaction":
                row.extend(self._docs[i] * q)
            rows.append(row)
        return np.asarray(rows, dtype=np.float64)


class Reranker:
    """A trained model bound to the service's embedder and course catalog. Load once at startup."""

    def __init__(self, model: LinearRanker, embedder: Embedder, courses: dict[str, Course]) -> None:
        if model.embedding_model != embedder.name:
            raise RankerLoadError(
                f"Ranker was trained with {model.embedding_model!r} embeddings, the service uses {embedder.name!r}"
            )
        self.model = model
        feature_set = "interaction" if len(model.feature_names) > len(BASE_FEATURES) else "base"
        self.extractor = FeatureExtractor(embedder, courses, feature_set)
        if model.feature_names != self.extractor.names:
            raise RankerLoadError("Ranker feature names do not match this code version's feature extractor")

    @classmethod
    def from_path(cls, path: Path, embedder: Embedder, courses: dict[str, Course]) -> Reranker:
        return cls(LinearRanker.load(path), embedder, courses)

    @property
    def model_version(self) -> str:
        return self.model.model_version

    def features(self, query: str, hits: list[Hit]) -> np.ndarray:
        return self.extractor.features(query, hits)

    def rerank(self, query: str, hits: list[Hit], top_k: int | None = None) -> list[RankedHit]:
        """Reorder retrieval candidates by model score; ties keep retrieval order."""
        scores = self.model.score(self.features(query, hits)) if hits else []
        order = sorted(range(len(hits)), key=lambda i: (-scores[i], i))
        ranked = [RankedHit(hits[i], round(float(scores[i]), 4)) for i in order]
        return ranked[:top_k] if top_k is not None else ranked
