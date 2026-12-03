"""Carry catalog evidence into serving without inferring academic approval."""
from __future__ import annotations

import json
from datetime import date


def unknown_approval(notes: str = "") -> dict[str, str]:
    return {"status": "unknown", "source": "", "date": "", "notes": notes, "record_type": "unknown"}


def read_approval(row: dict[str, str]) -> dict[str, str]:
    status = row.get("approval_status", "").strip() or "unknown"
    source = row.get("approval_source", "").strip()
    decision_date = row.get("approval_date", "").strip()
    notes = row.get("approval_notes", "").strip()
    record_type = row.get("approval_record_type", "").strip()
    if status not in {"approved", "not_approved", "unknown"}:
        return unknown_approval("The approval record needs verification.")
    if status != "unknown":
        try:
            if not source or date.fromisoformat(decision_date).isoformat() != decision_date:
                raise ValueError("Decision evidence is incomplete")
        except ValueError:
            return unknown_approval("The approval record needs a source and decision date.")
    return {"status": status, "source": source, "date": decision_date, "notes": notes,
            "record_type": "fixture" if record_type == "fixture" else "verified" if source else "unknown"}


def merge_metadata(course, row: dict[str, str], *, first: bool) -> None:
    """Approval is course-scoped; syllabus evidence retains its offering and term."""
    approval = read_approval(row)
    if first:
        course.approval = approval
    elif course.approval != approval:
        course.approval = unknown_approval("Approval records disagree across offerings. Ask your program advisor.")
        if "approval_conflict" not in course.missing_or_uncertain_fields:
            course.missing_or_uncertain_fields.append("approval_conflict")
    if "approval_conflict" in course.missing_or_uncertain_fields:
        course.approval = unknown_approval("Approval records disagree across offerings. Ask your program advisor.")

    # Verified aliases require the accompanying identity and source record.
    try:
        aliases = json.loads(row.get("alias_provenance", "") or "[]")
    except (ValueError, TypeError):
        aliases = []
    if isinstance(aliases, list):
        declared = {part.strip() for part in row.get("verified_aliases", "").split(";") if part.strip()}
        for record in aliases:
            if not isinstance(record, dict):
                continue
            if (record.get("alias") not in declared or not record.get("source_url")
                    or record.get("canonical_course_id") != course.canonical_course_id):
                continue
            evidence = {key: str(record.get(key, "")) for key in
                        ("alias", "alias_type", "canonical_course_id", "retrieved_at", "source_url")}
            if evidence not in course.alias_provenance:
                course.alias_provenance.append(evidence)
            if evidence["alias"] not in course.verified_aliases:
                course.verified_aliases.append(evidence["alias"])

    status = row.get("syllabus_status", "").strip() or "unknown"
    reference = row.get("syllabus_reference", "").strip()
    source = row.get("syllabus_source", "").strip()
    if status not in {"available", "local_draft", "unknown"} or (status == "available" and not (reference and source)):
        status = "unknown"
    syllabus = {"offering_id": row.get("canonical_offering_id", "").strip(),
                "term": row.get("term", "").strip(), "status": status,
                "reference": reference, "source": source, "notes": row.get("syllabus_notes", "").strip()}
    if syllabus not in course.syllabi:
        course.syllabi.append(syllabus)
    historical = row.get("historical_syllabus_reference", "").strip()
    if historical:
        evidence = {"reference": historical, "term": row.get("historical_syllabus_term", "").strip()}
        if evidence not in course.historical_syllabi:
            course.historical_syllabi.append(evidence)
