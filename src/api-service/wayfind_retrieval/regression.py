"""Fixed-example regression check for served recommendations.

The examples are the held-out **test** queries of the label split the deployed model was
evaluated on, so the model never trained on them. The check answers two questions:

1. Train/serve consistency: does the serving code reproduce the training evaluation?
   ``model_eval`` ranks the same 20 retrieval candidates the way ``wayfind_training.evaluate``
   does, so its numbers must equal the Vertex evaluation report for this model.
2. Regression: did what users see get worse? ``served`` is the API's actual output order,
   including cross-listed twins merged into one result, scored twin-aware (a result is
   relevant if any of its catalog numbers is labeled relevant).

Relevance is binary (label 1 or 2), unjudged courses count as not relevant, and metrics reuse
``wayfind_retrieval.evaluate`` unchanged, exactly as in training.

Run from ``src/api-service``::

    python -m wayfind_retrieval.regression freeze --split <test.jsonl>   # once per label version
    python -m wayfind_retrieval.regression run [--out report.json]       # compare with the baseline
    python -m wayfind_retrieval.regression record                        # after a deliberate change
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

from .config import BACKEND_DIR, REPO_DIR, Settings
from .embeddings import make_embedder
from .evaluate import hit_at_k, ndcg_at_k, reciprocal_rank
from .index import ensure_index
from .search import Retriever, collapse_twins
from .serving_ranker import ServingRanker, load_serving_ranker

K = 5
FIXTURES = BACKEND_DIR / "tests" / "regression"
QUERIES = FIXTURES / "heldout_queries.json"
BASELINE = FIXTURES / "baseline.json"
CATALOG = REPO_DIR / "data" / "ms4-course-dataset" / "catalog.csv"
RANKER = REPO_DIR / "src" / "model-deploy" / "artifacts" / "ranker.json"
INDEX_DIR = BACKEND_DIR / ".index-regression"

# Allowed drift before the check fails. The pipeline is deterministic, but ONNX float noise
# across CPUs can flip a near-tie, so allow a small nDCG change and one query's hit.
NDCG_TOLERANCE = 0.01
REPRODUCTION_TOLERANCE = 1e-4


def freeze(split: Path) -> dict:
    """Turn a label split (JSON lines, one judged pair per line) into the fixed query file."""
    raw = split.read_bytes()
    queries: dict[str, dict] = {}
    for line in raw.decode("utf-8").splitlines():
        if not line.strip():
            continue
        row = json.loads(line)
        item = queries.setdefault(row["query_id"], {"id": row["query_id"], "query": row["student_query"],
                                                    "group": row["split_group_id"], "relevant": []})
        if int(row["relevance"]) >= 1:
            item["relevant"].append(row["course_id"])
    return {"split_sha256": hashlib.sha256(raw).hexdigest(), "k": K,
            "queries": [{**q, "relevant": sorted(q["relevant"])} for q in queries.values()]}


def metrics(ranked: list[str], relevant: set[str]) -> dict:
    return {f"hit@{K}": hit_at_k(ranked, relevant, K), "mrr": reciprocal_rank(ranked[:K], relevant),
            f"ndcg@{K}": round(ndcg_at_k(ranked, relevant, K), 4)}


def mean(rows: list[dict], key: str) -> float:
    return round(sum(row[key] for row in rows) / len(rows), 4) if rows else 0.0


def by_group(rows: list[dict]) -> dict:
    """nDCG@K per scenario group for each system. Groups hold only a few queries, so this shows
    where a difference comes from; it is not evidence on its own and is not part of the pass rule."""
    groups: dict[str, list[dict]] = {}
    for row in rows:
        groups.setdefault(row["group"], []).append(row)
    key = f"ndcg@{K}"
    return {group: {"queries": len(items),
                    **{system: mean([row[f"{system}_metrics"] for row in items], key)
                       for system in ("baseline", "ranker", "served")}}
            for group, items in sorted(groups.items())}


def open_serving(catalog: Path = CATALOG, ranker_path: Path = RANKER, index_dir: Path = INDEX_DIR,
                 embedder: str = "minilm") -> tuple[Settings, Retriever, ServingRanker]:
    """The same retriever and model loading the API performs at startup."""
    settings = Settings(data_path=catalog, index_dir=index_dir, embedder=embedder,
                        ranker_path=ranker_path, ranker_required=True)
    model = make_embedder(embedder)
    ensure_index(settings, model)
    retriever = Retriever(index_dir, model, settings.min_score)
    return settings, retriever, load_serving_ranker(ranker_path, retriever, candidates=settings.rerank_candidates)


def run(fixed: dict, settings: Settings, retriever: Retriever, ranker: ServingRanker) -> dict:
    held_out = ranker.model.model.metadata.get("split_files_sha256", {}).get("test")
    if fixed["split_sha256"] != held_out:
        raise ValueError("The query file is not this model's held-out test split; its queries may overlap "
                         "training data. Freeze the model's own test split first.")
    twins = retriever.twins

    def same_course(course_id: str) -> str:
        return min([course_id, *twins.get(course_id, [])])

    rows = []
    for item in fixed["queries"]:
        relevant = set(item["relevant"])
        pool = retriever.search(item["query"], settings.rerank_candidates)
        ordered = ranker.rerank(item["query"], pool, len(pool))
        served = [hit.course.course_id for hit, _, _ in collapse_twins(ordered, twins, K)]
        rows.append({
            "id": item["id"], "group": item["group"], "relevant": sorted(relevant), "served": served,
            "baseline_metrics": metrics([h.course.course_id for h in pool], relevant),
            "ranker_metrics": metrics([h.course.course_id for h, _ in ordered], relevant),
            "served_metrics": metrics([same_course(c) for c in served], {same_course(c) for c in relevant}),
        })

    def summary(name: str) -> dict:
        return {key: mean([row[name] for row in rows], key) for key in (f"hit@{K}", "mrr", f"ndcg@{K}")}

    return {
        "model_version": ranker.version,
        "course_dataset_version": retriever.dataset_version,
        "label_dataset_version": ranker.training_data_version,
        "embedding_model": retriever.embedder.name,
        "split_sha256": fixed["split_sha256"],
        "k": K, "candidate_k": settings.rerank_candidates, "min_score": settings.min_score,
        "queries": len(rows),
        "model_eval": {"baseline": summary("baseline_metrics"), "ranker": summary("ranker_metrics")},
        "served": summary("served_metrics"),
        "by_group": by_group(rows),
        "per_query": rows,
    }


VERSION_KEYS = ("model_version", "course_dataset_version", "label_dataset_version", "embedding_model",
                "split_sha256", "k", "candidate_k", "min_score")


def compare(report: dict, baseline: dict) -> list[str]:
    """Problems that should fail the check; an empty list means no regression."""
    changed = [key for key in VERSION_KEYS if report[key] != baseline[key]]
    if changed:
        return [f"{key} changed from {baseline[key]!r} to {report[key]!r}: re-run the evaluation and "
                "`regression record` deliberately after a model, catalog or label change" for key in changed]
    problems = []
    for system in ("baseline", "ranker"):
        for key, expected in baseline["training_report"][system].items():
            actual = report["model_eval"][system][key]
            if abs(actual - expected) > REPRODUCTION_TOLERANCE:
                problems.append(f"serving does not reproduce training: {system} {key} {actual} != {expected}")
    served, recorded = report["served"], baseline["served"]
    if served[f"ndcg@{K}"] < recorded[f"ndcg@{K}"] - NDCG_TOLERANCE:
        problems.append(f"served ndcg@{K} dropped from {recorded[f'ndcg@{K}']} to {served[f'ndcg@{K}']}")
    if served[f"hit@{K}"] < recorded[f"hit@{K}"] - 1 / report["queries"] - 1e-9:
        problems.append(f"served hit@{K} dropped from {recorded[f'hit@{K}']} to {served[f'hit@{K}']}")
    return problems


def baseline_from(report: dict, training_report: Path) -> dict:
    trained = json.loads(training_report.read_text())
    return {
        **{key: report[key] for key in VERSION_KEYS},
        "queries": report["queries"],
        "training_report": {"path": str(training_report.relative_to(REPO_DIR)),
                            "baseline": trained["baseline"], "ranker": trained["ranker"]},
        "served": report["served"],
        "served_per_query": {row["id"]: row["served"] for row in report["per_query"]},
    }


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Fixed-example recommendation regression check.")
    sub = parser.add_subparsers(dest="command", required=True)
    frozen = sub.add_parser("freeze", help="write the fixed query file from a label test split")
    frozen.add_argument("--split", type=Path, required=True)
    frozen.add_argument("--out", type=Path, default=QUERIES)
    check = sub.add_parser("run", help="evaluate and compare with the recorded baseline")
    check.add_argument("--out", type=Path)
    record = sub.add_parser("record", help="overwrite the baseline after a deliberate change")
    record.add_argument("--training-report", type=Path, required=True,
                        help="evaluation_report.json of the deployed model's training run")
    args = parser.parse_args(argv)

    if args.command == "freeze":
        args.out.write_text(json.dumps(freeze(args.split), indent=2) + "\n")
        print(f"wrote {args.out}")
        return
    report = run(json.loads(QUERIES.read_text()), *open_serving())
    if args.command == "record":
        BASELINE.write_text(json.dumps(baseline_from(report, args.training_report.resolve()), indent=2) + "\n")
        print(f"wrote {BASELINE}")
        return
    if args.out:
        args.out.write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps({key: report[key] for key in ("model_version", "queries", "model_eval", "served")}, indent=2))
    print(f"\nnDCG@{K} by scenario group (few queries each; not part of the pass rule)")
    print(f"{'group':<40} {'n':>2} {'baseline':>9} {'ranker':>7} {'served':>7}")
    for group, row in report["by_group"].items():
        print(f"{group:<40} {row['queries']:>2} {row['baseline']:>9.4f} {row['ranker']:>7.4f} {row['served']:>7.4f}")
    problems = compare(report, json.loads(BASELINE.read_text()))
    for problem in problems:
        print(f"REGRESSION: {problem}", file=sys.stderr)
    raise SystemExit(1 if problems else 0)


if __name__ == "__main__":
    main()
