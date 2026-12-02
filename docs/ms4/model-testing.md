# Model testing: retrieval, ranking and inference

Owner: Shravya. Covers the tests for [`src/api-service/wayfind_retrieval/`](../../src/api-service/wayfind_retrieval/)
(retrieval, ranking and serving) and [`src/model-training/`](../../src/model-training/) (training and
evaluation). The design they test is in [inference architecture](inference-architecture.md).

## What the tests have to show

1. **The served model is the trained model.** Serving computes the same features and ranking as
   training, on the same catalog.
2. **A model that does not fit the data is never served.** A missing, damaged or mismatched model
   file stops search with a clear error instead of silently changing results.
3. **Failures are explicit.** Every error is a documented status code; the API never returns a
   partial list or falls back to the untrained order.
4. **One course takes one slot.** No result list contains the same course twice.
5. **Quality does not silently drop.** A fixed set of held-out queries is scored against a recorded
   baseline.

## Tools

| Tool | Use |
| --- | --- |
| `pytest` 9 + `pytest-cov` 7 | Test runner and line coverage |
| FastAPI `TestClient` (`httpx`) | Calls the real app, including startup loading, in process |
| `HashingEmbedder` + [`tests/fixtures/courses.csv`](../../src/api-service/tests/fixtures/courses.csv) | Deterministic offline embeddings and invented `TEST` courses, so the default suite needs no model download and runs in seconds |
| Real MiniLM + real catalog + deployed `ranker.json` | Regression check and real-artifact compatibility test |
| `ruff` | Lint (`--line-length 120`); the package passes with no findings |

## Test levels

| Level | What runs | Where |
| --- | --- | --- |
| Unit | Single functions with in-memory inputs: twin grouping and merging, ranker output checks, metric math, feature names, artifact parsing, chunking, CSV parsing | `test_duplicates.py` (first half), `test_ranker.py`, `test_chunking.py`, `test_data.py`, `test_evaluate.py`, `test_regression.py` (logic) |
| Integration | Catalog → index → retriever → ranker → API inside one process, with real startup loading, Chroma, and saved model files | `test_inference_guards.py`, `test_duplicates.py` (API half), `test_trained_serving.py`, `test_reranking_api.py`, `test_index_search.py`, `test_api.py` |
| Real-artifact | The committed catalog and the deployed `ranker.json` agree on catalog version and checksum | `test_expanded_catalog.py::test_committed_expanded_catalog_matches_native_model_and_has_economics` |
| Regression | Real MiniLM, real 505-course catalog, deployed ranker, 22 held-out queries | `test_regression.py::test_deployed_model_on_held_out_queries_has_not_regressed` (`-m regression`) |

Browser end-to-end tests of the full user flow belong to the frontend and CI sections.

## Required cases and the tests that cover them

### Empty results

| Case | Expected | Test |
| --- | --- | --- |
| Nothing above the score threshold, no ranker | 200, `results: []` | `test_api.py::test_no_match_returns_empty_results` |
| Empty candidate pool with the trained ranker | 200, `results: []`, model versions still reported, nothing scored | `test_inference_guards.py::test_empty_candidate_pool_returns_empty_results_with_model_identity`, `test_trained_serving.py::test_native_prediction_failure_and_empty_results`, `test_reranking_api.py::test_reranked_empty_results_keep_versions_without_scoring` |
| Ranker given no candidates | Empty list, no error | `test_ranker.py::test_rerank_empty_candidates`, `test_duplicates.py::test_collapse_of_nothing_is_empty` |
| Fewer distinct courses than `top_k` | Shorter list, not padding | `test_duplicates.py::test_fewer_distinct_courses_than_top_k_returns_fewer` |

### Duplicate candidates

