# API/backend coverage and untested functions

Measured against the MS5 integration checkout based on main `a582ef8`.
The API suite passed **203 tests**, with one real-model regression test
deselected by the project's default pytest configuration. Line coverage is
**1092 / 1138 = 95.96%**, measured with both `wayfind_retrieval` and `api`
included. A **70%** local threshold passed. PRs #47/#48 now enforce the same 70% threshold
in the shared CI workflow on main.

Command, from `src/api-service` after locked dependency installation:

```sh
uv run --frozen pytest --cov=wayfind_retrieval --cov=api \
  --cov-report=term-missing --cov-report=xml --cov-report=json \
  --cov-fail-under=70
```

Machine-readable evidence: [coverage JSON](evidence/local/api-coverage.json),
[coverage XML](evidence/local/api-coverage.xml),
[test log](evidence/local/api-tests.log), [JUnit](evidence/local/api-junit.xml).
Coverage is from Python tests only. Separate real-model browser checks exercise
MiniLM, Chroma and the ranker but are not included in this percentage. Passing
coverage does not establish recommendation quality or Kubernetes deployment.

The following **46 executable lines** remain outside this default test run.
Line numbers refer to the measured API source, not an ongoing coverage promise.

| Module / function | Missing lines | Reason / follow-up |
| --- | --- | --- |
| `api/service.py` module entrypoint and script block | 2, 4, 7–8, 10–11, 13, 15 | API factories are tested directly; the alternative Uvicorn entrypoint is not invoked under coverage. Validate the chosen image entrypoint during clean startup/rollout. |
| `wayfind_retrieval.api.main` and script guard | 265, 267, 269–270, 274 | Uvicorn process startup is outside the factory-based unit suite; deployment smoke tests cover the operational path separately. |
| `cloud.main` and script guard | 19, 21–22, 26 | Historical Cloud Run process launcher; factory validation is tested, launcher not invoked. Kubernetes may use a different entrypoint. |
| `Settings.from_env` | 35 | Invalid `WAYFIND_RANKER_REQUIRED` string rejection is not exercised. Add a negative environment/config test when extending configuration coverage. |
| `MiniLMEmbedder.__init__`, `.embed`; `make_embedder` | 28, 30, 33, 56 | Fast tests use deterministic offline hashing. Real MiniLM is exercised in the separate real-model app check, without coverage instrumentation. |
| `evaluate` script guard | 91 | CLI guard not run under unit coverage. |
| `index.main` and script guard | 150–156, 160 | Index functions are tested; CLI dispatch is not covered. Clean collector/indexer startup is a separate infrastructure check. |
| `merge_metadata` | 51, 54 | Rejection of non-dictionary aliases and aliases lacking matching identity/source is not covered by the Python suite. Browser normalization checks do not substitute for backend coverage. John/Akshaya can extend malformed-metadata fixtures. |
| `regression.freeze` | 58 | Blank line in label input is not exercised. |
| `regression.open_serving` and script guard | 93, 95–98, 214 | Actual model/index startup belongs to the separately selected slow regression path. Shravya owns that evaluation evidence. |
| `reranking.load_ranker` | 118, 121, 123 | Legacy generic-adapter invalid path, out-of-directory/manifest reference and checksum-format rejection branches. Add artifact-path negative tests if continuing to support that adapter. The native serving ranker has 100% measured line coverage. |
| `Retriever.search` | 94 | An entirely empty Chroma collection is not exercised in this suite; no-match retrieval is tested separately. Shravya can add an empty-index fixture. |
| `search.main` and script guard | 116, 135 | CLI wrapper not run under coverage. |

Do not hide these files with coverage exclusions to raise the score. Preserve
the honest scope and prioritize deployment startup, metadata rejection and
artifact validation where behavior matters, rather than tests that only mirror
CLI statements.
