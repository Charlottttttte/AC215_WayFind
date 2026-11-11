from dataclasses import replace
from fastapi.testclient import TestClient
import pytest
from wayfind_retrieval.cloud import create_cloud_app
from wayfind_retrieval.index import read_manifest


def test_cloud_requires_existing_index(settings):
    with pytest.raises(RuntimeError, match="Packaged index"):
        create_cloud_app(settings)
    assert not settings.index_dir.exists()


def test_cloud_rejects_stale_index_without_rebuilding(built, tmp_path):
    before = read_manifest(built.index_dir)
    changed = tmp_path / "changed.csv"
    changed.write_text(built.data_path.read_text().replace("Bayesian", "Frequentist"))
    with pytest.raises(RuntimeError, match="Packaged index"):
        create_cloud_app(replace(built, data_path=changed))
    assert read_manifest(built.index_dir) == before


def test_cloud_search_reuses_packaged_index(built, monkeypatch):
    before = read_manifest(built.index_dir)
    def forbidden(*args, **kwargs):
        raise AssertionError("Must not build at cloud startup")
    monkeypatch.setattr("wayfind_retrieval.api.ensure_index", forbidden)
    with TestClient(create_cloud_app(built)) as client:
        assert client.get("/health").status_code == 200
        response = client.post("/search", json={"query": "bayesian inference", "top_k": 2})
        assert response.status_code == 200
        assert response.json()["results"][0]["course_id"] == "TEST 101"
    assert read_manifest(built.index_dir) == before
