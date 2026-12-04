# MS4 continuous integration and startup

WayFind MS4 runs on pushes, pull requests and manual dispatch. The API job enforces 50% line coverage across api and wayfind_retrieval. Data checks collection and catalog quality. Training runs the training suite. Regression checks the real model separately. Frontend runs scoped Python lint, ESLint, syntax, unit, proxy and fixture browser tests.

Compose builds the stack on a fresh runner and exercises a real search in Chromium. It requires network access for dependencies and model downloads. No cloud deployment is performed. See [local startup](api-frontend-integration.md#run-and-demonstrate) and [test commands](frontend-api-testing.md).

Open Actions → WayFind MS4 → the run for the submission commit. Inspect each job and download the ms4 artifacts for coverage, test reports and startup logs. A passing startup check does not establish performance under load.

## Verified baseline

[Run 47037790344](https://github.com/Charlottttttte/AC215_WayFind/actions/runs/47037790344)
completed successfully for main commit `2238fa794ca0820e21d06b00de5cca24efd52ebb`.
GitHub run/job metadata was checked on December 3, 2026: `api`, `data`, `training`,
`regression`, `frontend` and `compose` each concluded success.
The run passed on December 2 Eastern time (its UTC completion is December 3).
This establishes the implementation baseline, not CI success on a later docs or
submission commit. Check the selected commit's own run before publishing it.

Artifacts: `ms4-api` (coverage/pytest), `ms4-data` (collector/quality),
`ms4-training`, `ms4-regression`, `ms4-frontend` (unit/proxy/browser), and
`ms4-compose` (container status/logs and real browser evidence).
