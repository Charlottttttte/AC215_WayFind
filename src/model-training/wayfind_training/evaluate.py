"""Compare the MS2 embedding baseline with the trained reranker on the same held-out queries.

Both systems see the *same* candidate list: the retriever's top ``candidate_k`` courses
(serving threshold applied). The baseline keeps retrieval order; the reranker reorders.
So any difference comes from the ranker, not from different candidates.

Metrics reuse the MS2 definitions in ``wayfind_retrieval.evaluate`` unchanged: binary
relevance (label 1 or 2 counts as relevant), Hit@k, MRR (over the top k) and NDCG@k.
Unjudged courses count as not relevant, so absolute scores are pessimistic; the
baseline-vs-ranker comparison is fair because both are scored the same way.

Run: ``python -m wayfind_training.evaluate --model <dir> --split <test.jsonl> --courses <csv> --out <report.json>``
"""

from __future__ import annotations

import argparse
import json
from dataclasses import dataclass
from pathlib import Path

from wayfind_retrieval.config import Settings
from wayfind_retrieval.data import Course
from wayfind_retrieval.embeddings import Embedder, make_embedder
from wayfind_retrieval.evaluate import hit_at_k, ndcg_at_k, reciprocal_rank
from wayfind_retrieval.index import ensure_index
from wayfind_retrieval.ranker import Reranker
from wayfind_retrieval.search import Retriever

import numpy as np

from .labels import LabeledQuery, catalog_aliases, load_split, translate

DEFAULT_K = 5
DEFAULT_CANDIDATE_K = 20


@dataclass
class Workspace:
    embedder: Embedder
    serving: Retriever  # serving threshold: what the API would retrieve
    full: Retriever  # no threshold: every course, used to build training rows
    index_manifest: dict

    @property
    def courses(self) -> dict[str, Course]:
        return self.serving.courses


def open_workspace(courses_csv: Path, index_dir: Path, embedder_name: str, min_score: float) -> Workspace:
    """Build (or reuse) the MS2 Chroma index for this course CSV and open retrievers on it."""
    settings = Settings(data_path=courses_csv, index_dir=index_dir, embedder=embedder_name, min_score=min_score)
    embedder = make_embedder(embedder_name)
    manifest = ensure_index(settings, embedder)
    return Workspace(embedder, Retriever(index_dir, embedder, min_score), Retriever(index_dir, embedder, -1.0), manifest)


def metrics(ranked: list[str], relevant: set[str], k: int) -> dict:
    return {f"hit@{k}": hit_at_k(ranked, relevant, k), "mrr": reciprocal_rank(ranked[:k], relevant),
            f"ndcg@{k}": ndcg_at_k(ranked, relevant, k)}


def mean(rows: list[dict], key: str) -> float:
    return round(sum(row[key] for row in rows) / len(rows), 4) if rows else 0.0


def bootstrap_delta(per_query: list[dict], name: str, seed: int, samples: int = 2000) -> dict:
    """95% interval for mean(ranker - baseline), resampling whole scenario groups.

    Paraphrases of one scenario are not independent, so we resample groups, not queries.
    With few test groups the interval is wide; that is the honest answer.
    """
    groups: dict[str, list[float]] = {}
    for row in per_query:
        groups.setdefault(row["group"], []).append(row["ranker_metrics"][name] - row["baseline_metrics"][name])
    if not groups:
        return {}
    blocks = list(groups.values())
    rng = np.random.default_rng(seed)
    draws = []
    for _ in range(samples):
        chosen = [blocks[i] for i in rng.integers(0, len(blocks), len(blocks))]
        draws.append(float(np.mean([value for block in chosen for value in block])))
    low, high = np.percentile(draws, [2.5, 97.5])
    return {"ci95": [round(float(low), 4), round(float(high), 4)], "groups": len(blocks),
            "fraction_of_resamples_ranker_better": round(float(np.mean(np.asarray(draws) > 0)), 4)}


def evaluate_queries(queries: list[LabeledQuery], retriever: Retriever, reranker: Reranker,
                     k: int = DEFAULT_K, candidate_k: int = DEFAULT_CANDIDATE_K, seed: int = 215) -> dict:
    per_query = []
    for query in queries:
        hits = retriever.search(query.text, candidate_k)
        candidates = [hit.course.course_id for hit in hits]
        reranked = [r.hit.course.course_id for r in reranker.rerank(query.text, hits, k)]
        relevant = query.relevant
        per_query.append({
            "query_id": query.query_id,
            "group": query.group,
            "relevant": sorted(relevant),
            "relevant_in_candidates": len(relevant & set(candidates)),
            "baseline": candidates[:k],
            "ranker": reranked,
            "baseline_metrics": metrics(candidates, relevant, k),
            "ranker_metrics": metrics(reranked, relevant, k),
        })
    names = [f"hit@{k}", "mrr", f"ndcg@{k}"]
    summary = {
        system: {name: mean([row[f"{system}_metrics"] for row in per_query], name) for name in names}
        for system in ("baseline", "ranker")
    }
    judged = sum(len(row["relevant"]) for row in per_query)
    return {
        "k": k,
        "candidate_k": candidate_k,
        "min_score": retriever.min_score,
        "queries": len(per_query),
        **summary,
        "delta": {name: round(summary["ranker"][name] - summary["baseline"][name], 4) for name in names},
        "delta_bootstrap": {name: bootstrap_delta(per_query, name, seed) for name in ("mrr", f"ndcg@{k}")},
        "label_coverage": {
            "judged_relevant": judged,
            "judged_relevant_in_candidates": sum(row["relevant_in_candidates"] for row in per_query),
            "fraction": round(sum(row["relevant_in_candidates"] for row in per_query) / judged, 4) if judged else 0.0,
            "queries_without_relevant_candidate": [r["query_id"] for r in per_query if r["relevant_in_candidates"] == 0],
        },
        "per_query": per_query,
    }


def main(argv: list[str] | None = None) -> None:
    defaults = Settings.from_env()
    parser = argparse.ArgumentParser(description="Evaluate a trained ranker against the embedding baseline.")
    parser.add_argument("--model", type=Path, required=True, help="directory containing ranker.json")
    parser.add_argument("--split", type=Path, required=True, help="a split .jsonl from the label preprocessor")
    parser.add_argument("--courses", type=Path, default=defaults.data_path)
    parser.add_argument("--index-dir", type=Path, default=defaults.index_dir)
    parser.add_argument("--embedder", default=defaults.embedder)
    parser.add_argument("--min-score", type=float, default=defaults.min_score)
    parser.add_argument("--k", type=int, default=DEFAULT_K)
    parser.add_argument("--candidate-k", type=int, default=DEFAULT_CANDIDATE_K)
    parser.add_argument("--seed", type=int, default=215, help="bootstrap seed")
    parser.add_argument("--out", type=Path)
    args = parser.parse_args(argv)

    workspace = open_workspace(args.courses, args.index_dir, args.embedder, args.min_score)
    reranker = Reranker.from_path(args.model, workspace.embedder, workspace.courses)
    report = {
        "model_version": reranker.model_version,
        "course_dataset_version": workspace.index_manifest["dataset_version"],
        "embedding_model": workspace.embedder.name,
        "split": str(args.split),
        **evaluate_queries(translate(load_split(args.split), catalog_aliases(args.courses)), workspace.serving, reranker, args.k, args.candidate_k, args.seed),
    }
    text = json.dumps(report, indent=2)
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(text + "\n")
    print(json.dumps({key: report[key] for key in ("model_version", "queries", "baseline", "ranker", "delta", "delta_bootstrap")}, indent=2))


if __name__ == "__main__":
    main()
