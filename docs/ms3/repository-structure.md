# Milestone 3 repository structure

This local implementation follows the component layout and container workflow in
the [official milestone3 template](https://github.com/dlops-io/project-setup-template/tree/milestone3),
checked November 11, 2026 at template tree
`f088790ec14093b6aac82b9e51f380a3f9cdda39`.
Matching the structure alone does not establish cloud execution or acceptance.

**Current expanded-catalog integration:** The app uses 505 school-qualified
courses, the pinned v0.2 ranker, index schema version 2 and institution-aware
cards/shortlist. See [the submission guide](submission.md) for current model and
deployment evidence. The historical checks below describe earlier snapshots.

**November 12 integration (historical):** the default app now requires the actual Vertex
ranker, with code from the merged training/deployment PRs. See
[the current API integration and evidence](api-integration.md). November 11
verification below records the earlier baseline-only layout run.

## Component mapping

| Template location | WayFind implementation and boundary |
| --- | --- |
| `src/docker-compose.yml` | Canonical local startup: `data-collector` → `data-processor` → `api-service` → `frontend-app`. Root Compose extends these definitions for compatibility. |
| `src/api-service/api/service.py` | FastAPI entrypoint. Serving logic stays in `wayfind_retrieval/` so indexing and API share course parsing, embeddings and schema. |
| API `Dockerfile`, `Dockerfile.dev`, entrypoint and shell helper | Default image runs without a source mount. Optional development image includes tests, a virtual environment outside the code mount, and Uvicorn reload. Both use the existing Python 3.12 lock. |
| `src/frontend-app/index.html`, `src/`, `tests/` | Existing profile form, course cards and shortlist. Assets moved from `static/`; public URLs remain stable. |
| Frontend Dockerfiles, entrypoint and shell helper | Default Python static server/proxy; development image also includes Node/npm for JavaScript checks. File edits appear on refresh; restart after editing the Python server. |
| `src/data-processor/cli.py`, Dockerfile, entrypoint and shell helper | Runnable indexing job, reusing `api-service/pyproject.toml`, `uv.lock` and `wayfind_retrieval/`. Build context is `src/`; the dependency lock is deliberately shared. This does not implement relevance-label preprocessing. |
| `src/data-collector/` | Existing Dockerized snapshot validation/staging and optional collection code. |
| `src/model-training/` | Training code, locked dependencies, tests, W&B tracking and Vertex scripts integrated from Shravya's PR. |
| `src/ml-workflow/` | Tavish's three-stage Vertex pipeline, launcher, build config and recorded successful run, integrated from merged PR #25. |
| `src/model-deploy/`, `src/deployment/` | Pinned JSON model and Tavish's Cloud Run scripts; exact pipeline artifact verified locally and remotely on revision `wayfind-api-00003-vmj`. |
| `src/mcp-service/` | Optional extension; not implemented. |

The template's React/Vite/nginx app is an example. WayFind retains its working
HTML/CSS/JavaScript and Python proxy, which validates upstream responses and
preserves explicit ranker errors. It has no JavaScript dependencies or build step,
so no unused Vite/React/eslint/nginx configuration is added. The local Python
server remains a local/demo server, not a newly production-hardened deployment.

WayFind uses embedded Chroma; PostgreSQL and an external Chroma container are not
needed. Local trained search needs no cloud credentials. Secrets remain outside committed code. The small reviewed ranker JSON is
versioned under `src/model-deploy/artifacts/` for reproducible serving. The existing MS2 documentation/evidence
is historical; its old service names and paths describe those recorded runs.

## Explicit template differences and dependency ownership

- Workflow: the original Cloud Shell `run.sh` retains its temporary virtualenv and
  KFP 2.18.0 installation. Optional Docker tools use `run-container.sh` and a separate
  workflow lockfile. The Docker cloud-submit path remains unverified.
- Deployment: a pinned JSON model is served inside Cloud Run. No Vertex Model
  Registry or Vertex Endpoint is used. Vertex still runs training and pipelines;
  API deployment is a separate step.
- API, collector, frontend Python proxy and model-training have independent
  pyproject.toml/uv.lock files. Data-processor indexing shares the API lock/code.
  Label preprocessing is standard-library Python. Optional workflow tooling owns
  another lock; the preserved legacy launcher does not consume it.
- Frontend JavaScript has no third-party dependencies; package.json provides test
  commands. The Python proxy replaces template React/nginx, and embedded Chroma
  replaces its standalone vector service. No unused PostgreSQL is added.
- PR #32 adds a partial degree validator, not a template requirement. PR #33 provides
  an optional container compiler without replacing the demonstrated submit path.

## Start the complete local app

Requires Docker Desktop or Docker Engine with Compose. From the repository root:

```sh
cd src
docker compose up -d --build
docker compose ps -a
docker compose logs data-processor api-service frontend-app
```

The two jobs should exit 0; the API and frontend should be healthy. MiniLM is
downloaded at image build time and the index is saved in `course_index`.

- UI: <http://127.0.0.1:8080>
- API readiness and model/data identity: <http://127.0.0.1:8000/api/status>
- API docs: <http://127.0.0.1:8000/api/docs>
- Liveness: <http://127.0.0.1:8000/healthz>

```sh
curl -fsS http://127.0.0.1:8080/api/search \
  -H 'Content-Type: application/json' \
  -d '{"query":"Bayesian statistics","top_k":3}'
docker compose down
```

Root `docker compose` also works via the compatibility wrapper. Keep the working
directory consistent for `.env` loading. Copy root `.env.example` to `src/.env`
for optional port overrides when launching from `src/`; `.env` files are ignored.
For an isolated checkout, use the same `-p PROJECT_NAME` with every command to
avoid reusing another checkout's containers and volumes.

## Develop and test in containers

From `src/`:

```sh
docker compose -f docker-compose.yml -f compose.dev.yaml up -d --build
docker compose -f docker-compose.yml -f compose.dev.yaml run --rm --no-deps \
  api-service pytest -q -p no:cacheprovider
docker compose -f docker-compose.yml -f compose.dev.yaml run --rm --no-deps \
  frontend-app npm test
docker compose -f docker-compose.yml -f compose.dev.yaml run --rm --no-deps \
  frontend-app npm run check
docker compose -f docker-compose.yml -f compose.dev.yaml down
```

The dev override bind-mounts each service's source directory and exposes the
frontend read-only to the API integration tests. Installed Python dependencies
stay in `/opt/venv`, so the mount does not hide them. After
dependency changes rebuild the development image. API code reloads automatically.

Each `docker-shell.sh` works from any directory, builds its component and opens
a disposable shell. Pass a command to run it directly, for example:

```sh
bash src/api-service/docker-shell.sh pytest -q -p no:cacheprovider
bash src/frontend-app/docker-shell.sh npm test
bash src/data-processor/docker-shell.sh python cli.py --help
```

These examples are from the repository root. For isolated work set
`COMPOSE_PROJECT_NAME` consistently before using the helpers. An indexing command
needs the staged CSV; run the collector first. Do not rebuild a shared index while
the API is serving it.

## Trained model and explicit baseline

Default startup requires the pinned actual JSON model in
`src/model-deploy/artifacts/ranker.json`. No factory is needed. Its exact version,
file hash and training/serving settings are recorded in
[API integration](api-integration.md). A supplied replacement must match the
indexed course version/hash, embedder, candidate count and threshold.

To compare the embedding baseline from `src/`:

```sh
docker compose -f docker-compose.yml -f compose.baseline.yaml up -d
# Restore the trained model:
docker compose up -d
```

The optional root `compose.reranker.yaml` accepts an external native artifact
directory via `WAYFIND_RANKER_DIR`. `WAYFIND_RANKER_FACTORY` is optional and used
only for the legacy generic-manifest adapter path. Local model serving, training
code, the Vertex pipeline and the Cloud Run package are now integrated. See
[the current Git/data/cloud status](nov12-team-update.md) for remote acceptance
for the historical handoff. The expanded finance catalog is now indexed;
current verification is in [the integration record](expanded-catalog-integration.md).

## Historical layout verification (before native ranker integration)

Fresh layout verification is stored in `evidence/template-layout/`. It checks
root/src configuration equivalence, development images and tests, both indexing
jobs, API readiness and live frontend proxy results. Previous evidence under
`evidence/api-integration/` retains the pre-move file hashes and service names.

Verified on November 11, 2026 in the isolated MS3 checkout:

- Root and `src/` Compose configurations resolve identically.
- Default and development images build successfully. Both stacks' batch jobs
  exit 0 and both servers become healthy. Development startup builds a fresh
  index in its own named volume; the default stack reuses the existing test index.
- **78 backend tests pass, with 96% line coverage; 7 frontend tests and syntax
  checks pass inside the development containers.** These are fixture-based
  correctness tests, not trained-ranker quality measurements.
- Both API baselines pass the real MiniLM smoke at `/api/status` and `/api/search`
  with 36 courses, 46 chunks and dataset `sha256-09fc6649582f`.
- A browser search through the default frontend displays five live course cards
  with dataset identity, an explicit embedding-baseline label and original
  sources. The development proxy also returns real context/sources and preserves
  the request ID. The API dev log records a successful source reload.

See [validation metadata](evidence/template-layout/validation.json),
[backend tests](evidence/template-layout/backend-tests.log),
[frontend tests](evidence/template-layout/frontend-tests.log),
[default API smoke](evidence/template-layout/local-baseline-smoke.json),
[development API smoke](evidence/template-layout/development-baseline-smoke.json),
and [live UI](evidence/template-layout/live-course-results.jpg).

Local Docker source mounts initially returned file-read errors after file moves.
Refreshing those file contents on disk cleared the stale mount references; the
mounted tests and startup then passed. This does not add a runtime workaround to
the repository. No trained cloud deployment, publication, or peer approval is
established by this verification.
