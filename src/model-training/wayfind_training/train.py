"""Train the WayFind reranker and compare it with the MS2 embedding baseline.

Steps (each recorded in ``training_report.json`` and W&B):
1. Load John's label splits and build the MS2 Chroma index for the course CSV.
2. For each train/validation query, compute features for *every* catalog course.
3. Grid-search feature set, L2 strength and unjudged-pair weight: fit on train, score
   NDCG@k on validation (serving candidate list). The test split is not looked at.
4. Refit the chosen configuration on train + validation, save ``model/ranker.json``.
5. Evaluate baseline and ranker once on test -> ``evaluation_report.json``.

Training is deterministic (Newton's method from zero weights, no sampling), so the same
inputs and code give the same ``model_version``. ``--seed`` only drives the bootstrap
confidence interval in the evaluation report.

Run: ``python -m wayfind_training.train --splits <dir> --courses <csv> --out <dir>``
"""

from __future__ import annotations

import argparse
import itertools
import json
import logging
import shutil
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

from wayfind_retrieval.config import Settings
from wayfind_retrieval.data import file_sha256
from wayfind_retrieval.ranker import BASE_FEATURES, FeatureExtractor, LinearRanker, Reranker, feature_names

from .evaluate import DEFAULT_CANDIDATE_K, DEFAULT_K, Workspace, evaluate_queries, open_workspace
from .fit import fit_pairwise, preference_pairs, standardization
from .labels import LabeledQuery, load_splits
from .tracking import Tracker, git_commit

log = logging.getLogger("wayfind.training")


class TrainingRows:
    """Feature rows for every catalog course, per query, computed once and reused by the grid."""

    def __init__(self, workspace: Workspace, queries: list[LabeledQuery]) -> None:
        extractor = FeatureExtractor(workspace.embedder, workspace.courses, "interaction")
        n_courses = len(workspace.courses)
        self.rows: list[tuple[LabeledQuery, list[str], np.ndarray]] = []
        for query in queries:
            hits = workspace.full.search(query.text, n_courses)
            self.rows.append((query, [h.course.course_id for h in hits], extractor.features(query.text, hits)))

    def subset(self, queries: list[LabeledQuery]) -> "TrainingRows":
        """The rows of these queries only (no recomputation), e.g. for cross-validation folds."""
        wanted = {query.query_id for query in queries}
        rows = TrainingRows.__new__(TrainingRows)
        rows.rows = [row for row in self.rows if row[0].query_id in wanted]
        return rows

    def fit(self, feature_set: str, l2: float, unjudged_weight: float, names: list[str],
            keep: list[str] | None = None) -> tuple[LinearRanker, dict]:
        """Fit a pairwise model. ``keep`` (base features only) fits on just those features and
        stores weight 0 for the rest, so the saved model has the usual format and loader."""
        width = len(BASE_FEATURES) if feature_set == "base" else None
        matrices = [features[:, :width] for _, _, features in self.rows]
        mean, std = standardization(np.vstack(matrices))
        columns = [names.index(name) for name in keep] if keep is not None else list(range(len(names)))
        differences, weights = [], []
        for (query, course_ids, _), features in zip(self.rows, matrices):
            scaled = ((features - mean) / std)[:, columns]
            for better, worse, weight in preference_pairs(query, course_ids, unjudged_weight):
                differences.append(scaled[better] - scaled[worse])
                weights.append(weight)
        fitted, stats = fit_pairwise(np.asarray(differences), np.asarray(weights), l2)
        w = np.zeros(len(names))
        w[columns] = fitted
        model = LinearRanker(names, mean.round(8).tolist(), std.round(8).tolist(), w.round(8).tolist(), "", "")
        return model, stats


