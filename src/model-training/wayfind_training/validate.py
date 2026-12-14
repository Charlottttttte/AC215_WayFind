"""Validation gate: decide whether a freshly trained ranker may be deployed.

Runs after ``train`` and ``crossval`` on the same splits. Every rule is a named check with its
measured value and threshold, so a failure says exactly why. The thresholds live in
``validation_thresholds.json`` (with the reasoning for each number); this file only applies them.

Three kinds of check:

* **integrity**: the reports describe this model file, it was trained on the catalog that will
  be served, cross-validation used the selected settings, and the code was committed.
* **data**: the held-out test split is big enough to decide anything on, and labels still line
  up with the catalog (label coverage).
* **quality**: absolute floors on test, non-inferiority to the plain embedding ranking on test,
  a real gain over it in grouped cross-validation, and no meaningful drop against the model
  that is deployed now (re-scored on the candidate's own test split).

Writes ``<run>/validation_report.json`` and exits 1 if any check fails.

Run: ``python -m wayfind_training.validate --run <train out> --splits <dir> --courses <csv>
--champion src/model-deploy/artifacts/ranker.json``
"""

from __future__ import annotations

import argparse
import json
import logging
import sys
from datetime import datetime, timezone
from pathlib import Path

from wayfind_retrieval.config import Settings
from wayfind_retrieval.data import file_sha256
from wayfind_retrieval.ranker import LinearRanker, RankerLoadError, Reranker

from .deploy_gate import THRESHOLDS
from .evaluate import evaluate_queries, open_workspace
from .labels import load_splits

log = logging.getLogger("wayfind.validate")
EPSILON = 1e-9  # reports round to 4 decimals; never fail a rule on float noise


def check(name: str, kind: str, value, threshold, passed: bool, detail: str = "") -> dict:
    return {"name": name, "kind": kind, "value": value, "threshold": threshold, "passed": bool(passed), "detail": detail}


def at_least(value: float, minimum: float) -> bool:
    return value >= minimum - EPSILON


def integrity_checks(model: LinearRanker, training: dict, evaluation: dict, crossval: dict,
                     thresholds: dict, catalog_sha: str, test_split_sha: str) -> list[dict]:
    meta = model.metadata
    versions = {model.model_version, training.get("model_version"), evaluation.get("model_version")}
    selected = {key: meta.get(key) for key in ("feature_set", "l2", "unjudged_weight")}
    cv_settings = {key: crossval.get("settings", {}).get(key) for key in selected}
    code = meta.get("code", {})
    return [
        check("reports_describe_this_model", "integrity", sorted(map(str, versions)), "one model_version",
              len(versions) == 1),
        check("trained_on_served_catalog", "integrity", str(meta.get("course_dataset_sha256"))[:12], catalog_sha[:12],
              meta.get("course_dataset_sha256") == catalog_sha),
        check("test_split_is_models_holdout", "integrity", test_split_sha[:12],
              str(meta.get("split_files_sha256", {}).get("test"))[:12],
              meta.get("split_files_sha256", {}).get("test") == test_split_sha),
        check("crossval_uses_selected_settings", "integrity", cv_settings, selected,
              cv_settings == selected and crossval.get("label_dataset_version") == model.dataset_version),
        check("metrics_use_gate_k", "integrity", evaluation.get("k"), thresholds["k"],
              evaluation.get("k") == thresholds["k"] and crossval.get("settings", {}).get("k") == thresholds["k"]),
        check("code_committed", "integrity", code.get("commit", "unknown")[:12], "clean commit",
              code.get("dirty") is False and code.get("commit", "unknown") != "unknown"),
    ]


