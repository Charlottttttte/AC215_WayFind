"""The fixed-example regression check: its logic offline, and the real model on demand.

The real check needs the MiniLM model (79 MB) and a 505-course index build, so it is marked
``regression`` and excluded from the default run. Run it with ``uv run pytest -m regression``.
"""
import copy
import hashlib
import json
from dataclasses import replace

import pytest

from wayfind_retrieval import regression
from wayfind_retrieval.index import read_manifest
from wayfind_retrieval.ranker import BASE_FEATURES, LinearRanker
from wayfind_retrieval.search import Retriever
from wayfind_retrieval.serving_ranker import load_serving_ranker


def split_file(tmp_path):
    rows = [("q1", "Bayesian inference", "TEST 101", 2), ("q1", "Bayesian inference", "TEST 202", 0),
            ("q2", "language models", "TEST 202", 1), ("q2", "language models", "TEST 303", 1)]
    path = tmp_path / "test.jsonl"
    path.write_text("".join(json.dumps({"query_id": q, "student_query": text, "course_id": c, "relevance": rel,
                                        "split_group_id": f"group-{q}"}) + "\n" for q, text, c, rel in rows))
    return path


def test_freeze_keeps_relevant_labels_and_the_split_hash(tmp_path):
    path = split_file(tmp_path)
    fixed = regression.freeze(path)
    assert fixed["split_sha256"] == hashlib.sha256(path.read_bytes()).hexdigest()
    assert fixed["queries"] == [
        {"id": "q1", "query": "Bayesian inference", "group": "group-q1", "relevant": ["TEST 101"]},
        {"id": "q2", "query": "language models", "group": "group-q2", "relevant": ["TEST 202", "TEST 303"]}]


@pytest.fixture
def offline(built, tmp_path):
    fixed = regression.freeze(split_file(tmp_path))
    manifest = read_manifest(built.index_dir)
    model = LinearRanker(list(BASE_FEATURES), [0.] * 5, [1.] * 5, [1., 0., 0., 0., 0.], "hashing-256",
                         "fixture-labels-v1",
                         {"course_dataset_version": manifest["dataset_version"],
                          "course_dataset_sha256": manifest["dataset_sha256"], "candidate_k": 20,
                          "min_score": built.min_score, "split_files_sha256": {"test": fixed["split_sha256"]}})
    settings = replace(built, ranker_path=model.save(tmp_path / "ranker"))
    retriever = Retriever(settings.index_dir, regression.make_embedder("hashing"), settings.min_score)
    return fixed, settings, retriever, load_serving_ranker(settings.ranker_path, retriever, candidates=20)


def test_run_reports_model_eval_and_served_metrics(offline):
    fixed, *serving = offline
    report = regression.run(fixed, *serving)
    assert report["queries"] == 2 and report["label_dataset_version"] == "fixture-labels-v1"
    # All weight on chunk_cos: the model reproduces retrieval order exactly.
    assert report["model_eval"]["ranker"] == report["model_eval"]["baseline"]
    for row in report["per_query"]:
        assert len(row["served"]) <= regression.K and len(set(row["served"])) == len(row["served"])


def test_by_group_splits_queries_by_scenario_and_averages_ndcg():
    def row(group, base, rank, served):
        return {"group": group, "baseline_metrics": {"ndcg@5": base}, "ranker_metrics": {"ndcg@5": rank},
                "served_metrics": {"ndcg@5": served}}
    rows = [row("b-group", 1.0, 0.5, 0.5), row("a-group", 0.2, 0.4, 0.6), row("a-group", 0.4, 0.8, 1.0)]
    assert regression.by_group(rows) == {
        "a-group": {"queries": 2, "baseline": 0.3, "ranker": 0.6, "served": 0.8},
        "b-group": {"queries": 1, "baseline": 1.0, "ranker": 0.5, "served": 0.5}}
    assert list(regression.by_group(rows)) == ["a-group", "b-group"]


