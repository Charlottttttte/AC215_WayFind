# Milestone 3 submission guide

This submission integrates the team's expanded catalog, trained model, automated
Vertex pipeline and Cloud Run API with Akshaya's institution-aware serving and
frontend. It follows the [MS3 component template](https://github.com/dlops-io/project-setup-template/tree/milestone3).
Use the full current commit hash on the GitHub `milestone3` branch for Canvas.

## What changed since Milestone 2

- Frozen MiniLM/Chroma retrieval proposes 20 candidates; the startup-loaded native
  JSON reranker returns trained predictions. A configured model failure returns
  explicit 503 responses rather than silently switching to embedding-only results.
- The expanded serving catalog contains 527 offering rows, 505 canonical courses
  from Harvard, MIT and Brown, and 541 indexed chunks. Seventeen indexed courses
  lack descriptions and retain that uncertainty.
- `course_id` and `canonical_course_id` preserve school-qualified identity;
  `subject_catalog` is the readable course code. School, source identifier type,
  offering IDs, supporting passages and source links survive loading and serving.
- The UI shows institution-aware cards, plain-language verification notices,
  optional finance/econometrics directions, model/data versions and a session
  shortlist. Catalog-code identifier flags are retained in API metadata, not
  shown as student warnings. There is no comparison/notes/download feature.
- Training, W&B/Vertex evidence, a three-stage automated pipeline, Cloud Run
  packaging, API tests, request IDs and structured Cloud Logging are integrated.

## Pinned inputs

| Input | Exact identity |
| --- | --- |
| Catalog | `data/serving-catalog/catalog.csv` |
| Catalog version | `catalog-sha256-875a4d311718` |
| Catalog SHA-256 | `828a72049065b0801396bb1c660fbf4ef5aa7a88579101495fcf4ce4e40f749e` |
| Model | `src/model-deploy/artifacts/ranker.json` |
| Model version | `linear-ms3-labels-v0.2-641ab3db15` |
| Model SHA-256 | `61b9561be2b86b35e2888120425e3d6c21c9c0140b8749edb767cda1a05f3cb8` |
| Label version | `ms3-labels-v0.2` |

The CSV, embedding text, five feature definitions and pinned weights are unchanged
from the recorded v0.2 training handoff. Training and retrieval now preserve the
same canonical IDs. Index schema version 2 rebuilds stale identity metadata.

## Reproduce the local application

Requires Docker Desktop/Engine and Compose. From a clean clone:

```sh
git switch milestone3
cd src
docker compose up -d --build
docker compose ps -a
```

The collector and processor exit 0; API and frontend become healthy. Open
<http://127.0.0.1:8080>, leave synthetic preview off, and search
`financial econometrics and time series`. Review Brown's Financial Econometrics
and MIT's Time Series Analysis, then save a course to the ordinary shortlist.

```sh
cd ..  # Return from src/ to the repository root.
curl -fsS http://127.0.0.1:8080/api/search \
  -H 'Content-Type: application/json' \
  -d '{"query":"finance or econometrics","top_k":5}'
python3 src/frontend-app/scripts/smoke_expanded_catalog.py \
  --backend http://127.0.0.1:8000 --frontend http://127.0.0.1:8080 \
  --output artifacts/expanded-catalog-smoke.json
```

The Python smoke runs from the repository root. It checks three real-model finance/econometrics searches
through the frontend proxy, canonical IDs, institutions and model/data identity.
API readiness: <http://127.0.0.1:8000/api/status>; API docs:
<http://127.0.0.1:8000/api/docs>. Local searches require no cloud credentials.
See [component setup/tests](repository-structure.md),
[the API contract](../../src/frontend-app/API_CONTRACT.md) and
[the short demo](api-demo.md).

## Training, workflow, monitoring and evidence

| MS3 requirement | Reproduce | Evidence |
| --- | --- | --- |
| Tracked serverless training | [Training instructions](../../src/model-training/README.md), including W&B and Vertex configuration | [v0.2 run, screenshots and evaluation](training/README.md) |
| Automated ML workflow | `bash src/ml-workflow/run.sh` from an authenticated clean committed checkout; [workflow guide](../../src/ml-workflow/README.md) | [Successful expanded-catalog pipeline](pipeline/runs/wayfind-20261114-015051-86602aa-8383/job.json) |
| Deployed trained API | `PROJECT_ID=ac215-508223 bash src/deployment/deploy.sh`; [deployment guide](../../src/deployment/README.md) | [Verified revision 00006](runs/20261115-013605-5e590f/log-verification.json) |
| Monitoring | Cloud Logging filter `resource.type="cloud_run_revision" resource.labels.service_name="wayfind-api"`; match request ID, model, artifact hash and result IDs | Deployment run `logs.json` and `log-verification.json` |
| Documented/tested API | [Contract](../../src/frontend-app/API_CONTRACT.md), [integration](expanded-catalog-integration.md) | [Expanded-catalog live responses](expanded-catalog-smoke.json), test evidence and screenshots |

The pipeline stages committed `HEAD`, not uncommitted changes. Existing successful
training and pipeline evidence is retained; a new training run is not necessary
for the identity/UI integration. Rerunning the pipeline launches billable jobs.
The v0.2 model artifact came from the training handoff; this update does not claim
to have retrained or improved it.

## Private Cloud Run API and reviewer access

- Project: `ac215-508223`; region: `us-central1`; service: `wayfind-api`.
- URL: <https://wayfind-api-ploiejf4oq-uc.a.run.app>.
- Current revision: `wayfind-api-00006-cqb`, ready with 100% of traffic.
- The [authenticated trained search](runs/20261115-013605-5e590f/smoke.json),
  [matching request log](runs/20261115-013605-5e590f/log-verification.json)
  verify the deployed API and pinned v0.2 model. The earlier revision's
  [canonical identity check](runs/20261114-053848-18c53f/identity-verification.json)
  remains historical evidence, not a new check of revision 00006.
- [Service IAM](runs/20261114-053848-18c53f/reviewer-iam.json) records the reviewer grant;
  [unauthenticated access](evidence/expanded-submission/unauthenticated-access.json)
  returns HTTP 403.
- TF `yuantang@g.harvard.edu` has the service-level `roles/run.invoker` grant.
  The service remains private, and no project administration or log-reading role
  was added. This verifies permission configuration; the TF must sign in as
  that account to test their own authentication.

An authorized reviewer signs into Cloud Shell with their own account and runs:

```sh
python3 src/api-service/scripts/smoke_reranker.py \
  --url https://wayfind-api-ploiejf4oq-uc.a.run.app --authenticated \
  --expected-ranker-version linear-ms3-labels-v0.2-641ab3db15 \
  --expected-dataset-version catalog-sha256-875a4d311718 \
  --expected-artifact-sha256 61b9561be2b86b35e2888120425e3d6c21c9c0140b8749edb767cda1a05f3cb8 \
  --output /tmp/wayfind-ms3-review.json
```

The script obtains an identity token at runtime without saving it. A normal
browser navigation has no Cloud Run identity token. The frontend is a local
application talking to its local API; frontend hosting is not added here.
Reviewers need service-level invocation, not project administration.
[Historical revision-00005 verification screenshot](screenshots/submission-cloud-verification.png).
A direct-response screenshot for revision 00006 is deferred; its JSON response
and correlated log evidence are linked above.

## Verification and limits

Final source validation at `34c5ac0802faf5553ded0a79a7533f86c4acb0ef` passed
134 API/retrieval tests, 43 model-training tests, 14 collector/deployment tests,
2 workflow tests and 19 frontend JavaScript tests, plus syntax checks. Compose,
three real MiniLM/native-v0.2 searches, the label audit and new degree/request-ID
API smoke passed. Optional workflow compilation also passed without networking.
See [final verification and reproduction steps](final-local-verification.md).
The earlier 95% API line coverage belongs to the earlier 111-test snapshot; no
new coverage percentage is claimed for the final source. Prior browser and cloud
evidence retain their original revision and scope.

PR #32's partial degree validator and label/request validation changes and PR #33's
optional Docker tooling are included in this source. PR #35 records deployment
of source `34c5ac0` to revision `wayfind-api-00006-cqb`, including the degree
endpoints. This API deployment does not verify the optional Docker workflow
cloud-submit path, which remains unverified.

The recorded official v0.2 held-out test NDCG@5 is 0.608 for the ranker and 0.638
for the baseline. Labels are provisional LLM judgments; the targeted finance
checks establish specific regressions, not broad superiority or suitability.
Monitoring covers errors, request/result IDs, versions and latency, not automated
drift alerts. This is course discovery, not verified degree eligibility, future
availability or a degree/mentor planner. CI/CD and Vercel hosting are not restored.
Canvas submission and the team presentation remain team actions.

## Deployed partial degree validator

Revision `wayfind-api-00006-cqb` also serves `GET /api/plan/rules`
and `POST /api/plan/validate`.

Saved cloud responses show the
[versioned rules](runs/20261115-013605-5e590f/degree-rules.json)
and a [one-course plan check](runs/20261115-013605-5e590f/degree-validation.json).
The plan returns overall `violated`, ethics `satisfied`, and elective
allocation `unknown`, as expected. Advisor review remains pending.

The earlier revision's canonical-identity verification and reviewer IAM
record are retained as historical evidence.
