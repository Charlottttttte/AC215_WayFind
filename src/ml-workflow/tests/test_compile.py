import json
import subprocess
import sys
from pathlib import Path
from pipeline import compile_request


def test_compiler_preserves_three_stage_contract(tmp_path):
    compile_request("test/pre@sha256:abc", "test/train@sha256:def", "test-bucket", "test-job",
                    "test@example.invalid", tmp_path / "nested")
    request = json.loads((tmp_path / "nested/request.json").read_text())
    tasks = request["pipelineSpec"]["root"]["dag"]["tasks"]
    assert set(tasks) == {"preprocess", "train", "evaluate"}
    assert tasks["train"]["dependentTasks"] == ["preprocess"]
    assert tasks["evaluate"]["dependentTasks"] == ["train"]
    assert all(t["cachingOptions"] == {"enableCache": False} for t in tasks.values())
    assert request["serviceAccount"] == "test@example.invalid"
    assert request["runtimeConfig"]["gcsOutputDirectory"] == "gs://test-bucket/pipeline-runs/test-job/vertex"
    executors = request["pipelineSpec"]["deploymentSpec"]["executors"]
    assert executors["exec-preprocess"]["container"]["image"] == "test/pre@sha256:abc"
    assert executors["exec-train"]["container"]["image"] == "test/train@sha256:def"


def test_compile_only_cli_needs_no_cloud_cli_or_credentials(tmp_path):
    import os
    env = {**os.environ, "PATH": "", "GOOGLE_APPLICATION_CREDENTIALS": str(tmp_path / "absent.json")}
    script = Path(__file__).resolve().parents[1] / "compile_only.py"
    result = subprocess.run([sys.executable, str(script), "--out", str(tmp_path / "out")],
                            env=env, capture_output=True, text=True)
    assert result.returncode == 0, result.stderr
    request = json.loads((tmp_path / "out/request.json").read_text())
    assert request["serviceAccount"].endswith("@example.invalid")
    assert "No cloud calls made" in result.stdout
