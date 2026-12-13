"""Promote a validated ranker to deployment, or check that the deployed one is current.

Only a run whose ``validation_report.json`` passed can be promoted. Promotion writes:

* ``src/model-deploy/artifacts/ranker.json``: the model the API and the deploy images load;
* ``src/model-deploy/artifacts/validation.json``: its validation record, bound to the model file
  by SHA-256 (``deploy_gate`` checks this before every deploy);
* ``docs/ms5/training/runs/<tag>/``: the evidence (model, all reports, split manifest).

Retraining on unchanged inputs gives the same model up to ONNX float noise (about 1e-8 between
machines), which changes ``model_version``. So "is there anything to promote?" compares what
matters: the data versions, selected settings and features, and the numbers within 1e-6.

Run::

    python -m wayfind_training.promote --run <dir> --splits <dir>             # promote if changed
    python -m wayfind_training.promote --run <dir> --splits <dir> --check     # CI: is deployment current?
"""

from __future__ import annotations

import argparse
import json
import shutil
import sys
from datetime import datetime, timezone
from pathlib import Path

from .deploy_gate import MODEL, REPO_DIR, sha256

TOLERANCE = 1e-6
EVIDENCE_ROOT = REPO_DIR / "docs" / "ms5" / "training" / "runs"
REPORTS = ("training_report.json", "evaluation_report.json", "crossval_report.json", "validation_report.json")
SAME_METADATA = ("label_dataset_version", "course_dataset_sha256", "split_files_sha256", "embedding_model",
                 "feature_set", "l2", "unjudged_weight", "k", "candidate_k", "min_score")


class PromotionError(RuntimeError):
    pass


def differences(candidate: dict, deployed: dict, tolerance: float = TOLERANCE) -> list[str]:
    """Why these two artifacts would behave differently; empty means equivalent."""
    reasons = [f"{key} differs" for key in ("feature_names", "embedding_model", "dataset_version")
               if candidate.get(key) != deployed.get(key)]
    new, old = candidate.get("metadata", {}), deployed.get("metadata", {})
    reasons += [f"metadata.{key}: {str(old.get(key))[:40]} -> {str(new.get(key))[:40]}"
                for key in SAME_METADATA if new.get(key) != old.get(key)]
    if reasons:
        return reasons
    for key in ("mean", "std", "weights"):
        gap = max((abs(a - b) for a, b in zip(candidate[key], deployed[key])), default=0.0)
        if gap > tolerance:
            reasons.append(f"{key} differ by up to {gap:.2e} (> {tolerance:.0e})")
    return reasons


def passed_report(run: Path) -> dict:
    path = run / "validation_report.json"
    if not path.is_file():
        raise PromotionError(f"{path} is missing: run wayfind_training.validate first")
    report = json.loads(path.read_text())
    if report.get("passed") is not True:
        failed = [c["name"] for c in report.get("checks", []) if not c["passed"]]
        raise PromotionError(f"the model failed validation ({', '.join(failed)}); it cannot be promoted")
    if report.get("model_sha256") != sha256(run / "model" / "ranker.json"):
        raise PromotionError("model/ranker.json changed after it was validated")
    return report


def status(run: Path, deployed: Path = MODEL) -> list[str]:
    """Differences between the run's validated model and the deployed one (raises if not validated)."""
    passed_report(run)
    if not deployed.is_file():
        return ["no model is deployed"]
    return differences(json.loads((run / "model" / "ranker.json").read_text()), json.loads(deployed.read_text()))


def promote(run: Path, splits: Path, tag: str, deployed: Path = MODEL, evidence_root: Path = EVIDENCE_ROOT,
            force: bool = False) -> dict:
    report = passed_report(run)
    reasons = status(run, deployed)
    if not reasons and not force:
        return {"action": "none", "detail": "the deployed model is equivalent to this run", "reasons": []}

    evidence = evidence_root / tag
    (evidence / "model").mkdir(parents=True, exist_ok=True)
    shutil.copy2(run / "model" / "ranker.json", evidence / "model" / "ranker.json")
    for name in REPORTS:
        shutil.copy2(run / name, evidence / name)
    shutil.copy2(splits / "split_manifest.json", evidence / "split_manifest.json")

    deployed.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(run / "model" / "ranker.json", deployed)
    repo = deployed.resolve().parents[3]  # <repo>/src/model-deploy/artifacts/ranker.json
    try:
        where = str(evidence.resolve().relative_to(repo))
    except ValueError:
        where = str(evidence)
    record = {**report, "promoted_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
              "evidence": where, "promotion_reasons": reasons}
    deployed.with_name("validation.json").write_text(json.dumps(record, indent=2) + "\n")
    return {"action": "promoted", "model_version": report["model_version"], "evidence": where, "reasons": reasons}


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Promote a validated ranker to deployment.")
    parser.add_argument("--run", type=Path, required=True)
    parser.add_argument("--splits", type=Path, required=True)
    parser.add_argument("--tag", default=datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S"))
    parser.add_argument("--deployed", type=Path, default=MODEL)
    parser.add_argument("--evidence-root", type=Path, default=EVIDENCE_ROOT)
    parser.add_argument("--check", action="store_true",
                        help="only report whether the deployed model matches this validated run (exit 1 if not)")
    parser.add_argument("--force", action="store_true", help="promote even if equivalent (refreshes the record)")
    args = parser.parse_args(argv)
    try:
        if args.check:
            reasons = status(args.run, args.deployed)
            result = {"action": "check", "current": not reasons, "reasons": reasons}
        else:
            result = promote(args.run, args.splits, args.tag, args.deployed, args.evidence_root, args.force)
    except PromotionError as error:
        print(f"PROMOTION REFUSED: {error}", file=sys.stderr)
        raise SystemExit(1) from error
    (args.run / "promotion.json").write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result, indent=2))
    if args.check and reasons:
        print("The deployed model is not what the pipeline produces from the committed data and code. "
              "Promote this run (src/ml-workflow/retrain.sh --promote) and commit the result.", file=sys.stderr)
        raise SystemExit(1)


if __name__ == "__main__":
    main()
