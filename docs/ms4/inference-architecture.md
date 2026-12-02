# Inference architecture: retrieval and ranking

Owner: Shravya. Code: [`src/api-service/wayfind_retrieval/`](../../src/api-service/wayfind_retrieval/).
Tests and the regression check: [model testing](model-testing.md).

This section covers how a student's request becomes a ranked list of courses: what is loaded at
startup, what runs per request, which model, catalog and label versions must match, and what the
API does when something is wrong. It ends at the API response. The frontend, the degree validator
and the training pipeline are described in their own sections.

## Components

| Step | Module | What it does |
| --- | --- | --- |
| Catalog | [data.py](../../src/api-service/wayfind_retrieval/data.py) | Reads `data/ms4-course-dataset/catalog.csv` (John's MS4 catalog), merges offerings of one course into one record keyed by its school-qualified ID (`harvard:STAT 110`). |
| Index | [index.py](../../src/api-service/wayfind_retrieval/index.py), [chunking.py](../../src/api-service/wayfind_retrieval/chunking.py) | Splits descriptions into windows of at most 120 words, embeds them, stores them in Chroma (cosine), and writes `manifest.json` with the catalog version and SHA-256, the embedding model, and a fingerprint of the exact chunk texts. |
| Embeddings | [embeddings.py](../../src/api-service/wayfind_retrieval/embeddings.py) | `all-MiniLM-L6-v2` through ONNX Runtime (384 dimensions), baked into the image. No GPU, no API key. |
| Retrieval | [search.py](../../src/api-service/wayfind_retrieval/search.py) | Embeds the query, fetches the nearest chunks, keeps each course's best chunk, and drops courses below a cosine of 0.25. |
| Ranking | [ranker.py](../../src/api-service/wayfind_retrieval/ranker.py), [serving_ranker.py](../../src/api-service/wayfind_retrieval/serving_ranker.py) | The trained linear model from MS3 rescores the candidates from five features. |
| Output checks | [reranking.py](../../src/api-service/wayfind_retrieval/reranking.py) `check_ranking` | Confirms the ranker returned a reordering of its candidates: right count, no repeats, nothing new, finite scores. |
| Twin merge | [search.py](../../src/api-service/wayfind_retrieval/search.py) `find_twins`, `collapse_twins` | Shows a course with two catalog numbers once (see [below](#one-course-two-catalog-numbers)). |
| HTTP | [api.py](../../src/api-service/wayfind_retrieval/api.py), entrypoint [api/service.py](../../src/api-service/api/service.py) | FastAPI: `POST /api/search`, `GET /api/status`, `GET /healthz`. |

The ranker's features are computed by the same `FeatureExtractor` code during training and
serving, so the two cannot drift apart. The regression check confirms this on real data (see
[model testing](model-testing.md#regression-evaluation)).

## Startup

Everything heavy is loaded once, before the first request.

1. **Build or reuse the index.** In Docker Compose, the `data-processor` job builds the index into
   the `course_index` volume and exits; `api-service` starts only after it succeeds. The index is
   reused only when the catalog SHA-256, embedding model, chunk size, course schema version and
   chunk-text fingerprint all still match. Otherwise it is rebuilt in a staging directory and
   swapped in, so a failed build leaves the previous index in place. The Cloud Run image builds the
   index at image-build time and [refuses to start](../../src/api-service/wayfind_retrieval/cloud.py)
   on a stale index instead of rebuilding.
2. **Open the retriever.** It loads the index manifest and course records and refuses an index built
   with a different embedding model. It also groups catalog twins.
3. **Load the ranker** from `WAYFIND_RANKER_PATH` and check that it fits this index (next section).
   If any check fails, the API still starts, but `/api/status` and every search return `503
   RANKER_UNAVAILABLE`. `/healthz` stays 200, so the container is not restarted in a loop over a
   configuration error. The API **never** quietly serves the untrained embedding order in place of
   a configured model.

## Versions that must match

The deployed combination, checked at startup:

| Piece | Deployed value | Pinned in | Startup check |
| --- | --- | --- | --- |
| Ranker | `linear-ms3-labels-v0.2-ddf24139ee` | [`src/model-deploy/artifacts/ranker.json`](../../src/model-deploy/artifacts/ranker.json), file SHA-256 `20a0a97f…ce30` | The version is a hash of the weights and must match them (an edited file is rejected). Artifact format `wayfind-linear-ranker/v1`, at most 1 MB, finite parameters, positive scales. |
| Course catalog | `ms4-sha256-fb5ee6d6b8a8bf4f`: 505 courses (527 offering rows), 541 chunks | [`data/ms4-course-dataset/catalog.csv`](../../data/ms4-course-dataset/catalog.csv), SHA-256 `db7ee290…8565` | Ranker metadata `course_dataset_version` and `course_dataset_sha256` must equal the index manifest. |
| Training labels | `ms3-labels-v0.2` (112 queries; held-out test split SHA-256 `2131c755…9627`) | [`data/ms3-labels-v0.2/labels.csv`](../../data/ms3-labels-v0.2/labels.csv) | Must be recorded in the artifact. Reported by `/api/status` as `ranker_training_data_version`. |
| Embedding model | `all-MiniLM-L6-v2 (onnx)`, 384-d | `chromadb` 1.5.9 and `onnxruntime` 1.31.0 in [`uv.lock`](../../src/api-service/uv.lock) | The index and the ranker must both name the model the service runs. |
| Features | `chunk_cos, title_cos, doc_cos, lex_title, lex_doc` | Artifact `feature_names` | Must equal what this code version's feature extractor produces. |
| Candidate pool | 20 | `WAYFIND_RERANK_CANDIDATES` | Must equal the artifact's `candidate_k`. |
| Score threshold | 0.25 | `WAYFIND_MIN_SCORE` | Must equal the artifact's `min_score`. |

Provenance: retrained locally (Apple M4, not Vertex AI) on John's MS4 catalog from commit `64b9027`
(clean checkout), with the same labels, splits and settings as the MS3 model. The run, including its reports and the model file, is in
[`docs/ms4/training/runs/20261202-64b9027/`](training/runs/20261202-64b9027/).

**Switching catalogs did not change recommendations.** John's catalog keeps every course, title and
description of the MS3 catalog and adds columns (verified aliases, syllabus and approval fields) that
the ranker does not use. Compared with the MS3 model (`linear-ms3-labels-v0.2-641ab3db15`, trained on
Vertex AI on `data/serving-catalog/catalog.csv`):

- the held-out test split is byte-identical (SHA-256 `2131c755…9627`)
- test metrics are identical (ranker nDCG@5 0.6081, baseline 0.6376)
- 5-fold grouped cross-validation is identical (nDCG@5 0.628 → 0.681, CI +0.019 to +0.094)
- weights differ by at most 1.5 × 10⁻⁷ (floating-point noise between machines)
- every one of the 22 regression queries serves the same courses in the same order

`data/serving-catalog/catalog.csv` stays in the repository as the input to John's dataset builder.

Every search response and `/api/status` report `dataset_version`, `model_version`,
`ranker_training_data_version` and `ranker_artifact_sha256`, so any result can be traced to the
exact files that produced it.

### When the catalog changes

The ranker's features depend on the catalog, so a new `catalog.csv` with an old model stops search
with `RANKER_UNAVAILABLE`, by design. To ship a new catalog:

1. Rebuild the label splits against it and retrain (`src/model-training`, or the Vertex pipeline).
2. Copy the new `ranker.json` into `src/model-deploy/artifacts/`.
3. Freeze the new test split and record a new regression baseline
   ([model testing](model-testing.md#after-a-deliberate-model-or-catalog-change)).
4. Commit the catalog, model and baseline together.

## One search request

```mermaid
sequenceDiagram
    actor Student
    participant UI as frontend-app
    participant API as api-service (FastAPI)
    participant R as Retriever (MiniLM + Chroma)
    participant M as ServingRanker (linear model)

    Student->>UI: profile and interests
    UI->>API: POST /api/search {query, top_k}
    API->>API: validate (1–4,000 chars, top_k 1–20), else 422
    API->>R: search(query, max(top_k, 20))
    R->>R: embed query, nearest 200 chunks, best chunk per course, drop < 0.25
    R-->>API: up to 20 candidate courses
    alt retrieval error
        API-->>UI: 503 Search service unavailable
    end
    API->>M: rerank(query, candidates)
    M->>M: 5 features per course, standardize, weighted sum, stable sort
    M-->>API: all candidates, best first
    API->>API: check_ranking, else 503 RANKER_PREDICTION_FAILED
    API->>API: merge catalog twins, cut to top_k
    API-->>UI: 200 results + model and data versions
    UI-->>Student: course cards with sources
```

Step by step:

1. **Validate.** `query` must be a non-blank string of at most 4,000 characters; `top_k` an integer
   from 1 to 20 (default 5). Anything else is `422` and retrieval never runs.
2. **Retrieve 20 candidates** (or `top_k` if larger). The query is embedded once; Chroma returns
   the 200 nearest chunks; each course keeps only its best chunk, whose text is returned as
   `context`; courses under cosine 0.25 are dropped. Fewer than 20 candidates is normal for niche
   queries, and zero is a valid answer (`200` with `results: []`).
3. **Rerank all candidates.** Features per course: the retrieval score (`chunk_cos`), query
   similarity to the title and to title plus description, and the share of the query's content
   words in the title and in the description. The model standardizes them with its stored means and
   scales and takes a weighted sum. Ties keep retrieval order, so the output is deterministic.
4. **Check the model's output** (`check_ranking`): one row per candidate, no candidate twice, no
   course that was not a candidate, every score finite. A violation is `503
   RANKER_PREDICTION_FAILED`, never a partial or unranked list.
5. **Merge twins and cut to `top_k`.**
6. **Respond.** Each result keeps the retrieval `score`, adds `ranker_score` and `also_listed_as`,
   and carries its source URLs. The log line records request ID, model and data versions, query
   length, result IDs and latency, never the query text.

Measured on an Apple M4 with the real catalog and model (22 held-out queries, 3 runs each):
retrieval median 17 ms (p95 25 ms), ranking and merging median 9 ms (p95 11 ms).

## One course, two catalog numbers

Some catalog records are the same course: cross-listings (Harvard APCOMP 209B = COMPSCI 1090B, MIT
14.416 = 15.470) and undergraduate/graduate numbers (MIT 14.13 = 14.131). Retrieval scores them
almost identically, so before MS4 both often took a slot: in 20 of 112 labeled queries, a reranked
top 5 contained the same course twice.

The API now treats records with the **same school, title and description** as one course
(32 groups in the current catalog). After ranking, it keeps the better-ranked record, lists the
other numbers in `also_listed_as`, and gives the freed slot to the next distinct course. On the
same queries this leaves no repeated course, and every query still returns 5 results. 30 queries
show a merged number: more than the 20 that had a duplicate, because a course lists its other
number even when the twin was ranked below the top 5.

- **Why the title is part of the rule.** Sequences such as Brown ECON 2510/2520 ("Economic
  Development I/II") share one description but are different courses. Requiring the same title
  keeps them apart.
- **Why both numbers stay visible.** The number matters for degree requirements: a graduate student
  may need the graduate listing. The API never hides a number; it moves it into `also_listed_as`.
- **Why merge after ranking.** The model scores both records, and the one it prefers is the one
  shown. Merging before ranking would let retrieval order decide.

## Failure behaviour

| Situation | `/healthz` | `/api/status` | `POST /api/search` |
| --- | --- | --- | --- |
| Normal | 200 | 200, `ranker_status: ready` | 200 |
| No course above the threshold | 200 | 200 | 200, `results: []` with model versions |
| Invalid request | 200 | 200 | 422 |
| Ranker missing, damaged, or built for another catalog, embedding model, feature set, pool size or threshold | 200 | 503 `RANKER_UNAVAILABLE` | 503 `RANKER_UNAVAILABLE` |
| Retrieval raises (index or embedding failure) | 200 | 200 | 503 `Search service unavailable` |
| Ranker raises, or returns a wrong, repeated or non-finite result | 200 | 200 | 503 `RANKER_PREDICTION_FAILED` |
| Index missing or built with another embedding model | API does not start | — | — |

Error bodies never include exception text, which could contain student text or file paths.

## Known limitations

- **The trained ranker does not beat the embedding baseline on the held-out test split** (nDCG@5
  0.608 vs 0.638; bootstrap 95% CI of the difference −0.094 to +0.013 over 6 scenario groups).
  On the larger 5-fold grouped cross-validation over train and validation it is better: nDCG@5
  0.628 → 0.681 (+0.053, CI +0.019 to +0.094), and 0.610 → 0.718 on finance queries, none of which
  landed in the test split. The test number stays the headline; the
  [MS3 training evidence](../ms3/training/README.md) has the full numbers and the feature ablation.
- **The labels are LLM-generated and provisional,** not judged by students or advisors.
- **Profile-format queries compress scores.** The labeled lines the frontend sends share
  vocabulary with every course, so the 0.25 threshold rarely produces an empty result.
- **Completed courses are not removed** from recommendations. That belongs to planning, not
  retrieval.
- **Recommendations are not degree approval.** Ranking says nothing about eligibility; the degree
  validator and advisors decide that.
