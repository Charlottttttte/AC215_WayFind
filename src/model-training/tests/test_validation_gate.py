"""The MS5 deployment path: validation gate -> promotion -> deploy gate.

One small training run (hashing embedder, fixture catalog) is shared by the tests; each test
copies it before changing anything. Thresholds are loosened for the 2-query fixture, and each
failure test tightens exactly one rule to show that rule alone blocks the model.
"""

import json
import shutil

import pytest

from wayfind_retrieval.ranker import LinearRanker
from wayfind_training import crossval, deploy_gate, promote, train, validate
from wayfind_training.deploy_gate import sha256

from conftest import COURSES, write_splits

LOOSE = {
    "version": "test-gate",
    "k": 5,
    "data": {"min_test_queries": 2, "min_test_groups": 2, "min_label_coverage": 0.0},
    "test_floor": {"ndcg@5": 0.0, "hit@5": 0.0, "mrr": 0.0},
    "test_max_drop_vs_baseline": {"ndcg@5": 1.0},
    "crossval_min_gain_vs_baseline": {"ndcg@5": -1.0},
    "max_drop_vs_deployed": {"ndcg@5": 1.0},
}


@pytest.fixture(scope="module")
def trained(tmp_path_factory):
    """splits + a run directory with model, training, evaluation and cross-validation reports."""
    root = tmp_path_factory.mktemp("gate")
    with pytest.MonkeyPatch.context() as env:
        env.setenv("WANDB_MODE", "disabled")
        env.setenv("WAYFIND_GIT_COMMIT", "0123456789abcdef")
        env.setenv("WAYFIND_GIT_DIRTY", "0")
        splits = write_splits(root / "splits")
        # Like the real preprocessor, record each split file's hash (the gate checks the test one).
        (splits / "split_manifest.json").write_text(json.dumps({"dataset_version": "labels-test", "output_sha256": {
            name: sha256(splits / f"{name}.jsonl") for name in ("train", "validation", "test")}}))
        run = root / "run"
        run.mkdir()
        train.train(train.parse_args(["--splits", str(splits), "--courses", str(COURSES), "--out", str(run),
                                      "--embedder", "hashing", "--min-score", "0", "--candidate-k", "4",
                                      "--feature-sets", "base", "--l2", "0.1", "--unjudged-weights", "0.5"]))
        selected = json.loads((run / "training_report.json").read_text())["selected"]
        crossval.main(["--splits", str(splits), "--courses", str(COURSES), "--index-dir", str(run / "index"),
                       "--embedder", "hashing", "--min-score", "0", "--candidate-k", "4", "--folds", "2",
                       "--feature-set", selected["feature_set"], "--l2", str(selected["l2"]),
                       "--unjudged-weight", str(selected["unjudged_weight"]), "--out", str(run / "crossval_report.json")])
    return splits, run


@pytest.fixture
def work(trained, tmp_path):
    """A private copy of the run, loose thresholds, and an empty 'repository' to promote into."""
    splits, run = trained
    shutil.copytree(run, tmp_path / "run")
    thresholds = tmp_path / "thresholds.json"
    thresholds.write_text(json.dumps(LOOSE))
    repo = tmp_path / "repo"
    deployed = repo / "src" / "model-deploy" / "artifacts" / "ranker.json"
    return {"splits": splits, "run": tmp_path / "run", "thresholds": thresholds, "deployed": deployed,
            "evidence": repo / "docs" / "ms5" / "training" / "runs", "catalog": COURSES}


def gate(work, champion=None, **overrides):
    thresholds = json.loads(work["thresholds"].read_text())
    for section, rules in overrides.items():
        thresholds[section] = {**thresholds[section], **rules} if isinstance(rules, dict) else rules
    work["thresholds"].write_text(json.dumps(thresholds))
    report = validate.validate(work["run"], work["splits"], COURSES, work["thresholds"], champion, embedder="hashing")
    (work["run"] / "validation_report.json").write_text(json.dumps(report))
    return report


def failed(report):
    return {c["name"] for c in report["checks"] if not c["passed"]}