| Case | Expected | Test |
| --- | --- | --- |
| Several chunks of one course match | One result per course, best chunk as context | `test_index_search.py::test_search_returns_one_result_per_course_best_first` |
| Retrieval hands the same course over twice | Shown once; slot goes to the next course | `test_duplicates.py::test_duplicate_hits_from_retrieval_take_one_slot`, `test_same_course_id_twice_takes_one_slot` |
| Ranker returns a candidate twice | 503 `RANKER_PREDICTION_FAILED` | `test_inference_guards.py::test_model_returning_a_candidate_twice_fails_cleanly`, `test_duplicates.py::test_ranker_output_check_rejects_duplicates_foreign_courses_and_bad_scores` |
| Cross-listed twins (same school, title, description) | One result, other numbers in `also_listed_as` | `test_duplicates.py::test_cross_listed_records_are_twins`, `test_three_way_cross_listing`, `test_twin_match_ignores_case_and_whitespace` |
| Not twins: a sequence sharing a description, the same course name at another school, blank descriptions | Kept separate | `test_duplicates.py::test_different_courses_are_not_twins`, `test_courses_without_descriptions_are_never_twins` |
| Twins through the API, embedding order | One card, freed slot filled | `test_duplicates.py::test_baseline_search_shows_a_cross_listed_course_once` |
| Twins through the API, trained ranker | The twin the model ranks higher is shown, with its `ranker_score` | `test_duplicates.py::test_reranked_search_keeps_the_twin_the_model_prefers` |

### Incompatible artifacts

| Case | Expected | Test |
| --- | --- | --- |
| Model trained on another catalog version or checksum, another candidate pool size or threshold | Startup check fails; `/api/status` and search 503 `RANKER_UNAVAILABLE`; `/healthz` 200 | `test_trained_serving.py::test_native_model_mismatch_is_503_with_no_fallback` (4 cases) |
| Catalog updated, model not retrained | Same | `test_inference_guards.py::test_model_trained_on_another_catalog_is_refused_after_catalog_update` |
| Model trained on other embeddings, with an empty label version, or with other feature names | Same | `test_inference_guards.py::test_incompatible_model_is_refused` (3 cases) |
| Model file truncated, compatibility block missing, weights edited after training, over 1 MB | Same | `test_inference_guards.py::test_damaged_artifact_is_refused` (4 cases) |
| Model file missing | Same | `test_inference_guards.py::test_missing_artifact_is_refused`, `test_reranking_api.py::test_missing_artifact_fails_readiness_and_search_but_not_liveness` |
| Non-finite weights | Same | `test_trained_serving.py::test_nonfinite_native_parameters_fail_readiness` |
| Ranker required but not configured | Never serves the baseline | `test_reranking_api.py::test_required_ranker_without_configuration_never_serves_baseline` |
| Index from another embedding model | Retriever refuses to open | `test_index_search.py::test_retriever_requires_index_and_matching_model` |
| Index built by older chunking code, or before the chunk fingerprint existed | Rebuilt, not reused | `test_inference_guards.py::test_index_is_rebuilt_when_chunking_code_changes`, `test_index_without_a_chunk_fingerprint_is_rebuilt` |
| Committed catalog and deployed model disagree | Test fails before deployment | `test_expanded_catalog.py::test_committed_expanded_catalog_matches_native_model_and_has_economics` |

### Inference failures

| Case | Expected | Test |
| --- | --- | --- |
| Retrieval raises, with or without the ranker | 503 `Search service unavailable`, no details | `test_api.py::test_retrieval_failure_returns_503_without_details`, `test_inference_guards.py::test_retrieval_failure_with_a_ranker_is_503` |
| Ranker raises | 503 `RANKER_PREDICTION_FAILED`, error text not exposed | `test_trained_serving.py::test_native_prediction_failure_and_empty_results`, `test_reranking_api.py::test_prediction_exception_is_explicit_and_private` |
| Query embedding fails inside the ranker | Same | `test_inference_guards.py::test_query_embedding_failure_inside_the_ranker_fails_cleanly` |
| Candidate course the model has no features for | Same | `test_inference_guards.py::test_candidate_unknown_to_the_model_fails_cleanly` |
| Model produces NaN or infinite scores, the wrong number of scores, or non-numeric scores | Same | `test_inference_guards.py::test_non_finite_model_scores_fail_cleanly`, `test_reranking_api.py::test_bad_prediction_batches_fail_without_baseline_fallback` (5 cases) |
| Any failure | Query text never appears in logs or error bodies | `test_api.py::test_logs_do_not_contain_query_text`, the `failing_search` helper in `test_inference_guards.py` |

