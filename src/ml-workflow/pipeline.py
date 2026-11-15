"""Compile the three WayFind steps into a Vertex AI Pipeline job request."""
import argparse
import json
from pathlib import Path

from kfp import compiler, dsl


def make_pipeline(preprocess_image, training_image, root):
    courses = f"{root}/inputs/catalog.csv"
    splits = f"{root}/splits"
    model_run = f"{root}/trained"

    @dsl.container_component
    def preprocess():
        return dsl.ContainerSpec(
            image=preprocess_image, command=["python", "/app/preprocess.py"],
            args=["--labels", f"{root}/inputs/labels.csv", "--courses", courses,
                  "--out", splits, "--dataset-version", "ms3-labels-v0.2"],
        )

    @dsl.container_component
    def train():
        return dsl.ContainerSpec(
            image=training_image, command=["/app/.venv/bin/python", "-m", "wayfind_training.train"],
            args=["--splits", splits, "--courses", courses, "--out", "/tmp/train",
                  "--export-dir", model_run],
        )

    @dsl.container_component
    def evaluate():
        return dsl.ContainerSpec(
            image=training_image, command=["/app/.venv/bin/python", "-m", "wayfind_training.evaluate"],
            args=["--model", f"{model_run}/model", "--split", f"{splits}/test.jsonl",
                  "--courses", courses, "--index-dir", "/tmp/eval-index",
                  "--out", f"{root}/evaluation_report.json"],
        )

    @dsl.pipeline(name="wayfind-ms3")
    def workflow():
        prepared = preprocess()
        trained = train().after(prepared).set_memory_limit("16Gi").set_cpu_limit("4")
        evaluate().after(trained).set_memory_limit("16Gi").set_cpu_limit("4")

    return workflow


def compile_request(preprocess_image, training_image, bucket, job, service_account, out):
    prefix = f"{bucket}/pipeline-runs/{job}"
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    template = out / "pipeline.json"
    workflow = make_pipeline(preprocess_image, training_image, f"/gcs/{prefix}")
    compiler.Compiler().compile(workflow, str(template))
    spec = json.loads(template.read_text())
    for task in spec["root"]["dag"]["tasks"].values():
        task["cachingOptions"] = {"enableCache": False}
    request = {"displayName": job, "pipelineSpec": spec, "serviceAccount": service_account,
               "runtimeConfig": {"gcsOutputDirectory": f"gs://{prefix}/vertex"}}
    (out / "request.json").write_text(json.dumps(request, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    for name in ("preprocess-image", "training-image", "bucket", "job", "service-account", "out"):
        parser.add_argument(f"--{name}", required=True)
    args = parser.parse_args()
    compile_request(args.preprocess_image, args.training_image, args.bucket, args.job, args.service_account, args.out)
