"""Read John's preprocessed label splits (``src/data-processor/ms3-labels/preprocess.py``).

Each split file is JSON lines with one judged (query, course) pair per line::

    {"query_id": "...", "student_query": "...", "course_id": "STAT 111", "relevance": 2,
     "split_group_id": "...", "review_status": "provisional"}

Only judged pairs are exported (0 = explicitly irrelevant, 1 = useful, 2 = strong match). Every other
catalog course is *unjudged* for that query: unknown, not a verified negative.
"""

from __future__ import annotations

import csv
import json
from dataclasses import dataclass, field
from pathlib import Path

SPLITS = ("train", "validation", "test")


@dataclass
class LabeledQuery:
    query_id: str
    text: str
    group: str  # scenario group; splits never share a group
    relevance: dict[str, int] = field(default_factory=dict)  # course_id -> 0, 1 or 2

    @property
    def relevant(self) -> set[str]:
        return {course for course, grade in self.relevance.items() if grade >= 1}


def load_split(path: Path) -> list[LabeledQuery]:
    queries: dict[str, LabeledQuery] = {}
    for line_number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip():
            continue
        row = json.loads(line)
        grade = row["relevance"]
        # Split files are the judged-only output of preprocessing. Never coerce
        # floats/bools or treat an unjudged row as a verified negative.
        if type(grade) is not int or grade not in (0, 1, 2):
            raise ValueError(f"{path}:{line_number}: relevance must be 0, 1 or 2")
        if row.get("review_status") not in ("provisional", "reviewed"):
            raise ValueError(f"{path}:{line_number}: training splits must contain judged rows only")
        query = queries.setdefault(row["query_id"], LabeledQuery(row["query_id"], row["student_query"], row["split_group_id"]))
        if query.text != row["student_query"]:
            raise ValueError(f"{path}:{line_number}: query {row['query_id']} has inconsistent text")
        if query.group != row["split_group_id"]:
            raise ValueError(f"{path}:{line_number}: query {row['query_id']} has inconsistent group")
        if row["course_id"] in query.relevance:
            raise ValueError(f"{path}:{line_number}: duplicate query/course pair")
        query.relevance[row["course_id"]] = grade
    return sorted(queries.values(), key=lambda q: q.query_id)


def catalog_aliases(courses: Path) -> dict[str, str]:
    """Map label course IDs to the IDs the retriever uses.

    Both labels and retrieval now use ``canonical_course_id``. Preserve those IDs.
    Translate older catalog-only labels only when the code has a unique owner;
    ambiguous codes cannot be assigned to an institution safely.
    """
    with courses.open(newline="", encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))
    aliases: dict[str, str] = {}
    owners: dict[str, set[str]] = {}
    canonical_mode = "canonical_course_id" in (rows[0] if rows else {})
    if not rows:
        raise ValueError("Course catalog is empty")
    for row in rows:
        canonical = (row.get("canonical_course_id") or "").strip()
        code = (row.get("subject_catalog") or "").strip()
        # Match the serving loader, which skips rows with no code or title.
        if not code or not (row.get("title") or "").strip():
            continue
        if canonical_mode and not canonical:
            raise ValueError("Course catalog has an empty course identity")
        if not canonical_mode:
            aliases[code] = code
            continue
        owners.setdefault(code, set()).add(canonical)
        aliases[canonical] = canonical
    for code, candidates in owners.items():
        if len(candidates) == 1:
            aliases[code] = next(iter(candidates))
    if not aliases:
        raise ValueError("Course catalog has no usable course identities")
    return aliases


def translate(queries: list[LabeledQuery], aliases: dict[str, str]) -> list[LabeledQuery]:
    for query in queries:
        if aliases and (unknown := set(query.relevance) - aliases.keys()):
            raise ValueError(f"Unknown or ambiguous labeled course IDs: {sorted(unknown)}")
        translated: dict[str, int] = {}
        for course, grade in query.relevance.items():
            canonical = aliases.get(course, course)
            if canonical in translated:
                raise ValueError(f"Duplicate label aliases for query {query.query_id}: {canonical}")
            translated[canonical] = grade
        query.relevance = translated
    return queries


def load_splits(directory: Path, courses: Path | None = None) -> tuple[dict[str, list[LabeledQuery]], dict]:
    """Return ({split: queries}, split_manifest) and check that no scenario group leaks.

    With ``courses``, label course IDs are translated to retriever IDs (see ``catalog_aliases``).
    """
    manifest = json.loads((directory / "split_manifest.json").read_text())
    aliases = catalog_aliases(courses) if courses else {}
    splits = {name: translate(load_split(directory / f"{name}.jsonl"), aliases) for name in SPLITS}
    seen: dict[str, str] = {}
    for name, queries in splits.items():
        for query in queries:
            if seen.setdefault(query.group, name) != name:
                raise ValueError(f"Scenario group {query.group!r} appears in both {seen[query.group]} and {name}")
    return splits, manifest
