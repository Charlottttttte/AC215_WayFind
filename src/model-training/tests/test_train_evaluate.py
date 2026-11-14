import base64
import io
import json

import pytest

from wayfind_retrieval.ranker import LinearRanker, Reranker
from wayfind_training import evaluate, tracking, train
from wayfind_training.evaluate import bootstrap_delta, evaluate_queries, open_workspace
from wayfind_training.labels import load_split

from conftest import COURSES

SMALL_GRID = ["--feature-sets", "base", "interaction", "--l2", "0.1", "1.0", "--unjudged-weights", "0.5"]


def run_training(splits_dir, out, *extra):
    args = train.parse_args(["--splits", str(splits_dir), "--courses", str(COURSES), "--out", str(out),
                             "--embedder", "hashing", "--min-score", "0", "--candidate-k", "4", *SMALL_GRID, *extra])
    out.mkdir(parents=True, exist_ok=True)
    return train.train(args)


def test_training_writes_reloadable_versioned_artifact(splits_dir, tmp_path):
    report = run_training(splits_dir, tmp_path / "run")
    model = LinearRanker.load(tmp_path / "run" / "model")
    assert model.model_version == report["model_version"]
    assert model.dataset_version == "labels-test"
    assert model.metadata["fit_on"] == "train+validation"
    assert model.metadata["code"]["commit"]
    assert len(report["grid_results"]) == 4
    assert report["selected"] in report["grid_results"]
    evaluation = json.loads((tmp_path / "run" / "evaluation_report.json").read_text())
    assert evaluation["split"] == "test" and evaluation["queries"] == 2
    assert set(evaluation["baseline"]) == set(evaluation["ranker"]) == {"hit@5", "mrr", "ndcg@5"}
    assert report["tracking"] == {"mode": "disabled"}


def test_training_is_reproducible(splits_dir, tmp_path):
    first = run_training(splits_dir, tmp_path / "a")
    second = run_training(splits_dir, tmp_path / "b")
    assert first["model_version"] == second["model_version"]
    assert first["test"] == second["test"]


def test_export_copies_outputs_but_not_scratch_index(splits_dir, tmp_path):
    train.main(["--splits", str(splits_dir), "--courses", str(COURSES), "--out", str(tmp_path / "run"),
                "--embedder", "hashing", *SMALL_GRID, "--export-dir", str(tmp_path / "exported")])
    assert (tmp_path / "exported" / "model" / "ranker.json").exists()
    assert (tmp_path / "exported" / "training_report.json").exists()
    assert not (tmp_path / "exported" / "index").exists()


def test_evaluate_cli_matches_training_report(splits_dir, tmp_path, capsys):
    report = run_training(splits_dir, tmp_path / "run")
    evaluate.main(["--model", str(tmp_path / "run" / "model"), "--split", str(splits_dir / "test.jsonl"),
                   "--courses", str(COURSES), "--index-dir", str(tmp_path / "run" / "index"), "--embedder", "hashing",
                   "--min-score", "0", "--candidate-k", "4", "--out", str(tmp_path / "eval.json")])
    standalone = json.loads((tmp_path / "eval.json").read_text())
    assert standalone["model_version"] == report["model_version"]
    assert standalone["ranker"] == report["test"]["ranker"]
    assert "model_version" in capsys.readouterr().out


def test_evaluation_shares_candidates_and_reports_coverage(splits_dir, tmp_path):
    workspace = open_workspace(COURSES, tmp_path / "index", "hashing", min_score=0.0)
    names = ["chunk_cos", "title_cos", "doc_cos", "lex_title", "lex_doc"]
    chunk_only = LinearRanker(names, [0.0] * 5, [1.0] * 5, [1.0, 0, 0, 0, 0], workspace.embedder.name, "v")
    queries = load_split(splits_dir / "train.jsonl")
    report = evaluate_queries(queries, workspace.serving, Reranker(chunk_only, workspace.embedder, workspace.courses), k=2, candidate_k=1)
    # The ranker can only reorder candidates, so with one candidate it equals the baseline.
    assert report["ranker"] == report["baseline"]
    assert report["delta"] == {"hit@2": 0.0, "mrr": 0.0, "ndcg@2": 0.0}
    coverage = report["label_coverage"]
    assert coverage["judged_relevant"] == 6
    assert coverage["judged_relevant_in_candidates"] <= 4
    assert all(row["ranker"] == row["baseline"] for row in report["per_query"])


