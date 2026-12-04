# WayFind — Group 29 · AC215

WayFind helps Data Science master's students discover courses, inspect supporting
sources and keep a session shortlist for an advising conversation. This README
covers the **MS4 implementation**. The original course-and-mentor roadmap proposal
was called Waypoint; automatic planning and mentor recommendations remain future scope.

## Start the local application

Requirements: Git and a running Docker Desktop/Engine with Docker Compose.
The first build needs network access for dependencies and the embedding model.
No cloud login, API key or mandatory `.env` editing is needed for the default app.
From the repository root:

```sh
docker compose -f src/docker-compose.yml up -d --build
```

- Frontend: <http://127.0.0.1:8080> — use live search.
- Backend readiness and model identity: <http://127.0.0.1:8000/api/status>.
- Interactive API documentation: <http://127.0.0.1:8000/api/docs>.
- Frontend health: <http://127.0.0.1:8080/health>.

The collector validates/stages the committed catalog; the processor builds or
reuses the index. These one-shot containers exit successfully before the API and
frontend become ready. Initial model initialization may take several minutes.

```sh
docker compose -f src/docker-compose.yml ps -a
docker compose -f src/docker-compose.yml logs --no-color
docker compose -f src/docker-compose.yml down
```

`down` retains the data/index volumes. This startup path stages a versioned
snapshot; it does not scrape fresh courses or retrain the model.

Enter `financial econometrics and time series`, inspect a source and save a course.
The shortlist survives another search but clears on page refresh. Optional
background, direction and completed courses can be included as query context;
completed courses are not automatically excluded from recommendations.

For a direct proxy request in Bash:

```sh
curl -fsS http://127.0.0.1:8080/api/search \
  -H 'Content-Type: application/json' \
  -d '{"query":"financial econometrics and time series","top_k":5}'
```

## MS4 design and delivery

- [Application design](docs/ms4/application-design.md): Group 29 solution and
  technical architecture diagrams, historical wireframe, current UI, data flow,
  runtime sequence, API summary and code organization.
- [Acceptance scenarios](docs/ms4/acceptance.md): ten scenarios mapped to executable tests.
- [Submission guide](docs/ms4/submission.md): requirement/evidence map, reproduction
  and final submission steps.
- [API/frontend integration](docs/ms4/api-frontend-integration.md),
  [API contract](src/frontend-app/API_CONTRACT.md) and
  [inference architecture](docs/ms4/inference-architecture.md).
- [Recorded local demo](docs/ms4/screenshots/local-api-demo.webm) and
  [integration verification](docs/ms4/evidence/api-frontend/validation.json).

![MS4 course recommendations](docs/ms4/screenshots/local-recommendations.png)

## Implemented behavior and scope

The browser submits to a Python same-origin proxy, which forwards to FastAPI.
Frozen MiniLM embeddings and embedded Chroma retrieve up to 20 candidate courses;
a startup-loaded linear ranker orders them. The API validates the output and
merges same-school/title/description catalog twins while preserving other course
numbers. Cards and saved courses retain institution, source passages, approval
uncertainty, verified aliases and offering-scoped syllabus evidence.

Loading, empty, error and retry states are explicit. A configured model failure
returns 503 rather than silently replacing trained results with baseline or
sample recommendations. The UI preserves saved courses during search failures.

`GET /api/plan/rules` and `POST /api/plan/validate` provide a separate partial
Harvard Data Science SM non-thesis combination checker. It checks the submitted
course set; it does not generate a plan or run automatically on the shortlist.
See [validator scope and examples](docs/ms3/degree-validator.md).

Current boundaries:

- All real catalog approval states remain unknown pending authoritative decisions.
  Recommendations, aliases and historical syllabi are not degree approval.
- No three-semester solver, prerequisite/schedule enforcement, locked-course
  replanning, faculty matching or LLM query rewriting is implemented.
- No student account/database is used. The shortlist is browser memory only;
  service logs omit raw query text and grades.
- The complete student UI/API flow is local. The separately deployed cloud backend
  is authenticated; public full-app hosting, Kubernetes scaling and deploy-on-merge
  are not established by this milestone.

## Data and model identity

| Component | Current committed value |
| --- | --- |
| Serving catalog | `data/ms4-course-dataset/catalog.csv` |
| Catalog version | `ms4-sha256-fb5ee6d6b8a8bf4f` |
| Catalog size | 527 offering rows, 505 canonical courses, 541 indexed chunks |
| Serving model | `src/model-deploy/artifacts/ranker.json` |
| Model version | `linear-ms3-labels-v0.2-ddf24139ee` |
| Embeddings | `all-MiniLM-L6-v2 (onnx)` |
| Training labels | `ms3-labels-v0.2`, provisional LLM judgments |

