# November 12 team integration update

## Git state

PRs [#22](https://github.com/Charlottttttte/AC215_WayFind/pull/22),
[#23](https://github.com/Charlottttttte/AC215_WayFind/pull/23),
[#24](https://github.com/Charlottttttte/AC215_WayFind/pull/24) and
[#25](https://github.com/Charlottttttte/AC215_WayFind/pull/25) are merged.
The verified remote `main` hash is
`6b8d497e850215587d172938231cd2d9a6413a05`.
This is the team's remote hash, not a hash containing Akshaya's unpublished
API/frontend changes. Fetching refs did not reset or pull over those local edits.

The latest data and pipeline files were copied from their exact upstream commits
into the integration checkout. See [file provenance](evidence/nov12-upstream-update/integration-sources.json)
and [the comparison with merged main](evidence/nov12-upstream-update/merged-main-comparison.json).
Seven frontend source/documentation files were checked against the pre-update
backup and remain unchanged by this upstream integration. The backup is local
at `/tmp/wayfind-ms3-before-nov12-updates.zip`.

## Added data is not automatically served data

| File | Records and limits |
| --- | --- |
| `data/finance_economics_courses.csv` | 398 offering rows, 377 distinct catalog codes; all rows have descriptions. Institutions: 12 Harvard, 201 MIT and 185 Brown rows. 288 rows have no term recorded. |
| `data/finance_economics_harvard_historical_courses.csv` | 342 historical offering rows, 144 catalog codes; all 342 lack descriptions. Keep separate from the descriptive search catalog. |
| `data/finance_economics_course_evaluations.csv` | 1,195 course-evaluation records; these are not course descriptions or relevance judgments. |
| `data/finance_economics_instructor_evaluations.csv` | 1,087 instructor-evaluation records; these are not 1,087 additional courses. |

The descriptive catalog includes Asset Pricing, Econometrics I, Introduction to
Econometrics, Financial Engineering and related subjects. Thus the earlier
finance-coverage finding applies to the **currently indexed 36-course dataset**,
not to all data now available in Git. New filenames alone do not change the
collector input, saved index, training labels or deployed model.

The [data/model audit](evidence/nov12-upstream-update/data-model-audit.json)
records exact file hashes and counts. The row counts and descriptions were
inspected locally; this is not a fresh verification of every source website,
future offering or cross-institution enrollment eligibility.

Before enabling these records in the app, prepare a versioned serving catalog,
preserve institution identity in results, rebuild the index, and agree a
compatible model/evaluation handoff with the training owner. The current strict
loader checks the training catalog hash. It must not be bypassed by editing the
model's metadata or silently replacing a failed ranker with a baseline. Until
that handoff, the default app and its direction choices still describe the
original data science snapshot.

## Vertex pipeline and selected model

Tavish's `src/ml-workflow/` now contains the preprocessing -> training ->
evaluation pipeline, launcher and recorded successful run. All three stage
states are `SUCCEEDED` in the supplied job record:
`wayfind-20261112-201414-6f87975-5258`.
No new training job was launched during this integration.
The launcher stages committed `HEAD`, not uncommitted working files. To rerun it,
use a clean checkout containing the merged pipeline/training commits or a reviewed
commit of the complete integration. Do not assume the older base commit of this
unpublished working tree contains every file visible on disk.

The pinned serving JSON now comes from that run:

- Model version: `linear-ms3-labels-v0.1-e0c44f31f1`.
- Exact artifact SHA-256: `e89ee2e5006fcb46e97859c8f8cc38ded3bda31c9227109f91fbd5030771ded2`.
- Training code recorded by the artifact: `6f87975ac08a3af127fb526205ffc57a1d2f8af2`.
- Course snapshot remains `sha256-09fc6649582f`, 36 courses and 46 chunks.

The learned feature names, weights, means, standard deviations and embedding
identity match the previously pinned artifact. The raw file hash differs because
the pipeline records its own training provenance. Original training outputs and
earlier smoke evidence remain preserved as historical records.

The restarted local API passes the [real-model smoke check](evidence/nov12-upstream-update/pipeline-local-smoke.json)
with this exact new hash, ranked responses, source context and invalid-input
validation. Pipeline Python syntax, launcher shell syntax and the three supplied
stage states were checked offline. These checks do not rerun cloud training or
establish recommendation-quality improvements.

## GCP and deployment status

The owner invitation was accepted for `akshaya_jayakanth@brown.edu` with the user's
explicit confirmation. The account can now view the team project and Cloud Run
service, describe revision `wayfind-api-00002-fbk`, and invoke its `/health`
endpoint with HTTP 200. That initial health response described the original
36-course baseline and did not report a trained ranker.

The exact pipeline artifact and allowlisted API source were packaged in
`artifacts/wayfind-ms3-pipeline-deployment-handoff.tar.gz`. Archive and extracted
file hashes were verified again in Brown's Cloud Shell. See
[the package manifest](evidence/nov12-upstream-update/deployment-bundle.json).
No credentials, frontend files, Git history or unindexed finance catalog were
uploaded in that package.

The deployment to the existing private `wayfind-api` service **passed**:

- Cloud Build: `122e8916-4012-4ac7-9c48-f24dec019de8`.
- Ready revision: `wayfind-api-00003-vmj`.
- Authenticated trained search and matching Cloud Logging verification succeeded
  for request `ms3-smoke-0bd98301675c4a058f7dbe6f232758ff`.
- The verified event reports the exact artifact digest above, dataset
  `sha256-09fc6649582f`, results `STAT 120`, `STAT 220`, `STAT 111`, and
  latency 229.26 ms. The deployment process exited 0.

See [the Cloud Shell verification screenshot](evidence/nov12-upstream-update/cloud-run-trained-success.jpg)
and [the observed acceptance record](evidence/nov12-upstream-update/cloud-acceptance.json).
The [raw build, service, smoke and log records](runs/20261112-235553-bb2c60/)
are included in the submission. The recovered archive checksum matches Cloud
Shell; all deployed source-file hashes match this integration. No new training run, service account, key or
public-access grant was part of this deployment. The frontend remains local.
