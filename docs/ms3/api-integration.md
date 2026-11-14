> Current submission: [505-course v0.2 integration and access instructions](submission.md).
> The November 11–12 records below retain their original versions and evidence.
> Current canonical course identity, student notices and test results are in
> [the expanded integration record](expanded-catalog-integration.md).

# MS3 API integration — Akshaya

Latest Git, data, pipeline-model and GCP status:
[November 12 team update](nov12-team-update.md). All four upstream MS3 PRs are
now merged; this submission adds Akshaya's API/frontend integration.

See [how this work applies the AC215 lectures](lecture-alignment.md) for the
verified teaching examples, intentional adaptations and remaining completion
boundaries.

The later [finance/econometrics diagnostic](frontend-search-quality.md) records
a frontend query-construction change and its remaining catalog-coverage limit.
The trained-integration test counts below describe the earlier saved run;
the updated frontend suite has 12 passing tests, including the optional subject
direction selector and custom input.

## Current outcome (November 12)

The API now uses Shravya's actual trained JSON artifact and `Reranker` implementation.
It loads once at startup, retrieves 20 course candidates above cosine 0.25, invokes
`Reranker.rerank(query, hits, top_k)`, and returns original course context/sources
with model and data provenance. The same artifact is used by local Compose and the
self-contained Cloud Run image. No synthetic production scorer or extra manifest
is required for the native JSON path.

