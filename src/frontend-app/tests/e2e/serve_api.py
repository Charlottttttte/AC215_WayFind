"""Isolated HTTP test server. Never imported by the application or production image.

Uses the real FastAPI app, Chroma index and deterministic offline hashing embedder.
All course/approval evidence is explicitly synthetic. Controlled fault queries exist
only in this helper, so browser tests can exercise otherwise rare UI states.
"""
import csv
import json
import sys
import tempfile
import time
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[3] / "api-service"
sys.path.insert(0, str(BACKEND))

import uvicorn  # noqa: E402
from wayfind_retrieval.api import create_app  # noqa: E402
from wayfind_retrieval.config import Settings  # noqa: E402
from wayfind_retrieval.search import Retriever  # noqa: E402


def main():
    with tempfile.TemporaryDirectory(prefix="wayfind-synthetic-browser-") as directory:
        root = Path(directory)
        rows = []
        for school, code, title, topic in [
            ("Harvard University", "harvard:FIXTURE 101", "Synthetic Econometrics", "Financial econometrics and time series"),
            ("Brown University", "brown:FIXTURE 101", "Synthetic Financial Markets", "Asset valuation and risk"),
            ("Massachusetts Institute of Technology", "mit:FIXTURE 201", "Synthetic Statistical Methods", "Statistical inference and regression"),
        ]:
            rows.append({"canonical_course_id": code, "subject_catalog": code.split(":")[1],
                         "school": school, "title": title, "description": topic,
                         "canonical_offering_id": code + "|2026 Fall", "term": "2026 Fall",
                         "dataset_version": "synthetic-browser-fixture-v1", "retrieved_at": "2026-01-01",
                         "source_urls": "https://example.edu/fixtures/course; javascript:alert(1)",
                         "missing_or_uncertain_fields": "meeting_time; credits; course_id_is_catalog_code",
                         "approval_status": "unknown", "syllabus_status": "unknown"})
        rows[0].update({"approval_status": "approved", "approval_record_type": "fixture",
                        "approval_source": "https://example.edu/fixtures/approval", "approval_date": "2026-01-01",
                        "approval_notes": "Synthetic decision for browser tests only.",
                        "verified_aliases": "FIXTURE 001", "alias_provenance": json.dumps([{
                            "alias": "FIXTURE 001", "canonical_course_id": rows[0]["canonical_course_id"],
                            "source_url": "https://example.edu/fixtures/alias", "alias_type": "historical_number"}]),
                        "syllabus_status": "available", "syllabus_reference": "https://example.edu/fixtures/syllabus",
                        "syllabus_source": "https://example.edu/fixtures/course"})
        rows[1].update({"historical_syllabus_reference": "https://example.edu/fixtures/past",
                        "historical_syllabus_term": "2020 Fall"})
        path = root / "synthetic.csv"
        with path.open("w", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=sorted({key for row in rows for key in row}))
            writer.writeheader()
            writer.writerows(rows)
        original = Retriever.search
        attempts = {}

        def controlled_search(self, query, top_k=5):
            if query == "e2e:no-results":
                return []
            if query == "e2e:delayed":
                time.sleep(0.7)
            if query == "e2e:retry":
                attempts[query] = attempts.get(query, 0) + 1
                if attempts[query] == 1:
                    raise RuntimeError("Synthetic one-time retrieval failure")
            return original(self, query, top_k)

        Retriever.search = controlled_search
        app = create_app(Settings(data_path=path, index_dir=root / "index", embedder="hashing", min_score=-1))
        uvicorn.run(app, host="127.0.0.1", port=18765, log_level="warning")


if __name__ == "__main__":
    main()