def test_a_good_model_passes_every_check(work):
    report = gate(work)
    assert report["passed"] and not failed(report), [c for c in report["checks"] if not c["passed"]]
    kinds = {c["kind"] for c in report["checks"]}
    assert kinds == {"integrity", "data", "quality"}
    assert report["model_sha256"] == sha256(work["run"] / "model" / "ranker.json")
    assert report["metrics"]["deployed"] is None  # nothing deployed yet


@pytest.mark.parametrize("section, rules, rule", [
    ("test_floor", {"ndcg@5": 1.01}, "test_ndcg@5_floor"),
    ("test_max_drop_vs_baseline", {"ndcg@5": -0.5}, "test_ndcg@5_vs_embedding_baseline"),
    ("crossval_min_gain_vs_baseline", {"ndcg@5": 0.5}, "crossval_ndcg@5_gain"),
    ("data", {"min_test_queries": 50}, "enough_test_queries"),
    ("data", {"min_test_groups": 9}, "enough_test_groups"),
    ("data", {"min_label_coverage": 1.01}, "label_coverage"),
])
def test_each_threshold_blocks_on_its_own(work, section, rules, rule):
    report = gate(work, **{section: rules})
    assert not report["passed"]
    assert failed(report) == {rule}


def test_metric_k_must_match_the_gate(work):
    assert "metrics_use_gate_k" in failed(gate(work, k=10))


def test_uncommitted_code_cannot_pass(work):
    path = work["run"] / "model" / "ranker.json"
    model = LinearRanker.load(path)
    model.metadata["code"] = {"commit": "abc", "dirty": True}
    model.save(path.parent)
    assert failed(gate(work)) == {"code_committed"}


def test_reports_must_describe_the_model_file(work):
    (work["run"] / "evaluation_report.json").write_text(json.dumps(
        {**json.loads((work["run"] / "evaluation_report.json").read_text()), "model_version": "linear-other"}))
    assert failed(gate(work)) == {"reports_describe_this_model"}


def test_model_must_be_trained_on_the_served_catalog(work, tmp_path):
    other = tmp_path / "other.csv"
    other.write_text(COURSES.read_text() + "\n")
    report = validate.validate(work["run"], work["splits"], other, work["thresholds"], embedder="hashing")
    assert "trained_on_served_catalog" in failed(report)


def test_crossval_must_use_selected_settings(work):
    path = work["run"] / "crossval_report.json"
    data = json.loads(path.read_text())
    data["settings"]["l2"] = 123.0
    path.write_text(json.dumps(data))
    assert failed(gate(work)) == {"crossval_uses_selected_settings"}


def test_test_split_must_be_the_models_holdout(work, tmp_path):
    splits = shutil.copytree(work["splits"], tmp_path / "splits2")
    (splits / "test.jsonl").write_text((splits / "test.jsonl").read_text() + "\n")
    report = validate.validate(work["run"], splits, COURSES, work["thresholds"], embedder="hashing")
    assert failed(report) == {"test_split_is_models_holdout"}


def test_a_tampered_model_fails_to_load(work):
    path = work["run"] / "model" / "ranker.json"
    data = json.loads(path.read_text())
    data["weights"][0] += 1.0
    path.write_text(json.dumps(data))
    report = validate.validate(work["run"], work["splits"], COURSES, work["thresholds"], embedder="hashing")
    assert not report["passed"] and failed(report) == {"model_loads"}


def test_champion_is_rescored_on_the_candidates_test_split(work, tmp_path):
    champion_dir = tmp_path / "champion"
    model = LinearRanker.load(work["run"] / "model")
    model.weights = [-w for w in model.weights]  # a worse, reversed ranker
    champion = model.save(champion_dir)
    report = gate(work, champion=champion)
    deployed = report["metrics"]["deployed"]
    assert deployed["model_version"] == model.model_version and set(deployed["ranker"]) == {"hit@5", "mrr", "ndcg@5"}
    check = next(c for c in report["checks"] if c["name"] == "test_ndcg@5_vs_deployed")
    assert check["value"] == round(report["metrics"]["test"]["ranker"]["ndcg@5"] - deployed["ranker"]["ndcg@5"], 4)
    # The reversed model as candidate would lose to the trained one: swap roles and tighten the rule.
    assert gate(work, champion=work["run"] / "model" / "ranker.json")["metrics"]["deployed"]["same_file"]


