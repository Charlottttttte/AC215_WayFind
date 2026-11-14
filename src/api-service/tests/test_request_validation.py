"""Exercise real HTTP validation/middleware without a vector-store dependency."""
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from wayfind_retrieval.api import create_app


@pytest.fixture
def client(settings, monkeypatch):
    import wayfind_retrieval.api as api

    def unexpected(*args, **kwargs):
        pytest.fail("Invalid input must not reach the retriever")

    retriever = SimpleNamespace(search=unexpected, dataset_version="test-validation")
    monkeypatch.setattr(api, "Retriever", lambda *args: retriever)
    with TestClient(create_app(settings, build_index=False)) as session:
        yield session


def test_invalid_input_keeps_request_id_and_never_calls_retrieval(client, monkeypatch):
    def unexpected(*args, **kwargs):
        pytest.fail("Invalid input must be rejected before retrieval")

    monkeypatch.setattr(client.app.state.retriever, "search", unexpected)
    response = client.post("/api/search", json={"query": "   ", "top_k": 5},
                           headers={"X-Request-ID": "ming-invalid-input-01"})
    assert response.status_code == 422
    assert response.headers["X-Request-ID"] == "ming-invalid-input-01"
    assert any(error["loc"] == ["body", "query"] for error in response.json()["detail"])


@pytest.mark.parametrize("supplied", ["invalid id!", "x" * 65])
def test_invalid_request_id_is_replaced_on_validation_failure(client, supplied):
    response = client.post("/api/search", json={"query": ""}, headers={"X-Request-ID": supplied})
    assert response.status_code == 422
    generated = response.headers["X-Request-ID"]
    assert len(generated) == 32
    assert all(character in "0123456789abcdef" for character in generated)

