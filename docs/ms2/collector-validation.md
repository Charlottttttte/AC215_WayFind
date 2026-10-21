# Collector closeout validation — October 19, 2026

Initial native Windows checks (superseded for Docker by the successful recheck below) on `ms2/closeout`, based on
`4ff0c0ddba90e26a82d888ee6cda2af1453b77a0`. This is not a Docker run or final
submission-commit verification.

| Check | Observed result |
| --- | --- |
| `python -m unittest discover -s src/data-collector/tests -v` | 6 passed: real snapshot replay, invalid input preservation, original dates, missing snapshot before network, live fetch failure, fixture-based live parsing/merge |
| Offline preparation on actual CSV | 37 rows, 36 unique codes, exact original SHA-256 preserved; [manifest](collector-evidence/snapshot-manifest.json) |
| Live collector on host | Both public SEAS pages returned 200; 9 live records + 37 snapshot records produced 41 deduplicated rows; [fetch metadata](collector-evidence/live-collection.json) |
| `uv sync --frozen --no-dev --project src/data-collector` | Passed; collector has standard-library-only dependencies |
| `docker compose config --quiet` | Passed; collector → indexer → backend → frontend dependency graph parsed |
| Frontend `npm test` and `npm run check` | 4 tests passed; JavaScript syntax checks passed |
| API `uv run --frozen pytest -q` | 22 passed, 1 failed, 23 errors: native Windows `PermissionError [WinError 5]` at existing `index.py` staging-directory rename while Chroma holds files open |
| Docker image build / full run | Not executed: Docker Desktop startup attempted, engine reported `Docker Desktop is unable to start` |
| Markdown local links / `git diff --check` | Passed |

Live output remains under ignored `data/generated/live-check`; it was not promoted
to the application snapshot. The second invocation reused the fetched HTML cache.
The live parser test uses a synthetic HTML fixture and is distinct from the real
host-network check. Historical PR #18 metrics remain attached to the original CSV.

No API/index implementation was changed here. The native Windows index failure
must not be described as a passing backend regression run. Reproduce the new
collector-inclusive pipeline in a functioning Linux Docker environment, then
record startup logs, health, sample proxy output and the exact final revision.
Previous Linux/container test evidence does not prove the changed pipeline passes.


## Docker recheck: passed

Docker Engine 29.8.0 became available. The current uncommitted `ms2/closeout`
working tree was built and run successfully; this is not a clean-checkout test
of a final submission commit. Source hashes and image IDs are saved in
[docker-recheck/run-info.json](collector-evidence/docker-recheck/run-info.json).

- Root `docker compose up -d --build` built collector, API/indexer and frontend.
  Collector and indexer exited 0; backend and frontend became healthy.
- Backend Linux-container tests: **46 passed**, resolving the previous native
  Windows verification blocker without changing backend index code.
- Collector tests in the container runtime: **6 passed**. The first test command
  mounted tests at the wrong directory depth; the corrected command mounts the
  repository read-only at `/workspace`. Both logs are retained.
- All five acceptance inputs also passed real HTTP requests through the frontend
  `/search` proxy, with matching dataset version, nonempty context and sources.
  This is HTTP verification, not browser visual verification.
- Container evaluator: **Hit@5 = MRR = NDCG@5 = 1.00**, identical to PR #18.
- Optional live collection in the collector image: **9 live rows + 37 snapshot
  rows → 41 merged rows**, saved separately under `/data/live-docker-check`.
  The initial attempt exposed a fixed-depth path bug in the default argument,
  even with an explicit snapshot supplied. `default_snapshot_path()` now checks
  existing candidate paths without indexing a fixed parent depth. The image
  was rebuilt and the live command and root workflow were rerun successfully.
- Original application snapshot hash remains `09fc6649582f…`, with 36 indexed
  courses and 46 chunks. Live output was not promoted to app input.

Artifacts: [final startup](collector-evidence/docker-recheck/final-startup.log),
[service status](collector-evidence/docker-recheck/compose-status.txt),
[pipeline logs](collector-evidence/docker-recheck/compose.log),
[backend tests](collector-evidence/docker-recheck/backend-tests.log),
[collector tests](collector-evidence/docker-recheck/collector-tests-final.log),
[proxy cases](collector-evidence/docker-recheck/proxy-checks.json),
[acceptance report](collector-evidence/docker-recheck/acceptance-report.json),
[live collector](collector-evidence/docker-recheck/live-collection-corrected.log).

The earlier failure records remain historical. Final commit/Canvas submission,
independent peer checkout and browser/mobile checks remain separate tasks.
