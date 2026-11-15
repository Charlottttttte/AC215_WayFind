"""Validate raw references/statuses and check the judged-only training handoff.

Uses the real preprocessor and training loader; no embeddings or cloud jobs.
Run from the repository root: python src/model-training/scripts/audit_labels.py
"""
import csv
import importlib.util
import json
import sys
import tempfile
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "src/model-training"))
from wayfind_training.labels import load_splits


def audit():
    source = ROOT / "src/data-processor/ms3-labels/preprocess.py"
    spec = importlib.util.spec_from_file_location("label_preprocessor", source)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    labels = ROOT / "data/ms3-labels-v0.2/labels.csv"
    courses = ROOT / "data/serving-catalog/catalog.csv"
    with labels.open(encoding="utf-8-sig", newline="") as handle:
        rows = list(csv.DictReader(handle))
    expected = Counter((r["query_id"], r["course_id"], int(r["relevance"]))
                       for r in rows if r["review_status"] in ("provisional", "reviewed"))
    with tempfile.TemporaryDirectory() as temporary:
        output = Path(temporary) / "splits"
        manifest = module.preprocess(labels, courses, output, "ms3-labels-v0.2")
        splits, _ = load_splits(output, courses)
        actual = Counter((q.query_id, course, grade) for queries in splits.values()
                         for q in queries for course, grade in q.relevance.items())
        if actual != expected:
            raise ValueError("Judged labels changed during preprocessing/loading")
    return {
        "success": True,
        "checks": ["all raw label references exist in catalog",
                   "review status and relevance agree",
                   "unjudged rows are excluded from exported labels",
                   "judged grades and course identities survive loading unchanged",
                   "scenario groups do not overlap across splits"],
        "counts": manifest["counts"],
        "input_sha256": manifest["input_sha256"],
        "relevance_counts": dict(Counter(r["relevance"] or "unjudged" for r in rows)),
        "limitations": "Structural validation is not expert validation of relevance. Training still uses unjudged candidates as downweighted weak comparisons; evaluation treats unjudged as zero gain. No model retraining or cloud deployment performed."
    }


if __name__ == "__main__":
    print(json.dumps(audit(), indent=2))
