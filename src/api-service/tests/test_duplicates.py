"""Duplicate candidates: one course must never take two result slots.

Two sources of duplicates are covered:
- the same course object or ID reaching the ranker twice (a retrieval bug), and
- cross-listed "twins": one course with two catalog numbers (APCOMP 209B = COMPSCI 1090B),
  which in the real catalog put a twin pair in the reranked top 5 for 20 of 112 labeled queries.
"""
import csv
from dataclasses import replace

import pytest
from fastapi.testclient import TestClient

from wayfind_retrieval.api import create_app
from wayfind_retrieval.data import Course
from wayfind_retrieval.embeddings import HashingEmbedder
from wayfind_retrieval.index import build_index, read_manifest
from wayfind_retrieval.ranker import BASE_FEATURES, LinearRanker
from wayfind_retrieval.reranking import check_ranking
from wayfind_retrieval.search import Hit, collapse_twins, find_twins

BAYES = "Priors, posteriors and Bayesian inference with hierarchical models."
FIELDS = ["canonical_course_id", "subject_catalog", "title", "school", "term", "description", "source_urls"]


def course(course_id, title="Bayesian Statistics", summary=BAYES, school="Harvard University"):
    return Course(course_id=course_id, title=title, summary=summary, notes="", description=summary, school=school)


def hit(course_id, score=0.5):
    return Hit(course(course_id), score, "context", f"{course_id}#0")


# --- which records count as the same course -------------------------------------------------

def test_cross_listed_records_are_twins():
    courses = {c.course_id: c for c in [course("APCOMP 209B"), course("COMPSCI 1090B"), course("STAT 110", "Probability", "Random variables.")]}
    assert find_twins(courses) == {"APCOMP 209B": ["COMPSCI 1090B"], "COMPSCI 1090B": ["APCOMP 209B"]}


def test_twin_match_ignores_case_and_whitespace():
    courses = {"A": course("A", title="Asset  Pricing"), "B": course("B", title="asset pricing", summary=BAYES + "  ")}
    assert find_twins(courses) == {"A": ["B"], "B": ["A"]}


@pytest.mark.parametrize("other", [
    course("ECON 2520", title="Bayesian Statistics II"),            # a sequence sharing one blurb
    course("mit:STAT 1", school="Massachusetts Institute of Technology"),  # same course name elsewhere
    course("STAT 9", summary="Something else entirely."),
])
def test_different_courses_are_not_twins(other):
    assert find_twins({"A": course("A"), other.course_id: other}) == {}


def test_courses_without_descriptions_are_never_twins():
    assert find_twins({"A": course("A", summary=""), "B": course("B", summary="")}) == {}


def test_three_way_cross_listing():
    twins = find_twins({cid: course(cid) for cid in ["A", "B", "C"]})
    assert twins["B"] == ["A", "C"]


# --- merging ranked results -------------------------------------------------------------------

def test_best_ranked_twin_is_kept_and_freed_slot_is_filled():
    ranked = [(hit("COMPSCI 1090B"), 3.0), (hit("STAT 110"), 2.0), (hit("APCOMP 209B"), 1.0), (hit("STAT 111"), 0.5)]
    twins = {"APCOMP 209B": ["COMPSCI 1090B"], "COMPSCI 1090B": ["APCOMP 209B"]}
    merged = collapse_twins(ranked, twins, top_k=3)
    assert [(h.course.course_id, s, also) for h, s, also in merged] == [
        ("COMPSCI 1090B", 3.0, ["APCOMP 209B"]), ("STAT 110", 2.0, []), ("STAT 111", 0.5, [])]


def test_same_course_id_twice_takes_one_slot():
    merged = collapse_twins([(hit("STAT 110"), None), (hit("STAT 110"), None), (hit("STAT 111"), None)], {}, 5)
    assert [h.course.course_id for h, _, _ in merged] == ["STAT 110", "STAT 111"]


def test_fewer_distinct_courses_than_top_k_returns_fewer():
    merged = collapse_twins([(hit("A"), None), (hit("B"), None)], {"A": ["B"], "B": ["A"]}, 5)
    assert len(merged) == 1


def test_collapse_of_nothing_is_empty():
    assert collapse_twins([], {}, 5) == []


# --- the shared ranker output check -----------------------------------------------------------