def data_checks(evaluation: dict, thresholds: dict) -> list[dict]:
    rules, k = thresholds["data"], thresholds["k"]
    groups = evaluation.get("delta_bootstrap", {}).get(f"ndcg@{k}", {}).get("groups", 0)
    coverage = evaluation.get("label_coverage", {}).get("fraction", 0.0)
    return [
        check("enough_test_queries", "data", evaluation.get("queries", 0), rules["min_test_queries"],
              evaluation.get("queries", 0) >= rules["min_test_queries"]),
        check("enough_test_groups", "data", groups, rules["min_test_groups"], groups >= rules["min_test_groups"]),
        check("label_coverage", "data", coverage, rules["min_label_coverage"],
              at_least(coverage, rules["min_label_coverage"]),
              "share of judged-relevant courses the retriever returns in its top candidates"),
    ]


def quality_checks(evaluation: dict, crossval: dict, thresholds: dict, champion: dict | None) -> list[dict]:
    checks = []
    for metric, floor in thresholds["test_floor"].items():
        checks.append(check(f"test_{metric}_floor", "quality", evaluation["ranker"][metric], floor,
                            at_least(evaluation["ranker"][metric], floor)))
    for metric, drop in thresholds["test_max_drop_vs_baseline"].items():
        delta = evaluation["delta"][metric]
        checks.append(check(f"test_{metric}_vs_embedding_baseline", "quality", delta, -drop, at_least(delta, -drop),
                            f"ranker {evaluation['ranker'][metric]} vs baseline {evaluation['baseline'][metric]}"))
    for metric, gain in thresholds["crossval_min_gain_vs_baseline"].items():
        cv = crossval["grouped_cv"]
        checks.append(check(f"crossval_{metric}_gain", "quality", cv["delta"][metric], gain,
                            at_least(cv["delta"][metric], gain),
                            f"{cv['queries']} held-out queries in {cv['groups']} groups"))
    for metric, drop in thresholds["max_drop_vs_deployed"].items():
        name = f"test_{metric}_vs_deployed"
        if champion is None:
            checks.append(check(name, "quality", None, -drop, True, "no model is deployed yet"))
        elif "unavailable" in champion:
            checks.append(check(name, "quality", None, -drop, True, f"skipped: {champion['unavailable']}"))
        else:
            delta = round(evaluation["ranker"][metric] - champion["ranker"][metric], 4)
            checks.append(check(name, "quality", delta, -drop, at_least(delta, -drop),
                                f"candidate {evaluation['ranker'][metric]} vs deployed "
                                f"{champion['model_version']} {champion['ranker'][metric]}"))
    return checks


def score_champion(path: Path | None, candidate_path: Path, splits: Path, courses: Path, index_dir: Path,
                   embedder: str, model: LinearRanker) -> dict | None:
    """The deployed model's test metrics on the *candidate's* test split, so both are scored alike."""
    if path is None or not path.is_file():
        return None
    try:
        deployed = LinearRanker.load(path)
    except RankerLoadError as error:
        return {"unavailable": str(error)}
    if file_sha256(path) == file_sha256(candidate_path):
        return {"model_version": deployed.model_version, "same_file": True, "ranker": None}
    meta = model.metadata
    workspace = open_workspace(courses, index_dir, embedder, meta.get("min_score", Settings.from_env().min_score))
    try:
        reranker = Reranker(deployed, workspace.embedder, workspace.courses)
    except RankerLoadError as error:
        return {"unavailable": str(error)}
    test = load_splits(splits, courses)[0]["test"]
    report = evaluate_queries(test, workspace.serving, reranker, meta.get("k", 5), meta.get("candidate_k", 20))
    return {"model_version": deployed.model_version, "ranker": report["ranker"]}