def test_bootstrap_interval():
    rows = [{"group": g, "ranker_metrics": {"mrr": r}, "baseline_metrics": {"mrr": b}}
            for g, r, b in [("a", 1.0, 0.5), ("b", 1.0, 0.5), ("c", 0.5, 0.5)]]
    result = bootstrap_delta(rows, "mrr", seed=1)
    assert result["groups"] == 3
    assert 0.0 <= result["ci95"][0] <= result["ci95"][1] <= 0.5
    assert bootstrap_delta(rows, "mrr", seed=1) == result
    assert bootstrap_delta([], "mrr", seed=1) == {}


def test_tracking_mode_and_provenance(monkeypatch):
    monkeypatch.delenv("WANDB_MODE")
    monkeypatch.delenv("WANDB_API_KEY", raising=False)
    assert tracking.resolve_mode() == "offline"
    monkeypatch.setenv("WANDB_API_KEY", "x")
    assert tracking.resolve_mode() == "online"
    monkeypatch.setenv("WAYFIND_GIT_COMMIT", "abc123")
    monkeypatch.setenv("WAYFIND_GIT_DIRTY", "0")
    assert tracking.git_commit() == {"commit": "abc123", "dirty": False}


def test_secret_manager_key_is_loaded(monkeypatch):
    responses = iter([{"access_token": "token"}, {"payload": {"data": base64.b64encode(b"wandb-key\n").decode()}}])

    class Response(io.StringIO):
        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

    seen = []
    monkeypatch.setattr(tracking.urllib.request, "urlopen",
                        lambda request, timeout: seen.append(request.full_url) or Response(json.dumps(next(responses))))
    monkeypatch.delenv("WANDB_MODE")
    monkeypatch.delenv("WANDB_API_KEY", raising=False)
    monkeypatch.setenv("WANDB_API_KEY_SECRET", "projects/p/secrets/wandb/versions/latest")
    assert tracking.resolve_mode() == "online"
    assert tracking.os.environ["WANDB_API_KEY"] == "wandb-key"
    assert seen[1].endswith("projects/p/secrets/wandb/versions/latest:access")


def test_secret_failure_falls_back_to_offline(monkeypatch):
    def fail(*args, **kwargs):
        raise OSError("no metadata server")

    monkeypatch.setattr(tracking.urllib.request, "urlopen", fail)
    monkeypatch.delenv("WANDB_MODE")
    monkeypatch.delenv("WANDB_API_KEY", raising=False)
    monkeypatch.setenv("WANDB_API_KEY_SECRET", "projects/p/secrets/wandb/versions/latest")
    assert tracking.resolve_mode() == "offline"


@pytest.mark.parametrize("mode", ["offline"])
def test_offline_wandb_run_is_written(splits_dir, tmp_path, monkeypatch, mode):
    monkeypatch.setenv("WANDB_MODE", mode)
    monkeypatch.setenv("WANDB_SILENT", "true")
    report = run_training(splits_dir, tmp_path / "run")
    assert report["tracking"]["mode"] == "offline"
    assert report["tracking"]["run_id"]
    assert list((tmp_path / "run" / "wandb").glob("offline-run-*"))


def test_tracker_summary_reports_selected_model_not_last_grid_step(splits_dir, tmp_path, monkeypatch):
    logged, summary = [], {}
    monkeypatch.setattr(train.Tracker, "__init__", lambda self, *a, **k: setattr(self, "run", None) or setattr(self, "mode", "disabled"))
    monkeypatch.setattr(train.Tracker, "log", lambda self, metrics: logged.append(metrics))
    monkeypatch.setattr(train.Tracker, "summary", lambda self, metrics: summary.update(metrics))
    report = run_training(splits_dir, tmp_path / "run")
    assert all(all(key.startswith("grid/") for key in step) for step in logged)
    assert {key[len("selected/"):]: value for key, value in summary.items() if key.startswith("selected/")} == report["selected"]
    assert summary["model_version"] == report["model_version"]


