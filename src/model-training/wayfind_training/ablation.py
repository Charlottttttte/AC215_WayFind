"""Feature ablation: which of the five reranker features actually help?

Each variant keeps a subset of the base features. Dropped features get weight 0 in an
otherwise normal model file, so every variant is scored by the same loader and reranker the API
uses. For each variant:

1. L2 is chosen on validation (fit on train), exactly like the main training run;
2. **grouped CV** over train + validation (each query scored by a model that never saw its
   scenario), overall and for the finance slice;
3. the **official test** split, with the model refit on train + validation.

``chunk_only`` reorders by the baseline score alone, so it must reproduce the baseline exactly.
It's a built-in check of the whole setup.

Run: ``python -m wayfind_training.ablation --splits <dir> --courses <csv> --out <dir>``
"""

from __future__ import annotations

import argparse
import json
import logging
from pathlib import Path

from wayfind_retrieval.config import Settings
from wayfind_retrieval.ranker import BASE_FEATURES, Reranker

from .crossval import summarize
from .evaluate import DEFAULT_CANDIDATE_K, DEFAULT_K, Workspace, evaluate_queries, open_workspace
from .labels import load_splits
from .tracking import Tracker, git_commit
from .train import TrainingRows

log = logging.getLogger("wayfind.ablation")

LEXICAL = ["lex_title", "lex_doc"]
VARIANTS: dict[str, list[str]] = {
    "all_five": list(BASE_FEATURES),
    "no_lexical": [f for f in BASE_FEATURES if f not in LEXICAL],
    **{f"without_{f}": [g for g in BASE_FEATURES if g != f] for f in BASE_FEATURES},
    "embeddings_only_chunk_title": ["chunk_cos", "title_cos"],
    "chunk_only": ["chunk_cos"],
}


def is_member(row: dict, prefix: str) -> bool:
    return row["query_id"].startswith(prefix) or row["group"].startswith(prefix)


