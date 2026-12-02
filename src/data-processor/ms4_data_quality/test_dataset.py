"""Offline contract and integration tests for the MS4 course dataset."""
from __future__ import annotations

import csv
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from dataset import build_dataset, render_dataset

ROOT = Path(__file__).resolve().parents[3]
FIXTURE = ROOT / "data/ms4-course-dataset/fixtures/catalog.synthetic.csv"
ALIAS_COLUMNS = ("canonical_course_id", "alias", "alias_type", "source_url", "retrieved_at")
SYLLABUS_COLUMNS = ("record_scope", "canonical_course_id", "canonical_offering_id", "syllabus_term", "syllabus_status", "syllabus_reference", "syllabus_source", "syllabus_notes")
APPROVAL_COLUMNS = ("canonical_course_id", "approval_status", "approval_source", "approval_date", "approval_notes", "record_type")
SYNTHETIC_APPROVALS = ROOT / "data/ms4-course-dataset/fixtures/approved_courses.synthetic.csv"
SIMULATED_APPROVALS = ROOT / "data/ms4-course-dataset/fixtures/approved_courses.reported_prefixes.simulated.csv"
SOURCE = ROOT / "data/serving-catalog/catalog.csv"
ALIASES = ROOT / "data/ms4-course-dataset/verified_aliases.csv"
SYLLABI = ROOT / "data/ms4-course-dataset/syllabus_evidence.csv"
SNAPSHOT = ROOT / "data/ms4-course-dataset/catalog.csv"
SCRIPT = ROOT / "src/data-processor/ms4_data_quality/dataset.py"


def write_csv(path: Path, fields, rows):
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


class DatasetTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.source = self.root / "catalog.csv"
        self.source.write_bytes(FIXTURE.read_bytes())
        with self.source.open(newline="", encoding="utf-8") as handle:
            reader = csv.DictReader(handle)
            self.columns = reader.fieldnames
            self.rows = list(reader)
        self.aliases = self.root / "aliases.csv"
        self.syllabi = self.root / "syllabi.csv"
        self.approvals = self.root / "approvals.csv"
        write_csv(self.aliases, ALIAS_COLUMNS, [])
        write_csv(self.syllabi, SYLLABUS_COLUMNS, [])
        write_csv(self.approvals, APPROVAL_COLUMNS, [])

    def build(self, approvals=None):
        return build_dataset(self.source, self.aliases, self.syllabi, approvals)

    def replace_rows(self, rows):
        write_csv(self.source, self.columns, rows)

    def test_baseline_is_deterministic_and_does_not_change_inputs(self):
        before = {path: path.read_bytes() for path in (self.source, self.aliases, self.syllabi)}
        rows, manifest = self.build()
        again, second_manifest = self.build()
        self.assertEqual(rows, again)
        self.assertEqual(manifest, second_manifest)
        self.assertEqual(len(rows), len(self.rows))
        self.assertEqual({row["canonical_offering_id"] for row in rows},
                         {row["canonical_offering_id"] for row in self.rows})
        self.assertTrue(all(row["approval_status"] == "unknown" for row in rows))
        self.assertTrue(all(row["syllabus_status"] == "unknown" for row in rows))
        self.assertEqual(len({row["dataset_version"] for row in rows}), 1)
        self.assertNotIn("generated_at", manifest)
        self.assertEqual(before, {path: path.read_bytes() for path in before})

    def test_provenance_changes_version_and_surfaces_verified_alias(self):
        rows, _ = self.build()
        alias = {"canonical_course_id": "harvard:FIXTURE 101", "alias": "FIXTURE 001",
                 "alias_type": "historical_number", "source_url": "https://example.edu/fixtures/alias",
                 "retrieved_at": "2026-01-01"}
        write_csv(self.aliases, ALIAS_COLUMNS, [alias])
        enriched, _ = self.build()
        self.assertNotEqual(rows[0]["dataset_version"], enriched[0]["dataset_version"])
        target = next(row for row in enriched if row["canonical_course_id"] == "harvard:FIXTURE 101")
        self.assertIn("FIXTURE 001", target["verified_aliases"])

    def test_duplicate_offering_and_missing_required_fields_are_rejected(self):
        bad = [dict(row) for row in self.rows]
        bad.append(dict(bad[0]))
        self.replace_rows(bad)
        with self.assertRaises(ValueError):
            self.build()
        for field in ("title", "source_urls"):
            bad = [dict(row) for row in self.rows]
            bad[0][field] = ""
            self.replace_rows(bad)
            with self.subTest(field=field), self.assertRaises(ValueError):
                self.build()

    def test_invalid_school_qualified_identity_date_and_malformed_csv_are_rejected(self):
        for field, value in (("canonical_course_id", "brown:FIXTURE 101"),
                             ("retrieved_at", "2026-02-30")):
            bad = [dict(row) for row in self.rows]
            bad[0][field] = value
            self.replace_rows(bad)
            with self.subTest(field=field), self.assertRaises(ValueError):
                self.build()
        self.source.write_text(",".join(self.columns) + '\n"unterminated\n', encoding="utf-8")
        with self.assertRaises(ValueError):
            self.build()

    def test_invalid_term_is_rejected_even_when_ids_agree(self):
        rows = [dict(row) for row in self.rows]
        rows[0].update(term="garbage", course_key="FIXTURE 101|garbage",
                       canonical_offering_id="harvard:FIXTURE 101|garbage")
        self.replace_rows(rows)
        with self.assertRaisesRegex(ValueError, "Invalid term"):
            self.build()

    def test_missing_description_remains_explicitly_flagged(self):
        rows = [dict(row) for row in self.rows]
        rows[0]["description"] = ""
        rows[0]["missing_or_uncertain_fields"] = "description"
        self.replace_rows(rows)
        result, _ = self.build()
        target = next(row for row in result if row["canonical_course_id"] == rows[0]["canonical_course_id"])
        self.assertEqual(target["description"], "")
        self.assertIn("description", target["missing_or_uncertain_fields"])

    def test_aliases_reject_duplicates_unknown_target_and_missing_provenance(self):
        valid = {"canonical_course_id": "harvard:FIXTURE 101", "alias": "FIXTURE 001",
                 "alias_type": "historical_number", "source_url": "https://example.edu/fixtures/alias",
                 "retrieved_at": "2026-01-01"}
        variants = ([valid, valid], [dict(valid, canonical_course_id="harvard:UNKNOWN")],
                    [dict(valid, alias="FIXTURE 102")],
                    [dict(valid, source_url="")], [dict(valid, retrieved_at="bad-date")])
        for records in variants:
            write_csv(self.aliases, ALIAS_COLUMNS, records)
            with self.subTest(records=records), self.assertRaises(ValueError):
                self.build()

    def test_conflicting_course_titles_are_rejected(self):
        rows = [dict(row) for row in self.rows]
        other = dict(rows[0], term="Spring 2027", course_key="FIXTURE 101|Spring 2027",
                     canonical_offering_id="harvard:FIXTURE 101|Spring 2027", title="Different course")
        self.replace_rows(rows + [other])
        with self.assertRaisesRegex(ValueError, "Conflicting titles"):
            self.build()

    def test_syllabus_evidence_is_scoped_to_known_offerings(self):
        valid = {"record_scope": "offering", "canonical_course_id": "", "syllabus_term": "",
                 "canonical_offering_id": "harvard:FIXTURE 101|Fall 2026", "syllabus_status": "available",
                 "syllabus_reference": "https://example.edu/fixtures/syllabus", "syllabus_source": "https://example.edu/fixtures/source",
                 "syllabus_notes": "Synthetic example"}
        write_csv(self.syllabi, SYLLABUS_COLUMNS, [valid])
        rows, _ = self.build()
        self.assertEqual(next(row for row in rows if row["canonical_offering_id"] == valid["canonical_offering_id"])["syllabus_status"], "available")
        for invalid in (dict(valid, syllabus_status="guessed"),
                        dict(valid, canonical_offering_id="harvard:UNKNOWN|Fall 2026"),
                        dict(valid, canonical_course_id="harvard:FIXTURE 101"),
                        dict(valid, syllabus_term="2026 Fall"),
                        dict(valid, syllabus_reference=""), dict(valid, syllabus_source=""),
                        dict(valid, syllabus_reference="http://example.edu/syllabus")):
            write_csv(self.syllabi, SYLLABUS_COLUMNS, [invalid])
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                self.build()

    def test_historical_syllabus_does_not_change_offering_availability(self):
        record = {"record_scope": "historical", "canonical_course_id": "harvard:FIXTURE 101",
                  "canonical_offering_id": "", "syllabus_term": "2024 Fall", "syllabus_status": "historical",
                  "syllabus_reference": "https://example.edu/old-syllabus", "syllabus_source": "https://example.edu",
                  "syllabus_notes": "Past offering only"}
        write_csv(self.syllabi, SYLLABUS_COLUMNS, [record])
        rows, manifest = self.build()
        course = next(row for row in rows if row["canonical_course_id"] == record["canonical_course_id"])
        self.assertEqual(course["syllabus_status"], "unknown")
        self.assertEqual(course["syllabus_reference"], "")
        self.assertEqual(course["historical_syllabus_reference"], record["syllabus_reference"])
        self.assertEqual(course["historical_syllabus_term"], "2024 Fall")
        self.assertNotIn("historical_syllabus_notes", course)
        self.assertEqual(manifest["historical_syllabus_reference_count_courses"], 1)
        self.assertTrue(manifest["input_sha256"]["syllabus_evidence"])

        for invalid in ([record, record], [dict(record, canonical_course_id="harvard:UNKNOWN")],
                        [dict(record, syllabus_term="")], [dict(record, syllabus_term="Fall sometime")],
                        [dict(record, syllabus_reference="http://example.edu/old-syllabus")],
                        [dict(record, syllabus_source="")], [dict(record, syllabus_notes="")],
                        [dict(record, record_scope="unexpected")],
                        [dict(record, syllabus_status="available")],
                        [dict(record, canonical_offering_id="harvard:FIXTURE 101|Fall 2026")]):
            write_csv(self.syllabi, SYLLABUS_COLUMNS, invalid)
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                self.build()

    def test_approval_is_explicit_and_fixture_decisions_are_rejected(self):
        approved = {"canonical_course_id": "harvard:FIXTURE 101", "approval_status": "approved",
                    "approval_source": "https://example.edu/fixtures/approval", "approval_date": "2026-01-01",
                    "approval_notes": "Synthetic approval evidence for a test", "record_type": "verified"}
        write_csv(self.approvals, APPROVAL_COLUMNS, [approved])
        rows, _ = self.build(self.approvals)
        self.assertEqual(next(row for row in rows if row["canonical_course_id"] == approved["canonical_course_id"])["approval_status"], "approved")
        self.assertTrue(all(row["approval_status"] == "unknown" for row in rows if row["canonical_course_id"] != approved["canonical_course_id"]))
        for invalid in (dict(approved, approval_source=""), dict(approved, approval_date=""),
                        dict(approved, canonical_course_id="harvard:UNKNOWN"), dict(approved, record_type="fixture")):
            write_csv(self.approvals, APPROVAL_COLUMNS, [invalid])
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                self.build(self.approvals)

    def test_synthetic_catalog_and_approval_fixtures_work_together_only_in_simulation(self):
        with self.assertRaisesRegex(ValueError, "explicit opt-in"):
            self.build(SYNTHETIC_APPROVALS)
        rows, manifest = build_dataset(self.source, self.aliases, self.syllabi,
                                       SYNTHETIC_APPROVALS, simulation=True)
        decisions = {r["canonical_course_id"]: r["approval_status"] for r in rows}
        self.assertEqual(decisions, {"harvard:FIXTURE 101": "approved",
                                     "harvard:FIXTURE 102": "not_approved",
                                     "brown:FIXTURE 103": "unknown"})
        self.assertTrue(all("simulated" in r["approval_notes"].lower() for r in rows))
        self.assertIn("simulat", manifest["approval_simulation"].lower())


