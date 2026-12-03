# MS4 frontend/API testing

Owner: Akshaya. These checks exercise profile input, real local HTTP boundaries,
course metadata and browser states. They complement Shravya's model tests and
John's data tests. Tavish integrated these commands/report artifacts in [the MS4 workflow](../../.github/workflows/ms4.yml).

## Setup

Python 3.12, uv, Node 24, and npm are required for the
host test workflow. Runtime app startup needs only Docker.

From the repository root:

```sh
cd src/api-service
uv sync --frozen --python 3.12
cd ../frontend-app
npm ci
npx playwright install --with-deps chromium  # Linux CI; on macOS use install chromium
```

The browser helper uses `../api-service/.venv/bin/python`. If necessary, set
`WAYFIND_E2E_PYTHON` to an interpreter with the locked API dependencies installed.
No keys, Google login or approval-list credentials are needed.

For the recorded macOS run, Python dependencies and the frontend test checkout
were staged under `/tmp` with the same lockfiles because workspace package reads
became slow. The final source hashes record the byte-identical staged inputs.
CI can use the normal checkout paths above; this is a host-filesystem workaround,
not an application fallback or an additional startup requirement.

## Commands and reports

From `src/api-service`:

```sh
uv run --frozen pytest --cov=wayfind_retrieval --cov=api \
  --cov-report=term-missing --cov-report=xml --cov-fail-under=50
```

This runs 203 tests; the separately marked real-model regression remains excluded
as documented in [model testing](model-testing.md). Current backend coverage is
95.96%, above the required 50%. CI should retain `coverage.xml` and pytest output.
New tests cover metadata surviving CSV/index/API, unknown/conflicting decisions,
offering-scoped syllabi, old-index invalidation, invalid types/extra fields and
validation responses that omit profile input.

From `src/frontend-app`:

```sh
npm run lint          # Actual ESLint rules, including source and JS browser tests
npm run check         # Additional JS syntax checks
npm test              # 28 Node unit tests
npm run test:proxy    # 8 standard-library real HTTP proxy tests
npm run test:e2e      # 13 Chromium journeys; starts and stops its own test services
```

The fixture suite starts the real FastAPI app with Chroma and an offline hashing
embedder at 127.0.0.1:18765. The real frontend/proxy runs at 127.0.0.1:18080.
Temporary catalogs/indexes are isolated and removed when the helper exits.
Do not run another server on those two ports. No preview fallback is involved.

All course/approval examples in this server are synthetic. Its controlled delayed,
empty and one-time failure queries exist **only in the test helper**, never in
application routes or production images. Two cases explicitly mock HTTP responses
to exercise verified-format decision display and malformed/model failures.
Those cases test UI behavior and are not real approval/retrieval evidence.

| Browser scenario | Boundary covered |
| --- | --- |
| Contextual profile to cards and opened source | Browser, proxy, FastAPI, index and evidence links |
| Interests-only default | Optional profile context is not silently included |
| Loading and double-submit prevention | Busy state, disabled action, recovery |
| Empty response after a prior success | Old cards clear; shortlist survives; edit focuses input |
| Failed request and retry | Safe error/request ID, original payload and saved courses retained |
| Same code at two schools; another search; refresh | Identity, source provenance, save/remove and session lifetime |
| Unknown approval and historical syllabus | Missing data and advisor confirmation stay explicit |
| Fixture approvals and syllabus/alias inspection | Simulated decisions never look like real approvals |
| Approved/not-approved response shapes (mock) | Evidence labels never imply a complete approved degree plan |
| Whitespace interests | Local validation, no API call, stale cards clear |
| Model failure and malformed result (mocks) | Visible failure; no synthetic fallback |
| Invalid proxy fields | 422 and request-ID correlation before forwarding |
| Narrow viewport | Usable layout and no horizontal overflow |

Playwright writes `playwright-report/`, `test-results/e2e-results.xml`, failure
screenshots and traces. Upload these in CI even if a check fails. Reports and
caches are ignored by Git. Inspect a trace with `npx playwright show-trace <path>`.
Fixture and live runs use the same report paths, so archive a run's reports before
starting another run if both are needed.

Python lint for the changed API/frontend surface is reproducible with:

```sh
uvx ruff check --isolated --select E4,E7,E9,F \
  src/api-service/wayfind_retrieval \
  src/api-service/tests/test_course_metadata.py \
  src/api-service/tests/test_search_contract.py \
  src/frontend-app/server.py src/frontend-app/tests/test_proxy.py \
  src/frontend-app/tests/e2e/serve_api.py
```

Run that command from the repository root. Tavish can retain/extend the shared
lint policy; this records the explicit essential error/unused-code rules checked
for this integration. The recorded verification command checks the changed files.

## Real-model local browser demonstration

Start the actual local Compose application, then from `src/frontend-app`:

```sh
E2E_APP_URL=http://127.0.0.1:8080 npm run test:e2e:live
# Optional short viewing pauses and slower actions for a presentation recording:
RECORD_DEMO=1 E2E_APP_URL=http://127.0.0.1:8080 npm run test:e2e:live
```

This test uses the current real catalog, MiniLM/Chroma and pinned native JSON
ranker. It requires no test fixture server. It compares the response with the
committed artifact's model/dataset identities, confirms nonempty sourced cards,
saves a course, and records screenshots, video, response evidence and a trace.
The retained December 2 demo uses 8094 instead of 8080 to isolate it from old work.
The check expects unknown approval for the current catalog; update that assertion
intentionally when authoritative decisions are supplied.

## CI integration and evidence limits

The merged [workflow](../../.github/workflows/ms4.yml) runs API, data, training,
regression, frontend and Compose jobs on pushes, pull requests and manual dispatch.
The frontend job executes lint, unit/proxy and fixture browser checks; Compose
builds the actual containers and executes the separate real-model browser test.
Reports are retained as `ms4-api`, `ms4-data`, `ms4-training`, `ms4-regression`,
`ms4-frontend` and `ms4-compose` artifacts, including on failed jobs.
See [CI](ci.md) for the successful baseline run and exact-commit qualification.

Local/CI success does not establish scalability or academic recommendation quality.
Ming's [acceptance scenarios](acceptance.md) map product requirements to the tests;
the [submission guide](submission.md) records final publication steps.