def ablate(args: argparse.Namespace) -> dict:
    splits, manifest = load_splits(args.splits, args.courses)
    workspace = open_workspace(args.courses, args.index_dir, args.embedder, args.min_score)
    names = list(BASE_FEATURES)
    pool = splits["train"] + splits["validation"]
    log.info("Computing features for %d train + validation queries", len(pool))
    pool_rows = TrainingRows(workspace, pool)
    train_rows = pool_rows.subset(splits["train"])
    groups = sorted({q.group for q in pool})
    folds = [groups[i::args.folds] for i in range(args.folds)]
    fold_rows = [pool_rows.subset([q for q in pool if q.group not in fold]) for fold in folds]

    def reranker(rows: TrainingRows, keep: list[str], l2: float) -> Reranker:
        model, _ = rows.fit("base", l2, args.unjudged_weight, names, keep)
        model.embedding_model, model.dataset_version = workspace.embedder.name, manifest["dataset_version"]
        return Reranker(model, workspace.embedder, workspace.courses)

    def score(queries, model: Reranker) -> dict:
        return evaluate_queries(queries, workspace.serving, model, args.k, args.candidate_k, args.seed)

    ndcg = f"ndcg@{args.k}"
    results = []
    for name in args.variants:
        keep = VARIANTS[name]
        val = {l2: score(splits["validation"], reranker(train_rows, keep, l2))["ranker"] for l2 in args.l2}
        l2 = max(args.l2, key=lambda v: (val[v][ndcg], val[v]["mrr"], v))  # ties: stronger L2
        held_out = []
        for fold, rows in zip(folds, fold_rows):
            held_out += score([q for q in pool if q.group in fold], reranker(rows, keep, l2))["per_query"]
        cv = summarize(held_out, args.k, args.seed)
        finance = summarize([r for r in held_out if is_member(r, args.slice_prefix)], args.k, args.seed)
        final = reranker(pool_rows, keep, l2)
        test = score(splits["test"], final)
        final = final.model
        row = {
            "variant": name, "features": keep, "l2": l2,
            "val_ndcg": val[l2][ndcg],
            "cv_baseline_ndcg": cv["baseline"][ndcg], "cv_ndcg": cv["ranker"][ndcg], "cv_delta": cv["delta"][ndcg],
            "cv_delta_ci95": cv["delta_bootstrap"][ndcg].get("ci95"),
            "finance_baseline_ndcg": finance["baseline"][ndcg], "finance_ndcg": finance["ranker"][ndcg],
            "finance_delta": finance["delta"][ndcg], "finance_delta_ci95": finance["delta_bootstrap"][ndcg].get("ci95"),
            "test_baseline_ndcg": test["baseline"][ndcg], "test_ndcg": test["ranker"][ndcg],
            "test_delta": test["delta"][ndcg], "test_delta_ci95": test["delta_bootstrap"][ndcg].get("ci95"),
            "test_hit@5": test["ranker"][f"hit@{args.k}"], "test_mrr": test["ranker"]["mrr"],
            "weights": {f: round(w, 3) for f, w in zip(final.feature_names, final.weights) if f in keep},
        }
        results.append(row)
        log.info("%s", {k: v for k, v in row.items() if k not in ("features", "weights")})
    return {
        "label_dataset_version": manifest["dataset_version"],
        "embedding_model": workspace.embedder.name,
        "code": git_commit(),
        "settings": {"l2_grid": args.l2, "unjudged_weight": args.unjudged_weight, "k": args.k,
                     "candidate_k": args.candidate_k, "min_score": args.min_score, "folds": args.folds,
                     "seed": args.seed, "finance_prefix": args.slice_prefix},
        "queries": {"cv": len(pool), "finance": sum(is_member({"query_id": q.query_id, "group": q.group}, args.slice_prefix)
                                                   for q in pool), "test": len(splits["test"])},
        "variants": results,
    }


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    defaults = Settings.from_env()
    parser = argparse.ArgumentParser(description="Feature ablation of the reranker.")
    parser.add_argument("--splits", type=Path, required=True)
    parser.add_argument("--courses", type=Path, default=defaults.data_path)
    parser.add_argument("--index-dir", type=Path, default=defaults.index_dir)
    parser.add_argument("--embedder", default=defaults.embedder)
    parser.add_argument("--min-score", type=float, default=defaults.min_score)
    parser.add_argument("--k", type=int, default=DEFAULT_K)
    parser.add_argument("--candidate-k", type=int, default=DEFAULT_CANDIDATE_K)
    parser.add_argument("--l2", type=float, nargs="+", default=[0.001, 0.01, 0.1, 1.0])
    parser.add_argument("--unjudged-weight", type=float, default=0.25)
    parser.add_argument("--folds", type=int, default=5)
    parser.add_argument("--slice-prefix", default="finance-")
    parser.add_argument("--variants", nargs="+", default=list(VARIANTS), choices=list(VARIANTS))
    parser.add_argument("--seed", type=int, default=215)
    parser.add_argument("--run-name")
    parser.add_argument("--out", type=Path, required=True)
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    args = parse_args(argv)
    args.out.mkdir(parents=True, exist_ok=True)
    report = ablate(args)
    tracker = Tracker(args.out, {k: report[k] for k in ("label_dataset_version", "embedding_model", "code", "settings", "queries")},
                      job_type="ablation", name=args.run_name)
    table = [{**{k: v for k, v in row.items() if k not in ("features", "weights")},
              "features": ", ".join(row["features"]), "weights": json.dumps(row["weights"]),
              **{key: str(row[key]) for key in row if key.endswith("_ci95")}} for row in report["variants"]]
    tracker.table("ablation", table)
    for step, row in enumerate(report["variants"]):
        tracker.log({"ablation/step": step, **{f"ablation/{k}": row[k] for k in
                     ("cv_ndcg", "cv_delta", "finance_ndcg", "finance_delta", "test_ndcg", "test_delta")}})
    report["tracking"] = tracker.finish()
    (args.out / "ablation_report.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps([{k: row[k] for k in ("variant", "l2", "cv_delta", "finance_delta", "test_delta")}
                      for row in report["variants"]], indent=2))


if __name__ == "__main__":
    main()