class CatalogIntegrationTests(unittest.TestCase):
    def test_saved_catalog_rebuilds_with_identical_input(self):
        with SNAPSHOT.open(newline="", encoding="utf-8") as f:
            saved = list(csv.DictReader(f))
        rows, manifest = build_dataset(SOURCE, ALIASES, SYLLABI)
        self.assertEqual(rows, saved)
        output, _ = render_dataset(rows, manifest)
        self.assertEqual(output, SNAPSHOT.read_bytes())
        self.assertEqual(manifest["course_count"], 505)
        self.assertEqual(manifest["approval_status_counts_courses"], {"unknown": 505})
        self.assertTrue(all(row["approval_status"] == "unknown" for row in rows))
        self.assertEqual(manifest["historical_syllabus_reference_count_courses"], 61)

        with tempfile.TemporaryDirectory() as tmp:
            output_dir = Path(tmp) / "built"
            command = [sys.executable, str(SCRIPT), "--output-dir", str(output_dir)]
            built = subprocess.run(command, capture_output=True, text=True)
            self.assertEqual(built.returncode, 0, built.stderr)
            self.assertEqual((output_dir / "catalog.csv").read_bytes(), output)
            self.assertEqual(subprocess.run(command + ["--check"], capture_output=True).returncode, 0)
            with (output_dir / "catalog.csv").open("ab") as handle:
                handle.write(b"\n")
            stale = subprocess.run(command + ["--check"], capture_output=True, text=True)
            self.assertNotEqual(stale.returncode, 0)
            self.assertIn("stale", stale.stderr)

    def test_real_catalog_simulation_is_separate_and_clearly_labeled(self):
        with SIMULATED_APPROVALS.open(newline="", encoding="utf-8") as handle:
            fixture = list(csv.DictReader(handle))
        with SOURCE.open(newline="", encoding="utf-8") as handle:
            source = list(csv.DictReader(handle))
        expected = {r["canonical_course_id"] for r in source
                    if r["school"] == "Harvard University"
                    and r["subject_catalog"].split()[0] in {"COMPSCI", "APCOMP", "STAT"}}
        self.assertEqual(len(fixture), 32)
        self.assertEqual(len({r["canonical_course_id"] for r in fixture}), len(fixture))
        self.assertEqual({r["canonical_course_id"] for r in fixture}, expected)
        self.assertTrue(all(r["record_type"] == "fixture" and r["approval_status"] == "approved"
                            and not r["approval_date"] for r in fixture))
        with self.assertRaisesRegex(ValueError, "explicit opt-in"):
            build_dataset(SOURCE, ALIASES, SYLLABI, SIMULATED_APPROVALS)
        rows, metadata = build_dataset(SOURCE, ALIASES, SYLLABI, SIMULATED_APPROVALS, simulation=True)
        self.assertEqual({r["canonical_course_id"] for r in rows if r["approval_status"] == "approved"}, expected)
        self.assertTrue(all(r["approval_status"] == "unknown" for r in rows if r["canonical_course_id"] not in expected))
        self.assertTrue(all("simulated" in r["approval_notes"].lower() for r in rows))
        self.assertIn("simulated", metadata["approval_simulation"].lower())
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / "demo"
            command = [sys.executable, str(SCRIPT), "--approvals", str(SIMULATED_APPROVALS),
                       "--simulate-approvals", "--output-dir", str(output)]
            result = subprocess.run(command, capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(subprocess.run(command + ["--check"], capture_output=True).returncode, 0)
            rejected = subprocess.run([sys.executable, str(SCRIPT), "--approvals", str(SIMULATED_APPROVALS),
                                       "--simulate-approvals", "--output-dir", str(SNAPSHOT.parent)],
                                      capture_output=True)
            self.assertNotEqual(rejected.returncode, 0)
            link = Path(tmp) / "normal-snapshot-link"
            link.symlink_to(SNAPSHOT.parent, target_is_directory=True)
            rejected = subprocess.run([sys.executable, str(SCRIPT), "--approvals", str(SIMULATED_APPROVALS),
                                       "--simulate-approvals", "--output-dir", str(link)], capture_output=True)
            self.assertNotEqual(rejected.returncode, 0)


if __name__ == "__main__":
    unittest.main()
