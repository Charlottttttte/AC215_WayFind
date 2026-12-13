"""Deployment gate: refuse to ship a ranker without a passing validation record.

Standard library only, so any deploy job can run it before building an image::

    python3 src/model-training/wayfind_training/deploy_gate.py

It checks the committed files, not a training run:

1. ``src/model-deploy/artifacts/validation.json`` exists and says the model passed every check.
2. The record's ``model_sha256`` is the SHA-256 of ``ranker.json``: the record belongs to this
   exact file, so swapping in another model invalidates it.
3. The record's ``thresholds_sha256`` is the SHA-256 of ``validation_thresholds.json``: the
   model was validated under the rules that are in force now.
4. ``ranker.json`` was trained on the catalog that will be served (its
   ``metadata.course_dataset_sha256`` equals the SHA-256 of the catalog CSV). The API refuses
   to start otherwise, so failing here is earlier and clearer.

A hand-edited record would pass this file check, which is why the ML pipeline workflow also
retrains from scratch and requires the committed model to match what it produced.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

# Inside the training image the package sits at /app/wayfind_training, which has no repository
# root above it; there every path is passed explicitly.
_HERE = Path(__file__).resolve()
REPO_DIR = _HERE.parents[3] if len(_HERE.parents) > 3 else Path.cwd()
MODEL = REPO_DIR / "src" / "model-deploy" / "artifacts" / "ranker.json"
RECORD = MODEL.with_name("validation.json")
THRESHOLDS = REPO_DIR / "src" / "model-training" / "validation_thresholds.json"
CATALOG = REPO_DIR / "data" / "ms4-course-dataset" / "catalog.csv"


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def verify(model: Path = MODEL, record: Path = RECORD, thresholds: Path = THRESHOLDS,
           catalog: Path = CATALOG) -> list[str]:
    """Problems that must block deployment; an empty list means the model may ship."""
    for path in (model, thresholds, catalog):
        if not path.is_file():
            return [f"missing {path}"]
    if not record.is_file():
        return [f"missing {record}: this model was never validated. Run src/ml-workflow/retrain.sh --promote"]
    try:
        data = json.loads(record.read_text())
        artifact = json.loads(model.read_text())
    except ValueError as error:
        return [f"unreadable JSON: {error}"]

    problems = []
    if data.get("passed") is not True:
        problems.append("the validation record does not say passed")
    failed = [check.get("name", "?") for check in data.get("checks", []) if check.get("passed") is not True]
    if failed or not data.get("checks"):
        problems.append(f"failed or missing checks in the record: {failed or 'none recorded'}")
    if data.get("model_sha256") != sha256(model):
        problems.append("ranker.json is not the file that was validated (SHA-256 differs)")
    if data.get("model_version") != artifact.get("model_version"):
        problems.append(f"record is for {data.get('model_version')!r}, ranker.json is {artifact.get('model_version')!r}")
    if data.get("thresholds_sha256") != sha256(thresholds):
        problems.append("validation_thresholds.json changed since the model was validated; re-run the pipeline")
    trained_on = artifact.get("metadata", {}).get("course_dataset_sha256")
    if trained_on != sha256(catalog):
        problems.append(f"the model was trained on catalog {str(trained_on)[:12]}, but {catalog.name} is "
                        f"{sha256(catalog)[:12]}: retrain and promote before deploying")
    return problems


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Block deployment of an unvalidated ranker.")
    parser.add_argument("--model", type=Path, default=MODEL)
    parser.add_argument("--record", type=Path, default=RECORD)
    parser.add_argument("--thresholds", type=Path, default=THRESHOLDS)
    parser.add_argument("--catalog", type=Path, default=CATALOG)
    args = parser.parse_args(argv)
    problems = verify(args.model, args.record, args.thresholds, args.catalog)
    for problem in problems:
        print(f"DEPLOY BLOCKED: {problem}", file=sys.stderr)
    if problems:
        raise SystemExit(1)
    record = json.loads(args.record.read_text())
    print(f"OK: {record['model_version']} passed {len(record['checks'])} checks "
          f"under {record['thresholds_version']} (validated {record.get('validated_at', '?')})")


if __name__ == "__main__":
    main()
