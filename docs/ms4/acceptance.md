# MS4 product acceptance

Owner: Ming. Baseline: `2238fa794ca0820e21d06b00de5cca24efd52ebb`.
These scenarios define acceptance for implemented course discovery. They map to
existing executable tests, not a newly claimed user study or fresh manual run.

## Acceptance scenarios

| ID | Action and expected outcome | Executable evidence |
| --- | --- | --- |
| A1 Discovery | Enter `financial econometrics and time series` with synthetic preview off. Obtain sourced real-model cards with school-qualified IDs and model/data identity; inspect a source and save a course. Do not require a fixed first-ranked course. | [Live browser test](../../src/frontend-app/tests/e2e/live.spec.mjs), [live result](evidence/api-frontend/live-search.json) |
| A2 Context | Enter optional background/completed-course text but leave context disabled: only interests are sent. Enable context: the chosen fields are included. Completed courses are context, not exclusions. | [Journey tests](../../src/frontend-app/tests/e2e/journey.spec.mjs): profile submission and interests-only default |
| A3 Busy/empty | Submit while the fixture server delays: show loading and block duplicate submission. After a successful search, run the fixture empty case: old cards clear, edit focuses input, shortlist remains. | Journey tests: loading; empty result |
| A4 Failure/retry | Save a course; trigger the fixture's one-time upstream failure; edit the form; retry. Show safe error/request ID, resend the original payload and retain saved courses. | Journey tests: upstream failure; [proxy tests](../../src/frontend-app/tests/test_proxy.py) |
| A5 Identity/lifetime | Save same-code courses from different schools, search again, remove one, then refresh. School identities and original sources stay distinct; refresh clears the session. | Journey tests: course identity and original evidence |
| A6 Approval evidence | Inspect a real card and its saved copy: approval remains unknown. Synthetic or mocked approvals are visibly qualified and never certify the degree. Historical syllabus is not a promise of a future offering. | Journey tests: unverified approval, synthetic approvals, verified-format mocks; [metadata tests](../../src/frontend-app/tests/metadata.test.mjs) |
| A7 Duplicates | Search a fixture containing cross-listed twins. Show one representative and preserve other numbers; retain different-school and different-title courses separately. | [Duplicate unit/API tests](../../src/api-service/tests/test_duplicates.py) |
| A8 Invalid/model failure | Blank interests do not call the API. Unsupported payloads return 422; malformed results or model errors remain visible failures without sample fallback. | Journey tests: blank interests, malformed/model mock responses, proxy validation; [inference guard tests](../../src/api-service/tests/test_inference_guards.py) |
| A9 Partial validator | Submit a proposed incomplete counted-course set directly to `/api/plan/validate`. Return named gaps and explicit unknowns; do not interpret HTTP 200 as a valid degree or claim the shortlist runs this check. | [Degree tests](../../src/api-service/tests/test_degree.py), [MS3 example](../ms3/degree-validator.md) |
| A10 Reproducible startup | From the repository root, run `docker compose -f src/docker-compose.yml up -d --build`. Initialization jobs exit successfully; API/frontend become healthy; real browser search succeeds. | [CI Compose job](../../.github/workflows/ms4.yml), [successful baseline run](https://github.com/Charlottttttte/AC215_WayFind/actions/runs/47037790344) |

## How to reproduce and interpret results

Follow [frontend/API testing](frontend-api-testing.md) for exact commands and
[model testing](model-testing.md) for the separate real-model regression suite.
Fixture failure/empty queries only exist in the test helper: do not use those
queries to claim real catalog behavior. Two browser scenarios mock responses.
The real-model browser test is separate and uses the committed catalog/artifact.

The [integration record](evidence/api-frontend/validation.json) reports 203 backend
tests, 95.96% API/backend line coverage, 28 frontend unit tests, 8 proxy tests,
13 fixture browser journeys and one real-model browser test. Its tests were
captured from an uncommitted integration tree identified by file hashes; it is
not a fresh test of this documentation change. The later baseline main CI run
linked above independently passed all six jobs on the committed baseline.

Acceptance does not imply academic approval, improved ranking quality, load
capacity, persistent accounts, automatic planning or verified future offerings.
Advisor review and real-student evaluation remain uncompleted evidence items.
