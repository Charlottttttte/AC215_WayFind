"""Read John's preprocessed label splits (``src/data-processor/ms3-labels/preprocess.py``).

Each split file is JSON lines with one judged (query, course) pair per line::

    {"query_id": "...", "student_query": "...", "course_id": "STAT 111", "relevance": 2,
     "split_group_id": "...", "review_status": "provisional"}

Only judged pairs are exported (relevance 1 = useful, 2 = strong match). Every other
catalog course is *unjudged* for that query: unknown, not a verified negative.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

SPLITS = ("train", "validation", "test")


@dataclass
class LabeledQuery:
    query_id: str
    text: str
    group: str  # scenario group; splits never share a group
    relevance: dict[str, int] = field(default_factory=dict)  # course_id -> 1 or 2

    @property
    def relevant(self) -> set[str]:
        return {course for course, grade in self.relevance.items() if grade >= 1}


def load_split(path: Path) -> list[LabeledQuery]:
    queries: dict[str, LabeledQuery] = {}
    for line_number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip():
            continue
        row = json.loads(line)
        grade = int(row["relevance"])
        if grade not in (0, 1, 2):
            raise ValueError(f"{path}:{line_number}: relevance must be 0, 1 or 2")
        query = queries.setdefault(row["query_id"], LabeledQuery(row["query_id"], row["student_query"], row["split_group_id"]))
        if query.text != row["student_query"]:
            raise ValueError(f"{path}:{line_number}: query {row['query_id']} has inconsistent text")
        query.relevance[row["course_id"]] = grade
    return sorted(queries.values(), key=lambda q: q.query_id)


def load_splits(directory: Path) -> tuple[dict[str, list[LabeledQuery]], dict]:
    """Return ({split: queries}, split_manifest) and check that no scenario group leaks."""
    manifest = json.loads((directory / "split_manifest.json").read_text())
    splits = {name: load_split(directory / f"{name}.jsonl") for name in SPLITS}
    seen: dict[str, str] = {}
    for name, queries in splits.items():
        for query in queries:
            if seen.setdefault(query.group, name) != name:
                raise ValueError(f"Scenario group {query.group!r} appears in both {seen[query.group]} and {name}")
    return splits, manifest
