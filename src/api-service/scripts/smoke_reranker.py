"""Check a local/deployed search API and save credential-free evidence.

Trained-model acceptance requires an explicit expected version. A deliberate
--allow-baseline run is reported as embedding-only, never trained-model evidence.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import subprocess
from urllib.error import HTTPError, URLError
from urllib.parse import urlparse
from urllib.request import HTTPRedirectHandler, Request, build_opener
import uuid

QUERY = "Interests: I want to learn Bayesian models and statistical inference.\nCareer goal: PhD / research"


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        # Do not forward a Cloud Run bearer token to a redirected destination.
        return None


def check(url: str, *, expected_ranker_version: str | None = None, allow_baseline: bool = False,
          expected_dataset_version: str | None = None, expected_artifact_sha256: str | None = None,
          token: str | None = None, query: str = QUERY) -> dict:
    report = {"recorded_at_utc": datetime.now(timezone.utc).isoformat(), "url": url,
              "verification": "embedding_only" if allow_baseline else "ranked_api",
              "expected_ranker_version": expected_ranker_version, "success": False}

    def require(condition, message):
        if not condition:
            raise ValueError(message)

    def request(path, payload=None, request_id=None):
        headers = {"Content-Type": "application/json"}
        if token:
            headers["Authorization"] = "Bearer " + token
        if request_id:
            headers["X-Request-ID"] = request_id
        req = Request(url.rstrip("/") + path, headers=headers,
                      data=json.dumps(payload).encode() if payload is not None else None)
        try:
            response = build_opener(NoRedirect()).open(req, timeout=120)
        except HTTPError as exc:
            response = exc
        with response:
            raw = response.read(2_000_001)
            require(len(raw) <= 2_000_000, "Response exceeded the evidence limit")
            try:
                body = json.loads(raw)
            except (ValueError, UnicodeDecodeError):
                body = None
            return response.code, body, response.headers.get("X-Request-ID")

    try:
        parsed = urlparse(url)
        require(parsed.scheme == "https" or (parsed.scheme == "http" and parsed.hostname in {"localhost", "127.0.0.1", "::1"}),
                "Use HTTPS for deployed services, or HTTP on loopback for local testing")
        require(not parsed.username and not parsed.password and not parsed.query and not parsed.fragment,
                "The service URL must not contain credentials, query parameters, or fragments")
        require(bool(expected_ranker_version) != allow_baseline, "Choose an expected ranker version or explicitly allow the baseline")
        status, health, _ = request("/api/status")
        report["health_status"] = status
        if status != 200:
            raise ValueError(f"Health returned HTTP {status}; check service readiness and invoker authentication")
        report["health"] = health
        require(isinstance(health, dict) and health.get("status") == "ok", "Service is not healthy")
        require(health.get("embedding_model") == "all-MiniLM-L6-v2 (onnx)", "Expected real MiniLM rather than a test embedder")
        if expected_dataset_version:
            require(health.get("dataset_version") == expected_dataset_version, "Unexpected dataset version")
        if not allow_baseline:
            require(health.get("ranker_status") == "ready", "Configured ranker is not ready")
            require(health.get("ranker_version") == expected_ranker_version, "Unexpected ranker version")
            require(bool(re.fullmatch(r"[0-9a-f]{64}", health.get("ranker_artifact_sha256", ""))), "Missing ranker artifact digest")
        if expected_artifact_sha256:
            require(health.get("ranker_artifact_sha256") == expected_artifact_sha256, "Unexpected ranker artifact digest")
        request_id = "ms3-smoke-" + uuid.uuid4().hex
        payload = {"query": query, "top_k": 3}
        status, body, returned_id = request("/api/search", payload, request_id)
        report.update(request_id=request_id, response_request_id=returned_id, search_status=status, request=payload)
        require(status == 200 and isinstance(body, dict), "Search did not return a successful JSON response")
        report["response"] = body
        rows = body.get("results")
        require(isinstance(rows, list) and 0 < len(rows) <= 3, "Search did not honor top_k or returned no courses")
        require(body.get("dataset_version") == health.get("dataset_version"), "Dataset changed between health and search")
        require(body.get("embedding_model") == health.get("embedding_model"), "Embedding model versions disagree")
        if not allow_baseline:
            require(returned_id == request_id, "Request ID was not preserved for log correlation")
            require(body.get("ranking_mode") == "reranked", "Endpoint did not use the reranked path")
            require(body.get("model_version") == expected_ranker_version, "Unexpected model_version")
            for key in ["ranker_version", "ranker_artifact_sha256", "ranker_training_data_version"]:
                require(body.get(key) == health.get(key) and bool(body.get(key)), f"Missing or inconsistent {key}")
        for course in rows:
            require(isinstance(course, dict) and bool(course.get("course_id")) and bool(course.get("title")), "Missing course identity")
            require(bool(course.get("context")), "Missing retrieved context")
            links = course.get("source_urls")
            require(isinstance(links, list) and bool(links), "Missing course sources")
            require(all(isinstance(link, str) and urlparse(link).scheme in {"http", "https"} for link in links), "Invalid source URL")
            if not allow_baseline:
                score = course.get("ranker_score")
                import math
                require(type(score) in {int, float} and math.isfinite(score), "Missing or invalid ranker score")
        invalid_status, _, _ = request("/api/search", {"query": " "})
        report["invalid_input_status"] = invalid_status
        require(invalid_status == 422, "Direct API did not reject blank input with 422")
        report["success"] = True
    except (ValueError, TypeError) as exc:
        report["error"] = str(exc)
    except (URLError, TimeoutError, OSError):
        report["error"] = "Could not reach service; check URL, access, network, and logs"
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", required=True)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--expected-ranker-version")
    mode.add_argument("--allow-baseline", action="store_true")
    parser.add_argument("--expected-dataset-version")
    parser.add_argument("--expected-artifact-sha256")
    parser.add_argument("--query", default=QUERY)
    parser.add_argument("--authenticated", action="store_true", help="Use the active gcloud identity; never save its token")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    token = None
    if args.authenticated:
        try:
            token = subprocess.run(["gcloud", "auth", "print-identity-token"], check=True,
                                   capture_output=True, text=True).stdout.strip()
        except (OSError, subprocess.CalledProcessError):
            parser.error("Could not obtain identity token. Install/sign in to gcloud with an account granted Cloud Run invoker access.")
    report = check(args.url, expected_ranker_version=args.expected_ranker_version,
                   allow_baseline=args.allow_baseline, expected_dataset_version=args.expected_dataset_version,
                   expected_artifact_sha256=args.expected_artifact_sha256, token=token, query=args.query)
    text = json.dumps(report, indent=2, allow_nan=False) + "\n"
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(text, encoding="utf-8")
    print(text)
    raise SystemExit(0 if report["success"] else 1)


if __name__ == "__main__":
    main()