def train(args: argparse.Namespace) -> dict:
    splits, split_manifest = load_splits(args.splits, args.courses)
    workspace = open_workspace(args.courses, args.index_dir, args.embedder, args.min_score)
    label_version = split_manifest["dataset_version"]
    dims = len(workspace.embedder.embed(["dimension probe"])[0])
    provenance = {
        "label_dataset_version": label_version,
        "split_manifest_sha256": file_sha256(args.splits / "split_manifest.json"),
        "split_files_sha256": split_manifest.get("output_sha256", {}),
        "course_dataset_version": workspace.index_manifest["dataset_version"],
        "course_dataset_sha256": workspace.index_manifest["dataset_sha256"],
        "embedding_model": workspace.embedder.name,
        "code": git_commit(),
        "seed": args.seed,
    }
    grid = list(itertools.product(args.feature_sets, args.l2, args.unjudged_weights))
    config = {**provenance, "k": args.k, "candidate_k": args.candidate_k, "min_score": args.min_score,
              "grid": {"feature_sets": args.feature_sets, "l2": args.l2, "unjudged_weights": args.unjudged_weights},
              "queries": {name: len(queries) for name, queries in splits.items()}}
    tracker = Tracker(args.out, config, job_type="train", name=args.run_name)

    def bind(model: LinearRanker, stats: dict, feature_set: str, l2: float, weight: float, fit_on: str) -> LinearRanker:
        model.embedding_model, model.dataset_version = workspace.embedder.name, label_version
        model.metadata = {**provenance, "feature_set": feature_set, "l2": l2, "unjudged_weight": weight,
                          "fit_on": fit_on, "fit": stats, "k": args.k, "candidate_k": args.candidate_k,
                          "min_score": args.min_score}
        return model

    log.info("Computing features for %d train and %d validation queries", len(splits["train"]), len(splits["validation"]))
    train_rows = TrainingRows(workspace, splits["train"])
    results = []
    for step, (feature_set, l2, weight) in enumerate(grid):
        model, stats = train_rows.fit(feature_set, l2, weight, feature_names(feature_set, dims))
        model = bind(model, stats, feature_set, l2, weight, "train")
        report = evaluate_queries(splits["validation"], workspace.serving,
                                  Reranker(model, workspace.embedder, workspace.courses), args.k, args.candidate_k)
        row = {"feature_set": feature_set, "l2": l2, "unjudged_weight": weight, "train_loss": round(stats["loss"], 5),
               "train_pair_accuracy": round(stats["pair_accuracy"], 4),
               **{f"val_{key}": value for key, value in report["ranker"].items()}}
        results.append(row)
        tracker.log({"grid/step": step, **{f"grid/{key}": value for key, value in row.items()}})
        log.info("grid %s", row)
    baseline_val = report["baseline"]  # identical for every grid point: same candidates, retrieval order

    # Highest validation NDCG, then MRR; ties prefer the simpler model (base features, stronger L2).
    ndcg, mrr = f"val_ndcg@{args.k}", "val_mrr"
    best = max(results, key=lambda r: (r[ndcg], r[mrr], r["feature_set"] == "base", r["l2"], -r["unjudged_weight"]))
    log.info("Selected %s", best)

    final_rows = TrainingRows(workspace, splits["train"] + splits["validation"])
    model, stats = final_rows.fit(best["feature_set"], best["l2"], best["unjudged_weight"], feature_names(best["feature_set"], dims))
    model = bind(model, stats, best["feature_set"], best["l2"], best["unjudged_weight"], "train+validation")
    model_path = model.save(args.out / "model")
    reranker = Reranker.from_path(model_path, workspace.embedder, workspace.courses)  # proves the artifact reloads

    test = evaluate_queries(splits["test"], workspace.serving, reranker, args.k, args.candidate_k, args.seed)
    evaluation = {"model_version": model.model_version, "split": "test", **provenance, **test}
    (args.out / "evaluation_report.json").write_text(json.dumps(evaluation, indent=2) + "\n")

    summary = {
        "model_version": model.model_version,
        "selected": best,
        "validation": {"baseline": baseline_val, "ranker_selected_fit_on_train": {k[4:]: best[k] for k in best if k.startswith("val_")}},
        "test": {key: test[key] for key in ("queries", "baseline", "ranker", "delta", "delta_bootstrap", "label_coverage")},
        "weights": dict(zip(model.feature_names[: len(BASE_FEATURES)], model.weights[: len(BASE_FEATURES)])),
    }
    # Explicit keys, so the run page shows the *selected* model, not the last grid step.
    tracker.summary({"model_version": model.model_version,
                     **{f"selected/{key}": value for key, value in best.items()},
                     **{f"test/baseline_{k}": v for k, v in test["baseline"].items()},
                     **{f"test/ranker_{k}": v for k, v in test["ranker"].items()},
                     **{f"val/baseline_{k}": v for k, v in baseline_val.items()},
                     "test/label_coverage": test["label_coverage"]["fraction"]})
    tracker.table("grid_results", results)
    tracker.table("test_per_query", [
        {"query_id": r["query_id"], "relevant": ", ".join(r["relevant"]), "baseline": ", ".join(r["baseline"]),
         "ranker": ", ".join(r["ranker"]), f"baseline_ndcg@{args.k}": round(r["baseline_metrics"][f"ndcg@{args.k}"], 4),
         f"ranker_ndcg@{args.k}": round(r["ranker_metrics"][f"ndcg@{args.k}"], 4)}
        for r in test["per_query"]])
    report = {
        "trained_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "config": config,
        "grid_results": results,
        **summary,
        "artifacts": {"model": "model/ranker.json", "evaluation": "evaluation_report.json"},
    }
    report_path = args.out / "training_report.json"
    report_path.write_text(json.dumps(report, indent=2) + "\n")
    tracker.artifact("wayfind-ranker", "model", [model_path, report_path, args.out / "evaluation_report.json"],
                     {"model_version": model.model_version, "label_dataset_version": label_version})
    report["tracking"] = tracker.finish()
    report_path.write_text(json.dumps(report, indent=2) + "\n")
    return report


