"""Runtime settings, read from environment variables so containers can override them."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent
REPO_DIR = BACKEND_DIR.parent.parent


@dataclass(frozen=True)
class Settings:
    data_path: Path
    index_dir: Path
    embedder: str = "minilm"
    dataset_version: str | None = None
    max_chunk_words: int = 120
    min_score: float = 0.25
    ranker_path: Path | None = None
    ranker_factory: str | None = None
    ranker_required: bool = False
    rerank_candidates: int = 20

    def __post_init__(self) -> None:
        if not 1 <= self.rerank_candidates <= 200:
            raise ValueError("WAYFIND_RERANK_CANDIDATES must be between 1 and 200")

    @classmethod
    def from_env(cls) -> Settings:
        env = os.environ
        required = env.get("WAYFIND_RANKER_REQUIRED", "false").lower()
        if required not in {"true", "false", "1", "0"}:
            raise ValueError("WAYFIND_RANKER_REQUIRED must be true or false")
        return cls(
            data_path=Path(env.get("WAYFIND_DATA_PATH", REPO_DIR / "data" / "scraped_sheet1.csv")),
            index_dir=Path(env.get("WAYFIND_INDEX_DIR", BACKEND_DIR / ".index")),
            embedder=env.get("WAYFIND_EMBEDDER", "minilm"),
            dataset_version=env.get("WAYFIND_DATASET_VERSION") or None,
            max_chunk_words=int(env.get("WAYFIND_MAX_CHUNK_WORDS", "120")),
            min_score=float(env.get("WAYFIND_MIN_SCORE", "0.25")),
            ranker_path=Path(env["WAYFIND_RANKER_PATH"]) if env.get("WAYFIND_RANKER_PATH") else None,
            ranker_factory=env.get("WAYFIND_RANKER_FACTORY") or None,
            ranker_required=required in {"true", "1"},
            rerank_candidates=int(env.get("WAYFIND_RERANK_CANDIDATES", "20")),
        )
