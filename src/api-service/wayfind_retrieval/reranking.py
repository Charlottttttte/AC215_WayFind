"""Startup artifact verification and a framework-neutral scoring contract.

The model owner supplies an installed factory ``module:function``. It loads the
trained model once and returns an object with ``score(query, candidates)``.
Scores must align with the supplied course candidates, with larger values better.
No synthetic or untrained production model is bundled with this adapter.
"""

from __future__ import annotations

import hashlib
import importlib
import json
import math
import re
import threading
from dataclasses import dataclass, field
from numbers import Real
from pathlib import Path
from typing import Protocol, Sequence

from .embeddings import Embedder
from .search import Hit


class ScoringModel(Protocol):
    def score(self, query: str, candidates: Sequence[Hit]) -> Sequence[float]: ...


class RankerLoadError(ValueError):
    """A configured artifact or model adapter cannot serve the indexed data."""


class RankerPredictionError(ValueError):
    """The loaded scorer failed or returned an invalid prediction batch."""


def check_ranking(candidates: Sequence[Hit], ranked: Sequence[tuple[Hit, float]], top_k: int) -> None:
    """Shared output contract for every ranker: a reordering of the candidates, nothing else.

    Raises ValueError, which the rankers turn into RankerPredictionError.
    """
    if len(ranked) != min(top_k, len(candidates)):
        raise ValueError("Ranker returned the wrong number of courses")
    allowed = {id(hit) for hit in candidates}
    if len({id(hit) for hit, _ in ranked}) != len(ranked):
        raise ValueError("Ranker returned the same candidate twice")
    for hit, score in ranked:
        if id(hit) not in allowed:
            raise ValueError("Ranker returned a course that was not a candidate")
        if isinstance(score, bool) or not isinstance(score, Real) or not math.isfinite(score):
            raise ValueError("Ranker returned a non-finite score")


@dataclass
class LoadedRanker:
    model: ScoringModel
    version: str
    training_data_version: str
    artifact_sha256: str
    # Serialize scoring for adapters that are not thread-safe under FastAPI's
    # worker threads. Training adapters can batch within a single call.
    _lock: threading.Lock = field(default_factory=threading.Lock, repr=False)

    def rerank(self, query: str, candidates: list[Hit], top_k: int) -> list[tuple[Hit, float]]:
        if not candidates:
            return []
        try:
            with self._lock:
                scores = list(self.model.score(query, tuple(candidates)))
            if len(scores) != len(candidates):
                raise ValueError("Expected one score per candidate")
            if any(isinstance(value, bool) or not isinstance(value, Real) or not math.isfinite(value)
                   for value in scores):
                raise ValueError("Expected finite numeric scores")
            # Stable sorting retains retrieval order for equal model scores.
            ranked = sorted(zip(candidates, map(float, scores)), key=lambda pair: pair[1], reverse=True)[:top_k]
            check_ranking(candidates, ranked, top_k)
            return ranked
        except Exception as exc:
            # Do not expose arbitrary adapter exception text, which may contain
            # student text, artifact paths, or service credentials.
            raise RankerPredictionError("Ranker prediction failed") from exc


def _required_text(manifest: dict, name: str) -> str:
    value = manifest.get(name)
    if not isinstance(value, str) or not value.strip() or len(value) > 200:
        raise RankerLoadError(f"Invalid manifest field: {name}")
    return value


def load_ranker(artifact_dir: Path, factory_spec: str, *, dataset_version: str,
                embedder: Embedder) -> LoadedRanker:
    """Verify version compatibility and every listed artifact before loading.

    Only server configuration selects executable adapter code. The artifact
    manifest cannot choose a Python import, and clients cannot choose an artifact.
    Treat the configured adapter and model files as trusted team-built code/data.
    """
    try:
        root = artifact_dir.resolve(strict=True)
        manifest_bytes = (root / "ranker-manifest.json").read_bytes()
        manifest = json.loads(manifest_bytes)
        if not isinstance(manifest, dict) or type(manifest.get("schema_version")) is not int or manifest["schema_version"] != 1:
            raise RankerLoadError("Unsupported ranker manifest schema")
        version = _required_text(manifest, "ranker_version")
        training_data = _required_text(manifest, "training_data_version")
        if _required_text(manifest, "course_dataset_version") != dataset_version:
            raise RankerLoadError("Ranker and course dataset versions differ")
        if _required_text(manifest, "embedding_model") != embedder.name:
            raise RankerLoadError("Ranker and index embedding models differ")
        files = manifest.get("files")
        if not isinstance(files, dict) or not files:
            raise RankerLoadError("Manifest must list artifact file hashes")
        for name, expected in files.items():
            if not isinstance(name, str) or not name or Path(name).is_absolute():
                raise RankerLoadError("Invalid artifact file path")
            path = (root / name).resolve(strict=True)
            if not path.is_relative_to(root) or path == root / "ranker-manifest.json":
                raise RankerLoadError("Artifact file must be inside the model directory")
            if not isinstance(expected, str) or not re.fullmatch(r"[0-9a-f]{64}", expected):
                raise RankerLoadError("Invalid artifact checksum")
            with path.open("rb") as handle:
                actual = hashlib.file_digest(handle, "sha256").hexdigest()
            if actual != expected:
                raise RankerLoadError("Artifact checksum mismatch")
        if not re.fullmatch(r"[A-Za-z_][\w.]*:[A-Za-z_]\w*", factory_spec):
            raise RankerLoadError("Factory must be module:function")
        module_name, function_name = factory_spec.split(":")
        factory = getattr(importlib.import_module(module_name), function_name)
        model = factory(artifact_dir=root, embedder=embedder)
        if not callable(getattr(model, "score", None)):
            raise RankerLoadError("Model must expose score(query, candidates)")
        return LoadedRanker(model, version, training_data, hashlib.sha256(manifest_bytes).hexdigest())
    except RankerLoadError:
        raise
    except Exception as exc:
        raise RankerLoadError("Configured ranker could not be loaded") from exc
