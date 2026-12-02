"""Institution identity regressions and the committed catalog/model handoff."""
import csv
import json
from dataclasses import replace
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from wayfind_retrieval.api import create_app
from wayfind_retrieval.chunking import chunk_course
from wayfind_retrieval.data import file_sha256, load_dataset
from wayfind_retrieval.index import ACTIVE, MANIFEST, is_current
from wayfind_retrieval.ranker import document_text

ROOT = Path(__file__).resolve().parents[3]


@pytest.fixture
def institution_catalog(tmp_path):
    path = tmp_path / 'catalog.csv'
    fields = ['canonical_course_id', 'canonical_offering_id', 'subject_catalog', 'course_id',
              'course_id_type', 'title', 'school', 'term', 'description', 'source_urls']
    rows = [dict(canonical_course_id=f'{school}:ECON 101', canonical_offering_id=f'{school}:ECON 101|{term}',
                 subject_catalog='ECON 101', course_id='ECON 101', course_id_type='institution_catalog_code',
                 title='Financial Econometrics', school=name, term=term,
                 description='Finance and econometrics: estimation of financial time series.',
                 source_urls=f'https://{school}.edu/econ101')
            for school, name, term in [('brown', 'Brown University', 'Fall'),
                                      ('brown', 'Brown University', 'Spring'),
                                      ('mit', 'Massachusetts Institute of Technology', 'Fall')]]
    with path.open('w', newline='') as handle:
        writer = csv.DictWriter(handle, fields)
        writer.writeheader()
        writer.writerows(rows)
    return path


def test_same_code_at_two_schools_stays_distinct_and_offerings_merge(institution_catalog):
    courses = {c.course_id: c for c in load_dataset(institution_catalog).courses}
    assert set(courses) == {'brown:ECON 101', 'mit:ECON 101'}
    brown = courses['brown:ECON 101']
    assert brown.terms == ['Fall', 'Spring']
    assert brown.offering_ids == ['brown:ECON 101|Fall', 'brown:ECON 101|Spring']
    assert brown.school == 'Brown University'
    assert brown.source_course_id == brown.subject_catalog == 'ECON 101'
    assert brown.harvard_course_id == ''
    assert courses['mit:ECON 101'].source_urls == ['https://mit.edu/econ101']


def test_legacy_ambiguous_school_identity_fails_instead_of_merging(institution_catalog):
    text = institution_catalog.read_text().replace('brown:ECON 101,', ',').replace('mit:ECON 101,', ',')
    institution_catalog.write_text(text)
    with pytest.raises(ValueError, match='Ambiguous course identity'):
        load_dataset(institution_catalog)


def test_identity_change_keeps_v02_embedding_and_ranker_text_unchanged(institution_catalog):
    course = load_dataset(institution_catalog).courses[0]
    legacy = replace(course, course_id=course.subject_catalog, subject_catalog='', canonical_course_id='')
    assert [c.embedding_text for c in chunk_course(course)] == [c.embedding_text for c in chunk_course(legacy)]
    assert document_text(course) == document_text(legacy)
    assert chunk_course(course)[0].chunk_id != chunk_course(legacy)[0].chunk_id


def test_economics_search_returns_school_identity_and_sources(institution_catalog, settings, embedder, monkeypatch):
    monkeypatch.setattr('wayfind_retrieval.api.make_embedder', lambda _: embedder)
    with TestClient(create_app(replace(settings, data_path=institution_catalog))) as client:
        response = client.post('/api/search', json={'query': 'finance or econometrics', 'top_k': 5})
        assert response.status_code == 200
        rows = response.json()['results']
        assert {row['course_id'] for row in rows} == {'brown:ECON 101', 'mit:ECON 101'}
        for row in rows:
            assert row['course_id'] == row['canonical_course_id']
            assert row['subject_catalog'] == 'ECON 101'
            assert row['school']
            assert row['offering_ids']
            assert row['context'] and row['source_urls']
            assert row['harvard_course_id'] == ''


def test_pre_identity_index_must_be_rebuilt(built, embedder):
    path = built.index_dir / ACTIVE / MANIFEST
    manifest = json.loads(path.read_text())
    manifest.pop('course_schema_version')
    path.write_text(json.dumps(manifest))
    assert not is_current(built, embedder)


def test_committed_expanded_catalog_matches_native_model_and_has_economics():
    path = ROOT / 'data/ms4-course-dataset/catalog.csv'
    dataset = load_dataset(path)
    artifact = json.loads((ROOT / 'src/model-deploy/artifacts/ranker.json').read_text())
    assert artifact['metadata']['course_dataset_sha256'] == file_sha256(path)
    assert artifact['metadata']['course_dataset_version'] == dataset.version
    assert artifact['dataset_version'] == 'ms3-labels-v0.2'
    assert len(dataset.courses) == 505
    assert len({c.course_id for c in dataset.courses}) == 505
    assert {c.school for c in dataset.courses} == {
        'Brown University', 'Harvard University', 'Massachusetts Institute of Technology'}
    assert all(c.course_id == c.canonical_course_id and c.subject_catalog for c in dataset.courses)
    assert any('econometrics' in c.title.lower() for c in dataset.courses)
    assert any('finance' in c.title.lower() for c in dataset.courses)