def export(out: Path, destination: Path) -> None:
    """Copy outputs (not the scratch index) to e.g. a /gcs/<bucket>/... path on Vertex AI."""
    shutil.copytree(out, destination, ignore=shutil.ignore_patterns("index"), dirs_exist_ok=True)


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    defaults = Settings.from_env()
    parser = argparse.ArgumentParser(description="Train the WayFind reranker.")
    parser.add_argument("--splits", type=Path, required=True, help="output directory of the label preprocessor")
    parser.add_argument("--courses", type=Path, default=defaults.data_path, help="course CSV the labels refer to")
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--index-dir", type=Path, help="scratch Chroma index (default <out>/index)")
    parser.add_argument("--embedder", default=defaults.embedder)
    parser.add_argument("--min-score", type=float, default=defaults.min_score, help="serving retrieval threshold")
    parser.add_argument("--k", type=int, default=DEFAULT_K)
    parser.add_argument("--candidate-k", type=int, default=DEFAULT_CANDIDATE_K)
    parser.add_argument("--feature-sets", nargs="+", default=["base", "interaction"], choices=["base", "interaction"])
    parser.add_argument("--l2", nargs="+", type=float, default=[0.001, 0.01, 0.1, 1.0])
    parser.add_argument("--unjudged-weights", nargs="+", type=float, default=[0.25, 1.0])
    parser.add_argument("--seed", type=int, default=215)
    parser.add_argument("--run-name")
    parser.add_argument("--export-dir", type=Path, help="also copy outputs here (e.g. /gcs/<bucket>/models/<run>)")
    args = parser.parse_args(argv)
    args.index_dir = args.index_dir or args.out / "index"
    return args


def main(argv: list[str] | None = None) -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    args = parse_args(argv)
    args.out.mkdir(parents=True, exist_ok=True)
    report = train(args)
    if args.export_dir:
        export(args.out, args.export_dir)
        log.info("Exported outputs to %s", args.export_dir)
    print(json.dumps({key: report[key] for key in ("model_version", "selected", "validation", "test", "tracking")}, indent=2))


if __name__ == "__main__":
    main()
