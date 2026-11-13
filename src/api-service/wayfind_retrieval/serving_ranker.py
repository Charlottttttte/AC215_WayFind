"""Bind Shravya's JSON ranker to the indexed catalog and serving settings."""
from __future__ import annotations

import hashlib
import json
import math
import threading
from dataclasses import dataclass, field
from pathlib import Path

from .ranker import Reranker
from .reranking import RankerLoadError, RankerPredictionError
from .search import Hit, Retriever


@dataclass
class ServingRanker:
    model: Reranker
    version: str
    training_data_version: str
    artifact_sha256: str
    _lock: threading.Lock = field(default_factory=threading.Lock, repr=False)

    def rerank(self, query: str, candidates: list[Hit], top_k: int) -> list[tuple[Hit, float]]:
        try:
            with self._lock:
                ranked = self.model.rerank(query, candidates, top_k)
            if len(ranked) != min(top_k, len(candidates)):
                raise ValueError("Ranker returned the wrong number of courses")
            allowed = {id(hit) for hit in candidates}
            if len({id(row.hit) for row in ranked}) != len(ranked):
                raise ValueError("Ranker returned duplicate courses")
            if any(id(row.hit) not in allowed or not math.isfinite(row.ranker_score) for row in ranked):
                raise ValueError("Ranker returned an invalid course or score")
            return [(row.hit, row.ranker_score) for row in ranked]
        except Exception as exc:
            raise RankerPredictionError("Ranker prediction failed") from exc


def load_serving_ranker(path: Path, retriever: Retriever, *, candidates: int) -> ServingRanker:
    """Load once, including training/serving compatibility and raw-file identity."""
    try:
        path = path / "ranker.json" if path.is_dir() else path
        raw = path.read_bytes()
        if len(raw) > 1_000_000:
            raise RankerLoadError("Ranker JSON exceeds the artifact size limit")
        artifact = json.loads(raw)
        metadata = artifact["metadata"]
        if metadata["course_dataset_version"] != retriever.dataset_version:
            raise RankerLoadError("Ranker and indexed course versions differ")
        if metadata["course_dataset_sha256"] != retriever.manifest["dataset_sha256"]:
            raise RankerLoadError("Ranker and indexed course checksums differ")
        if metadata["candidate_k"] != candidates or metadata["min_score"] != retriever.min_score:
            raise RankerLoadError("Candidate count or retrieval threshold differs from training")
        for name in ("mean", "std", "weights"):
            if not artifact[name] or any(type(v) not in (int, float) or not math.isfinite(v) for v in artifact[name]):
                raise RankerLoadError("Ranker parameters must be finite numbers")
        model = Reranker.from_path(path, retriever.embedder, retriever.courses)
        if not isinstance(model.model.dataset_version, str) or not model.model.dataset_version.strip():
            raise RankerLoadError("Ranker label dataset version is missing")
        return ServingRanker(model, model.model_version, model.model.dataset_version,
                             hashlib.sha256(raw).hexdigest())
    except RankerLoadError:
        raise
    except Exception as exc:
        raise RankerLoadError("Configured JSON ranker could not be loaded") from exc
