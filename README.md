# WayFind — Group 29 · AC215

WayFind helps Data Science master's students discover courses, inspect supporting
sources and keep a session shortlist for an advising conversation. The original
proposal was called Waypoint.

## Try WayFind (MS5)

Open the [public GKE demo](http://34.66.36.194/) and enter
**financial econometrics and time series** under *What would you like to explore?*
Choose **Explore courses**, open a course source, then select **Save course**.
The temporary demo uses HTTP. Use fictional examples and leave personal details
out. If the site has been retired, use Docker Compose below.

- [Deployment guide](ms5/README.md): verify the live app, release to GKE and reproduce scaling.
- [Known limitations](docs/ms5/known-limitations.md): catalog coverage, model quality and advising boundaries.
- [Frontend and API](docs/ms5/frontend-api-integration.md) and [release verification](docs/ms5/validation.md).
- [ML workflow](docs/ms5/ml-workflow.md): retraining, evaluation and promotion.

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

## MS4 design and delivery (archive)

- [Application design](docs/ms4/application-design.md): Group 29 solution and
  technical architecture diagrams, historical wireframe, MS4 UI, data flow,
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

Check course eligibility with an advisor. The shortlist lives in browser memory
and is cleared on refresh. See [known limitations](docs/ms5/known-limitations.md)
before interpreting a recommendation or a validation result.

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

MS3 Vertex AI and W&B runs are historical. MS5 retraining evaluates candidates;
a model change reaches the app through the committed ranker and validation record.

## Testing and continuous deployment

The [application workflow](.github/workflows/ms4.yml) retains the name **WayFind MS4**.
Pushes, pull requests and manual runs check the API, data, training, regression,
frontend, Docker Compose and additional MS5 tests. The API job requires **70%
line coverage** across `api` and `wayfind_retrieval`. The [model deploy gate](.github/workflows/model-gate.yml)
checks the committed artifact against its validation record.

Only a push to `main` can trigger deployment after those checks pass. The release
updates both GKE deployments, tests a live search and passes the released model
and dataset identity to browser verification. [Run 49366641858](https://github.com/Charlottttttte/AC215_WayFind/actions/runs/49366641858)
passed these stages on `2ca40ab`. Check the Actions run for the commit under review.

Manual commands, tools and test limitations:

- [Frontend/API testing](docs/ms4/frontend-api-testing.md).
- [Model and retrieval testing](docs/ms4/model-testing.md).
- [CI jobs, reports and recorded baseline](docs/ms4/ci.md).

Synthetic fixture approvals and mocked error responses test behavior, not real
academic eligibility. Coverage and regression stability do not establish student
satisfaction, recommendation quality or performance under load.

## Historical Cloud Run backend and optional ML tooling

The [MS4 cloud record](docs/ms4/evidence/cloud-run/README.md) documents authenticated
Cloud Run revision `wayfind-api-00007-xmk`, serving the MS4 catalog and model above,
with a search response and matching Cloud Logging evidence. Backend URL:
<https://wayfind-api-ploiejf4oq-uc.a.run.app>. Unauthenticated access is not the
student demo path; use the GKE demo or local application.

[Legacy Cloud Run instructions](src/deployment/README.md) cover authorized Cloud Run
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
| `ms5/`, `docs/ms5/` | GKE scripts, release verification, ML evidence and limitations |
| `docs/ms4/` | MS4 design, acceptance, testing and submission evidence |
| `docs/ms2/`, `docs/ms3/` | Historical milestone evidence and reusable component guides |
| `src/mcp-service/` | Optional placeholder; not implemented |

## Milestone history

[MS2 scope](docs/ms2/scope-and-preparation.md), [MS3 submission](docs/ms3/submission.md)
and [MS4 submission](docs/ms4/submission.md) describe earlier snapshots. Use the
[MS5 guide](ms5/README.md) for the current deployment.
