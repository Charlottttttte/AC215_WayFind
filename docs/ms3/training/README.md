# MS3 ranker training: evidence and results

Owner: Shravya. The code and how-to are in [src/model-training](../../../src/model-training/README.md).

## Recorded Vertex AI run

| | |
|---|---|
| Vertex AI CustomJob | `projects/629812124305/locations/us-central1/customJobs/1396613215927926784` (`wayfind-ranker-20261112-032457-66262ba`) |
| State | `JOB_STATE_SUCCEEDED`. Created 03:25:59Z, started 03:29:01Z, ended 03:31:33Z on 2026-11-12 (about 2.5 min of training). |
| Project / region / machine | `macro-truck-514502-n9` / `us-central1` / `n1-standard-4` (CPU) |
| Runtime identity | `wayfind-training@macro-truck-514502-n9.iam.gserviceaccount.com` |
| Image (by digest) | `us-central1-docker.pkg.dev/macro-truck-514502-n9/wayfind/training@sha256:e682401b…5e2f` |
| Code | commit `66262ba7ea165cd623a6a5a25dc19d13d21265e8`, clean tree (baked into the image) |
| Labels | `ms3-labels-v0.1` (John, PR #22): **LLM-generated, provisional** (Codex judged each course from its title and the first 145 characters of its description; 2 = direct match, 1 = related, blank = not judged). Split files are hashed in [split_manifest.json](runs/20261112-032457-66262ba/split_manifest.json). |
| Courses | `data/scraped_sheet1.csv`, dataset `sha256-09fc6649582f` (36 courses, 46 chunks) |
| Embeddings | `all-MiniLM-L6-v2 (onnx)`, frozen |
| Model artifact | `gs://macro-truck-514502-n9-wayfind/models/20261112-032457-66262ba/model/ranker.json`; also W&B artifact `wayfind-ranker:v0`, and a copy in [runs/…/model/ranker.json](runs/20261112-032457-66262ba/model/ranker.json) |
| Model version | `linear-ms3-labels-v0.1-e0c44f31f1` |
| W&B | [run `76k7ri53`](https://forge.coreweave.com/wandb/shravya29munugala-brown-university/wayfind-ranker/runs/76k7ri53) (`vertex-20261112-032457-66262ba`), project `wayfind-ranker`. Logged **online** from the job: the key is read from Secret Manager (`wandb-api-key`) by the job's service account. |

Everything the job produced is in [runs/20261112-032457-66262ba/](runs/20261112-032457-66262ba/):
- the job spec and job record (`job-spec.yaml`, `job.json`);
- the Cloud Build record (`build.json`);
- the training log from Cloud Logging (`job-logs.txt`);
- `training_report.json`, with every grid point and the provenance;
- `evaluation_report.json`, with per-query test rankings.

An earlier Vertex run, [runs/20261112-022958-29cbb4d/](runs/20261112-022958-29cbb4d/) (commit `29cbb4d`, W&B
[`khcz01iu`](https://forge.coreweave.com/wandb/shravya29munugala-brown-university/wayfind-ranker/runs/khcz01iu)),
is kept as a reproducibility check. It logged offline and was uploaded with `wandb sync`. Two problems with it,
both fixed in the run above:
- its model artifact was lost, because offline W&B stages artifact files outside the run folder and that
  staging folder disappeared with the container;
- its run summary showed the last grid step's settings rather than the selected model's.

## W&B screenshots (run `76k7ri53`)

Captured on 2026-11-12, because the W&B project may not be visible to teaching staff.

| Screenshot | What it shows |
|---|---|
| [Overview 1](../screenshots/wandb-run-overview-1.png) | the run ran on Vertex AI: hostname `cmle-training-workerpool0-…`, Linux x86, `/app/.venv/bin/python` |
| [Overview 2](../screenshots/wandb-run-overview-2.png) | the exact command (`/gcs/...` inputs and outputs) and config `code.commit = 66262ba…`, `dirty: false` |
| [Overview 3](../screenshots/wandb-run-overview-3.png) | data versions and the grid in the config; `model_version` and the `selected/*` model in the summary |
| [Overview 4](../screenshots/wandb-run-overview-4.png) | the run's output artifacts, including `wayfind-ranker:v0` (type `model`) |
| [Model artifact](../screenshots/wandb-model-artifact.png) | `wayfind-ranker` v0: 3 files, 23.9 KB, created by `vertex-20261112-032457-66262ba` |
| [Grid results](../screenshots/wandb-grid-results.png) | every grid point's train loss, pair accuracy and validation Hit@5 / MRR / NDCG@5 |
| [Grid charts](../screenshots/wandb-grid-charts.png) | the same grid metrics plotted by grid step |
| [Test per query](../screenshots/wandb-test-per-query.png) | test-set rankings and NDCG@5 for the baseline vs the reranker, per query |

![W&B run overview: config and selected model](../screenshots/wandb-run-overview-3.png)

## Results

The selected model uses the base features, L2 = 0.1, and unjudged-pair weight 0.25. It was refit on train + validation.

| Split | Queries (groups) | System | Hit@5 | MRR | NDCG@5 |
|---|---|---|---|---|---|
| Validation | 12 (5) | MS2 baseline | 1.000 | 1.000 | **0.831** |
| | | Reranker (fit on train) | 1.000 | 1.000 | 0.828 |
| Test | 20 (5) | MS2 baseline | 1.000 | **0.875** | **0.668** |
| | | Reranker | 1.000 | 0.843 | 0.632 |

Test difference (reranker − baseline), with a 95% bootstrap interval over scenario groups:
NDCG@5 −0.036 [−0.074, 0.000] and MRR −0.033 [−0.098, 0.000].

Label coverage: 33 of the 40 judged-relevant test pairs (82.5%) are among the 20 candidates
above the 0.25 threshold. The other 7 can't be ranked by *either* system.

Learned weights on standardized features: `chunk_cos` 0.37, `title_cos` 0.36,
`doc_cos` 0.38, `lex_title` 0.20, `lex_doc` 0.19. The 384-dim `interaction` set fit
training pairs almost perfectly (pair accuracy 0.9996) but scored lower on validation (≤ 0.807),
so it overfits and wasn't selected.

### Cross-validation check: code or data?

With only 5 test groups, one question is whether the test loss comes from a bug or from the data.
[`wayfind_training.crossval`](../../../src/model-training/wayfind_training/crossval.py) runs two checks
with the selected settings (base features, L2 0.1, unjudged weight 0.25). The test split is not used.
Results are in [crossval_report.json](crossval_report.json).

| Check | Queries (groups) | Baseline NDCG@5 | Reranker NDCG@5 | Δ, 95% group-bootstrap interval | Reranker better / worse / tied |
|---|---|---|---|---|---|
| Train queries, in-sample | 64 (23) | 0.811 | **0.828** | +0.018 [−0.012, +0.048] | 19 / 8 / 37 |
| 5-fold grouped CV over train + validation | 76 (28) | 0.814 | **0.829** | +0.015 [−0.012, +0.040] | 19 / 11 / 46 |

MRR in CV: baseline 0.962, reranker 0.982.

- The reranker improves on the queries it was fit on. A broken model (wrong signs, misaligned
  features, scoring bug) would not, and the unit tests also check that a chunk-cosine-only model
  reproduces the baseline order exactly. **So the test result is not explained by a code bug.**
- On 28 held-out scenario groups the reranker is slightly *better*. On the 5 test groups it is slightly
  *worse*. Both intervals include zero.

### What this means

**The trained reranker is on par with the MS2 embedding baseline: no reliable improvement.**
Cross-validation leans slightly positive (+0.015 NDCG@5) and the held-out test leans slightly
negative (−0.036). Neither difference is distinguishable from zero. The official test numbers above
remain the headline result, because the cross-validation was run after seeing them. Why the gain is small:

- **The baseline is already strong on these labels.** Hit@5 is 1.0 for both systems, so every test
  query already has a relevant course in the top 5. The only room left is the order within the top 5.
- **The labels come from an LLM reading course text.** Codex judged relevance from each course's title
  and the first 145 characters of its description. The baseline is also a similarity score over
  course descriptions, so it is likely to agree with labels built from the same text, which leaves
  little room for a reranker. The metrics measure agreement with the LLM's judgments, not real
  student relevance; human-reviewed labels (`review_status = reviewed`) would make the comparison
  stronger.
- **The data is small, and so is the test set.** About 210 judged pairs, all graded 1 or 2 (no verified
  negatives), and the test set has just 5 scenario groups. Changes of ±0.03 come down to 3–4 queries,
  which is why test and cross-validation point in opposite directions.
- **Error analysis** (from `evaluation_report.json`). The ranker loses on applied-AI and
  production queries (`ml-production-*`, `real-world-ai-*`, `language-models-1`), where it promotes
  research seminars (COMPSCI 2821R/2822R/2823R) whose titles share words like "AI" and "machine
  learning" with the query. It wins on `data-systems-1`, where it lifts APCOMP 215 into the top 3. The
  lexical features are the most likely cause.

Possible next steps (not in MS3 scope): more labels with explicit non-relevant judgments; a
held-out set with more scenario groups; and dropping or re-weighting the lexical features, or training
a cross-encoder once there's enough data.

**Serving decision (team):** the plan requires the deployed API to use the trained artifact,
and the loader supports that. The numbers above should be stated in the slides and README
next to it. Because the ranker is within noise of the baseline, the API could also keep the MS2 order
behind a config switch.

## Reproducibility

- **Same inputs, same platform → identical model.** Training is Newton's method from zero
  weights with no sampling, and `test_training_is_reproducible` checks that two runs give the same
  `model_version` and metrics.
- **Two Vertex runs, different commits (training code unchanged):** identical `model_version`
  (`…e0c44f31f1`), selection and metrics.
- **Local Mac (ARM) vs Vertex (Linux x86):** the same commit gave **identical metrics and
  selection**, and the weights differ by at most 5×10⁻⁸. ONNX Runtime's MiniLM output
  differs at about the 8th decimal across CPU architectures, so the content-hash version also differs
  (`…9776823d7e` locally vs `…e0c44f31f1` on Vertex). To reproduce this exact version, run the
  container image above.

To repeat the run (needs an Owner on a GCP project with billing):

```sh
export PROJECT_ID=<project>
src/model-training/vertex/setup.sh
src/model-training/vertex/submit.sh
```

Or locally in about 30 s, with no cloud needed: see [src/model-training/README.md](../../../src/model-training/README.md#run-locally).

## Monitoring and logs

- Live: `gcloud ai custom-jobs stream-logs <job> --region=us-central1 --project=<project>`.
- Cloud Logging filter: `resource.type="ml_job" AND resource.labels.job_id="1396613215927926784"`.
- The job logs the index build, feature computation, each grid point's validation metrics,
  the selected configuration, the export location and the final summary.
- Earlier attempts that failed before training, kept for the record:
  - Cloud Build's default service account couldn't read the staged source. Fixed with a dedicated
    `wayfind-build` SA that stages source in our bucket.
  - Vertex AI rejected an empty `WANDB_ENTITY` env value. Optional variables are now added only when set.
  - One job in another project was cancelled before it started.

## Pending

- [x] W&B screenshots: see [W&B screenshots](#wb-screenshots-run-76k7ri53).
- [ ] Akshaya: wire `Reranker` into `/search` and return `model_version` in responses.
- [ ] Tavish: run train → evaluate as Vertex AI Pipeline steps after John's preprocess step
      (component arguments are in the training README), and deploy with this artifact.
