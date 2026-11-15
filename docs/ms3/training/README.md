# MS3 ranker training: evidence and results

Owner: Shravya. The code and how-to are in [src/model-training](../../../src/model-training/README.md).

There are two trained models. The **current** one is trained on John's expanded multi-school
catalog (PR #27). The first one, further down, was trained on the original 36 Harvard courses.

## Current model: expanded catalog (labels v0.2)

### What changed

- **Courses:** `data/serving-catalog/catalog.csv` (dataset `catalog-sha256-875a4d311718`): 505 courses from
  Harvard (49 rows), MIT (257) and Brown (221), including the new finance and economics courses. Up from 36
  Harvard courses.
- **Labels:** `ms3-labels-v0.2`: 112 queries in 37 scenario groups, 466 judged pairs (286 strong, 180 related),
  still LLM-generated and provisional. 16 queries are about finance or econometrics (`finance-*`).
- **Course IDs:** the recorded v0.2 run mapped school-qualified labels onto catalog codes.
  The [subsequent serving integration](../expanded-catalog-integration.md) now preserves canonical IDs
  in both retrieval and training; unique legacy codes can still be translated. Codes shared by
  schools remain distinct. The catalog bytes, embedding text, feature definitions and pinned model
  weights are unchanged; the recorded training run itself has not been rerun by that integration.
- **Training method:** the recorded run added the mapping and a finance slice in the cross-validation report.

### Recorded Vertex AI run

| | |
|---|---|
| Vertex AI CustomJob | `projects/629812124305/locations/us-central1/customJobs/6099670849646755840` (`wayfind-ranker-20261114-000416-b1af1ed`) |
| State | `JOB_STATE_SUCCEEDED`. Started 00:13:51Z, ended 00:38:32Z on 2026-11-14 (about 25 min; the larger catalog makes the 384-dim grid points slower) |
| Project / region / machine | `macro-truck-514502-n9` / `us-central1` / `n1-standard-4` (CPU), runtime SA `wayfind-training` |
| Image (by digest) | `us-central1-docker.pkg.dev/macro-truck-514502-n9/wayfind/training@sha256:77c2d509…87e6` |
| Code | commit `b1af1ed7c02b213484fd0939844ddf8f66562f37`, clean tree. That commit was later rebased onto `main` as `9f85196`, which has byte-identical `src/model-training`, `src/api-service` and `src/data-processor` trees (git tree `0fdfe78`, `cc4bb1d`, `f856684`) |
| Model artifact | `gs://macro-truck-514502-n9-wayfind/models/20261114-000416-b1af1ed/model/ranker.json`, and a copy in [runs/…/model/ranker.json](runs/20261114-000416-b1af1ed/model/ranker.json) |
| Model version | `linear-ms3-labels-v0.2-641ab3db15` |
| W&B | [run `3e0c15ui`](https://forge.coreweave.com/wandb/shravya29munugala-brown-university/wayfind-ranker/runs/3e0c15ui) (`vertex-20261114-000416-b1af1ed`), logged online, with the model artifact `wayfind-ranker` |

Everything the job produced is in [runs/20261114-000416-b1af1ed/](runs/20261114-000416-b1af1ed/). A local run
of the same commit gave identical selection and metrics.

### W&B screenshots (run `3e0c15ui`)

Captured on 2026-11-13.

| Screenshot | What it shows |
|---|---|
| [Overview 1](../screenshots/wandb-v2-overview-1.png) | the run ran on Vertex AI: hostname `cmle-training-workerpool0-…`, Linux x86, runtime 23m 36s |
| [Overview 2](../screenshots/wandb-v2-overview-2.png) | the exact command (`ms3-labels-v0.2` splits, `catalog.csv`, `/gcs/...` export) and `code.commit = b1af1ed…`, `dirty: false` |
| [Overview 3](../screenshots/wandb-v2-overview-3.png) | course dataset version and checksum, the grid in the config; `model_version …641ab3db15` and the `selected/*` model in the summary |
| [Overview 4](../screenshots/wandb-v2-overview-4.png) / [Artifacts](../screenshots/wandb-v2-artifacts.png) | the run's outputs, including the model `wayfind-ranker:v1` |
| [Grid charts](../screenshots/wandb-v2-grid-charts.png) | validation NDCG@5 / MRR / Hit@5, train loss and pair accuracy for each grid point |
| [Grid results](../screenshots/wandb-v2-grid-results.png) | the grid table (the selected row: base, L2 0.01, weight 0.25, val NDCG@5 0.748) |
| [Test per query](../screenshots/wandb-v2-test-per-query.png) | test-set rankings and NDCG@5 for the baseline vs the reranker, per query |
| [System](../screenshots/wandb-v2-system.png) | Vertex machine metrics during the job (no out-of-memory kills) |

![W&B run 3e0c15ui: config and selected model](../screenshots/wandb-v2-overview-3.png)

### Results

Selected: base features, L2 = 0.01, unjudged-pair weight 0.25, refit on train + validation. Learned weights:
`chunk_cos` 0.65, `title_cos` 0.67, `doc_cos` 0.55, `lex_title` 0.13, `lex_doc` 0.43. The 384-dim
`interaction` set overfit again (training pair accuracy 0.997, validation NDCG@5 at most 0.734).

| Evaluation | Queries (groups) | Baseline NDCG@5 | Reranker NDCG@5 | Δ, 95% group-bootstrap interval | Reranker better / worse / tied |
|---|---|---|---|---|---|
| **Finance + econometrics**, 5-fold grouped CV | 16 (5) | 0.610 | **0.718** | **+0.108 [+0.003, +0.187]** | 12 / 2 / 2 |
| Everything else, 5-fold grouped CV | 74 | 0.632 | **0.673** | +0.041 [+0.007, +0.078] | 26 / 13 / 35 |
| All train + validation, 5-fold grouped CV | 90 (31) | 0.628 | **0.681** | +0.053 [+0.019, +0.094] | 38 / 15 / 37 |
| Validation (used for selection) | 16 (6) | 0.672 | **0.748** | | |
| **Official test** | 22 (6) | **0.638** | 0.608 | −0.030 [−0.094, +0.013] | |

Test Hit@5 0.909 → 0.818 and MRR 0.833 → 0.773. Cross-validation details are in
[crossval_report_v0.2.json](crossval_report_v0.2.json) (`python -m wayfind_training.crossval … --l2 0.01`).

**How the finance queries were evaluated.** John's split hashes scenario groups, and none of the 4
finance scenarios landed in test (2 in train, 2 in validation; the 2 econometrics queries sit in the
`stat-inference` scenario in train). So the finance numbers come from grouped cross-validation: every
finance query is scored by a model that never saw its scenario. Test was not changed or re-split.

### What this means

- **On finance and econometrics the reranker clearly helps.** In cross-validation it ranks better on 12 of 16
  queries, and MRR goes from 0.81 to 0.92: the first result is a relevant course much more often. The interval only
  just excludes zero (5 scenario groups). One econometrics query got worse (`finance-econometrics-1`, 0.62 → 0.15).
- **Across all 90 held-out queries it is better too** (+0.053, interval above zero), unlike the first model,
  which was on par.
- **On the official test split it is slightly worse**, with an interval that includes zero. Test has no finance
  queries, and the losses are on `ml-production` / `real-world-ai`. There the reranker promotes new MIT and Brown
  courses that the labels never judged, for example MIT's "Capstone for AI Applications to Decision Making and
  Economics" (14.C396/14.C896) for *real-world AI*. Unjudged counts as not relevant, so some of this loss is missing
  labels rather than bad rankings. Label coverage: 43 of 58 judged-relevant test pairs (74%) are in the 20 candidates.
- The test result stays the headline number; cross-validation is the second, larger check. The caveat from
  before still applies: the labels are LLM judgments, not student feedback.

### Serving check (local)

[api-check.json](runs/20261114-000416-b1af1ed/api-check.json): the unchanged API (`create_app`) loads this
`ranker.json` with `catalog.csv`, `WAYFIND_RANKER_REQUIRED=true`, 20 candidates and threshold 0.25. It
reports `ranking_mode: reranked` and 505 courses, and returns finance courses for finance questions. For
example, "corporate finance and valuation" returns MIT 15.425 Corporate Finance and Brown ECON 1780 Advanced
Topics in Corporate Finance first. The artifact's metadata carries the catalog version and checksum that the API
checks, so it only loads against this catalog.

For deployment (Tavish): set `WAYFIND_DATA_PATH` to `data/serving-catalog/catalog.csv` and use this `ranker.json`
in `src/model-deploy/artifacts/`, both together. I left `src/model-deploy/` unchanged, because the new model
refuses to load against the old 36-course CSV that the current deployment still uses.

### Feature ablation: which signals help?

The reranker combines five signals. To see which ones matter, [`wayfind_training.ablation`](../../../src/model-training/wayfind_training/ablation.py)
retrains it with features removed and scores each variant the same way as above: L2 chosen on validation,
grouped CV over train + validation (with the finance slice), and the official test split. A removed feature gets
weight 0 in an otherwise normal model file, so every variant goes through the same loader and reranker the API
uses. Commit `ce6f069` (clean), labels v0.2, W&B run
[`4h61ls91`](https://forge.coreweave.com/wandb/shravya29munugala-brown-university/wayfind-ranker/runs/4h61ls91)
(table `ablation`). Full numbers are in [ablation_report.json](ablation_report.json).

![Feature ablation chart](../screenshots/ablation-chart.png)

| Variant | All queries, CV Δ | Finance, CV Δ | Test Δ | Test Hit@5 |
|---|---|---|---|---|
| All five (current model) | +0.053 [+0.019, +0.094] | **+0.108** [+0.003, +0.187] | −0.029 | 0.818 |
| No keyword signals (`lex_title`, `lex_doc`) | +0.009 | +0.074 | −0.024 | 0.818 |
| Without original search score (`chunk_cos`) | +0.041 | +0.080 | −0.071 | 0.818 |
| **Without title match (`title_cos`)** | **+0.065** [+0.036, +0.101] | +0.095 | **+0.021** [−0.016, +0.056] | **0.909** |
| Without full-description match (`doc_cos`) | +0.041 | +0.109 | −0.026 | 0.818 |
| Without title keywords (`lex_title`) | +0.040 | +0.090 | −0.037 | 0.818 |
| Without description keywords (`lex_doc`) | +0.021 | +0.089 | −0.047 | 0.818 |
| Original search score + title match only | −0.003 | +0.037 | −0.037 | 0.818 |
| Original search score only | **0.000** | **0.000** | **0.000** | 0.909 |

Δ is the NDCG@5 change vs the original search; brackets are 95% group-bootstrap intervals.

What it shows:

- **The setup is sound.** Reordering by the original search score alone reproduces the baseline exactly
  (Δ = 0 everywhere), as it must.
- **The keyword signals carry the gain**, the description keywords (`lex_doc`) most of all. Without both keyword
  signals the overall CV gain falls from +0.053 to +0.009, and without `lex_doc` alone to +0.021. My earlier guess
  (that the keyword features caused the test-set mistakes) was wrong.
- **Embedding similarity alone adds nothing.** Search score + title match is no better than the baseline (−0.003).
  The extra embeddings help only together with the description and keyword signals.
- **The title match is redundant or slightly harmful.** Without it, the reranker is better on all held-out queries
  (+0.065), close on finance (+0.095 vs +0.108), and the only variant that beats the original search on the
  official test (+0.021, Hit@5 back to 0.909). Titles are short, so a title that shares one broad word with the
  question ("AI", "economics") can get a high similarity. That fits the test errors above, where new MIT/Brown
  courses with broad titles moved up.
- **This doesn't replace the current model.** Validation selection would still have kept all five features
  (validation NDCG@5 0.748 vs 0.739 without the title match), and this variant was singled out *after* seeing test
  numbers, so its test score is optimistic. It's the most promising next step: drop `title_cos`, then confirm
  with new labels or a fresh held-out set.

Run it: `PYTHONPATH=../api-service uv run python -m wayfind_training.ablation --splits /tmp/wayfind-splits --courses ../../data/serving-catalog/catalog.csv --out /tmp/ablation`
(from `src/model-training`, about 35 min on a laptop). Chart: `src/model-training/scripts/ablation_chart.py`.

## First model: Harvard-only catalog (labels v0.1)

### Recorded Vertex AI run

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
- [x] Akshaya: wire `Reranker` into `/search` and return `model_version` in responses (PR #26).
- [x] Tavish: run train → evaluate as Vertex AI Pipeline steps after John's preprocess step (PR #25).
- [x] Retrain and evaluate on the expanded catalog and labels v0.2 (see the current model above).
- [x] Expanded catalog/v0.2 pipeline and deployment completed: see the [successful pipeline](../pipeline/runs/wayfind-20261114-015051-86602aa-8383/job.json) and [Cloud Run response](../runs/20261114-053848-18c53f/smoke.json). These recorded runs predate PR #32/#33 and do not validate the optional Docker submit path.
- [x] W&B screenshots of run `3e0c15ui`: see [the current model's screenshots](#wb-screenshots-run-3e0c15ui).
