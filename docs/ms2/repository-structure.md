# Milestone 2 repository structure

Aligned locally on October 18–19, 2026 with the
[course template's milestone2 branch](https://github.com/dlops-io/project-setup-template/tree/milestone2).

## Moved components

| Previous path | Current path | Status |
| --- | --- | --- |
| `frontend/` | `src/frontend-app/` | Working UI and same-origin Python search proxy; Akshaya's component |
| `backend/` | `src/api-service/` | Working FastAPI retrieval and shared indexing code |
| `harvard_msds_courses/scripts/` | `src/data-collector/scripts/` | Containerized snapshot validation plus optional live collector using the committed CSV |
| `ingestion/README.md` | `src/data-collector/README.md` | Consolidated collection documentation |
| `compose.yaml` | `docker-compose.yml` | Root local pipeline; service names and index volume retained |

`data/` and `docs/ms2/` remain at the repository root. API defaults, component
data mounts, root build contexts, and current documentation links were updated.
Historical run logs and revision manifests retain the paths and hashes that were
recorded at the time; they are not evidence of a fresh run after this move.

## Template boundaries

- `data-processor/` documents the implemented `indexer` job. The job reuses the
  API image and `wayfind_retrieval` modules; a separate processing package is not
  claimed or duplicated merely to fill a directory.
- `model-training/`, `model-deploy/`, `ml-workflow/`, and `deployment/` are clearly
  marked future work. `mcp-service/` is an optional, unimplemented placeholder.
- No separate PostgreSQL or Chroma server is added: the current retrieval engine
  uses persistent embedded Chroma. The template's example MCP build path also
  differs from its folder name, so its Compose file was not copied verbatim.
- Root ignore rules protect local environments and generated indexes while
  retaining the CSV snapshot, JSON evidence, and dependency lockfiles.
- Hosting and GitHub CI remain outside this local MS2 change.

## Reproduce the working app

From the repository root, with Docker running:

```sh
docker compose config --quiet
docker compose up -d --build
curl -fsS http://127.0.0.1:8000/health
curl -fsS http://127.0.0.1:8080/health
curl -fsS http://127.0.0.1:8080/search \
  -H 'Content-Type: application/json' \
  -d '{"query":"Bayesian statistics","top_k":5}'
npm --prefix src/frontend-app test
npm --prefix src/frontend-app run check
```

For local API tests, install `uv`, change into `src/api-service`, and run
`uv run --frozen pytest`. Component-only Compose files remain available within
`src/api-service` and `src/frontend-app`.

## Validation and submission status

Fresh local verification after the move passed:

- Root and both component Compose configurations parsed successfully.
- `docker compose up -d --build` built both images, completed indexing, and
  started the API and frontend successfully.
- API health reported 36 courses, 46 chunks, MiniLM embeddings, and dataset
  `sha256-09fc6649582f`. Frontend health and all five checked UI asset URLs returned
  successfully (`/`, `/style.css`, `/app.js`, `/api.mjs`, `/shortlist.mjs`).
- A live proxy query for `Bayesian statistics`, with `top_k: 5`, returned STAT 120,
  STAT 220, STAT 111, STAT 131, and STAT 244, with source URLs and the expected
  dataset version. This was an HTTP smoke check, not a new browser visual review.
- All four frontend tests and the JavaScript syntax checks passed from the new
  component path.
- All 46 existing API tests passed inside a temporary container using the moved
  test directory and frozen dependencies. The initial attempt failed on a Docker
  bind-mount read of `tests/fixtures/courses.csv` (`OSError: [Errno 5]`). Reading the
  fixture on the host succeeded; the same test command then passed without code
  or fixture changes. This local filesystem issue remains relevant for peer runs.
- The API's default local data path resolves to the committed root CSV, the
  collector's `--help` runs, and current Markdown file links resolve.

API test command used from the repository root (the `uv` CLI is bundled in the
image; this installs development dependencies only inside the temporary container):

```sh
docker compose run --rm --no-deps --user 0 \
  -v "$PWD/src/api-service/tests:/app/tests:ro" \
  indexer uv run --frozen pytest -q -p no:cacheprovider --tb=short
```

These changes are prepared for the required `milestone2` submission branch. After
publishing, obtain its full commit hash with `git rev-parse HEAD` and submit that
hash on Canvas by **10:00 PM Eastern, October 20, 2026**, as specified in the
[MS2 instructions](https://harvard-iacs.github.io/2026-AC215/milestone2/).

PR #18 merged the five acceptance results into `milestone2` at
`4ff0c0ddba90e26a82d888ee6cda2af1453b77a0`; [report](retrieval-logs/acceptance-report.json).
The collector now validates/stages the committed CSV before indexing; optional
live collection accepts that CSV instead of the absent historical JSON.
See [collector documentation](../../src/data-collector/README.md).
The historical checks above predate this collector addition. Record a fresh
full-pipeline run and final commit before submission; never replace historical
run identities with a newer hash that was not actually tested.
