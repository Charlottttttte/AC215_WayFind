from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from wayfind_retrieval.degree import PlanRequest, PlannedCourse, VERSION, validate_plan


def course(code, **kwargs):
    return PlannedCourse(course_id=f"harvard:{code}", credits=4, **kwargs)


def outcomes(courses):
    result = validate_plan(PlanRequest(courses=courses))
    return result, {r.rule_id: r for r in result.rules}


def core_plan():
    return [course(c) for c in ["APCOMP 209A", "APCOMP 209B", "STAT 111", "APCOMP 215", "APCOMP 221", "APCOMP 297R"]]


def test_known_named_categories_are_satisfied_but_plan_is_incomplete():
    result, checks = outcomes(core_plan())
    assert all(checks[k].status == "satisfied" for k in ["core_choices", "computing", "ethics", "research"])
    assert checks["declared_credit_total"].status == "violated"
    assert checks["elective_allocation"].status == "unknown"
    assert checks["grades"].status == "unknown"
    assert result.status == "violated"


def test_stats_alternatives_cannot_fill_three_core_options():
    _, checks = outcomes([course(c) for c in ["STAT 111", "STAT 139", "STAT 211"]])
    assert checks["core_choices"].status == "violated"


def test_crosslist_does_not_double_count_credits_or_core():
    _, checks = outcomes([course("APCOMP 209A"), course("COMPSCI 1090A")])
    assert checks["no_double_counting"].status == "violated"
    assert checks["declared_credit_total"].detail.startswith("4 declared")
    assert checks["core_choices"].status == "violated"


def test_other_school_same_code_cannot_satisfy_harvard_core():
    _, checks = outcomes([PlannedCourse(course_id="brown:APCOMP 221", credits=4)])
    assert checks["ethics"].status == "violated"
    assert checks["course_eligibility"].status == "unknown"


def test_unknown_eligibility_is_not_approved_by_credit_total():
    courses = core_plan() + [PlannedCourse(course_id=f"mit:15.{n}", credits=4) for n in range(100, 106)]
    result, checks = outcomes(courses)
    assert checks["declared_credit_total"].status == "satisfied"
    assert checks["course_eligibility"].status == "unknown"
    assert result.status == "unknown"


@pytest.mark.parametrize("code", ["COMPSCI 50", "COMPSCI 300", "COMPSCI 3000"])
def test_excluded_levels(code):
    _, checks = outcomes([course(code)])
    assert checks["course_eligibility"].status == "violated"


def test_failed_grade_cannot_fill_ethics_slot():
    _, checks = outcomes([course("APCOMP 221", status="completed", grading_basis="letter", grade_points=1.0)])
    assert checks["ethics"].status == "violated"
    assert checks["grades"].status == "violated"


def test_unknown_credit_is_not_assumed_to_be_four():
    _, checks = outcomes([PlannedCourse(course_id="harvard:APCOMP 221")])
    assert checks["ethics"].status == "unknown"
    assert checks["declared_credit_total"].status == "unknown"


def test_half_course_does_not_fill_full_named_slot():
    _, checks = outcomes([PlannedCourse(course_id="harvard:APCOMP 221", credits=2)])
    assert checks["ethics"].status == "violated"


def test_completed_gpa_and_individual_grade_are_separate():
    _, checks = outcomes([course("APCOMP 221", status="completed", grading_basis="letter", grade_points=2.5)])
    assert checks["course_eligibility"].status == "satisfied"
    assert checks["grades"].status == "violated"


def test_lower_level_limit():
    _, checks = outcomes([course(f"STAT {n}") for n in range(110, 117)])
    assert checks["lower_level_limit"].status == "violated"


@pytest.fixture
def client(settings, monkeypatch):
    import wayfind_retrieval.api as api
    monkeypatch.setattr(api, "Retriever", lambda *args: SimpleNamespace(dataset_version="fixture"))
    with TestClient(api.create_app(settings, build_index=False)) as session:
        yield session


def test_api_is_integrated_and_returns_version_and_request_id(client):
    response = client.post("/api/plan/validate", json={"courses": []}, headers={"X-Request-ID": "plan-check-1"})
    assert response.status_code == 200
    assert response.json()["status"] == "violated"
    assert response.json()["rules_version"] == VERSION
    assert response.headers["X-Request-ID"] == "plan-check-1"
    assert client.get("/api/plan/rules").json()["version"] == VERSION
    assert "/api/plan/validate" in client.get("/api/openapi.json").json()["paths"]


@pytest.mark.parametrize("payload", [
    {"track": "thesis", "courses": []},
    {"rules_version": "old", "courses": []},
    {"courses": [{"course_id": "APCOMP 221"}]},
    {"courses": [{"course_id": "harvard:APCOMP 221", "credits": -4}]},
    {"courses": [{"course_id": "harvard:APCOMP 221", "grade_points": 4}]},
    {"courses": [], "verified_approvals": ["trust me"]},
])
def test_unsupported_or_invalid_input_is_422(client, payload):
    assert client.post("/api/plan/validate", json=payload).status_code == 422
