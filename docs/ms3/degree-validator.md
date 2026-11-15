# Partial degree-plan validator

Endpoints: `GET /api/plan/rules`, `POST /api/plan/validate`.
Rules: `harvard-ds-sm-nonthesis-2026-11-14-v1`, packaged inside
`wayfind_retrieval/degree_rules.json` so both existing Docker builds include them.
Source: https://seas.harvard.edu/masters-data-science/degree-requirements
Retrieved November 14, 2026. Program-advisor review and cohort applicability are
pending. This is a source-transcribed engineering prototype, not academic approval.

## Supported behavior

The validator checks the submitted combination, not a generated plan. It checks
declared credit totals, known named categories, duplicate IDs and source-listed
equivalences, explicit grade/level exclusions, and the known lower-level limit.
Core options are counted as distinct groups: several statistics alternatives do
not satisfy several core options. Explicit failed or pass/fail courses cannot fill
named categories. Unknown credits do not become four credits automatically.

`satisfied` is local to a particular check. `declared_credit_total` includes
self-reported planned credits and is NOT an approved-credit total. The overall
status is `violated` when a checked requirement fails, otherwise `unknown` while
approvals, elective allocation or policy applicability remain unresolved. This
version intentionally cannot certify an entire degree. An incomplete plan is
valid API input: HTTP 200 contains its gaps; HTTP 422 means malformed/unsupported
input, not an academically incomplete plan.

Only canonical school-qualified IDs are accepted. The Harvard named-course map
comes from the requirement page, not from model scores or keyword inference.
Unlisted courses (including MIT/Brown entries) remain unknown, even if present
in the retrieval catalog. A Harvard prefix is a self-reported school identity;
Extension courses must not be misrepresented as FAS courses. Caller-provided
approval overrides are deliberately not supported. No user grades are logged.

Each course is a claim that it should count toward the degree. Do not submit an
entire transcript with unrelated courses; only the proposed counted set. Grades
are self-reported GPA points on a 0–4 scale, not letter strings. Planned courses
cannot carry an actual grade. Course status and eligibility are separate: a planned
core course can fill a proposed category while final grades remain unknown.

## Try it

Against an already-running local API in PowerShell:

```powershell
$body = @{
  program = 'harvard-ds-sm'
  track = 'non_thesis'
  rules_version = 'harvard-ds-sm-nonthesis-2026-11-14-v1'
  courses = @(
    @{course_id='harvard:APCOMP 209A'; credits=4; status='planned'; grading_basis='letter'},
    @{course_id='harvard:APCOMP 209B'; credits=4; status='planned'; grading_basis='letter'},
    @{course_id='harvard:STAT 111'; credits=4; status='planned'; grading_basis='letter'},
    @{course_id='harvard:APCOMP 215'; credits=4; status='planned'; grading_basis='letter'},
    @{course_id='harvard:APCOMP 221'; credits=4; status='planned'; grading_basis='letter'},
    @{course_id='harvard:APCOMP 297R'; credits=4; status='planned'; grading_basis='letter'}
  )
} | ConvertTo-Json -Depth 5
Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8000/api/plan/validate `
  -ContentType 'application/json' -Body $body | ConvertTo-Json -Depth 8
```

Expected: the named core/computing/ethics/research checks are satisfied, declared
credits are insufficient (24), grades/electives/applicability are unknown, and
overall status is violated. No retrieval or reranking occurs in this endpoint.
The existing application still initializes its retrieval services at startup.

Offline verification (real application router and middleware, stubbed retriever):

```powershell
cd src/api-service
uv run pytest tests/test_degree.py tests/test_request_validation.py -q
```

These tests do not require Docker, embeddings, or cloud access. Coverage includes
category counting, cross-list deduplication, school identity, unknown eligibility,
grades, missing/half credits, level exclusions and HTTP schema/version validation.
They do not demonstrate fresh deployed behavior or program-advisor approval.

## Remaining scope

No shortlist UI, automatic course selection, semester scheduling, prerequisites,
thesis route, waiver processing, transfer approvals or audited elective mapping.
The next step is to review course/category eligibility and policy applicability
with the program advisor, then implement distinct elective-slot assignment so the
same course is not counted twice. Rule changes require a new version and tests.
Automatic planning should call this validator independently on its output.

## Recorded cloud deployment

PR #35 records source `34c5ac0` deployed as `wayfind-api-00006-cqb`, ready with
100% traffic. The authenticated Cloud Run API serves `GET /api/plan/rules` and
`POST /api/plan/validate`. Saved [rules](runs/20261115-013605-5e590f/degree-rules.json)
and [one-course response](runs/20261115-013605-5e590f/degree-validation.json)
confirm overall `violated`, ethics `satisfied`, and elective allocation `unknown`.
This confirms deployed behavior for that example, not complete policy coverage
or advisor approval. The existing v0.2 search model was reused without retraining.
