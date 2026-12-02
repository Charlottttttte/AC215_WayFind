# WayFind retrieval and ranking API

## MS4 changes

- **One course, one result.** Cross-listed records (same school, title and description, e.g.
  APCOMP 209B = COMPSCI 1090B) are merged after ranking. Each result has `also_listed_as` with the
  other catalog numbers; the freed slot goes to the next course. Both modes now retrieve
  `max(top_k, WAYFIND_RERANK_CANDIDATES)` candidates before cutting to `top_k`.
- **One output check for both ranker paths** (`reranking.check_ranking`): no repeated, foreign or
  non-finite results.
- **The index records a fingerprint of the embedded chunk texts,** so a change to chunking code
  rebuilds the index instead of reusing a stale one.
- **Fixed-example regression check** on the 22 held-out test queries:
  `uv run pytest -m regression`.

Design, version compatibility and failure behaviour:
[inference architecture](../../docs/ms4/inference-architecture.md). Test strategy and results:
[model testing](../../docs/ms4/model-testing.md).

## MS3 serving integration

Akshaya's serving integration loads Shravya's actual JSON artifact at startup via
`Reranker.from_path()` and calls `Reranker.rerank()` per search. Native JSON needs
only `WAYFIND_RANKER_PATH`; no invented manifest or factory is required. The
integration checks the indexed course version/SHA-256, 20-candidate setting,
0.25 threshold, finite parameters/results, and original course identity.

The course-template entrypoint is `api/service.py` (`uvicorn api.service:app`).
Preferred routes: `POST /api/search`, `GET /api/status`, `/api/docs`,
`/api/openapi.json`, and `/healthz`. Legacy `/search`, `/health`, and `/live` remain.
Both health/search return `model_version`, its compatible `ranker_version` alias,
label version, course version, and raw artifact SHA-256. Configured-model failures
return 503 with no embedding fallback. Logs omit query text and include request ID,
model/data/artifact identity, result IDs and latency.

Default repository Compose requires the pinned Vertex model. The component-only
Compose file below retains its legacy baseline default. For actual MS3 commands,
contracts and recorded tests, see [API integration](../../docs/ms3/api-integration.md)
and [the structure guide](../../docs/ms3/repository-structure.md).

The MS2 retrieval design below remains the unchanged candidate-retrieval baseline.

Owner: Shravya. This component implements the MS2 RAG retrieval slice: course data → chunks → embeddings → Chroma vector index → `POST /search`, returning matching courses with the retrieved passage and sources. It serves the response shape in [frontend API contract](../frontend-app/API_CONTRACT.md).

Planning, prerequisite checking, trained ranking, LLM interpretation, and mentor matching are outside MS2. Results are similarity matches, not degree advice.

## Pipeline

```
data/<courses>.csv ──load──> 1 record per course ──chunk──> sentence windows ──embed──> Chroma (cosine)
   (John's ingestion)        (offerings merged)            + course header        MiniLM-L6-v2 (ONNX)
                                                                                         │
            query ──embed──> top chunks ──max-pool per course──> top_k courses + best passage ──> /search
```

| Step | Module | What it does |
| --- | --- | --- |
| Load | [data.py](wayfind_retrieval/data.py) | Reads the processed CSV, merges offerings of one catalog number (e.g. APCOMP 297R Fall + Spring) into one course, converts semicolon-delimited fields to lists, moves the `Course site:` URL into `source_urls`, and separates catalog notes from the description. |
| Chunk | [chunking.py](wayfind_retrieval/chunking.py) | Splits each description into windows of at most 120 words on sentence boundaries, with one sentence of overlap, and prefixes each with `CODE: Title (requirement area).` |
| Embed | [embeddings.py](wayfind_retrieval/embeddings.py) | `all-MiniLM-L6-v2` (384-d) through ONNX Runtime, using Chroma's bundled copy. No PyTorch, GPU, or API key. |
| Index | [index.py](wayfind_retrieval/index.py) | Writes the Chroma store, a `courses.json` snapshot, and `manifest.json` (dataset version, SHA-256 of the input file, model, chunk settings, counts). Reuses the index only when all of these still match; builds into a staging directory so a failed build keeps the previous index. |
| Search | [search.py](wayfind_retrieval/search.py) | Embeds the query, fetches `10 × top_k` chunks, keeps each course's best chunk, drops matches below `WAYFIND_MIN_SCORE`, and returns courses in score order. |
| Serve | [api.py](wayfind_retrieval/api.py) | FastAPI `POST /search` and `GET /health`. Loads the model and index once at startup. |
| Evaluate | [evaluate.py](wayfind_retrieval/evaluate.py) | hit@k, MRR, and NDCG@k over labeled queries. This is the embedding-similarity baseline the MS3 ranker must beat (proposal objective O3). |

