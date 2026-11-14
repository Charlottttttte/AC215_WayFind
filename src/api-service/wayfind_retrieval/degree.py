"""Deterministic, partial non-thesis plan checks. No model or catalog inference."""
import json
import re
from pathlib import Path
from typing import Literal

from fastapi import APIRouter
from pydantic import BaseModel, ConfigDict, Field, model_validator

RULES = json.loads(Path(__file__).with_name("degree_rules.json").read_text(encoding="utf-8"))
VERSION = RULES["version"]
router = APIRouter(prefix="/api/plan", tags=["Degree planning (partial validator)"])


class PlannedCourse(BaseModel):
    model_config = ConfigDict(extra="forbid")
    course_id: str = Field(pattern=r"^[a-z][a-z0-9_-]*:[A-Z0-9][A-Z0-9 ._-]*[A-Z0-9]$", max_length=100)
    credits: float | None = Field(default=None, gt=0, le=32, strict=True, allow_inf_nan=False)
    status: Literal["planned", "completed"] = "planned"
    grade_points: float | None = Field(default=None, ge=0, le=4, strict=True, allow_inf_nan=False)
    grading_basis: Literal["letter", "pass_fail", "unknown"] = "unknown"

    @model_validator(mode="after")
    def actual_grades_only(self):
        if self.grade_points is not None and (self.status != "completed" or self.grading_basis != "letter"):
            raise ValueError("grade_points requires a completed, letter-graded course")
        return self


class PlanRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    program: Literal["harvard-ds-sm"] = "harvard-ds-sm"
    track: Literal["non_thesis"] = "non_thesis"
    rules_version: Literal[VERSION] = VERSION
    courses: list[PlannedCourse] = Field(max_length=60)


class RuleResult(BaseModel):
    rule_id: str
    status: Literal["satisfied", "violated", "unknown"]
    detail: str
    course_ids: list[str] = Field(default_factory=list)
    source: str = RULES["source"]


class PlanResponse(BaseModel):
    rules_version: str = VERSION
    status: Literal["satisfied", "violated", "unknown"]
    scope: str = "Partial non-thesis plan check; not degree approval"
    rules: list[RuleResult]
    limitations: list[str] = RULES["limitations"]


def validate_plan(plan: PlanRequest) -> PlanResponse:
    results = []

    def add(key, status, detail, ids=()):
        results.append(RuleResult(rule_id=key, status=status, detail=detail, course_ids=list(ids)))

    equivalents = {f"harvard:{code}": f"harvard:{group[0]}"
                   for group in RULES["equivalence_groups"] for code in group}
    seen, courses, duplicates = set(), [], []
    for course in plan.courses:
        identity = equivalents.get(course.course_id, course.course_id)
        if identity in seen:
            duplicates.append(course.course_id)
        else:
            courses.append(course)
            seen.add(identity)
    add("no_double_counting", "violated" if duplicates else "satisfied",
        "Repeated IDs and source-listed equivalent courses count only once.", duplicates)

    # Named source courses are known only for category matching, not transcript approval.
    known_codes = set(sum(RULES["core_choices"].values(), [])) | set(RULES["computing"] + RULES["ethics"] + RULES["research"])
    known_ids = {f"harvard:{code}" for code in known_codes}
    invalid, unknown, usable, lower = [], [], [], 0.0
    for course in courses:
        school, code = course.course_id.split(":", 1)
        match = re.search(r"\b(\d+)", code)
        level = int(match.group(1)) if match else None
        forbidden_level = school == "harvard" and level is not None and (level < 100 or 300 <= level < 400 or 3000 <= level < 4000)
        if forbidden_level or course.grading_basis == "pass_fail" or (course.grade_points is not None and course.grade_points < RULES["minimum_course_grade"]):
            invalid.append(course.course_id)
            continue
        if course.course_id not in known_ids:
            unknown.append(course.course_id)
        usable.append(course)
        if school == "harvard" and level is not None and (100 <= level < 200 or 1000 <= level < 2000):
            lower += (course.credits or 0) / 4
    add("course_eligibility", "violated" if invalid else "unknown" if unknown else "satisfied",
        "Checks explicit level/grade exclusions; unlisted courses require eligibility review. School prefixes must identify the actual school; harvard does not include Extension.", invalid + unknown)
    declared = sum(c.credits or 0 for c in courses)
    add("declared_credit_total", "unknown" if any(c.credits is None for c in courses) else "satisfied" if declared >= RULES["minimum_credits"] else "violated",
        f"{declared:g} declared credits after deduplication; target 48. This is not an approved-credit total.")
    add("lower_level_limit", "violated" if lower > RULES["maximum_lower_level_equivalents"] else "unknown" if unknown or any(c.credits is None for c in usable) else "satisfied",
        f"Known Harvard lower-level course equivalents: {lower:g}; maximum 6. MIT level and unreviewed courses remain unresolved.")
    independent = [c.course_id for c in courses if c.course_id == "harvard:APCOMP 299R"]
    add("independent_study", "unknown" if independent else "satisfied",
        "At most one independent-study semester; repeated course IDs are rejected and term/approval review is required.", independent)

    # Require a full course-equivalent for these named slots; uncertain credit
    # values cannot silently satisfy a four-credit requirement.
    full = {c.course_id for c in usable if c.credits is not None and c.credits >= 4}
    uncertain = {c.course_id for c in usable if c.credits is None}
    choices = RULES["core_choices"]
    matched = [name for name, codes in choices.items() if full & {f"harvard:{x}" for x in codes}]
    possible = [name for name, codes in choices.items() if (full | uncertain) & {f"harvard:{x}" for x in codes}]
    required = RULES["core_choices_required"]
    add("core_choices", "satisfied" if len(matched) >= required else "unknown" if len(possible) >= required else "violated",
        f"{len(matched)} of 3 required distinct core options matched: {', '.join(matched) or 'none'}. Multiple statistics options count as one core option.")
    for name in ("computing", "ethics", "research"):
        allowed = {f"harvard:{x}" for x in RULES[name]}
        add(name, "satisfied" if full & allowed else "unknown" if uncertain & allowed else "violated",
            "Requires one full source-listed course; substitutions/waivers are not evaluated.", sorted((full | uncertain) & allowed))
    add("elective_allocation", "unknown",
        "Requires separate CS and statistics electives plus four additional electives. No advisor-reviewed elective mapping exists; category assignment and no-double-counting need review.", unknown)
    grades_known = bool(courses) and all(c.status == "completed" and c.grading_basis == "letter" and c.grade_points is not None and c.credits is not None for c in courses)
    if grades_known:
        gpa = sum(c.grade_points * c.credits for c in courses) / declared
        add("grades", "satisfied" if gpa >= RULES["minimum_gpa"] and all(c.grade_points >= 2 for c in courses) else "violated",
            f"Self-reported credit-weighted GPA {gpa:.3f}; minimum GPA 3.0 and individual grade 2.0. Official transcript review required.")
    else:
        add("grades", "violated" if any(c.grading_basis == "pass_fail" or (c.grade_points is not None and c.grade_points < 2) for c in courses) else "unknown",
            "Planned courses and missing grades cannot establish completed letter-grade requirements.")
    add("policy_applicability", "unknown", "Program-advisor review of cohort rules, approvals and official records is pending.")
    status = "violated" if any(r.status == "violated" for r in results) else "unknown" if any(r.status == "unknown" for r in results) else "satisfied"
    return PlanResponse(status=status, rules=results)


@router.get("/rules")
def rules():
    return RULES


@router.post("/validate", response_model=PlanResponse)
def validate(body: PlanRequest):
    return validate_plan(body)
