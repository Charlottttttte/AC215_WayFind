"""Read explicit course approvals; this module never modifies the catalog.

An approval list is not a list of every known course: an absent course has
unknown approval status. Fixture input is forbidden unless explicitly enabled
for an isolated test or demonstration.
"""

from __future__ import annotations

import csv
import re
from datetime import date
from pathlib import Path
from typing import Collection


APPROVAL_COLUMNS = (
    "canonical_course_id",
    "approval_status",
    "approval_source",
    "approval_date",
    "approval_notes",
    "record_type",
)
APPROVAL_STATUSES = frozenset({"approved", "not_approved", "unknown"})
RECORD_TYPES = frozenset({"verified", "fixture"})
_ISO_DATE = re.compile(r"\d{4}-\d{2}-\d{2}\Z")


def load_approvals(
    path: str | Path,
    valid_course_ids: Collection[str],
    *,
    allow_fixtures: bool = False,
) -> dict[str, dict[str, str]]:
    """Validate and load an approval CSV keyed by canonical course ID.

    Missing course IDs are not approved or rejected: consumers must treat them
    as unknown. Known verified decisions must have a source and decision date.
    Synthetic fixtures are only accepted on explicit opt-in and must not be
    used as production approval evidence.
    """
    valid_ids = set(valid_course_ids)
    records: dict[str, dict[str, str]] = {}
    with Path(path).open(newline="", encoding="utf-8-sig") as handle:
        try:
            reader = csv.DictReader(handle, strict=True)
            if reader.fieldnames != list(APPROVAL_COLUMNS):
                raise ValueError(
                    f"Invalid approval CSV header; expected {','.join(APPROVAL_COLUMNS)}"
                )
            for raw in reader:
                line = reader.line_num
                if None in raw or any(value is None for value in raw.values()):
                    raise ValueError(f"Malformed approval row at line {line}")
                row = {field: raw[field].strip() for field in APPROVAL_COLUMNS}
                course_id = row["canonical_course_id"]
                if not course_id or course_id not in valid_ids:
                    raise ValueError(f"Unknown course ID {course_id!r} at line {line}")
                if course_id in records:
                    raise ValueError(f"Duplicate course ID {course_id!r} at line {line}")
                if row["approval_status"] not in APPROVAL_STATUSES:
                    raise ValueError(f"Invalid approval status at line {line}")
                if row["record_type"] not in RECORD_TYPES:
                    raise ValueError(f"Invalid approval record type at line {line}")
                if row["record_type"] == "fixture" and not allow_fixtures:
                    raise ValueError(f"Fixture approval input requires explicit opt-in at line {line}")
                value = row["approval_date"]
                if value:
                    if not _ISO_DATE.fullmatch(value):
                        raise ValueError(f"Invalid approval date at line {line}: {value!r}")
                    try:
                        date.fromisoformat(value)
                    except ValueError as error:
                        raise ValueError(f"Invalid approval date at line {line}: {value!r}") from error
                if row["record_type"] == "verified" and row["approval_status"] != "unknown":
                    if not row["approval_source"] or not value:
                        raise ValueError(f"Verified approval decision requires source and date at line {line}")
                records[course_id] = row
        except csv.Error as error:
            raise ValueError(f"Malformed approval CSV: {error}") from error
    return records
