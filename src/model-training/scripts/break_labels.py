"""Simulate a broken data update to show the validation gate blocking it.

Every judged label is moved to a random catalog course (seeded), as if a data update had
broken the course-ID mapping. The file still passes the preprocessor's format checks, so
nothing before training notices; the validation gate has to. Unjudged rows are kept.

Run from the repository root:
    python3 src/model-training/scripts/break_labels.py --out artifacts/broken-labels.csv
    LABELS=artifacts/broken-labels.csv LABEL_VERSION=broken-demo bash src/ml-workflow/retrain.sh
"""
import argparse
import csv
import random
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--labels", type=Path, default=ROOT / "data/ms3-labels-v0.2/labels.csv")
    parser.add_argument("--catalog", type=Path, default=ROOT / "data/ms4-course-dataset/catalog.csv")
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--seed", type=int, default=215)
    args = parser.parse_args()
    rng = random.Random(args.seed)
    with args.catalog.open(encoding="utf-8-sig", newline="") as handle:
        courses = sorted({row["canonical_course_id"] for row in csv.DictReader(handle)})
    with args.labels.open(encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        fields, rows = reader.fieldnames, list(reader)
    used: dict[str, set[str]] = {}
    for row in rows:
        used.setdefault(row["query_id"], set()).add(row["course_id"])
    moved = 0
    for row in rows:
        if row["review_status"] == "unjudged":
            continue
        taken = used[row["query_id"]]
        row["course_id"] = rng.choice([course for course in courses if course not in taken])
        taken.add(row["course_id"])
        moved += 1
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)
    print(f"moved {moved} judged labels to random courses -> {args.out}")


if __name__ == "__main__":
    main()
