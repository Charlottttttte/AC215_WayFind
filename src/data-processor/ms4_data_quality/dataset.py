"""Build a reproducible, evidence-backed MS4 course snapshot.

From the repository root run:

  python3 src/data-processor/ms4_data_quality/dataset.py
  python3 src/data-processor/ms4_data_quality/dataset.py --check

To use the simulated approval fixture, explicitly choose a separate output:

  python3 src/data-processor/ms4_data_quality/dataset.py \\
    --approvals data/ms4-course-dataset/fixtures/approved_courses.reported_prefixes.simulated.csv \\
    --simulate-approvals --output-dir /tmp/wayfind-simulated

When Duy's list arrives, its format is not yet known. Map and verify it as CSV
using this exact header, then pass its path to --approvals (without simulation):

  canonical_course_id,approval_status,approval_source,approval_date,approval_notes,record_type

Decisions must be verified, with a source and YYYY-MM-DD date. Unlisted courses
remain unknown. The existing serving catalog is an input, never modified. A
historical syllabus only describes an earlier course; it does not establish the
syllabus status of a current offering.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import os
import re
import tempfile
from collections import Counter, defaultdict
from datetime import date
from pathlib import Path
from urllib.parse import urlsplit

from approvals import load_approvals

ROOT = Path(__file__).resolve().parents[3]
BASE_COLUMNS = (
    "retrieved_at", "course_key", "course_id", "course_id_type", "subject_catalog",
    "title", "school", "department", "term", "credits", "instructors", "meeting_days",
    "meeting_time", "requirement_area", "description", "source_urls",
    "missing_or_uncertain_fields", "canonical_course_id", "canonical_offering_id",
    "dataset_version", "source_dataset",
)
ALIAS_COLUMNS = ("canonical_course_id", "alias", "alias_type", "source_url", "retrieved_at")
SYLLABUS_COLUMNS = (
    "record_scope", "canonical_course_id", "canonical_offering_id", "syllabus_term",
    "syllabus_status", "syllabus_reference", "syllabus_source", "syllabus_notes",
)
EXTRA_COLUMNS = (
    "verified_aliases", "alias_provenance", "syllabus_status", "syllabus_reference",
    "syllabus_source", "syllabus_notes", "historical_syllabus_reference",
    "historical_syllabus_term", "approval_status", "approval_source",
    "approval_date", "approval_notes",
)
SCHOOL_PREFIX = {"Harvard University": "harvard", "Brown University": "brown", "Massachusetts Institute of Technology": "mit"}
ISO_DATE = re.compile(r"\d{4}-\d{2}-\d{2}\Z")
HASH_REFERENCE = re.compile(r"sha256:[0-9a-f]{64}\Z")
TERM = re.compile(r"(?:\d{4} (?:Spring|Summer|Fall|Winter|IAP)|(?:Spring|Summer|Fall|Winter|IAP) \d{4})\Z")


def read_csv(path: Path, columns: tuple[str, ...]) -> list[dict[str, str]]:
    try:
        with path.open(newline="", encoding="utf-8-sig") as handle:
            reader = csv.DictReader(handle, strict=True)
            if reader.fieldnames != list(columns):
                raise ValueError(f"{path}: unexpected CSV header")
            rows = []
            for raw in reader:
                if None in raw or any(value is None for value in raw.values()):
                    raise ValueError(f"{path}: malformed row at line {reader.line_num}")
                rows.append({key: raw[key].strip() for key in columns})
            return rows
    except csv.Error as error:
        raise ValueError(f"{path}: invalid CSV: {error}") from error


def check_date(value: str, context: str) -> None:
    if not ISO_DATE.fullmatch(value):
        raise ValueError(f"{context}: invalid date {value!r}")
    try:
        date.fromisoformat(value)
    except ValueError as error:
        raise ValueError(f"{context}: invalid date {value!r}") from error


def check_url(value: str, context: str, https_only: bool = False) -> None:
    parsed = urlsplit(value)
    if parsed.scheme not in ({"https"} if https_only else {"http", "https"}) or not parsed.netloc or any(c.isspace() for c in value):
        raise ValueError(f"{context}: invalid source URL {value!r}")


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def render_dataset(rows: list[dict[str, str]], manifest: dict) -> tuple[bytes, bytes]:
    """Encode deterministic outputs and bind the manifest to the exact CSV."""
    buffer = io.StringIO(newline="")
    writer = csv.DictWriter(buffer, fieldnames=BASE_COLUMNS + EXTRA_COLUMNS, lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    catalog = buffer.getvalue().encode("utf-8")
    manifest = dict(manifest, catalog_sha256=hashlib.sha256(catalog).hexdigest())
    return catalog, (json.dumps(manifest, ensure_ascii=False, indent=2, sort_keys=True) + "\n").encode("utf-8")


def build_dataset(source_path: str | Path, aliases_path: str | Path, syllabus_path: str | Path,
                  approvals_path: str | Path | None = None, *,
                  simulation: bool = False) -> tuple[list[dict[str, str]], dict]:
    """Validate inputs and return the enriched offering rows and manifest.

    Synthetic approvals require explicit simulation mode. The returned rows and
    manifest are labeled as simulated; normal builds reject fixture records.
    No input or output files are written by this function.
    """
    source_path, aliases_path, syllabus_path = map(Path, (source_path, aliases_path, syllabus_path))
    source = read_csv(source_path, BASE_COLUMNS)
    if not source:
        raise ValueError("Source catalog is empty")
    ids, offerings, source_versions = set(), set(), set()
    courses = {}
    for row in source:
        for field in ("course_key", "course_id", "course_id_type", "subject_catalog", "title", "school", "source_urls", "canonical_course_id", "canonical_offering_id", "dataset_version", "source_dataset"):
            if not row[field]:
                raise ValueError(f"Missing required {field} in catalog")
        prefix = SCHOOL_PREFIX.get(row["school"])
        if not prefix or row["canonical_course_id"] != f'{prefix}:{row["subject_catalog"]}':
            raise ValueError(f'Invalid school-qualified course ID {row["canonical_course_id"]!r}')
        if row["canonical_course_id"] in courses and courses[row["canonical_course_id"]] != row["title"]:
            raise ValueError(f'Conflicting titles for course {row["canonical_course_id"]!r}')
        courses[row["canonical_course_id"]] = row["title"]
        if row["canonical_offering_id"] != f'{row["canonical_course_id"]}|{row["term"]}' or row["course_key"] != f'{row["subject_catalog"]}|{row["term"]}':
            raise ValueError(f'Invalid offering identity {row["canonical_offering_id"]!r}')
        if row["term"] and not TERM.fullmatch(row["term"]):
            raise ValueError(f'Invalid term {row["term"]!r}')
        if row["canonical_offering_id"] in offerings:
            raise ValueError(f'Duplicate offering {row["canonical_offering_id"]!r}')
        offerings.add(row["canonical_offering_id"])
        ids.add(row["canonical_course_id"])
        source_versions.add(row["dataset_version"])
        check_date(row["retrieved_at"], "catalog")
        for url in row["source_urls"].split(";"):
            check_url(url.strip(), "catalog")
        flags = [item.strip() for item in row["missing_or_uncertain_fields"].split(";") if item.strip()]
        for field in ("description", "term"):
            if not row[field] and field not in flags:
                flags.append(field)
        row["missing_or_uncertain_fields"] = "; ".join(flags)
    if len(source_versions) != 1:
        raise ValueError("Source catalog must contain exactly one dataset version")

    aliases_by_id: dict[str, list[dict[str, str]]] = defaultdict(list)
    alias_keys = set()
    current_ids = {cid.casefold(): cid for cid in ids}
    for row in read_csv(aliases_path, ALIAS_COLUMNS):
        cid, alias = row["canonical_course_id"], row["alias"]
        if cid not in ids or not alias or row["alias_type"] != "historical_number":
            raise ValueError(f"Invalid alias record for {cid!r}")
        key = (cid.split(":", 1)[0], alias.casefold())
        occupied = current_ids.get(f"{key[0]}:{key[1]}".casefold())
        if occupied and occupied != cid:
            raise ValueError(f"Alias {alias!r} conflicts with current course {occupied!r}")
        if key in alias_keys:
            raise ValueError(f"Duplicate or ambiguous alias {alias!r}")
        alias_keys.add(key)
        check_url(row["source_url"], "alias", https_only=True)
        check_date(row["retrieved_at"], "alias")
        aliases_by_id[cid].append(row)

    syllabi: dict[str, dict[str, str]] = {}
    historical_syllabi: dict[str, dict[str, str]] = {}
    for row in read_csv(syllabus_path, SYLLABUS_COLUMNS):
        scope, cid, oid, status = (row[key] for key in
                                    ("record_scope", "canonical_course_id", "canonical_offering_id", "syllabus_status"))
        if not row["syllabus_source"] or not row["syllabus_reference"]:
            raise ValueError(f"Syllabus record requires provenance for {oid or cid!r}")
        if scope == "offering":
            if cid or row["syllabus_term"] or oid not in offerings or oid in syllabi or status not in {"available", "local_draft"}:
                raise ValueError(f"Invalid or duplicate syllabus record for {oid!r}")
            if status == "available":
                check_url(row["syllabus_reference"], "syllabus", https_only=True)
            elif not HASH_REFERENCE.fullmatch(row["syllabus_reference"]):
                raise ValueError(f"Local draft needs a sha256 reference for {oid!r}")
            syllabi[oid] = row
        elif scope == "historical":
            # A past syllabus is course-level context, not evidence for an offering.
            if oid or status != "historical":
                raise ValueError(f"Invalid historical syllabus record for {cid!r}")
            if cid not in ids or cid in historical_syllabi:
                raise ValueError(f"Invalid or duplicate historical syllabus record for {cid!r}")
            if not TERM.fullmatch(row["syllabus_term"]):
                raise ValueError(f"Historical syllabus record requires a valid term for {cid!r}")
            check_url(row["syllabus_reference"], "historical syllabus", https_only=True)
            check_url(row["syllabus_source"], "historical syllabus source", https_only=True)
            if not row["syllabus_notes"]:
                raise ValueError(f"Historical syllabus record requires notes for {cid!r}")
            historical_syllabi[cid] = row
        else:
            raise ValueError(f"Invalid syllabus scope {scope!r}")

    if simulation and not approvals_path:
        raise ValueError("Simulation requires a fixture approval file")
    approvals = load_approvals(approvals_path, ids, allow_fixtures=simulation) if approvals_path else {}
    if simulation and (not approvals or any(item["record_type"] != "fixture" for item in approvals.values())):
        raise ValueError("Simulation requires nonempty fixture-only approval records")
    for row in source:
        alias_rows = sorted(aliases_by_id.get(row["canonical_course_id"], []), key=lambda x: x["alias"])
        row["verified_aliases"] = "; ".join(item["alias"] for item in alias_rows)
        row["alias_provenance"] = json.dumps(alias_rows, sort_keys=True, separators=(",", ":"), ensure_ascii=False) if alias_rows else ""
        evidence = syllabi.get(row["canonical_offering_id"], {})
        row["syllabus_status"] = evidence.get("syllabus_status", "unknown")
        for field in ("syllabus_reference", "syllabus_source", "syllabus_notes"):
            row[field] = evidence.get(field, "")
        historical = historical_syllabi.get(row["canonical_course_id"], {})
        for field in ("reference", "term"):
            row[f"historical_syllabus_{field}"] = historical.get(f"syllabus_{field}", "")
        approval = approvals.get(row["canonical_course_id"], {})
        row["approval_status"] = approval.get("approval_status", "unknown")
        for field in ("approval_source", "approval_date", "approval_notes"):
            row[field] = approval.get(field, "")
        if simulation:
            row["approval_notes"] = "SIMULATED DATASET - NOT VERIFIED. " + row["approval_notes"]

    hashes = {"source_catalog": sha256(source_path), "verified_aliases": sha256(aliases_path), "syllabus_evidence": sha256(syllabus_path), "approvals": sha256(Path(approvals_path)) if approvals_path else None}
    # Include both input content and normalized results; no clock time or machine paths.
    canonical = json.dumps({"schema": "wayfind-ms4-course-dataset-v1", "inputs": hashes, "rows": source}, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()
    version = ("simulated-" if simulation else "") + "ms4-sha256-" + hashlib.sha256(canonical).hexdigest()[:16]
    for row in source:
        row["dataset_version"] = version
    manifest = {
        "schema": "wayfind-ms4-course-dataset-v1", "dataset_version": version,
        "source_dataset_version": next(iter(source_versions)), "input_sha256": hashes,
        "offering_count": len(source), "course_count": len(ids),
        "verified_alias_count": len(alias_keys),
        "syllabus_status_counts_offerings": dict(sorted(Counter(r["syllabus_status"] for r in source).items())),
        "historical_syllabus_reference_count_courses": len(historical_syllabi),
        "approval_status_counts_courses": dict(sorted(Counter(approvals.get(cid, {}).get("approval_status", "unknown") for cid in ids).items())),
        "missing_description_offerings": sum(not r["description"] for r in source),
        "missing_term_offerings": sum(not r["term"] for r in source),
    }
    if simulation:
        manifest["approval_simulation"] = "SIMULATED DATASET - NOT VERIFIED; fixture decisions are for demonstration only"
    return source, manifest


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--catalog", type=Path, default=ROOT / "data/serving-catalog/catalog.csv")
    parser.add_argument("--aliases", type=Path, default=ROOT / "data/ms4-course-dataset/verified_aliases.csv")
    parser.add_argument("--syllabi", type=Path, default=ROOT / "data/ms4-course-dataset/syllabus_evidence.csv")
    parser.add_argument("--approvals", type=Path, help="Approval CSV; fixture records require simulation mode")
    parser.add_argument("--simulate-approvals", action="store_true", help="Use fixture approvals for an isolated, labeled simulation")
    parser.add_argument("--output-dir", type=Path, help="Output directory (required for a simulation)")
    parser.add_argument("--check", action="store_true", help="Check existing outputs without writing")
    args = parser.parse_args()
    default_output = ROOT / "data/ms4-course-dataset"
    if args.simulate_approvals:
        if not args.approvals or not args.output_dir:
            parser.error("--simulate-approvals requires --approvals and an explicit --output-dir")
        if args.output_dir.resolve() == default_output.resolve():
            parser.error("simulation output must be separate from the normal snapshot")
    if args.output_dir is None:
        args.output_dir = default_output
    output = args.output_dir / "catalog.csv"
    inputs = [args.catalog, args.aliases, args.syllabi] + ([args.approvals] if args.approvals else [])
    if any(output.resolve() == inp.resolve() for inp in inputs):
        parser.error("output paths must not overwrite input files")
    rows, manifest = build_dataset(args.catalog, args.aliases, args.syllabi, args.approvals,
                                   simulation=args.simulate_approvals)
    catalog, _ = render_dataset(rows, manifest)
    if args.check:
        if not output.is_file() or output.read_bytes() != catalog:
            raise SystemExit(f"Output missing or stale: {output}")
        print(f"Verified {manifest['dataset_version']} ({len(rows)} offerings)")
        return
    args.output_dir.mkdir(parents=True, exist_ok=True)
    fd, path = tempfile.mkstemp(prefix=".ms4-", dir=args.output_dir)
    temporary = Path(path)
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(catalog)
        os.replace(temporary, output)
        print(json.dumps(manifest, indent=2, sort_keys=True))
    finally:
        temporary.unlink(missing_ok=True)


if __name__ == "__main__":
    main()
