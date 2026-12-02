import csv
import tempfile
import unittest
from pathlib import Path

from approvals import APPROVAL_COLUMNS, load_approvals


ROOT = Path(__file__).resolve().parents[3]
FIXTURE = ROOT / "data/ms4-course-dataset/fixtures/approved_courses.synthetic.csv"
IDS = {"harvard:FIXTURE 101", "harvard:FIXTURE 102", "brown:FIXTURE 103"}


def row(**changes):
    record = dict(zip(APPROVAL_COLUMNS, [
        "harvard:FIXTURE 101", "approved", "Duy decision record", "2026-11-01", "", "verified"
    ]))
    record.update(changes)
    return record


class ApprovalImportTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.path = Path(self.temp.name) / "approval.csv"
        self.addCleanup(self.temp.cleanup)

    def write_rows(self, rows, header=APPROVAL_COLUMNS):
        with self.path.open("w", encoding="utf-8", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=header, lineterminator="\n")
            writer.writeheader()
            writer.writerows(rows)

    def test_synthetic_fixture_is_never_loaded_without_explicit_opt_in(self):
        with self.assertRaisesRegex(ValueError, "requires explicit opt-in"):
            load_approvals(FIXTURE, IDS)
        records = load_approvals(FIXTURE, IDS, allow_fixtures=True)
        self.assertEqual(set(records), IDS)
        self.assertEqual(records["harvard:FIXTURE 101"]["approval_status"], "approved")
        self.assertEqual(records["harvard:FIXTURE 102"]["approval_status"], "not_approved")
        self.assertEqual(records["brown:FIXTURE 103"]["approval_status"], "unknown")
        self.assertTrue(all(item["record_type"] == "fixture" for item in records.values()))

    def test_absent_and_explicit_unknown_courses_are_not_promoted_to_approved(self):
        self.write_rows([row(approval_status="unknown", approval_source="", approval_date="")])
        records = load_approvals(self.path, IDS)
        self.assertEqual(records["harvard:FIXTURE 101"]["approval_status"], "unknown")
        self.assertNotIn("harvard:FIXTURE 102", records)

    def test_duplicate_and_unknown_ids_are_rejected(self):
        self.write_rows([row(), row(approval_status="not_approved")])
        with self.assertRaisesRegex(ValueError, "Duplicate course ID"):
            load_approvals(self.path, IDS)
        self.write_rows([row(canonical_course_id="brown:NOT IN CATALOG")])
        with self.assertRaisesRegex(ValueError, "Unknown course ID"):
            load_approvals(self.path, IDS)

    def test_verified_decisions_require_source_and_valid_iso_date(self):
        for changes in ({"approval_source": ""}, {"approval_date": ""},
                        {"approval_date": "2026-02-30"}, {"approval_date": "20261101"}):
            with self.subTest(changes=changes):
                self.write_rows([row(**changes)])
                with self.assertRaises(ValueError):
                    load_approvals(self.path, IDS)
        self.write_rows([row(approval_status="not_approved")])
        self.assertEqual(load_approvals(self.path, IDS)["harvard:FIXTURE 101"]["approval_status"], "not_approved")

    def test_invalid_status_record_type_and_header_are_rejected(self):
        for changes in ({"approval_status": "yes"}, {"record_type": "unverified"}):
            with self.subTest(changes=changes):
                self.write_rows([row(**changes)])
                with self.assertRaises(ValueError):
                    load_approvals(self.path, IDS)
        self.path.write_text("canonical_course_id,approval_status\nharvard:FIXTURE 101,approved\n")
        with self.assertRaisesRegex(ValueError, "header"):
            load_approvals(self.path, IDS)

    def test_malformed_rows_are_rejected(self):
        header = ",".join(APPROVAL_COLUMNS)
        for body in ("harvard:FIXTURE 101,approved,source\n",
                     "harvard:FIXTURE 101,approved,source,2026-01-01,,verified,extra\n",
                     '"unterminated,approved,source,2026-01-01,,verified\n'):
            with self.subTest(body=body):
                self.path.write_text(header + "\n" + body)
                with self.assertRaises(ValueError):
                    load_approvals(self.path, IDS)


if __name__ == "__main__":
    unittest.main()
