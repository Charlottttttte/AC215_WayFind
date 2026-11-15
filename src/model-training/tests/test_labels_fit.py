import json

import numpy as np
import pytest

from wayfind_training.fit import fit_pairwise, preference_pairs, standardization
from wayfind_training.labels import LabeledQuery, catalog_aliases, load_split, load_splits, translate

from conftest import SPLITS, write_splits


def test_load_splits_groups_queries(splits_dir):
    splits, manifest = load_splits(splits_dir)
    assert manifest["dataset_version"] == "labels-test"
    assert [q.query_id for q in splits["train"]] == ["bayes-1", "bayes-2", "nlp-1", "nlp-2"]
    bayes = splits["train"][1]
    assert bayes.relevance == {"TEST 101": 2, "TEST 303": 1}
    assert bayes.relevant == {"TEST 101", "TEST 303"}


def write_catalog(path, rows):
    path.write_text("subject_catalog,title,description,canonical_course_id\n"
                    + "".join(f"{code},T,D,{canonical}\n" for code, canonical in rows))
    return path


def test_canonical_label_ids_are_mapped_to_retriever_ids(tmp_path):
    canonical = {name: [(qid, text, group, {f"test:{c}": g for c, g in grades.items()})
                        for qid, text, group, grades in queries] for name, queries in SPLITS.items()}
    catalog = write_catalog(tmp_path / "catalog.csv",
                            [("TEST 101", "test:TEST 101"), ("TEST 202", "test:TEST 202"), ("TEST 303", "test:TEST 303")])
    splits, _ = load_splits(write_splits(tmp_path / "splits", canonical), catalog)
    assert splits["train"][1].relevance == {"test:TEST 101": 2, "test:TEST 303": 1}


def test_catalog_code_shared_by_two_schools_preserves_canonical_labels(tmp_path):
    catalog = write_catalog(tmp_path / "catalog.csv", [("ECON 101", "brown:ECON 101"), ("ECON 101", "mit:ECON 101")])
    assert catalog_aliases(catalog) == {"brown:ECON 101": "brown:ECON 101", "mit:ECON 101": "mit:ECON 101"}
    with pytest.raises(ValueError, match="ambiguous"):
        translate([LabeledQuery('q', 'finance', 'g', {'ECON 101': 2})], catalog_aliases(catalog))


def test_legacy_labels_translate_only_unambiguous_codes(tmp_path):
    catalog = write_catalog(tmp_path / 'catalog.csv', [('ECON 101', 'brown:ECON 101')])
    query = LabeledQuery('q', 'finance', 'g', {'ECON 101': 2})
    assert translate([query], catalog_aliases(catalog))[0].relevance == {'brown:ECON 101': 2}


def test_single_school_csv_needs_no_aliases(splits_dir):
    from conftest import COURSES
    assert catalog_aliases(COURSES)["TEST 101"] == "TEST 101"
    assert load_splits(splits_dir, COURSES)[0]["train"][1].relevance == {"TEST 101": 2, "TEST 303": 1}


def test_unknown_label_in_legacy_catalog_is_rejected(tmp_path):
    from conftest import COURSES
    bad = {**SPLITS, "test": [("unknown-1", "text", "new-group", {"MISSING 999": 2})]}
    with pytest.raises(ValueError, match="Unknown or ambiguous"):
        load_splits(write_splits(tmp_path, bad), COURSES)


@pytest.mark.parametrize("grade", [True, False, 1.5, "1", None, ""])
def test_split_relevance_is_not_silently_coerced(tmp_path, grade):
    row = {"query_id": "q-1", "student_query": "text", "course_id": "A",
           "relevance": grade, "split_group_id": "g", "review_status": "provisional"}
    path = tmp_path / "split.jsonl"
    path.write_text(json.dumps(row))
    with pytest.raises(ValueError, match="relevance"):
        load_split(path)


@pytest.mark.parametrize("status", ["unjudged", "unknown", None])
def test_split_rejects_nonjudged_status_even_with_numeric_grade(tmp_path, status):
    row = {"query_id": "q-1", "student_query": "text", "course_id": "A",
           "relevance": 0, "split_group_id": "g", "review_status": status}
    path = tmp_path / "split.jsonl"
    path.write_text(json.dumps(row))
    with pytest.raises(ValueError, match="judged rows only"):
        load_split(path)