def validate(run: Path, splits: Path, courses: Path, thresholds_path: Path = THRESHOLDS,
             champion_path: Path | None = None, index_dir: Path | None = None, embedder: str | None = None) -> dict:
    thresholds = json.loads(thresholds_path.read_text())
    model_file = run / "model" / "ranker.json"
    header = {
        "thresholds_version": thresholds["version"],
        "thresholds_sha256": file_sha256(thresholds_path),
        "model_sha256": file_sha256(model_file) if model_file.is_file() else None,
        "validated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    }
    try:
        model = LinearRanker.load(model_file)
    except RankerLoadError as error:
        return {**header, "passed": False, "model_version": None,
                "checks": [check("model_loads", "integrity", None, "loadable artifact", False, str(error))]}

    training = json.loads((run / "training_report.json").read_text())
    evaluation = json.loads((run / "evaluation_report.json").read_text())
    crossval = json.loads((run / "crossval_report.json").read_text())
    champion = score_champion(champion_path, model_file, splits, courses, index_dir or run / "index",
                              embedder or Settings.from_env().embedder, model)
    if champion and champion.get("same_file"):
        champion["ranker"] = evaluation["ranker"]

    checks = [check("model_loads", "integrity", model.model_version, "loadable artifact", True)]
    checks += integrity_checks(model, training, evaluation, crossval, thresholds,
                               file_sha256(courses), file_sha256(splits / "test.jsonl"))
    checks += data_checks(evaluation, thresholds)
    checks += quality_checks(evaluation, crossval, thresholds, champion)
    meta = model.metadata
    return {
        **header,
        "passed": all(c["passed"] for c in checks),
        "model_version": model.model_version,
        "label_dataset_version": model.dataset_version,
        "course_dataset_version": meta.get("course_dataset_version"),
        "course_dataset_sha256": meta.get("course_dataset_sha256"),
        "test_split_sha256": meta.get("split_files_sha256", {}).get("test"),
        "code": meta.get("code"),
        "selected": {key: meta.get(key) for key in ("feature_set", "l2", "unjudged_weight")},
        "metrics": {
            "test": {"baseline": evaluation["baseline"], "ranker": evaluation["ranker"], "delta": evaluation["delta"]},
            "crossval": {key: crossval["grouped_cv"][key] for key in ("queries", "groups", "baseline", "ranker", "delta")},
            "deployed": champion,
        },
        "checks": checks,
    }


def print_table(report: dict) -> None:
    print(f"\nValidation gate {report['thresholds_version']} for {report['model_version']}")
    print(f"{'check':<38} {'kind':<10} {'value':>14} {'threshold':>14}  result")
    for c in report["checks"]:
        value, threshold = (str(x) if isinstance(x, (int, float, str)) or x is None else "(see report)"
                            for x in (c["value"], c["threshold"]))
        print(f"{c['name']:<38} {c['kind']:<10} {value[:14]:>14} {threshold[:14]:>14}  "
              f"{'PASS' if c['passed'] else 'FAIL'} {c['detail']}".rstrip())
    print(f"\nRESULT: {'PASSED' if report['passed'] else 'FAILED'}")


def main(argv: list[str] | None = None) -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    defaults = Settings.from_env()
    parser = argparse.ArgumentParser(description="Apply the deployment thresholds to a training run.")
    parser.add_argument("--run", type=Path, required=True, help="train --out directory (with crossval_report.json)")
    parser.add_argument("--splits", type=Path, required=True)
    parser.add_argument("--courses", type=Path, default=defaults.data_path)
    parser.add_argument("--thresholds", type=Path, default=THRESHOLDS)
    parser.add_argument("--champion", type=Path, help="the deployed ranker.json to compare against")
    parser.add_argument("--index-dir", type=Path, help="scratch index (default <run>/index, reused from training)")
    parser.add_argument("--embedder", default=defaults.embedder)
    args = parser.parse_args(argv)
    report = validate(args.run, args.splits, args.courses, args.thresholds, args.champion, args.index_dir, args.embedder)
    (args.run / "validation_report.json").write_text(json.dumps(report, indent=2) + "\n")
    print_table(report)
    if not report["passed"]:
        print("The model did not pass validation and must not be deployed.", file=sys.stderr)
        raise SystemExit(1)


if __name__ == "__main__":
    main()
