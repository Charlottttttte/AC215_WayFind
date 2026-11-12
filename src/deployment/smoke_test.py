"""Verify live retrieval, versions, sources and invalid-input handling; stdlib only."""
import argparse
import json
from pathlib import Path
import subprocess
from urllib.error import HTTPError
from urllib.request import Request, urlopen


def check(url, token=None):
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = "Bearer " + token

    def request(path, payload=None):
        req = Request(url.rstrip("/") + path,
                      data=None if payload is None else json.dumps(payload).encode(), headers=headers)
        try:
            with urlopen(req, timeout=120) as response:
                return response.status, json.load(response)
        except HTTPError as error:
            return error.code, json.load(error)

    status, health = request("/health")
    if status != 200 or health.get("status") != "ok" or health.get("courses", 0) < 1:
        raise RuntimeError(f"Health check failed: {status} {health}")
    if health.get("embedding_model") != "all-MiniLM-L6-v2 (onnx)":
        raise RuntimeError("Expected real MiniLM, not the hashing test embedder")
    payload = {"query": "machine learning and statistical inference", "top_k": 3}
    status, result = request("/search", payload)
    if status != 200 or not 0 < len(result.get("results", [])) <= 3:
        raise RuntimeError(f"Search failed: {status} {result}")
    if result.get("dataset_version") != health.get("dataset_version") or result.get("embedding_model") != health.get("embedding_model"):
        raise RuntimeError("Health and search versions disagree")
    for course in result["results"]:
        if not course.get("course_id") or not course.get("source_urls"):
            raise RuntimeError("Course result has no ID or sources")
    status, _ = request("/search", {"query": " "})
    if status != 422:
        raise RuntimeError(f"Invalid input was not rejected: {status}")
    return {"url": url, "health": health, "request": payload, "response": result, "invalid_input_status": status}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", required=True)
    parser.add_argument("--authenticated", action="store_true")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    token = subprocess.check_output(["gcloud", "auth", "print-identity-token"], text=True).strip() if args.authenticated else None
    evidence = check(args.url, token)
    text = json.dumps(evidence, indent=2) + "\n"
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(text)
    print(text)


if __name__ == "__main__":
    main()