def test_run_reports_every_query_in_exactly_one_group(offline):
    report = regression.run(*offline)
    assert sum(g["queries"] for g in report["by_group"].values()) == report["queries"]


def test_run_refuses_queries_that_are_not_the_models_held_out_split(offline):
    fixed, *serving = offline
    with pytest.raises(ValueError, match="held-out"):
        regression.run({**fixed, "split_sha256": "0" * 64}, *serving)


@pytest.fixture
def passing(offline):
    """A report and a baseline recorded from that same report: no regression by construction."""
    report = regression.run(*offline)
    return report, {**{k: report[k] for k in regression.VERSION_KEYS}, "queries": report["queries"],
                    "training_report": copy.deepcopy(report["model_eval"]), "served": dict(report["served"])}


def test_identical_run_passes(passing):
    report, baseline = passing
    assert regression.compare(report, baseline) == []


@pytest.mark.parametrize("change,expected", [
    (lambda r: r.update(model_version="linear-other"), "model_version changed"),
    (lambda r: r.update(course_dataset_version="catalog-new"), "course_dataset_version changed"),
    (lambda r: r["model_eval"]["ranker"].update({"ndcg@5": r["model_eval"]["ranker"]["ndcg@5"] - .01}),
     "does not reproduce training"),
    (lambda r: r["served"].update({"ndcg@5": r["served"]["ndcg@5"] - .02}), "served ndcg@5 dropped"),
    (lambda r: r["served"].update({"hit@5": r["served"]["hit@5"] - .6}), "served hit@5 dropped"),
])
def test_regressions_and_version_changes_fail(passing, change, expected):
    report, baseline = passing
    report = copy.deepcopy(report)
    change(report)
    assert any(expected in problem for problem in regression.compare(report, baseline))


def test_small_float_noise_is_tolerated(passing):
    report, baseline = passing
    report = copy.deepcopy(report)
    report["served"]["ndcg@5"] -= regression.NDCG_TOLERANCE / 2
    assert regression.compare(report, baseline) == []


@pytest.mark.regression
def test_deployed_model_on_held_out_queries_has_not_regressed():
    """Real MiniLM, real catalog, the deployed ranker artifact, 22 held-out test queries."""
    report = regression.run(json.loads(regression.QUERIES.read_text()), *regression.open_serving())
    problems = regression.compare(report, json.loads(regression.BASELINE.read_text()))
    assert problems == [], "\n".join(problems)


def test_command_line_freeze_record_run_and_failure_exit(offline, tmp_path, monkeypatch, capsys):
    fixed, *serving = offline
    queries, baseline, trained = tmp_path / "q.json", tmp_path / "b.json", tmp_path / "trained.json"
    monkeypatch.setattr(regression, "QUERIES", queries)
    monkeypatch.setattr(regression, "BASELINE", baseline)
    monkeypatch.setattr(regression, "REPO_DIR", tmp_path)
    monkeypatch.setattr(regression, "open_serving", lambda: serving)

    regression.main(["freeze", "--split", str(split_file(tmp_path)), "--out", str(queries)])
    assert json.loads(queries.read_text()) == fixed
    trained.write_text(json.dumps(regression.run(fixed, *serving)["model_eval"]))
    regression.main(["record", "--training-report", str(trained)])
    assert json.loads(baseline.read_text())["training_report"]["path"] == "trained.json"

    with pytest.raises(SystemExit) as passed:
        regression.main(["run", "--out", str(tmp_path / "report.json")])
    assert passed.value.code == 0 and (tmp_path / "report.json").exists()

    recorded = json.loads(baseline.read_text())
    recorded["served"]["ndcg@5"] += 0.5  # pretend the recorded quality was much higher
    baseline.write_text(json.dumps(recorded))
    with pytest.raises(SystemExit) as failed:
        regression.main(["run"])
    assert failed.value.code == 1 and "REGRESSION: served ndcg@5 dropped" in capsys.readouterr().err
