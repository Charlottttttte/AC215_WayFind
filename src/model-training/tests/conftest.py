"""Synthetic labels over the API service's 4-course fixture catalog, plus offline settings.

The hashing embedder keeps tests deterministic and offline; the real MiniLM run is the
training job itself (see README).
"""

import json
from pathlib import Path

import pytest

COURSES = Path(__file__).resolve().parents[2] / "api-service" / "tests" / "fixtures" / "courses.csv"

# (query_id, text, group, {course: grade}) -- each group sits in exactly one split.
SPLITS = {
    "train": [
        ("bayes-1", "bayesian priors and posteriors", "bayes", {"TEST 101": 2}),
        ("bayes-2", "hierarchical bayesian models", "bayes", {"TEST 101": 2, "TEST 303": 1}),
        ("nlp-1", "transformers for language", "nlp", {"TEST 202": 2}),
        ("nlp-2", "large language models and tokenization", "nlp", {"TEST 202": 2, "TEST 101": 1}),
    ],
    "validation": [
        ("team-1", "team project with an industry partner", "team", {"TEST 303": 2}),
    ],
    "test": [
        ("lang-1", "deep learning for language", "lang", {"TEST 202": 2}),
        ("mcmc-1", "markov chain monte carlo inference", "mcmc", {"TEST 101": 2}),
    ],
}


def write_splits(directory: Path, splits: dict = SPLITS) -> Path:
    directory.mkdir(parents=True, exist_ok=True)
    for name, queries in splits.items():
        lines = [
            json.dumps({"query_id": qid, "student_query": text, "course_id": course, "relevance": grade,
                        "split_group_id": group, "review_status": "provisional"})
            for qid, text, group, grades in queries for course, grade in grades.items()
        ]
        (directory / f"{name}.jsonl").write_text("\n".join(lines) + "\n")
    (directory / "split_manifest.json").write_text(json.dumps({"dataset_version": "labels-test", "output_sha256": {}}))
    return directory


@pytest.fixture
def splits_dir(tmp_path) -> Path:
    return write_splits(tmp_path / "splits")


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    monkeypatch.setenv("WANDB_MODE", "disabled")
    monkeypatch.setenv("WAYFIND_EMBEDDER", "hashing")
    monkeypatch.delenv("WANDB_API_KEY_SECRET", raising=False)