def test_grouped_crossval_scores_every_pooled_query_once(splits_dir, tmp_path):
    from wayfind_training import crossval

    report_path = tmp_path / "cv.json"
    crossval.main(["--splits", str(splits_dir), "--courses", str(COURSES), "--index-dir", str(tmp_path / "index"),
                   "--embedder", "hashing", "--min-score", "0", "--candidate-k", "4", "--folds", "3",
                   "--out", str(report_path)])
    report = json.loads(report_path.read_text())
    cv = report["grouped_cv"]
    # train (4 queries) + validation (1) are pooled; test is never touched.
    assert cv["queries"] == 5 and cv["groups"] == 3
    assert sorted(r["query_id"] for r in report["per_query"]) == ["bayes-1", "bayes-2", "nlp-1", "nlp-2", "team-1"]
    assert sum(cv["per_query_ndcg"].values()) == 5
    assert report["train_in_sample"]["queries"] == 4


def test_crossval_reports_named_slices(splits_dir, tmp_path):
    from wayfind_training import crossval

    report = crossval.crossval(crossval.parse_args([
        "--splits", str(splits_dir), "--courses", str(COURSES), "--index-dir", str(tmp_path / "index"),
        "--embedder", "hashing", "--min-score", "0", "--candidate-k", "4", "--folds", "3", "--slice", "nlp", "nlp", "--slice", "second", "bayes-2"]))
    slices = report["grouped_cv"]["slices"]
    assert slices["nlp"]["queries"] == 2 and slices["nlp"]["groups"] == 1
    assert slices["not_nlp"]["queries"] == 3
    assert slices["second"]["queries"] == 1  # matched by query ID, not group
    assert crossval.parse_args(["--splits", "x"]).slice == [["finance", "finance-"]]


def test_ablation_chunk_only_reproduces_baseline_and_zeroes_dropped_weights(splits_dir, tmp_path):
    from wayfind_training import ablation

    args = ablation.parse_args(["--splits", str(splits_dir), "--courses", str(COURSES), "--index-dir", str(tmp_path / "index"),
                                "--embedder", "hashing", "--min-score", "0", "--candidate-k", "4", "--folds", "3",
                                "--l2", "0.1", "1.0", "--slice-prefix", "nlp", "--variants", "chunk_only", "no_lexical",
                                "--out", str(tmp_path / "out")])
    report = ablation.ablate(args)
    rows = {row["variant"]: row for row in report["variants"]}
    chunk = rows["chunk_only"]
    # Reordering by the baseline score alone must give the baseline back exactly.
    assert chunk["cv_delta"] == chunk["test_delta"] == chunk["finance_delta"] == 0.0
    assert set(chunk["weights"]) == {"chunk_cos"}
    assert set(rows["no_lexical"]["weights"]) == {"chunk_cos", "title_cos", "doc_cos"}
    assert report["queries"] == {"cv": 5, "finance": 2, "test": 2}


def test_training_rows_fit_with_keep_stores_zero_weights(splits_dir, tmp_path):
    workspace = open_workspace(COURSES, tmp_path / "index", "hashing", min_score=0.0)
    names = ["chunk_cos", "title_cos", "doc_cos", "lex_title", "lex_doc"]
    rows = train.TrainingRows(workspace, load_split(splits_dir / "train.jsonl"))
    model, _ = rows.fit("base", 0.1, 0.5, names, keep=["title_cos", "doc_cos"])
    assert model.feature_names == names
    assert model.weights[0] == model.weights[3] == model.weights[4] == 0.0
    assert model.weights[1] != 0.0 and model.weights[2] != 0.0
    full, _ = rows.fit("base", 0.1, 0.5, names)
    assert full.weights == rows.fit("base", 0.1, 0.5, names, keep=names)[0].weights
