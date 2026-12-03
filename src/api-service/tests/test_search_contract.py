"""HTTP validation is strict, correlated, and never echoes private profile text."""
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from wayfind_retrieval.api import create_app


@pytest.fixture
def contract_client(settings, monkeypatch):
    def unexpected(*args, **kwargs):
        pytest.fail("Invalid requests must not run retrieval")

    monkeypatch.setattr("wayfind_retrieval.api.Retriever", lambda *args: SimpleNamespace(
        search=unexpected, dataset_version="synthetic-contract-fixture-v1"))
    with TestClient(create_app(settings, build_index=False)) as client:
        yield client


@pytest.mark.parametrize("payload", [
    {"query": " "}, {"query": 123}, {"query": True}, {"query": "valid", "top_k": True},
    {"query": "valid", "top_k": "5"}, {"query": "valid", "top_k": 0}, {"query": "valid", "top_k": 21},
    {"query": "valid", "approval_status": "approved"}, {"query": "valid", "url": "https://example.edu"}, [], None,
])
def test_contract_rejects_unsupported_shapes_before_retrieval(contract_client, payload):
    response = contract_client.post("/api/search", json=payload, headers={"X-Request-ID": "ms4-invalid-01"})
    assert response.status_code == 422
    assert response.headers["X-Request-ID"] == "ms4-invalid-01"
    assert response.json()["code"] == "INVALID_REQUEST"
    assert all(set(item) == {"type", "loc", "msg"} for item in response.json()["detail"])


def test_oversized_profile_is_not_echoed_in_validation_response(contract_client):
    private_profile = "private-background-" * 250
    response = contract_client.post("/api/search", json={"query": private_profile})
    assert response.status_code == 422
    assert "private-background" not in response.text


def test_malformed_json_is_correlated_and_rejected(contract_client):
    response = contract_client.post("/api/search", content='{"query":', headers={"Content-Type": "application/json"})
    assert response.status_code == 422
    assert response.headers["X-Request-ID"]