The MS4 model was retrained locally on the enriched catalog, with W&B disabled
and unchanged labels, splits and features. Held-out NDCG@5 remains **0.6081 for
the ranker versus 0.6376 for the embedding baseline**; this is not a demonstrated
held-out quality improvement. See the [MS4 training comparison and reproduction](docs/ms4/training/runs/20261202-64b9027/README.md).

MS3 Vertex AI and W&B runs remain historical evidence, not a claim that the MS4
retrain ran in the cloud. New training/workflow runs do not automatically replace
the pinned serving artifact or deploy the API.

## Testing and continuous integration

[WayFind MS4](.github/workflows/ms4.yml) runs on pushes, pull requests and manual
dispatch. Its six jobs cover API, data, training, real-model regression, frontend,
and a clean Docker Compose build with real browser search. ESLint and scoped
Ruff checks run with frontend tests. The API job enforces **50% line coverage**
across `api` and `wayfind_retrieval`; coverage and test/browser/startup reports
are uploaded as CI artifacts, including on failed jobs.

[Run 47232913835](https://github.com/Charlottttttte/AC215_WayFind/actions/runs/47232913835)
passed all six jobs on commit `40141b4`. Its backend log records **203 passed,
1 separately marked regression deselected, and 95.96% coverage**. The regression
job runs that excluded real-model check separately. The same run passed 13 fixture
browser journeys, 8 proxy tests and one real-model browser test. These results
identify that tested commit; inspect the final submission commit's own Actions
run before submitting its SHA.

Manual commands, tools and test limitations:

- [Frontend/API testing](docs/ms4/frontend-api-testing.md).
- [Model and retrieval testing](docs/ms4/model-testing.md).
- [CI jobs, reports and recorded baseline](docs/ms4/ci.md).

Synthetic fixture approvals and mocked error responses test behavior, not real
academic eligibility. Coverage and regression stability do not establish student
satisfaction, recommendation quality or performance under load.

## Recorded cloud backend and optional ML tooling

The [MS4 cloud record](docs/ms4/evidence/cloud-run/README.md) documents authenticated
Cloud Run revision `wayfind-api-00007-xmk`, serving the MS4 catalog and model above,
with a search response and matching Cloud Logging evidence. Backend URL:
<https://wayfind-api-ploiejf4oq-uc.a.run.app>. Unauthenticated access is not the
student demo path; use the local application for the full UI flow.

[Deployment instructions](src/deployment/README.md) cover authorized Cloud Run
build/deploy and smoke tests. [Training instructions](src/model-training/README.md)
cover local/Vertex runs and tracking; [workflow instructions](src/ml-workflow/README.md)
cover preprocessing → training → evaluation. Cloud operations can incur costs.
The optional Docker workflow submission wrapper remains separately qualified in
its README; historical cloud runs do not verify that wrapper.

The degree endpoints have retained MS3 revision `00006` evidence in the
[validator guide](docs/ms3/degree-validator.md). The MS4 search smoke is not a fresh
cloud check of every degree endpoint. No new cloud probe is claimed here.

## Repository organization

| Path | Responsibility |
| --- | --- |
| `src/docker-compose.yml` | Canonical local startup; root Compose is a compatibility wrapper |
| `src/frontend-app/` | HTML/JS UI, Python proxy, browser tests and frontend container |
| `src/api-service/` | FastAPI, shared retrieval/ranking, partial validator and backend tests |
| `src/data-collector/` | Snapshot validation/staging and optional collection tooling |
| `src/data-processor/` | Indexing container, label preprocessing and MS4 data quality checks |
| `src/model-training/`, `src/model-deploy/` | Training/evaluation and pinned serving artifact |
| `src/ml-workflow/`, `src/deployment/` | Vertex pipeline and Cloud Run packaging |
| `data/` | Versioned catalogs, labels and evidence metadata |
| `docs/ms4/` | Current design, acceptance, testing and submission evidence |
| `docs/ms2/`, `docs/ms3/` | Historical milestone evidence and reusable component guides |
| `src/mcp-service/` | Optional placeholder; not implemented |

## Submission and history

The MS4 submission branch is `milestone4`. Submit its exact 40-character commit
SHA on Canvas after checking that commit's CI. The team has requested late
submission; the agreed deadline and Canvas confirmation are handled separately.
This README does not claim an approved extension or completed Canvas submission.
Presentation slides are maintained separately from the repository.

Historical references: [MS2 scope](docs/ms2/scope-and-preparation.md),
[MS3 submission](docs/ms3/submission.md), and
[MS3 training evidence](docs/ms3/training/README.md). They describe their recorded
milestones; their old catalog paths, deployment revisions and handoff status
should not override the current MS4 instructions above.