### Design decisions

- **Retrieval unit is the course, not the chunk.** Chroma ranks chunks; showing three chunks of one course as three results would be wrong. Max-pooling keeps the best chunk per course and returns it as the supporting `context`.
- **Only descriptions are embedded.** The first version also embedded catalog notes and a requirement-area/instructor chunk. On real queries those short chunks were dominated by the course header, behaved like title matches, and outranked the description, so the returned "context" was boilerplate such as room numbers. The requirement area now lives in the header of every chunk, so queries like "statistics elective" still match. Notes stay on the record for MS3 prerequisite parsing.
- **Why chunk 100-word descriptions?** The median description is 103 words and the longest 223, so most courses are one chunk (36 courses → 46 chunks). Windowing matters for the long ones and for MS3 sources such as faculty pages and publications. The header keeps every chunk attributable to its course.
- **Local ONNX MiniLM.** It is free, deterministic, runs offline, and is baked into the image at build time, so containers never download a model at query time. A Vertex AI embedding model can replace it in MS3 by adding an embedder. The manifest records the model, and an index built with one model refuses queries from another.
- **Minimum score 0.25.** With MiniLM on this dataset, nonsense input scored at most 0.15–0.20, while relevant top matches scored 0.29–0.73. The threshold is set from about ten smoke queries. Ming's five acceptance queries keep every expected course above it, but they do not test the cutoff: every query still returns five results scoring 0.30 or more (see [acceptance results](../../docs/ms2/retrieval-evidence.md#acceptance-queries)). It does **not** produce empty results for queries in the frontend's labeled profile format, because the label text alone scores up to 0.37 (see [retrieval evidence](../../docs/ms2/retrieval-evidence.md#observed-failures), failure 6).
- **Course ID.** `course_id` is the catalog code (`APCOMP 209A`), which students recognize and the acceptance queries use. The numeric Harvard ID is returned as `harvard_course_id`.
- **Privacy.** Queries contain student background, so logs record only query length, result IDs, and latency.

## Data and versioning

The input is John's processed course CSV. Required columns: `subject_catalog`, `title`, `description`. Optional columns pass through when present: `term`, `instructors`, `source_urls`, `requirement_area`, `retrieved_at`, `missing_or_uncertain_fields`, `dataset_version`, `course_id`.

`dataset_version` resolves in this order: `WAYFIND_DATASET_VERSION` → the CSV's `dataset_version` column, if it has a single value → `sha256-<first 12 hex chars of the file>`. The full SHA-256 is always recorded in `manifest.json` and reported by `/health`, so every response traces to one exact input file.

The repository includes the 36-course CSV at `data/scraped_sheet1.csv`; containers mount it read-only rather than copying it into this component. Local unit tests use the synthetic fixture [tests/fixtures/courses.csv](tests/fixtures/courses.csv) (invented `TEST` courses).

## Run

### Docker (recommended)

From this directory, with the course CSV in the repository's `data/` folder:

```sh
docker compose up --build
```

`indexer` builds the index into a named volume and exits. `backend` then starts on http://127.0.0.1:8000. Copy `.env.example` to `.env` to change the port, data file, version label, or score threshold. Stop with `docker compose down`; add `-v` to delete the index volume.

For the canonical MS3 pipeline, run `cd src; docker compose up -d --build` from the repository root. `data-processor` stages the index before `api-service` starts, and the frontend uses `SEARCH_API_URL=http://api-service:8000/api/search`. The component-only Compose file above retains the historical `indexer` and `backend` names.

### Local Python

Requires [uv](https://docs.astral.sh/uv/). It installs Python 3.12 if needed.

```sh
uv sync
uv run python -m wayfind_retrieval.index           # build or reuse the index; prints the manifest
uv run python -m wayfind_retrieval.search "Bayesian statistics" 5   # one query, JSON output
uv run python -m wayfind_retrieval.api             # http://127.0.0.1:8000
uv run python -m wayfind_retrieval.evaluate queries.json --k 5 --out report.json
```

The first local run downloads the 79 MB model to `~/.cache/chroma`.

| Variable | Default | Meaning |
| --- | --- | --- |
| `WAYFIND_DATA_PATH` | `../../data/scraped_sheet1.csv` (`/data/scraped_sheet1.csv` in Docker) | Course CSV to index |
| `WAYFIND_INDEX_DIR` | `src/api-service/.index` (`/index` in Docker) | Index location |
| `WAYFIND_DATASET_VERSION` | — | Version label override |
| `WAYFIND_MIN_SCORE` | `0.25` | Cosine-similarity cutoff |
| `WAYFIND_MAX_CHUNK_WORDS` | `120` | Chunk window size; changing it triggers a rebuild |
| `WAYFIND_EMBEDDER` | `minilm` | `hashing` is a test-only offline embedder |
| `HOST`, `PORT` | `127.0.0.1`, `8000` (`0.0.0.0` in Docker) | API bind address |

## API

`POST /search` with body `{"query": "<text>", "top_k": 5}`. `query` is required, non-blank, and at most 4,000 characters; `top_k` is 1–20 (default 5).

```json
{
  "dataset_version": "sha256-09fc6649582f",
  "embedding_model": "all-MiniLM-L6-v2 (onnx)",
  "results": [{
    "course_id": "STAT 120",
    "title": "Introduction to Bayesian Inference and Applications",
    "term": "2026 Fall",
    "description": "<full catalog text>",
    "context": "<the description passage that matched>",
    "source_urls": ["https://www.coursicle.com/harvard/courses/STAT/120/", "..."],
    "retrieved_at": "2026-10-08",
    "missing_or_uncertain_fields": [],
    "score": 0.6213,
    "chunk_id": "STAT 120#0",
    "requirement_area": "Statistics elective",
    "harvard_course_id": "156425"
  }]
}
```

The frontend displays optional `requirement_area` as a catalog category; this does not establish degree eligibility. Other extra fields (`embedding_model`, `score`, `chunk_id`, `harvard_course_id`) are ignored by the current frontend. `term` joins multiple offerings with `; `.

| Status | When |
| --- | --- |
| 200 with `results: []` | No course scores above the threshold |
| 422 | Missing, blank, or oversized query, or `top_k` out of range |
| 503 `{"error": "Search service unavailable"}` | Retrieval raised an error; details go to the server log only |
| 503 `{"code": "RANKER_UNAVAILABLE"}` | A configured ranker failed its startup compatibility checks |
| 503 `{"code": "RANKER_PREDICTION_FAILED"}` | The ranker raised, or returned a repeated, foreign or non-finite result |

Since MS4 each result also has `also_listed_as`: the other catalog numbers of the same course
(empty for most courses). The example above predates the MS3 fields; see `/api/docs` for the
current schema.

`GET /health` returns `status`, `component`, `dataset_version`, `embedding_model`, `courses`, and `chunks`. The container healthcheck uses it.

## Tests

```sh
uv run pytest --cov=wayfind_retrieval --cov=api --cov-report=term-missing   # 180 tests, offline, ~7 s
uv run pytest -m regression     # real MiniLM + catalog + deployed ranker on 22 held-out queries
```

The default suite uses the hashing embedder and synthetic fixtures, so it needs no model download.
It covers parsing, chunking, indexing, retrieval, the ranker, the API contract, the degree validator,
and the inference guards: empty results, duplicate candidates, incompatible artifacts and inference
failures. The regression check is excluded by default because it downloads MiniLM and indexes 505
courses. Line coverage is 96% (December 1, 2026). Details and the case-by-case table:
[model testing](../../docs/ms4/model-testing.md).

## Known limitations

See [docs/ms2/retrieval-evidence.md](../../docs/ms2/retrieval-evidence.md) for example runs and observed failures. In short:

- **Profile-format queries compress scores.** The frontend sends labeled lines (`Interests:`, `Career goal:`, …). The labels add shared vocabulary, so all scores rise to about 0.45–0.55 and gaps between good and mediocre matches shrink. The proposal's LLM interpretation step (MS3) is the intended fix.
- **Completed courses are not excluded.** This follows the contract; filtering belongs to the MS3 planner.
- **Cross-listed duplicates** (MS2) are merged since MS4; see [MS4 changes](#ms4-changes).
- **Coverage gaps follow the data.** The MS2 36-course dataset had no finance courses; the MS3 serving catalog adds them. See the [MS3 training evidence](../../docs/ms3/training/README.md) for finance results.
