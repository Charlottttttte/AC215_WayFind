"""MS4 catalog evidence survives indexing and HTTP serving without invented approval."""
import csv
import json
from dataclasses import replace
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from wayfind_retrieval.api import create_app
from wayfind_retrieval.data import load_dataset
from wayfind_retrieval.index import ACTIVE, MANIFEST, build_index, is_current, load_courses

ROOT = Path(__file__).resolve().parents[3]


def write_catalog(path, rows):
    base = {"canonical_course_id": "harvard:FIXTURE 101", "subject_catalog": "FIXTURE 101",
            "title": "Synthetic metadata test course", "description": "Financial econometrics and time series.",
            "school": "Harvard University", "source_urls": "https://example.edu/fixtures/course",
            "canonical_offering_id": "harvard:FIXTURE 101|2026 Fall", "term": "2026 Fall",
            "dataset_version": "synthetic-metadata-fixture-v1"}
    rows = [{**base, **row} for row in rows]
    fields = sorted({key for row in rows for key in row})
    with path.open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)
    return path


def approval(status="approved"):
    return {"approval_status": status, "approval_source": "https://example.edu/fixtures/decision",
            "approval_date": "2026-01-01", "approval_record_type": "fixture"}


def test_serving_catalog_remains_unknown_and_retains_real_alias_and_syllabus_evidence():
    dataset = load_dataset(ROOT / "data/ms4-course-dataset/catalog.csv")
    assert len(dataset.courses) == 505
    assert all(course.approval["status"] == "unknown" for course in dataset.courses)
    course = next(c for c in dataset.courses if c.course_id == "harvard:COMPSCI 1200")
    assert "COMPSCI 120" in course.verified_aliases
    assert course.alias_provenance[0]["source_url"].startswith("https://")
    assert any(x["status"] == "available" and x["term"] == "2026 Fall" for x in course.syllabi)
    assert any(c.historical_syllabi for c in dataset.courses)


def test_metadata_roundtrips_through_index_and_search(tmp_path, settings, embedder):
    alias = {"alias": "FIXTURE 001", "alias_type": "historical_number",
             "canonical_course_id": "harvard:FIXTURE 101", "source_url": "https://example.edu/fixtures/alias"}
    common = {**approval(), "verified_aliases": "FIXTURE 001", "alias_provenance": json.dumps([alias])}
    path = write_catalog(tmp_path / "courses.csv", [
        {**common, "syllabus_status": "available", "syllabus_reference": "https://example.edu/fixtures/syllabus",
         "syllabus_source": "https://example.edu/fixtures/course"},
        {**common, "canonical_offering_id": "harvard:FIXTURE 101|2027 Spring", "term": "2027 Spring",
         "syllabus_status": "unknown", "historical_syllabus_reference": "https://example.edu/fixtures/past",
         "historical_syllabus_term": "2024 Fall"},
    ])
    config = replace(settings, data_path=path)
    build_index(config, embedder)
    assert load_courses(config.index_dir)["harvard:FIXTURE 101"].approval["record_type"] == "fixture"
    with TestClient(create_app(config)) as client:
        body = client.post("/api/search", json={"query": "financial econometrics"}).json()
        result = body["results"][0]
        assert result["approval"]["status"] == "approved"
        assert result["approval"]["record_type"] == "fixture"
        assert result["verified_aliases"] == ["FIXTURE 001"]
        assert len(result["syllabi"]) == 2
        assert {x["term"]: x["status"] for x in result["syllabi"]} == {
            "2026 Fall": "available", "2027 Spring": "unknown"}
        assert result["historical_syllabi"] == [{"reference": "https://example.edu/fixtures/past", "term": "2024 Fall"}]
        schema = client.get("/api/openapi.json").json()
        assert "ApprovalMetadata" in schema["components"]["schemas"]


@pytest.mark.parametrize("row", [
    {}, {"approval_status": "approved"}, {**approval(), "approval_date": "2026-02-30"},
    {**approval(), "approval_source": ""}, {**approval(), "approval_status": "guessed"},
])
def test_absent_or_invalid_approval_is_unknown(tmp_path, row):
    course = load_dataset(write_catalog(tmp_path / "courses.csv", [row])).courses[0]
    assert course.approval["status"] == "unknown"


def test_conflicting_offerings_cannot_promote_approval(tmp_path):
    rows = [approval(), approval("not_approved"), approval()]
    course = load_dataset(write_catalog(tmp_path / "courses.csv", rows)).courses[0]
    assert course.approval["status"] == "unknown"
    assert "approval_conflict" in course.missing_or_uncertain_fields


def test_alias_without_its_own_provenance_and_incomplete_syllabus_stay_unverified(tmp_path):
    course = load_dataset(write_catalog(tmp_path / "courses.csv", [{
        "verified_aliases": "GUESS 101", "alias_provenance": "not JSON", "syllabus_status": "available",
    }])).courses[0]
    assert course.verified_aliases == []
    assert course.syllabi[0]["status"] == "unknown"


def test_old_metadata_schema_requires_reindex(built, embedder):
    path = built.index_dir / ACTIVE / MANIFEST
    manifest = json.loads(path.read_text())
    manifest["course_schema_version"] = 2
    path.write_text(json.dumps(manifest))
    assert not is_current(built, embedder)