The guard tests were checked by removing the guard: with `check_ranking` disabled, the NaN-score
and repeated-candidate tests fail; with twin merging disabled, four tests in `test_duplicates.py`
fail.

## Regression evaluation

[`wayfind_retrieval/regression.py`](../../src/api-service/wayfind_retrieval/regression.py) scores a
fixed set of examples on every run.

**The examples** are the 22 queries of the held-out **test** split of `ms3-labels-v0.2`
([`tests/regression/heldout_queries.json`](../../src/api-service/tests/regression/heldout_queries.json)),
with 58 judged-relevant courses. They were regenerated from the committed labels with the team's
preprocessor and are byte-identical to the split the deployed model was evaluated on: their SHA-256
`2131c755…9627` equals the one stored in the model artifact. The check refuses to run on any other
query file, so the examples cannot quietly overlap training data.

**Method.** Same as training: binary relevance (label 1 or 2), unjudged courses count as not
relevant, k = 5, 20 candidates, threshold 0.25, metrics from `wayfind_retrieval.evaluate`.
Two numbers are computed:

- `model_eval`: the ranker's order over the 20 candidates, exactly as `wayfind_training.evaluate`
  does. This must **reproduce the training report** (tolerance 0.0001).
- `served`: what the API actually returns, including the twin merge. A result counts as relevant if
  any of its catalog numbers is labeled relevant.

**Results** (recorded in [`tests/regression/baseline.json`](../../src/api-service/tests/regression/baseline.json)):

| | Hit@5 | MRR | nDCG@5 |
| --- | --- | --- | --- |
| Embedding baseline, training report | 0.9091 | 0.8333 | 0.6376 |
| Embedding baseline, recomputed by serving code | 0.9091 | 0.8333 | 0.6376 |
| Trained ranker, training report | 0.8182 | 0.7727 | 0.6081 |
| Trained ranker, recomputed by serving code | 0.8182 | 0.7727 | 0.6081 |
| **As served** (ranker + twin merge) | 0.8182 | 0.7727 | **0.6116** |