Integrated upstream code is recorded in
[evidence/trained-integration/upstream-sources.json](evidence/trained-integration/upstream-sources.json):
John's labels through Shravya's branch (`247d1bd5cb3bbdb31e2845dec6ccf951739157a6`),
and Tavish's deployment (`a790ff377f5aa41a3ff134bd99deafad55201441`). Their PRs
[#22](https://github.com/Charlottttttte/AC215_WayFind/pull/22),
[#24](https://github.com/Charlottttttte/AC215_WayFind/pull/24) and
[#23](https://github.com/Charlottttttte/AC215_WayFind/pull/23), plus pipeline
[#25](https://github.com/Charlottttttte/AC215_WayFind/pull/25), are now merged into
remote `main` at `6b8d497e850215587d172938231cd2d9a6413a05`. That remote hash does
not contain Akshaya's API/frontend integration. This submission branch adds it
and its final validation evidence. The original working tree was preserved before integration.

## Pinned model and response contract

| Field | Value / meaning |
| --- | --- |
| `model_version` | `linear-ms3-labels-v0.1-e0c44f31f1`, the supplied model's content-based identity |
| `ranker_version` | Compatibility alias of `model_version` |
| `ranker_training_data_version` | `ms3-labels-v0.1` |
| `dataset_version` | `sha256-09fc6649582f`, the course snapshot |
| `ranker_artifact_sha256` | `e89ee2e5006fcb46e97859c8f8cc38ded3bda31c9227109f91fbd5030771ded2`, SHA-256 of exact pipeline JSON bytes |
| `score` | Original retrieval cosine; unchanged |
| `ranker_score` | Trained model score; used to order candidates, not a probability |
| `ranking_mode` | `reranked`; explicit comparison mode uses `embedding` with null model IDs |

The model at `src/model-deploy/artifacts/ranker.json` is byte-identical to
`docs/ms3/pipeline/runs/wayfind-20261112-201414-6f87975-5258/ranker.json`, produced
using training code `6f87975ac08a3af127fb526205ffc57a1d2f8af2`.
See [training and W&B evidence](training/README.md). Checksums establish identity,
not model quality. No cross-project GCS permission is needed for this supplied JSON.

Preferred routes are `/api/search`, `/api/status` (readiness), `/healthz` (liveness),
`/api/docs` and `/api/openapi.json`. Legacy `/search`, `/health`, `/live` remain.
`POST /api/search` accepts `{"query":"Bayesian statistics","top_k":3}`. Query must
be nonblank and at most 4,000 characters; `top_k` is a strict integer from 1–20.
Results preserve course IDs, titles, descriptions, retrieved context, source URLs,
terms, retrieval dates and uncertainty. Fewer than `top_k` results and `[]` are valid.

The frontend searches interests by default; profile context is an explicit opt-in.
It calls its same-origin `/api/search`; the Python proxy forwards to
`SEARCH_API_URL`. The UI prefers `model_version` and keeps the original model/data
provenance on saved courses. No live error falls back to synthetic preview.

## Startup, errors and logging

`serving_ranker.load_serving_ranker()` validates the indexed course version and
full CSV hash, candidate count, threshold and finite parameters. It calls the
training owner's `Reranker.from_path()` using the same embedder and indexed
catalog; that loader validates model format, version, feature names and embedding
identity. Native JSON needs `WAYFIND_RANKER_PATH` only. Default Compose requires
this artifact with `WAYFIND_RANKER_REQUIRED=true` and `WAYFIND_RERANK_CANDIDATES=20`.

A configured load failure returns readiness/search **503** with
`RANKER_UNAVAILABLE`; liveness remains 200. Prediction exceptions, invalid results
or nonfinite scores return `RANKER_PREDICTION_FAILED`. Neither failure becomes a
baseline response. The earlier `WAYFIND_RANKER_FACTORY`/manifest path remains only
for compatibility and fixture tests; it is not used by default trained serving.

JSON application logs include validated/generated `X-Request-ID`, course version,
model version, artifact hash, candidate count, returned course IDs and latency.
They exclude profile text and arbitrary model exception details. The frontend
proxy preserves request IDs and known public ranker error codes.

## Run and verify locally

From the repository root:

```sh
cd src
docker compose up -d --build
```

The collector and processor exit 0; API/frontend become healthy. Open
<http://127.0.0.1:8080>, keep preview off and search. Course metadata should show the
pinned ranker version. The training owner's held-out settings are used for serving.
For an intentional baseline comparison, from `src/`:

```sh
docker compose -f docker-compose.yml -f compose.baseline.yaml up -d
# Restore trained serving:
docker compose up -d
```

From the repository root, verify exact identity:

```sh
python3 src/api-service/scripts/smoke_reranker.py \
  --url http://127.0.0.1:8000 \
  --expected-ranker-version linear-ms3-labels-v0.1-e0c44f31f1 \
  --expected-dataset-version sha256-09fc6649582f \
  --expected-artifact-sha256 e89ee2e5006fcb46e97859c8f8cc38ded3bda31c9227109f91fbd5030771ded2 \
  --output /tmp/wayfind-trained-smoke.json
```

Use [the structure guide](repository-structure.md) for development images, container
shells and tests. The isolated evidence run uses API 8011/UI 8091 and the standalone
Cloud Run image on port 8013. Those are local tests, not live cloud invocations.

## Tests and running-system evidence

The numbered test suite and image reports below describe the earlier artifact
from Shravya's standalone Vertex run. The later pipeline artifact has identical
learned parameters but different provenance bytes. Its exact-file local smoke
and cloud acceptance are recorded in [the latest update](nov12-team-update.md).

- **105 API/backend tests pass, 95% line coverage** of `wayfind_retrieval`:
  [test log](evidence/trained-integration/backend-tests.log). Includes native JSON
  loader called once, actual `Reranker.rerank()` invocation, result reordering,
  original source/context preservation, malformed inputs, empty results, corrupted
  or mismatched model/data/settings, model failures and private errors/logs.
- **8 frontend tests** and syntax checks pass:
  [tests](evidence/trained-integration/frontend-tests.log),
  [syntax](evidence/trained-integration/frontend-syntax.log). Includes the native
  model version from `/api/search` through display and saved-course provenance.
- [Compose trained-model smoke](evidence/trained-integration/local-trained-smoke.json)
  and [self-contained Cloud Run image smoke](evidence/trained-integration/cloud-image-trained-smoke.json)
  pass with real MiniLM, 36 courses, 46 chunks and the exact expected model/hash.
- **7 [deployment checks](evidence/trained-integration/deployment-tests.log)** pass; these are offline
  checks of script/error behavior, not Google Cloud execution.
- The self-contained image validates/stages CSV and builds its index at image
  build time. Its runtime needs no Compose volumes, external indexer, API key,
  model download or access to Shravya's training bucket.
- [Cloud image logs](evidence/trained-integration/cloud-image.log) and
  [local logs](evidence/trained-integration/local-service-logs.txt) retain real
  request/model identity. Historical pre-model results in `api-integration/` and
  `template-layout/` remain baseline evidence only.

Fixture tests use synthetic weights/hashing embeddings. Real artifact and MiniLM
execution are established separately by the container smoke reports. Neither
kind of test establishes broad recommendation quality.

[Validation metadata and source hashes](evidence/trained-integration/validation.json)
identify the tested local tree. The [UI screenshot](evidence/trained-integration/trained-course-results.jpg)
and [UI state](evidence/trained-integration/trained-ui-state.txt) record the native
model label and saved-course provenance. The
[local image log check](evidence/trained-integration/cloud-image-log-verification.json)
correlates model, artifact, request and results; `cloud_revision` is null because
this is Docker-local evidence.

## Cloud acceptance and Tavish handoff

Earlier, both the personal Google account and `akshaya_jayakanth@brown.edu` were tested
through Google Cloud Shell:
`run.services.get` returned permission denied and authenticated calls to both
`/api/status` and `/health` returned **403**. See
[the access record](evidence/trained-integration/cloud-access-check.json) and
[Brown-account check](evidence/trained-integration/gcp-brown-account-check.json).
Those denial records are historical: Brown's invitation was subsequently accepted
with explicit user confirmation. Project/service reads and authenticated baseline
health now return success. No new key, service account or public-access grant
was created. Exact pipeline-model deployment and matching log acceptance passed
on revision `wayfind-api-00003-vmj`, recorded in
[the current update](nov12-team-update.md).
The earlier deployment evidence describes the MS2 baseline; it cannot establish
that the newly integrated ranker is live.

The current pipeline-artifact package is
`artifacts/wayfind-ms3-pipeline-deployment-handoff.tar.gz`; see
[its manifest](evidence/nov12-upstream-update/deployment-bundle.json).
It was verified and used for the successful remote deployment.

An earlier independently built minimal handoff archive remains locally at
`artifacts/wayfind-ms3-deployment-handoff.tar.gz`, with
[a file/hash manifest](evidence/trained-integration/deployment-bundle.json).
It contains only allowlisted deployment inputs, model and verification scripts;
no credentials, `.env`, Git history or unrelated local files. Extract it in an
authorized Cloud Shell and follow `HANDOFF.md`; it is not the complete course
submission. Its [build log](evidence/trained-integration/deployment-bundle-build.log)
confirms the extracted package builds independently.

The updated deployment package now copies the exact JSON artifact into the build
allowlist and image. `src/deployment/deploy.sh` resolves the immutable image
digest, deploys with the existing authenticated access policy, runs the trained
smoke with expected model/data/file hash, then checks matching Cloud Logging events.
It retries briefly for log ingestion; missing/mismatched logs fail verification.
Run from the integrated checkout in an authorized Cloud Shell:

```sh
export PROJECT_ID=ac215-508223
bash src/deployment/deploy.sh
```

Existing infrastructure is reused; do not rerun bootstrap or change IAM merely
to test predictions. The operator needs the existing project's deploy/build/act-as
permissions; staff need authorized invocation. Deployment evidence goes to
`docs/ms3/runs/<run-id>/`: build/source hashes, image digest, service revision,
smoke response, matching logs and `log-verification.json`.

After redeployment, an authorized invoker can run:

```sh
python3 src/api-service/scripts/smoke_reranker.py \
  --url https://wayfind-api-ploiejf4oq-uc.a.run.app --authenticated \
  --expected-ranker-version linear-ms3-labels-v0.1-e0c44f31f1 \
  --expected-artifact-sha256 e89ee2e5006fcb46e97859c8f8cc38ded3bda31c9227109f91fbd5030771ded2 \
  --output /tmp/wayfind-cloud-trained-smoke.json
```

The ML workflow folder now contains Tavish's preprocess → train → evaluate
orchestration and the supplied successful run evidence from merged PR #25.
The pipeline still uses the original course snapshot. Peer verification, merging into
`milestone3` and submission of the full hash also remain team steps.

## Demo interpretation

“My integration retrieves 20 candidates, calls the trained ranker loaded at
startup and returns the requested courses with their original sources. The API
and UI identify the exact trained model and data. Local tests and the packaged
Cloud Run image pass; the exact pipeline artifact's cloud response and matching
logs are verified separately from those local tests.”

The held-out test NDCG@5 is 0.632 versus baseline 0.668, with no reliable improvement.
The labels are provisional LLM judgments. Demonstrate trained inference honestly;
do not call it better personalized advice or a validated degree planner.
