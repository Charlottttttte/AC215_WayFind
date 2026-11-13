"""Verify the course-template routes retain the search contract."""
from fastapi.testclient import TestClient

from wayfind_retrieval.api import create_app


def test_prefixed_routes_and_legacy_search_agree(settings):
    with TestClient(create_app(settings)) as client:
        assert client.get("/healthz").json()["status"] == "ok"
        assert client.get("/api/status").json() == client.get("/health").json()
        payload = {"query": "bayesian inference", "top_k": 2}
        preferred = client.post("/api/search", json=payload)
        assert preferred.status_code == 200
        assert preferred.json() == client.post("/search", json=payload).json()
        schema = client.get("/api/openapi.json").json()
        assert "/api/search" in schema["paths"]
        assert "/search" not in schema["paths"]
        assert client.get("/api/docs").status_code == 200