def test_reviewed_zero_is_preserved_as_explicit_negative(tmp_path):
    row = {"query_id": "q-1", "student_query": "text", "course_id": "A",
           "relevance": 0, "split_group_id": "g", "review_status": "reviewed"}
    path = tmp_path / "split.jsonl"
    path.write_text(json.dumps(row))
    query = load_split(path)[0]
    assert query.relevance == {"A": 0}
    assert query.relevant == set()


@pytest.mark.parametrize("change, message", [
    ({"relevance": 2}, "duplicate"),
    ({"course_id": "B", "split_group_id": "other"}, "inconsistent group"),
])
def test_duplicate_or_inconsistent_split_rows_fail(tmp_path, change, message):
    row = {"query_id": "q-1", "student_query": "text", "course_id": "A",
           "relevance": 1, "split_group_id": "g", "review_status": "reviewed"}
    path = tmp_path / "split.jsonl"
    path.write_text(json.dumps(row) + "\n" + json.dumps({**row, **change}))
    with pytest.raises(ValueError, match=message):
        load_split(path)


def test_alias_collision_does_not_overwrite_grade(tmp_path):
    catalog = write_catalog(tmp_path / "catalog.csv", [("ECON 101", "brown:ECON 101")])
    query = LabeledQuery("q", "text", "g", {"ECON 101": 1, "brown:ECON 101": 2})
    with pytest.raises(ValueError, match="Duplicate label aliases"):
        translate([query], catalog_aliases(catalog))


def test_empty_catalog_cannot_disable_reference_validation(tmp_path):
    catalog = write_catalog(tmp_path / "catalog.csv", [])
    with pytest.raises(ValueError, match="empty"):
        catalog_aliases(catalog)


def test_group_leak_across_splits_is_rejected(tmp_path):
    leaky = {**SPLITS, "test": SPLITS["test"] + [("bayes-9", "bayes again", "bayes", {"TEST 101": 2})]}
    with pytest.raises(ValueError, match="appears in both"):
        load_splits(write_splits(tmp_path, leaky))


@pytest.mark.parametrize("row", [
    {"relevance": 3},
    {"student_query": "different text for the same id"},
])
def test_bad_rows_are_rejected(tmp_path, row):
    base = {"query_id": "q-1", "student_query": "text", "course_id": "A", "relevance": 1,
            "split_group_id": "g", "review_status": "provisional"}
    path = tmp_path / "split.jsonl"
    path.write_text(json.dumps(base) + "\n" + json.dumps({**base, "course_id": "B", **row}) + "\n\n")
    with pytest.raises(ValueError):
        load_split(path)


def test_preference_pairs_downweight_unjudged():
    query = LabeledQuery("q", "text", "g", {"A": 2, "B": 1})
    pairs = preference_pairs(query, ["A", "B", "C"], unjudged_weight=0.25)
    assert sorted(pairs) == [(0, 1, 1.0), (0, 2, 0.25), (1, 2, 0.25)]


def test_verified_negative_has_full_weight_but_unjudged_does_not():
    query = LabeledQuery("q", "text", "g", {"A": 2, "B": 0})
    assert preference_pairs(query, ["A", "B", "C"], 0.25) == [(0, 1, 1.0), (0, 2, 0.25)]


def test_standardization_handles_constant_columns():
    mean, std = standardization(np.array([[1.0, 5.0], [3.0, 5.0]]))
    assert mean.tolist() == [2.0, 5.0]
    assert std.tolist() == [1.0, 1.0]


def test_fit_learns_the_informative_feature_and_is_deterministic():
    rng = np.random.default_rng(0)
    differences = rng.normal(size=(200, 3))
    differences[:, 0] = np.abs(differences[:, 0]) + 0.1  # feature 0 always favours the better item
    weights = np.ones(200)
    w1, stats = fit_pairwise(differences, weights, l2=0.01)
    w2, _ = fit_pairwise(differences, weights, l2=0.01)
    assert np.array_equal(w1, w2)
    assert w1[0] > abs(w1[1]) and w1[0] > abs(w1[2])
    assert stats["pair_accuracy"] == 1.0
    assert stats["iterations"] < 100


def test_fit_without_pairs_fails_loudly():
    with pytest.raises(ValueError, match="No preference pairs"):
        fit_pairwise(np.zeros((0, 2)), np.zeros(0), l2=0.1)
