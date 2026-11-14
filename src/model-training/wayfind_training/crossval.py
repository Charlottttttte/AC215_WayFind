"""Grouped cross-validation: a second, more stable look at ranker vs baseline.

The official test split has only 5 scenario groups, so one or two scenarios can swing its
result. This check rotates through the train + validation groups instead: each fold holds
out whole scenario groups, fits the ranker on the rest with fixed settings (the ones the
training run selected), and scores the held-out queries. Every query is scored exactly
once, by a model that never saw its scenario. The test split is not used here.

It also scores the training queries in-sample: a correct ranker should at least beat the
baseline on data it was fit on, so a loss there would point to a bug, not the data.

Run: ``python -m wayfind_training.crossval --splits <dir> --courses <csv> --out <report.json>``
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from wayfind_retrieval.config import Settings
from wayfind_retrieval.ranker import Reranker, feature_names

from .evaluate import DEFAULT_CANDIDATE_K, DEFAULT_K, Workspace, bootstrap_delta, evaluate_queries, mean, open_workspace
from .labels import LabeledQuery, load_splits
from .train import TrainingRows


def fit_reranker(workspace: Workspace, queries: list[LabeledQuery], feature_set: str, l2: float,
                 unjudged_weight: float) -> Reranker:
    dims = len(workspace.embedder.embed(["dimension probe"])[0])
    model, _ = TrainingRows(workspace, queries).fit(feature_set, l2, unjudged_weight, feature_names(feature_set, dims))
    model.embedding_model, model.dataset_version = workspace.embedder.name, "crossval"
    return Reranker(model, workspace.embedder, workspace.courses)


def summarize(per_query: list[dict], k: int, seed: int) -> dict:
    names = [f"hit@{k}", "mrr", f"ndcg@{k}"]
    out = {system: {name: mean([row[f"{system}_metrics"] for row in per_query], name) for name in names}
           for system in ("baseline", "ranker")}
    ndcg = f"ndcg@{k}"
    out["queries"] = len(per_query)
    out["delta"] = {name: round(out["ranker"][name] - out["baseline"][name], 4) for name in names}
    out["delta_bootstrap"] = {name: bootstrap_delta(per_query, name, seed) for name in ("mrr", ndcg)}
    out["per_query_ndcg"] = {
        "ranker_better": sum(r["ranker_metrics"][ndcg] > r["baseline_metrics"][ndcg] for r in per_query),
        "ranker_worse": sum(r["ranker_metrics"][ndcg] < r["baseline_metrics"][ndcg] for r in per_query),
    }
    out["per_query_ndcg"]["tied"] = len(per_query) - sum(out["per_query_ndcg"].values())
    return out


def crossval(args: argparse.Namespace) -> dict:
    splits, manifest = load_splits(args.splits, args.courses)
    workspace = open_workspace(args.courses, args.index_dir, args.embedder, args.min_score)
    settings = (args.feature_set, args.l2, args.unjudged_weight)

    train = splits["train"]
    in_sample = evaluate_queries(train, workspace.serving, fit_reranker(workspace, train, *settings),
                                 args.k, args.candidate_k, args.seed)

    pool = splits["train"] + splits["validation"]
    groups = sorted({q.group for q in pool})
    folds = [groups[i::args.folds] for i in range(args.folds)]  # deterministic round-robin
    held_out: list[dict] = []
    for fold in folds:
        fit_on = [q for q in pool if q.group not in fold]
        scored = [q for q in pool if q.group in fold]
        held_out += evaluate_queries(scored, workspace.serving, fit_reranker(workspace, fit_on, *settings),
                                     args.k, args.candidate_k, args.seed)["per_query"]
    slices = {}
    for name, prefix in args.slice:
        # A query belongs to the slice if its ID or its scenario group starts with the prefix
        # (e.g. finance-econometrics-1 sits in the stat-inference group).
        member = lambda row: row["query_id"].startswith(prefix) or row["group"].startswith(prefix)
        inside = [row for row in held_out if member(row)]
        if inside:
            slices[name] = {"prefix": prefix, "groups": len({row["group"] for row in inside}),
                            **summarize(inside, args.k, args.seed)}
            slices[f"not_{name}"] = summarize([row for row in held_out if not member(row)], args.k, args.seed)
    return {
        "label_dataset_version": manifest["dataset_version"],
        "embedding_model": workspace.embedder.name,
        "settings": {"feature_set": args.feature_set, "l2": args.l2, "unjudged_weight": args.unjudged_weight,
                     "k": args.k, "candidate_k": args.candidate_k, "min_score": args.min_score, "seed": args.seed},
        "train_in_sample": summarize(in_sample["per_query"], args.k, args.seed),
        "grouped_cv": {"folds": args.folds, "groups": len(groups), **summarize(held_out, args.k, args.seed),
                       "slices": slices},
        "per_query": [{key: row[key] for key in ("query_id", "group", "baseline_metrics", "ranker_metrics")} for row in held_out],
    }


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    defaults = Settings.from_env()
    parser = argparse.ArgumentParser(description="Grouped cross-validation of the reranker vs the baseline.")
    parser.add_argument("--splits", type=Path, required=True)
    parser.add_argument("--courses", type=Path, default=defaults.data_path)
    parser.add_argument("--index-dir", type=Path, default=defaults.index_dir)
    parser.add_argument("--embedder", default=defaults.embedder)
    parser.add_argument("--min-score", type=float, default=defaults.min_score)
    parser.add_argument("--k", type=int, default=DEFAULT_K)
    parser.add_argument("--candidate-k", type=int, default=DEFAULT_CANDIDATE_K)
    # Defaults = the configuration the recorded training run selected on validation.
    parser.add_argument("--feature-set", default="base", choices=["base", "interaction"])
    parser.add_argument("--l2", type=float, default=0.1)
    parser.add_argument("--unjudged-weight", type=float, default=0.25)
    parser.add_argument("--folds", type=int, default=5)
    parser.add_argument("--slice", nargs=2, action="append", metavar=("NAME", "PREFIX"),
                        help="also report held-out queries whose ID or scenario group starts with PREFIX "
                             "(default: finance finance-)")
    parser.add_argument("--seed", type=int, default=215)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args(argv)
    args.slice = args.slice or [["finance", "finance-"]]
    return args


def main(argv: list[str] | None = None) -> None:
    args = parse_args(argv)
    report = crossval(args)
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps({key: report[key] for key in ("settings", "train_in_sample", "grouped_cv")}, indent=2))


if __name__ == "__main__":
    main()