def test_ranker_output_check_rejects_duplicates_foreign_courses_and_bad_scores():
    a, b = hit("A"), hit("B")
    check_ranking([a, b], [(b, 1.0), (a, 0.0)], top_k=2)
    for bad in ([(a, 1.0), (a, 1.0)], [(a, 1.0), (hit("A"), 0.0)], [(a, float("nan")), (b, 0.0)],
                [(a, True), (b, 0.0)], [(a, 1.0)]):
        with pytest.raises(ValueError):
            check_ranking([a, b], bad, top_k=2)


# --- end to end through the API ---------------------------------------------------------------

@pytest.fixture
def twin_catalog(tmp_path):
    path = tmp_path / "catalog.csv"
    rows = [
        ("h:APCOMP 209B", "APCOMP 209B", "Bayesian Statistics", "Harvard University", BAYES),
        ("h:COMPSCI 1090B", "COMPSCI 1090B", "Bayesian Statistics", "Harvard University", BAYES),
        ("h:STAT 111", "STAT 111", "Bayesian Statistics II", "Harvard University", BAYES),
        ("mit:6.1", "6.1", "Bayesian Statistics", "Massachusetts Institute of Technology", BAYES),
        ("h:CS 50", "CS 50", "Programming", "Harvard University", "Loops, functions and data structures."),
    ]
    with path.open("w", newline="") as handle:
        writer = csv.DictWriter(handle, FIELDS)
        writer.writeheader()
        for cid, code, title, school, text in rows:
            writer.writerow({"canonical_course_id": cid, "subject_catalog": code, "title": title, "school": school,
                                 "term": "2026 Fall", "description": text, "source_urls": f"https://example.edu/{code}"})
    return path


@pytest.fixture
def twin_settings(settings, twin_catalog):
    built = replace(settings, data_path=twin_catalog)
    build_index(built, HashingEmbedder())
    return built


def ids(body):
    return [(r["course_id"], r["also_listed_as"]) for r in body["results"]]


def test_baseline_search_shows_a_cross_listed_course_once(twin_settings):
    with TestClient(create_app(twin_settings, build_index=False)) as client:
        body = client.post("/api/search", json={"query": "Bayesian inference priors", "top_k": 5}).json()
    found = ids(body)
    assert len(found) == 4  # five records, one course listed twice
    twin_rows = [row for row in found if row[0] in {"h:APCOMP 209B", "h:COMPSCI 1090B"}]
    assert len(twin_rows) == 1 and twin_rows[0][1] in (["h:COMPSCI 1090B"], ["h:APCOMP 209B"])
    assert ("h:STAT 111", []) in found and ("mit:6.1", []) in found


def test_reranked_search_keeps_the_twin_the_model_prefers(twin_settings, tmp_path):
    manifest = read_manifest(twin_settings.index_dir)
    # Weight on title similarity only: the twins tie, so retrieval order breaks the tie.
    model = LinearRanker(list(BASE_FEATURES), [0.] * 5, [1.] * 5, [0., 1., 0., 0., 0.],
                         HashingEmbedder().name, "fixture-labels-v1",
                         {"course_dataset_version": manifest["dataset_version"],
                          "course_dataset_sha256": manifest["dataset_sha256"],
                          "candidate_k": 20, "min_score": twin_settings.min_score})
    settings = replace(twin_settings, ranker_path=model.save(tmp_path / "ranker"), ranker_required=True)
    with TestClient(create_app(settings, build_index=False)) as client:
        body = client.post("/api/search", json={"query": "Bayesian Statistics", "top_k": 5}).json()
        retrieval = [h.course.course_id for h in client.app.state.retriever.search("Bayesian Statistics", 20)]
    assert body["ranking_mode"] == "reranked"
    twins = {"h:APCOMP 209B", "h:COMPSCI 1090B"}
    shown = [r for r in body["results"] if r["course_id"] in twins]
    assert len(body["results"]) == 4 and len(shown) == 1
    first_twin = next(cid for cid in retrieval if cid in twins)
    assert shown[0]["course_id"] == first_twin
    assert shown[0]["also_listed_as"] == sorted(twins - {first_twin})
    assert shown[0]["ranker_score"] is not None


def test_duplicate_hits_from_retrieval_take_one_slot(built, monkeypatch):
    with TestClient(create_app(built, build_index=False)) as client:
        real = client.app.state.retriever.search("course", 20)
        doubled = [real[0], Hit(real[0].course, real[0].score, real[0].context, real[0].chunk_id), *real[1:]]
        monkeypatch.setattr(client.app.state.retriever, "search", lambda *a: doubled)
        found = [r["course_id"] for r in client.post("/api/search", json={"query": "course"}).json()["results"]]
    assert len(found) == len(set(found)) == min(5, len(real))
