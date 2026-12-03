# WayFind — AC215

## MS4 delivery

Start with the [MS4 submission guide](docs/ms4/submission.md),
[application design](docs/ms4/application-design.md),
[acceptance scenarios](docs/ms4/acceptance.md), and
[demo/Q&A notes](docs/ms4/presentation-notes.md).
The consolidated guide distinguishes recorded evidence from final publication steps.

## MS4 local API/frontend integration

The latest integration preserves John's approval, verified-alias and syllabus
metadata through loading, indexing, API results, cards and saved courses. Missing
approval remains unknown; a recommendation is not formal degree approval.
The frontend includes visible loading/empty/error states, request-correlated
failures and automated browser user-flow tests.

Start the local app with `docker compose -f src/docker-compose.yml up -d --build`.
UI: <http://127.0.0.1:8080>; API: <http://127.0.0.1:8000/api/status>.
See [the MS4 integration record](docs/ms4/api-frontend-integration.md),
[tests and CI](docs/ms4/frontend-api-testing.md) and
[current API contract](src/frontend-app/API_CONTRACT.md).
The [MS4 CI workflow](.github/workflows/ms4.yml) now builds and tests the integrated
application. All six jobs passed on main `2238fa7`; see the
[CI evidence](docs/ms4/ci.md). Ming's consolidated design and acceptance materials
are linked above. Older milestone evidence below remains historical.


## Partial degree-plan validation (MS3 deployment evidence)

`GET /api/plan/rules` and `POST /api/plan/validate` expose a deterministic,
versioned Harvard Data Science SM non-thesis combination checker. It reports
named-category gaps, duplicate equivalents, declared credits and known grade/level
constraints. Elective eligibility, cohort applicability and approvals remain
explicitly unknown; this is not degree certification or automatic planning.
See [examples, tests and scope](docs/ms3/degree-validator.md). PR #35 records
these endpoints running on Cloud Run revision `wayfind-api-00006-cqb`, deployed
from source commit `34c5ac0`. The [rules response](docs/ms3/runs/20261115-013605-5e590f/degree-rules.json)
and [one-course validation response](docs/ms3/runs/20261115-013605-5e590f/degree-validation.json)
show overall `violated`, ethics `satisfied`, and elective allocation `unknown`.

## Merged MS3 validation and optional tooling

PR #32 adds strict label checks, a real-data audit, request-validation tests and
the partial degree-plan API. PR #35 redeploys the API and records successful
finance search, matching cloud logs and the deployed degree endpoints. The
existing v0.2 model is reused; this deployment does not retrain the model.

PR #33 adds optional Docker workflow tooling and offline compilation. The original
Cloud Shell `run.sh` is preserved unchanged. Optional `run-container.sh` uses locked
dependencies and still needs cloud submission verification. See
[workflow instructions](src/ml-workflow/README.md). See the [final local container
verification and reproduction steps](docs/ms3/final-local-verification.md).

## MS3 foundation with MS4 serving inputs

