# MS2 evidence index

Historical evidence retains its original run identity.

| Evidence | Recorded status |
| --- | --- |
| October 14 integration | [Report](integration-report.md), base `daadcb9fdc52acee1a4f13345975656e6276b90c`; not the final revision |
| Container and search screenshots | [Containers](screenshots/integration-containers.png), [search](screenshots/integration-live-search.png) |
| Dataset | 37 rows, 36 courses, source date 2026-10-08; SHA-256 `09fc6649582ff140cab0e50a7fdfe555cf80c2b1d4de7758ad94b1e8e8d20b88` |
| Model/index | MiniLM ONNX, 46 chunks; [index log](retrieval-logs/index-build.log) |
| API output/logs | [Response](integration-runs/run-20261014-161037/live-search.json), [logs](integration-runs/run-20261014-161037/docker-compose.log) |
| Five retrieval cases | Completed in [PR #18](https://github.com/Charlottttttte/WayFind-ac215/pull/18); [inputs](acceptance-queries.json), [results](retrieval-logs/acceptance-report.json); Hit@5/MRR/NDCG@5 all 1.00 |
| Acceptance identity | Rerun October 19 on `8838a42`; merged at `4ff0c0ddba90e26a82d888ee6cda2af1453b77a0`; [limitations](retrieval-evidence.md#acceptance-queries) |
| UI/backend and shortlist | [Validation](application-validation.md), [wireframe](application-wireframe.png), [response](application-evidence/bayesian-search.json) |
| Repository restructure | [Recorded checks](repository-structure.md#validation-and-submission-status), predating the collector addition |
| Collector-inclusive Docker run | Current working tree passed build/start, 46 backend tests, 6 collector tests, five HTTP proxy cases and the evaluator; [recheck](collector-validation.md#docker-recheck-passed). Final committed clean-checkout verification is still separate |
| Final submission/Canvas | Not confirmed here; submit the final verified full hash |

Collector changes: [current validation and environment limitations](collector-validation.md).

The five tests directly invoke retrieval, not five browser flows. Mobile visual verification and live empty/error behavior remain open as described in application validation. Frontend health alone does not prove retrieval. See [scope and preparation](scope-and-preparation.md).
