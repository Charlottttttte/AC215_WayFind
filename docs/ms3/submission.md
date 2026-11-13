# Milestone 3 submission guide

This submission integrates the merged data, training, Cloud Run and Vertex
pipeline work with Akshaya's API/frontend implementation. It follows the
[MS3 component template](https://github.com/dlops-io/project-setup-template/tree/milestone3).
Use the full commit hash on the repository's `milestone3` branch for Canvas;
the course requires this branch, rather than a hash containing only the team PRs.

## What changed since Milestone 2

- The API loads the actual trained JSON reranker once, retrieves 20 MiniLM/Chroma
  candidates at cosine threshold 0.25, and returns the model's ranked predictions.
- Requests and responses are validated. Invalid inputs return 422; configured
  model failures return explicit 503 responses instead of silently using a baseline.
- The UI displays live cards, sources, model/data versions and a temporary
  shortlist. Interests drive search by default; profile context is optional.
  Direction options reflect the current catalog, with a custom option.
- The component layout includes development containers, tests, indexing jobs,
  a pinned model, training, deployment and the automated Vertex pipeline.
- Cloud Run runs the exact pipeline artifact. Structured Cloud Logging records
  request IDs, result IDs, model/data identity and latency without raw profiles.

## Reproduce the local application

Requires Docker Engine/Desktop and Docker Compose. From a clean clone:

```sh
git switch milestone3
cd src
docker compose up -d --build
docker compose ps -a
```

The collector and processor should exit 0; API and frontend should be healthy.
Open <http://127.0.0.1:8080>, keep synthetic preview off, and search for Bayesian
statistics. The cards should show source links and model
`linear-ms3-labels-v0.1-e0c44f31f1`.

```sh
curl -fsS http://127.0.0.1:8080/api/search \
  -H 'Content-Type: application/json' \
  -d '{"query":"Bayesian statistics","top_k":3}'
```

See [component setup and tests](repository-structure.md),
[the API contract](../../src/frontend-app/API_CONTRACT.md), and
[the demonstration steps](api-demo.md). API readiness is
<http://127.0.0.1:8000/api/status>; interactive API docs are
<http://127.0.0.1:8000/api/docs>. Local serving requires no cloud credentials.

## Training, workflow and evidence

| MS3 requirement | Implementation and reproduction | Retained evidence |
| --- | --- | --- |
| Tracked serverless training | [Training instructions](../../src/model-training/README.md), including W&B and Vertex job configuration | [Training report and screenshots](training/README.md) |
| Automated ML workflow | From a clean committed checkout in authorized Cloud Shell: `bash src/ml-workflow/run.sh`; see [workflow instructions](../../src/ml-workflow/README.md) | [Successful three-stage pipeline run](pipeline/runs/wayfind-20261112-201414-6f87975-5258/job.json) |
| Deployed trained API | `PROJECT_ID=ac215-508223 bash src/deployment/deploy.sh`; see [deployment configuration](../../src/deployment/README.md) | [Cloud acceptance](evidence/nov12-upstream-update/cloud-acceptance.json) and screenshot below |
| Monitoring | Cloud Logging filter: `resource.type="cloud_run_revision" resource.labels.service_name="wayfind-api"`; correlate `request_id`, model/artifact and result IDs | [Observed matching search event](evidence/nov12-upstream-update/cloud-acceptance.json) |
| Documented, tested API | [API integration and endpoints](api-integration.md), [request/response contract](../../src/frontend-app/API_CONTRACT.md) | [Final backend tests](evidence/submission/backend-tests.log), [frontend tests](evidence/submission/frontend-tests.log), [deployment checks](evidence/submission/deployment-tests.log) |

The workflow stages committed `HEAD`, not uncommitted edits. Training/pipeline
reruns create billable cloud jobs. Existing successful run records are retained;
the submission checks do not launch another training run.

## Access the private deployed API

- Project: `ac215-508223`; region: `us-central1`; service: `wayfind-api`.
- URL: <https://wayfind-api-ploiejf4oq-uc.a.run.app>.
- Verified trained revision: `wayfind-api-00003-vmj`.
- Verified authorized demo identity supplied by Akshaya:
  `akshaya_jayakanth@brown.edu`.

In Cloud Shell signed in with that authorized account, from the repository root:

```sh
python3 src/api-service/scripts/smoke_reranker.py \
  --url https://wayfind-api-ploiejf4oq-uc.a.run.app \
  --authenticated \
  --expected-ranker-version linear-ms3-labels-v0.1-e0c44f31f1 \
  --expected-dataset-version sha256-09fc6649582f \
  --expected-artifact-sha256 e89ee2e5006fcb46e97859c8f8cc38ded3bda31c9227109f91fbd5030771ded2 \
  --output /tmp/wayfind-ms3-review.json
```

Tokens are obtained at runtime and are not written to the evidence. A normal
browser navigation has no Cloud Run identity token. The local frontend uses its
local API; it is not hosted or configured to authenticate to this private cloud
service. A TF testing with a different Google identity needs Cloud Run invoker
access arranged with the project owner. That separate identity has not been
provided or verified; the Brown account's successful access does not prove it.

![Trained Cloud Run request and matching log verification](evidence/nov12-upstream-update/cloud-run-trained-success.jpg)

## Final verification

The final source snapshot passes 105 backend tests (95% line coverage), 12
frontend tests and JavaScript syntax checks, and 7 deployment checks. A clean
Compose startup builds the index from scratch; both jobs exit 0 and both HTTP
services become healthy. Direct API and frontend-proxy searches return the exact
pinned artifact, with matching request logs. The browser displays five live
cards and preserves model/data/source provenance on a saved course.

See [validation and source hashes](evidence/submission/validation.json),
[local trained smoke](evidence/submission/local-trained-smoke.json),
[frontend response](evidence/submission/frontend-live-response.json), and
[the raw cloud run](runs/20261112-235553-bb2c60/).

![Live frontend search](evidence/submission/live-ui.jpg)

## Scope and limits

- Serving still uses the original 36-course, 46-chunk snapshot. The newly merged
  finance/economics files are available in `data/`, but are not indexed or used
  by this model. See [the data/model audit](nov12-team-update.md).
- Held-out NDCG@5 is 0.632 for the ranker and 0.668 for the baseline on provisional
  LLM labels. Integration success does not establish better recommendations.
- Monitoring includes logs and request latency, not automated drift alerts.
- CI/CD and Vercel hosting are not restored. Tests run locally in containers.
- This is course search with a shortlist, not a validated degree/mentor planner.
- Canvas submission and the team presentation remain team actions.