def test_candidate_worse_than_deployed_is_blocked(work, tmp_path):
    good = shutil.copy(work["run"] / "model" / "ranker.json", tmp_path / "good.json")
    path = work["run"] / "model" / "ranker.json"
    model = LinearRanker.load(path)
    model.weights = [-w for w in model.weights]
    model.save(path.parent)
    for name in ("training_report.json", "evaluation_report.json"):
        data = json.loads((work["run"] / name).read_text())
        (work["run"] / name).write_text(json.dumps({**data, "model_version": model.model_version}))
    report = gate(work, champion=good, max_drop_vs_deployed={"ndcg@5": -1.0})
    assert "test_ndcg@5_vs_deployed" in failed(report)


def test_unloadable_champion_is_reported_not_fatal(work, tmp_path):
    broken = tmp_path / "broken.json"
    broken.write_text("{}")
    report = gate(work, champion=broken)
    check = next(c for c in report["checks"] if c["name"] == "test_ndcg@5_vs_deployed")
    assert check["passed"] and check["detail"].startswith("skipped")


def test_validate_cli_exit_codes(work, capsys):
    validate.main(["--run", str(work["run"]), "--splits", str(work["splits"]), "--courses", str(COURSES),
                   "--thresholds", str(work["thresholds"]), "--embedder", "hashing"])
    assert "RESULT: PASSED" in capsys.readouterr().out
    gate(work, test_floor={"mrr": 2.0})
    with pytest.raises(SystemExit) as stop:
        validate.main(["--run", str(work["run"]), "--splits", str(work["splits"]), "--courses", str(COURSES),
                       "--thresholds", str(work["thresholds"]), "--embedder", "hashing"])
    assert stop.value.code == 1
    assert json.loads((work["run"] / "validation_report.json").read_text())["passed"] is False


# --- promotion -------------------------------------------------------------------------------

def test_failed_model_cannot_be_promoted(work):
    gate(work, test_floor={"mrr": 2.0})
    with pytest.raises(promote.PromotionError, match="failed validation"):
        promote.promote(work["run"], work["splits"], "t1", work["deployed"], work["evidence"])
    assert not work["deployed"].exists()


def test_unvalidated_or_changed_model_cannot_be_promoted(work):
    with pytest.raises(promote.PromotionError, match="missing"):
        promote.promote(work["run"], work["splits"], "t1", work["deployed"], work["evidence"])
    gate(work)
    model = work["run"] / "model" / "ranker.json"
    model.write_text(model.read_text() + " ")
    with pytest.raises(promote.PromotionError, match="changed after"):
        promote.promote(work["run"], work["splits"], "t1", work["deployed"], work["evidence"])


def test_promotion_writes_model_record_and_evidence(work):
    gate(work)
    result = promote.promote(work["run"], work["splits"], "t1", work["deployed"], work["evidence"])
    assert result["action"] == "promoted" and result["reasons"] == ["no model is deployed"]
    record = json.loads(work["deployed"].with_name("validation.json").read_text())
    assert record["passed"] and record["model_sha256"] == sha256(work["deployed"])
    assert record["evidence"] == "docs/ms5/training/runs/t1"
    for name in (*promote.REPORTS, "split_manifest.json", "model/ranker.json"):
        assert (work["evidence"] / "t1" / name).is_file()
    # Same inputs again: nothing to promote, and --check agrees the deployment is current.
    assert promote.promote(work["run"], work["splits"], "t2", work["deployed"], work["evidence"])["action"] == "none"
    assert not (work["evidence"] / "t2").exists()
    assert promote.status(work["run"], work["deployed"]) == []


def test_float_noise_is_not_a_change_but_real_differences_are():
    base = {"feature_names": ["a"], "embedding_model": "m", "dataset_version": "v", "mean": [0.5], "std": [1.0],
            "weights": [0.25], "metadata": {"course_dataset_sha256": "x", "l2": 0.1}}
    noisy = json.loads(json.dumps(base))
    noisy["weights"] = [0.25 + 1e-8]
    assert promote.differences(noisy, base) == []
    moved = json.loads(json.dumps(base))
    moved["weights"] = [0.3]
    assert promote.differences(moved, base) == ["weights differ by up to 5.00e-02 (> 1e-06)"]
    new_data = json.loads(json.dumps(base))
    new_data["metadata"]["course_dataset_sha256"] = "y"
    assert promote.differences(new_data, base) == ["metadata.course_dataset_sha256: x -> y"]