The local app now retrieves 20 candidates with MiniLM/Chroma, invokes Shravya's
trained JSON reranker loaded once at startup, and returns course cards with their
original context/sources and `model_version`. Default Compose requires the pinned
artifact `linear-ms3-labels-v0.2-ddf24139ee` (the PR #28 model retrained for MS4) paired with
`data/ms4-course-dataset/catalog.csv` (John's MS4 catalog, 505 school-qualified courses). Model/data/threshold mismatches
produce explicit 503 responses, with no silent baseline fallback. An explicit
baseline override supports comparison.

Akshaya's changes cover serving integration, response validation, request IDs,
private structured logs, API/frontend tests, the model-aware UI, and demo evidence.
The training, label data and Cloud Run code are integrated from merged team PRs
[#24](https://github.com/Charlottttttte/AC215_WayFind/pull/24),
[#22](https://github.com/Charlottttttte/AC215_WayFind/pull/22), and
[#23](https://github.com/Charlottttttte/AC215_WayFind/pull/23). The Vertex pipeline
from [#25](https://github.com/Charlottttttte/AC215_WayFind/pull/25) and new
finance/economics files from #22 are also integrated. See
[the November 12 Git/data/cloud record](docs/ms3/nov12-team-update.md). Akshaya's
API/frontend changes are included by this submission integration.

Start with [the MS3 submission guide](docs/ms3/submission.md) for reproduction,
API access, evidence and the staff-access requirement.

See [API integration and current evidence](docs/ms3/api-integration.md),
[the lecture-to-implementation mapping](docs/ms3/lecture-alignment.md),
[the demo runbook](docs/ms3/api-demo.md),
[training and W&B/Vertex evidence](docs/ms3/training/README.md), and
[Cloud Run redeployment](src/deployment/README.md).
Historical MS3 evidence records the institution-aware API privately on Cloud Run revision
`wayfind-api-00006-cqb`, recorded ready with 100% of traffic, the 505-course
catalog and pinned v0.2 model. [The MS3 deployment record](docs/ms3/runs/20261115-013605-5e590f/)
retains the build, source hashes, authenticated finance search, matching request
log and degree-validator responses. The earlier canonical-identity and TF
service-invocation IAM records remain historical evidence; see the submission guide.

Cards show the institution and catalog code; retrieval and the shortlist use
`canonical_course_id` to distinguish schools. MS4 preserves the course embedding text and label set, but adds metadata columns
and a retrained artifact; see the [MS4 training comparison](docs/ms4/training/runs/20261202-64b9027/README.md). See [expanded-catalog integration and
verification](docs/ms3/expanded-catalog-integration.md).

**Quality limitation:** the recorded v0.2 held-out test NDCG@5 is 0.608 for the
ranker versus 0.638 for the baseline; labels are provisional LLM judgments.
The targeted finance regressions verify specific searches and the integration,
not a general improvement in recommendation quality.

## MS3 deliverables: changes and reproduction

### Changes since Milestone 2

MS2 provided snapshot ingestion, frozen MiniLM embeddings, Chroma retrieval and
local course search. MS3 adds the 505-course multi-school catalog and canonical
identities; a trained pairwise linear reranker and evaluation; W&B experiment
tracking and Vertex AI training; a preprocessing → training → evaluation pipeline;
and authenticated Cloud Run serving with request-correlated logs. The UI exposes
institution and model/data identity. PR #32 adds stricter label validation and a
partial degree-plan API; PR #33 adds optional Docker workflow tools. Automatic
planning and official degree approval are not implemented.

### Reproduce training and experiment tracking

Run these Bash commands from the repository root in Linux, WSL or Cloud Shell.
Local training needs Python 3.12 and uv. The following uses the committed catalog
and v0.2 labels, and records W&B experiments offline without a cloud account:

```bash
uv sync --frozen --project src/model-training
python3 src/data-processor/ms3-labels/preprocess.py \
  --labels data/ms3-labels-v0.2/labels.csv \
  --courses data/ms4-course-dataset/catalog.csv \
  --out /tmp/wayfind-splits --dataset-version ms3-labels-v0.2
WANDB_MODE=offline PYTHONPATH=src/api-service:src/model-training \
  uv run --frozen --project src/model-training python -m wayfind_training.train \
  --splits /tmp/wayfind-splits --courses data/ms4-course-dataset/catalog.csv \
  --out /tmp/wayfind-run
```

The output includes `model/ranker.json`, training/evaluation reports and `wandb/`.
For online tracking, run `uv run --project src/model-training wandb login`, set
`WANDB_MODE=online`, and optionally set `WANDB_PROJECT` (default `wayfind-ranker`)
and `WANDB_ENTITY`. For an existing offline run, use
`uv run --project src/model-training wandb sync <offline-run-directory>`.
Set `WANDB_BASE_URL` before login if your W&B account uses a different host.

To reproduce cloud training, use an authorized, billing-enabled GCP project:

```bash
export PROJECT_ID=ac215-508223
export REGION=us-central1
export MACHINE_TYPE=n1-standard-4
bash src/model-training/vertex/setup.sh
bash src/model-training/vertex/submit.sh
```

The scripts configure a `wayfind-training` service account, build a digest-pinned
training image, submit a CPU Vertex AI CustomJob, and export results to
`gs://$PROJECT_ID-wayfind/models/<tag>/`. Online Vertex tracking uses the
`wandb-api-key` Secret Manager secret, never a key in Git or the image. Follow
[the tracking secret and job configuration instructions](src/model-training/README.md)
when setting up a new project. Setup changes cloud resources/IAM and submission
starts billable training. Re-running with current code is a new experiment; the
recorded v0.2 artifact remains pinned for serving until explicitly replaced.

### Deploy the service and run the ML pipeline

Run from the repository root in authenticated Cloud Shell:

```bash
export PROJECT_ID=ac215-508223
export REGION=us-central1
# Once for a new project; requires resource-creation and IAM permissions:
bash src/deployment/bootstrap.sh
# Build and deploy the pinned model/catalog to Cloud Run:
bash src/deployment/deploy.sh
# Separately run preprocessing -> training -> evaluation on Vertex:
bash src/ml-workflow/run.sh
```

Cloud Run defaults: service `wayfind-api`, 1 CPU, 2 GiB memory, concurrency 4,
minimum 0 and maximum 1 revision instance, authenticated invocation. Deployment
uses the committed JSON model; no Vertex Model Registry or Endpoint is used.
The ML workflow stages committed HEAD and saves outputs under
`gs://$PROJECT_ID-wayfind/pipeline-runs/<run-id>/`; it does not replace the API
model or deploy the API. Both commands launch billable cloud operations. See
[deployment configuration](src/deployment/README.md) and
[workflow configuration and optional Docker entrypoint](src/ml-workflow/README.md).

### Access the deployed API

An authorized reviewer signs into gcloud with their own account. The service is
private; ordinary unauthenticated browser requests return 403. From Cloud Shell:

```bash
URL=https://wayfind-api-ploiejf4oq-uc.a.run.app
curl --fail-with-body --silent --show-error "$URL/api/search" \
  -H "Authorization: Bearer $(gcloud auth print-identity-token)" \
  -H 'Content-Type: application/json' \
  -d '{"query":"corporate finance and valuation","top_k":3}'
```

Search: `POST /api/search`; readiness/model identity: `GET /api/status`;
health: `GET /health`; interactive API docs: `GET /api/docs`. The local default
base URL is `http://127.0.0.1:8000` and needs no token. The new
`GET /api/plan/rules` and `POST /api/plan/validate` routes are also verified on
Cloud Run revision `wayfind-api-00006-cqb`. See
[degree-plan request examples](docs/ms3/degree-validator.md).

### Running-system evidence

The [W&B v0.2 evidence](docs/ms3/training/README.md) includes run `3e0c15ui`,
configuration, metrics and model artifacts:

![Completed W&B training run on Vertex AI](docs/ms3/screenshots/wandb-v2-overview-1.png)

The [recorded Cloud Run HTTP 200 response](docs/ms3/runs/20261115-013605-5e590f/smoke.json)
and [correlated logs](docs/ms3/runs/20261115-013605-5e590f/log-verification.json)
identify revision `wayfind-api-00006-cqb` and the pinned v0.2 model.
[The existing screenshot](docs/ms3/screenshots/submission-cloud-verification.png)
shows an earlier revision's verification summary, not the current raw HTTP response.
A new direct-response screenshot is deferred; the linked JSON records contain
the deployed request, HTTP 200 response and matching log evidence.
The [PowerShell live request script](docs/ms3/evidence/deliverables-cloud/request.ps1)
prints a credential-free response excerpt and saves the full response alongside
it when run by an authorized account. Capture its terminal output for direct
request/response screenshot evidence; do not display or save the identity token.

## MS2 baseline (historical)

MS2 delivers versioned course-snapshot ingestion, validation, chunking, MiniLM embeddings, Chroma retrieval, and a working local form-to-API application with context, source links and a temporary shortlist. **Agentic search is a later extension, not implemented or required for this submission.** Multi-step tool use, LLM query rewriting, trained reranking, degree planning and hosting are deferred. See [scope, rubric and Q&A preparation](docs/ms2/scope-and-preparation.md).

## Repository structure

The layout follows the course's [Milestone 3 project template](https://github.com/dlops-io/project-setup-template/tree/milestone3).
See [the template mapping and setup guide](docs/ms3/repository-structure.md) for
implemented components, deliberate adaptations, and pending owner handoffs.

```text
WayFind/
├── README.md
├── docker-compose.yml            # Compatibility wrapper for src/docker-compose.yml
├── compose.reranker.yaml          # Optional actual-artifact configuration
├── data/                         # Versioned course snapshot
├── docs/ms2/                     # Historical MS2 design and evidence
├── docs/ms3/                     # API contract, demo, structure and evidence
└── src/
    ├── docker-compose.yml        # Canonical local pipeline
    ├── compose.dev.yaml          # Development images and code mounts
    ├── api-service/
    │   ├── api/service.py        # FastAPI entrypoint
    │   ├── wayfind_retrieval/    # Shared retrieval + ranker integration
    │   ├── tests/               # Unit and integration tests
    │   ├── Dockerfile / Dockerfile.dev
    │   └── docker-shell.sh / docker-entrypoint.dev.sh
    ├── frontend-app/
    │   ├── index.html / src/     # Profile, live course cards, shortlist
    │   ├── server.py / tests/    # Same-origin proxy and JavaScript tests
    │   ├── Dockerfile / Dockerfile.dev
    │   └── docker-shell.sh / docker-entrypoint.dev.sh
    ├── data-collector/           # Snapshot validation and staging
    ├── data-processor/           # Dockerized indexing CLI using shared API lock/code
    ├── model-training/           # Tracked training + Vertex scripts and tests
    ├── ml-workflow/              # Vertex preprocessing -> training -> evaluation
    ├── model-deploy/             # Pinned trained JSON artifact
    ├── deployment/               # Cloud Run packaging and verification scripts
    └── mcp-service/              # Optional, not implemented
```

The template's React, PostgreSQL, external Chroma and cloud sample configuration
are adapted to WayFind's existing HTML/JavaScript UI, Python proxy and embedded
Chroma. They are not added as unused services. Training, pipeline and Cloud Run
code now come from the merged team PRs. Local validation is separate from live
cloud acceptance.

## Background

WayFind, introduced as **Waypoint** in our MS1 proposal, is a course-and-mentor roadmap project for Harvard SEAS Data Science master's students.

Students need to connect their academic background and career interests with course choices, degree requirements, and potential research mentors. Relevant information is spread across course catalogs, program requirements, faculty profiles, and publications. A useful recommendation must account for these sources and constraints, rather than simply return courses with similar descriptions.

Our primary users are Data Science master's students. Program advisors and faculty are secondary stakeholders: the project aims to support more informed advising conversations and research inquiries.

## Project task and proposed solution

Given a student's background, completed courses, interests, and career goal, the proposed system will generate a three-semester course-and-mentor roadmap and update it as the student's situation changes. The proposal considers three goal tracks: tech/ML, quantitative finance, and PhD/research.

The planned tasks are to:

1. **Build a versioned data pipeline:** Collect and normalize course information, degree rules, faculty profiles, and publication evidence.
2. **Retrieve and rank relevant options:** Use retrieval to identify candidates and evaluate a trained relevance ranker against an embedding-similarity baseline.
3. **Construct and validate course plans:** Apply encoded degree requirements, prerequisites, known term offerings, and known time constraints through a constraint solver and validation checks.
4. **Ground mentor suggestions in research:** Link faculty recommendations to verified author identities and real publications; do not infer whether a faculty member is accepting students.
5. **Support adaptive replanning:** Update the roadmap after feedback or changes in completed courses while minimizing unnecessary changes.

**Proposed workflow:** Student profile → interpretation of goals → candidate retrieval → relevance ranking → constraint solver and validator → roadmap with supporting sources → feedback and replanning.

The proposal assigns interpretation and explanation to an LLM, relevance scoring to a ranking model, and rule enforcement to the solver and validator. Validity is limited to the audited rules and available data: unknown future offerings, unresolved prerequisites, and approval-dependent requirements must remain explicitly conditional. The output supports advising; it does not constitute official degree approval.

**Planned data sources:** Harvard course information and SEAS degree requirements; public faculty profiles; OpenAlex publication records; O*NET career-skill information; team-collected relevance labels; and test student profiles. These are proposal-level sources, not a claim that all integrations are implemented or access conditions have been verified in this repository.

**Evaluation focus:** Plan validity, source and citation correctness, relevance against baselines, and replanning stability. The initial scope is one degree program and a desktop web application; job search, automated faculty outreach, and predictions about faculty availability are outside scope.

**MS2 implementation slice:** A user enters their background and interests; the application retrieves relevant courses from a versioned dataset and displays matching courses, supporting context, and sources. The initial target is 10 sample courses, expanding to approximately 30–50. Full planning, trained ranking, and mentor recommendations follow in later milestones. Outputs below are planned deliverables, not completion claims.

**Shared tasks:** Each member writes their component's tests and documentation and contributes presentation material. Another member verifies each deliverable. All members must understand the complete system; integration and final documentation are not assigned to one person alone.

## Milestone timeline and expected outputs

All deadlines below are in 2026, at **10:00 PM Eastern Time**. Dates and requirements follow the [official course milestones](https://harvard-iacs.github.io/2026-AC215/projects/). Product scope reductions remain proposals to align with the TF.

### MS1 — Proposal | September 29

**Tasks:** Define the user problem, stakeholders, data sources, success criteria, initial architecture, and application mockup.

**Proposal contribution:** Ming led brainstorming and wrote the main proposal content.

**Expected outputs:** Written proposal and user-flow mockup. The local proposal uses the name Waypoint; this repository is named WayFind.

### MS2 — Data pipeline and application skeleton | October 20

**Tasks:**

- Ming: Finalize scope, rule terminology, and five retrieval acceptance examples.
- John: Deliver the initial course dataset, preprocessing scripts, and snapshot/version records.
- Shravya: Implement chunking, embeddings, vector database integration, and query-to-context retrieval.
- Tavish: Package the components with Docker, `uv`/`pyproject.toml`, configuration examples, and a single-command pipeline.
- Akshaya: Connect the input form to the retrieval API and display results with sources.

**Expected outputs:** Reproducible environment, versioned dataset, containerized retrieval pipeline, working app skeleton, setup instructions, environment screenshots, and sample input/output logs. Full roadmap generation, trained ranking, and mentor recommendations are deferred beyond MS2.

**Internal timeline:** October 12 — sample data and API contract; October 15 — integrated retrieval demo; October 18 — feature freeze and clean-checkout verification; October 19 — final checks and slides.

**Submission:** `milestone2` branch and full commit hash on Canvas; slides for the TF evaluation. [MS2 requirements](https://harvard-iacs.github.io/2026-AC215/milestone2/)

### MS3 — Model and backend integration | November 12

**Tasks:**

- Encode and audit the supported degree rules; build a baseline planner and independent validator.
- Prepare relevance labels, train the course ranker, and compare it against the baseline.
- Record experiments, complete a reproducible Vertex AI training run, and automate preprocessing/training/evaluation with a pipeline.
- Deploy the backend on Cloud Run, add logging, and verify API access and responses.

**Expected outputs:** Tracked training run, model and evaluation artifacts, automated ML pipeline, working planning API, serverless deployment, monitoring logs, API tests, and reproducibility instructions. Unknown future offerings remain conditional rather than verified.

**Internal timeline:** November 1 — initial training and baseline comparison; November 8 — cloud API and pipeline working; November 11 — evidence and integration checks complete.

**Submission:** `milestone3` branch and full commit hash on Canvas; slides and running-system evidence. [MS3 requirements](https://harvard-iacs.github.io/2026-AC215/milestone3/)

### MS4 — Complete user workflow and CI | December 1

**Tasks:**

- Implement locked-course and minimal-change replanning with validation.
- Add a small set of source-backed faculty cards and verify displayed evidence.
- Complete the roadmap interface, API integration, and visible failure/uncertainty states.
- Document architecture, set up CI, and add unit, integration, and end-to-end tests.

**Expected outputs:** Application design document, functioning local end-to-end application, containerized frontend, GitHub Actions CI, test documentation, and at least **50% API/backend code coverage**.

**Internal timeline:** November 22 — complete primary user flow and an early Kubernetes smoke deployment; November 29 — freeze features and complete MS4 evidence. The early cluster check is an internal risk-reduction target for MS5.

**Submission:** `milestone4` branch and full commit hash on Canvas; slides and frontend/API demo evidence. [MS4 requirements](https://harvard-iacs.github.io/2026-AC215/milestone4/)

### MS5 — Deployment and final delivery | December 11

**Tasks:**

- Complete Kubernetes deployment and demonstrate scaling.
- Trigger retraining on data or code updates and deploy models only after documented validation checks pass.
- Reach at least 70% API/backend line coverage, verify CI/CD, and finalize documentation.
- Prepare the demo, video, blog, and final presentation.

**Expected outputs:** Publicly accessible cloud application, Kubernetes scaling evidence, deploy-on-merge CI/CD, gated retraining/deployment workflow, at least **70% API/backend line coverage**, final README, a **6-minute MP4 video (at least 720p)**, a **600–800-word Medium post**, and self/peer evaluations.

**Internal timeline:** December 6 — engineering checks complete; December 7 — release freeze; December 9 — demo rehearsal; **December 10 — live showcase**; December 11 — final submission.

**Submission:** `main` branch/repository link, video, blog link, and self/peer reviews through the course portal. No late submissions. [MS5 requirements](https://harvard-iacs.github.io/2026-AC215/milestone5/)

<!-- BEGIN WAYFIND MS2 LOCAL SETUP -->
## MS2 application mock-up

The [application design and wireframe](docs/ms2/application-mockup.md) extend the MS1 onboarding and roadmap concept into a working profile → course discovery → session shortlist flow. See the [revision validation](docs/ms2/application-validation.md) for current checks and UI evidence.

## Run the local application (MS3 layout)

The canonical [Compose configuration](src/docker-compose.yml) starts four services:
**data-collector** (stage the validated CSV), **data-processor** (indexing job),
**api-service** (FastAPI search), and **frontend-app** (website and search proxy).

**Requirements:** Git and Docker Desktop (macOS/Windows) or Docker Engine with Compose
(Linux). Start the Docker engine before running the commands below.

From the repository root:

```sh
cd src
docker compose up -d --build
```

The root `docker compose up -d --build` command also works. Use the same working
directory when running later Compose commands; `.env` is read from that directory.
For development mounts and API reload, see the [structure guide](docs/ms3/repository-structure.md).

The initial build downloads Python dependencies and the local embedding model, so it
can take several minutes. Subsequent builds generally reuse Docker's cache.
Docker waits for indexing to complete before starting the backend and for the
backend to become healthy before starting the frontend.

- Web application: <http://127.0.0.1:8080> (use **live search**; expect the pinned trained-model version)
- Backend readiness: <http://127.0.0.1:8000/api/status>
- API documentation: <http://127.0.0.1:8000/api/docs>
- Frontend health: <http://127.0.0.1:8080/health>

Try a query from the website, or test the full proxy path:

```sh
curl -fsS http://127.0.0.1:8080/api/search \
  -H 'Content-Type: application/json' \
  -d '{"query":"Bayesian statistics","top_k":5}'
```

**Useful commands:**

```sh
docker compose ps                 # inspect service status
docker compose logs --no-color   # inspect service logs
docker compose down              # stop/remove services; keeps the index volume
docker compose up -d             # restart in the background
```

The default ingestion source is `data/ms4-course-dataset/catalog.csv` (built by John's MS4 dataset builder from `data/serving-catalog/catalog.csv`), staged as `/data/catalog.csv`. The old `scraped_sheet1.csv` is historical MS2 data. This Compose workflow
validates and stages the snapshot in a collector container, then indexes it; it **does not** scrape new data by default. See [collector instructions](src/data-collector/README.md) for the optional containerized live update. See [API service](src/api-service/README.md) for the
retriever, [frontend](src/frontend-app/README.md) for the UI, and
[`docs/ms2/integration-report.md`](docs/ms2/integration-report.md) for verified
local integration evidence and remaining peer-verification steps.
<!-- END WAYFIND MS2 LOCAL SETUP -->
