"""Match a successful trained-model smoke response to Cloud Logging events."""
import argparse
import json
from pathlib import Path


def verify(smoke, records):
    if not smoke.get("success") or smoke.get("verification") != "ranked_api":
        raise ValueError("A successful trained-model smoke report is required")
    response = smoke["response"]
    for record in records:
        payload = record.get("jsonPayload", {})
        if not isinstance(payload, dict):
            continue
        if payload.get("event") != "search":
            message = payload.get("message") or record.get("textPayload", "")
            try:
                payload = json.loads(message[message.index("{"):])
            except (ValueError, TypeError, AttributeError):
                continue
        if not isinstance(payload, dict) or payload.get("event") != "search":
            continue
        if (payload.get("request_id") == smoke["request_id"]
                and payload.get("dataset_version") == response["dataset_version"]
                and payload.get("model_version") == response["model_version"]
                and payload.get("ranker_artifact_sha256") == response["ranker_artifact_sha256"]
                and payload.get("results") == [row["course_id"] for row in response["results"]]):
            return {"success": True, "request_id": smoke["request_id"],
                    "model_version": response["model_version"],
                    "dataset_version": response["dataset_version"],
                    "ranker_artifact_sha256": response["ranker_artifact_sha256"],
                    "result_ids": payload["results"], "latency_ms": payload.get("latency_ms"),
                    "cloud_revision": record.get("resource", {}).get("labels", {}).get("revision_name")}
    raise ValueError("No search log matches the smoke request, model, data, artifact and course IDs")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--smoke", type=Path, required=True)
    parser.add_argument("--logs", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    result = verify(json.loads(args.smoke.read_text()), json.loads(args.logs.read_text()))
    args.output.write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result))