def test_promote_cli_check_and_promote(work, capsys):
    gate(work)
    args = ["--run", str(work["run"]), "--splits", str(work["splits"]), "--deployed", str(work["deployed"]),
            "--evidence-root", str(work["evidence"])]
    with pytest.raises(SystemExit) as stop:
        promote.main([*args, "--check"])
    assert stop.value.code == 1  # nothing deployed yet
    promote.main([*args, "--tag", "cli"])
    promote.main([*args, "--check"])
    assert json.loads((work["run"] / "promotion.json").read_text()) == {"action": "check", "current": True, "reasons": []}
    gate(work, test_floor={"mrr": 2.0})
    with pytest.raises(SystemExit) as stop:
        promote.main(args)
    assert stop.value.code == 1
    assert "PROMOTION REFUSED" in capsys.readouterr().err


# --- deploy gate -----------------------------------------------------------------------------

@pytest.fixture
def shipped(work):
    gate(work)
    promote.promote(work["run"], work["splits"], "t1", work["deployed"], work["evidence"])
    return {"model": work["deployed"], "record": work["deployed"].with_name("validation.json"),
            "thresholds": work["thresholds"], "catalog": COURSES}


def test_deploy_gate_accepts_a_promoted_model(shipped, capsys):
    assert deploy_gate.verify(**shipped) == []
    deploy_gate.main([f"--{key}={value}" for key, value in shipped.items()])
    assert capsys.readouterr().out.startswith("OK: linear-")


def test_deploy_gate_blocks_a_swapped_model(shipped):
    model = LinearRanker.load(shipped["model"])
    model.weights = [w * 2 for w in model.weights]
    model.save(shipped["model"].parent)
    problems = deploy_gate.verify(**shipped)
    assert any("not the file that was validated" in p for p in problems)
    assert any("record is for" in p for p in problems)


def test_deploy_gate_blocks_a_failed_or_edited_record(shipped):
    record = json.loads(shipped["record"].read_text())
    record["checks"][0]["passed"] = False
    record["passed"] = False
    shipped["record"].write_text(json.dumps(record))
    problems = deploy_gate.verify(**shipped)
    assert "the validation record does not say passed" in problems
    assert any("failed or missing checks" in p for p in problems)


def test_deploy_gate_blocks_changed_thresholds_and_catalog(shipped, tmp_path):
    shipped["thresholds"].write_text(shipped["thresholds"].read_text() + " ")
    other = tmp_path / "catalog.csv"
    other.write_text("changed")
    problems = deploy_gate.verify(**{**shipped, "catalog": other})
    assert any("validation_thresholds.json changed" in p for p in problems)
    assert any("retrain and promote" in p for p in problems)


def test_deploy_gate_blocks_missing_record_and_files(shipped, capsys):
    shipped["record"].unlink()
    assert "never validated" in deploy_gate.verify(**shipped)[0]
    with pytest.raises(SystemExit):
        deploy_gate.main([f"--{key}={value}" for key, value in shipped.items()])
    assert "DEPLOY BLOCKED" in capsys.readouterr().err
    assert deploy_gate.verify(**{**shipped, "catalog": shipped["catalog"].with_name("absent.csv")})[0].startswith("missing")
    shipped["record"].write_text("{not json")
    assert deploy_gate.verify(**shipped)[0].startswith("unreadable JSON")


def test_committed_thresholds_are_well_formed():
    thresholds = json.loads(deploy_gate.THRESHOLDS.read_text())
    assert set(LOOSE) <= set(thresholds)
    for section in ("data", "test_floor", "test_max_drop_vs_baseline", "crossval_min_gain_vs_baseline",
                    "max_drop_vs_deployed"):
        assert section in thresholds["notes"], f"{section} needs a documented reason"
