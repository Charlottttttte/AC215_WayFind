# WayFind — AC215

## MS3 cloud deployment

The November 5 deployment of the MS2 retrieval backend passed a live search on two fresh Cloud Run revisions. An authorized user can repeat the recorded search from Cloud Shell:

```bash
python3 src/deployment/smoke_test.py --authenticated --url https://wayfind-api-ploiejf4oq-uc.a.run.app
```

See the [request, response and logs](docs/ms3/cloud-run.md) and [deployment instructions](src/deployment/README.md).

## MS2 scope

MS2 delivers versioned course-snapshot ingestion, validation, chunking, MiniLM embeddings, Chroma retrieval, and a working local form-to-API application with context, source links and a temporary shortlist. **Agentic search is a later extension, not implemented or required for this submission.** Multi-step tool use, LLM query rewriting, trained reranking, degree planning and hosting are deferred. See [scope, rubric and Q&A preparation](docs/ms2/scope-and-preparation.md).

## Repository structure

The layout follows the course's [Milestone 2 project template](https://github.com/dlops-io/project-setup-template/tree/milestone2).
Each component README distinguishes working code from later-milestone placeholders.

```text
WayFind-ac215/
├── README.md
├── .env.example
├── .gitignore
├── .dockerignore
├── docker-compose.yml       # Snapshot validation → indexing → API → frontend
├── data/                    # Committed course snapshot
├── docs/ms2/                # Wireframe, application design, evidence
└── src/
    ├── api-service/         # FastAPI + shared retrieval/indexing package
    ├── data-collector/      # Containerized snapshot validation + optional live collection
    ├── data-processor/      # Documents the shared indexer implementation
    ├── frontend-app/        # Working UI, Python proxy, Dockerfile, local tests
    ├── mcp-service/         # Optional; not implemented
    ├── model-training/      # Later milestone
    ├── model-deploy/        # Later milestone
    ├── ml-workflow/         # Later milestone
    └── deployment/          # Hosting deferred
```

The working services retain their `pyproject.toml`, `uv.lock`, Dockerfiles, and
component instructions. The frontend also provides dependency-free `npm test`
and `npm run check` commands. Root `.env` configuration is optional; copy
`.env.example` to `.env` to override the local ports.

The template's database and MCP examples are not additional requirements of this
app: WayFind currently uses an embedded Chroma index shared by its indexer and API.
See the [structure notes and validation](docs/ms2/repository-structure.md) for
path changes, current boundaries, and remaining submission work.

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

## Run MS2 locally: complete application

The repository-wide [Compose configuration](docker-compose.yml) starts four services using the
component Dockerfiles: **collector** (validate and stage the committed snapshot), **indexer** (one-time course vector-index build), **backend**
(FastAPI retrieval service), and **frontend** (course explorer website and search proxy).

**Requirements:** Git and Docker Desktop (macOS/Windows) or Docker Engine with Compose
(Linux). Start the Docker engine before running the commands below.

From the **repository root** (the directory containing `docker-compose.yml`):

```sh
docker compose up -d --build
```

The initial build downloads Python dependencies and the local embedding model, so it
can take several minutes. Subsequent builds generally reuse Docker's cache.
Docker waits for indexing to complete before starting the backend and for the
backend to become healthy before starting the frontend.

- Web application: <http://127.0.0.1:8080> (use **live search**, not synthetic preview)
- Backend health: <http://127.0.0.1:8000/health>
- Frontend health: <http://127.0.0.1:8080/health>

Try a query from the website, or test the full proxy path:

```sh
curl -fsS http://127.0.0.1:8080/search \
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

The ingestion source is the committed `data/scraped_sheet1.csv`. This Compose workflow
validates and stages the snapshot in a collector container, then indexes it; it **does not** scrape new data by default. See [collector instructions](src/data-collector/README.md) for the optional containerized live update. See [API service](src/api-service/README.md) for the
retriever, [frontend](src/frontend-app/README.md) for the UI, and
[`docs/ms2/integration-report.md`](docs/ms2/integration-report.md) for verified
local integration evidence and remaining peer-verification steps.
<!-- END WAYFIND MS2 LOCAL SETUP -->