The training report is the
[MS4 retrain on John's catalog](training/runs/20261202-64b9027/evaluation_report.json). The MS3
model's Vertex report has exactly the same numbers (see
[the catalog switch](inference-architecture.md#versions-that-must-match)).

Serving reproduces training exactly, so there is no train/serve skew. Twin merging changes two
queries (`ai-sequential-decisions-2` 0.877 → 0.920, `reinforcement-2` 0.671 → 0.704), because a
freed slot went to another relevant course.

### Where the difference comes from

`regression run` also prints nDCG@5 for each scenario group (`by_group` in the report). This
breakdown explains the overall numbers; it is **not** part of the pass rule, because each group has
only 2–4 queries.

| Scenario group | Queries | Embedding baseline | Trained ranker | As served |
| --- | --- | --- | --- | --- |
| ai-planning | 2 | 0.9386 | 0.9386 | 0.9386 |
| data-systems | 4 | 0.7654 | 0.7368 | 0.7368 |
| fairness | 4 | 0.5556 | 0.5684 | 0.5684 |
| language-models | 4 | 0.6760 | 0.6832 | 0.6832 |
| ml-production | 4 | 0.1734 | **0.0000** | **0.0000** |
| reinforcement | 4 | 0.8673 | 0.8871 | 0.9059 |
| **All 22 queries** | 22 | 0.6376 | 0.6081 | 0.6116 |

```mermaid
xychart-beta
    title "nDCG@5 by scenario group (bars: embedding baseline, line: as served)"
    x-axis ["ai-planning", "data-systems", "fairness", "language-models", "ml-production", "reinforcement"]
    y-axis "nDCG@5" 0 --> 1
    bar [0.9386, 0.7654, 0.5556, 0.6760, 0.1734, 0.8673]
    line [0.9386, 0.7368, 0.5684, 0.6832, 0.0000, 0.9059]
```

**One group accounts for more than the whole gap.** The ranker is 0.0295 nDCG@5 behind the baseline
over 22 queries, a total shortfall of 0.649 across all queries. `ml-production` alone costs 0.694
of that, and `data-systems` costs 0.114. Three groups gain a little (+0.159 together), and one is
unchanged. Without `ml-production`, the two systems are level: 0.7408 for the baseline and 0.7433
for the ranker over the other 18 queries.

In `ml-production`, the labels name only three relevant courses across the four queries
(Harvard APCOMP 215, COMPSCI 1650 and APCOMP 209B). The baseline finds one of them in the top 5 for
two queries and none for the other two. The ranker pushes them out of the top 5 for all four in
favour of other machine-learning courses. A group this hard is where one ranking change moves the
average most, and four queries are too few to tell a systematic weakness from chance. The
cross-validation in the [MS3 training evidence](../ms3/training/README.md) covers more groups and
shows the ranker ahead overall. The next label round should add `ml-production` queries before
anyone concludes the ranker is weak on that topic.

**Pass rule.** The check fails if:

- any of these differ from the baseline: model, catalog, label or embedding version, split hash, k,
  pool size, or threshold
- the training numbers are not reproduced
- served nDCG@5 drops by more than 0.01
- served Hit@5 drops by more than one query

The run is deterministic, but the tolerances absorb ONNX float noise across CPUs, which can flip a
near-tie.

**Limits of this check.** 22 queries from only 6 scenario groups (AI planning, data systems,
fairness, language models, ML production, reinforcement learning), and **no finance queries**: no
finance scenario landed in the test split. A finance regression would not be caught here; the
finance evidence is the grouped cross-validation in the
[MS3 training evidence](../ms3/training/README.md). The labels are LLM-generated and provisional.
This check guards against regressions; it does not prove recommendation quality.

### After a deliberate model or catalog change

A new model or catalog makes the check fail with "`model_version` changed…" until the baseline is
re-recorded on purpose:

```sh
cd src/api-service
# 1. Write the new held-out test split with src/data-processor/ms3-labels/preprocess.py, then:
uv run python -m wayfind_retrieval.regression freeze --split <splits>/test.jsonl
# 2. Record the baseline against the new model's training report:
uv run python -m wayfind_retrieval.regression record --training-report <run>/evaluation_report.json
# 3. Review the diff of tests/regression/ in the pull request.
```

This was done once, for the switch to John's MS4 catalog. The check first failed as designed
("`model_version` changed", "`course_dataset_version` changed"). The test split did not change, so
step 1 was not needed. After step 2 the baseline differed in only three lines: the model version,
the catalog version and the training report path. Every query's served courses stayed the same.

## Running the tests

From `src/api-service` (needs [uv](https://docs.astral.sh/uv/)):

```sh
uv sync
uv run pytest                                      # default suite: 180 tests, offline, ~7 s
uv run pytest --cov=wayfind_retrieval --cov=api --cov-report=term-missing   # with coverage
uv run pytest -m regression                        # real-model regression check
uv run python -m wayfind_retrieval.regression run --out report.json   # same check, full per-query report
uvx ruff check --line-length 120 wayfind_retrieval tests api           # lint
```

The regression check downloads MiniLM (79 MB, to `~/.cache/chroma`) on first use and builds the
505-course index in `src/api-service/.index-regression/` (git-ignored). That takes about 25 seconds
when cached, and it is excluded from the default run (`addopts = -m "not regression"` in
`pyproject.toml`).

Training and evaluation code, from `src/model-training`: `uv run pytest` (43 tests, about 2 minutes).

Recorded results on December 1, 2026: 180 passed and 1 deselected by default, regression check
passed, line coverage 96% for `wayfind_retrieval` + `api`. `ruff` reports no new warnings: the new
files are clean, and the few warnings in older modules are unchanged from `main`.

### Notes for CI

- Default job: `uv sync --frozen`, then `uv run pytest --cov=wayfind_retrieval --cov=api
  --cov-fail-under=50`. No network or model download is needed.
- Regression job: `uv run pytest -m regression`. It needs network access for the first model
  download; caching `~/.cache/chroma` makes later runs faster.

## Not covered

- **Recommendation quality for real students.** The labels are synthetic; the regression check
  only detects change.
- **Concurrency under load.** Scoring is serialized by a lock and measured at about 26 ms per
  search on one machine; there is no load test.
- **The Docker image path** is covered by the container smoke scripts and the CI and startup
  section, not by these tests.
