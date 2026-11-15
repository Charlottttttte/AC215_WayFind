# Final local MS3 container verification

Recorded November 14, 2026 (US Eastern). Tested source commit:
`6e8aeb511d43c54f4c307c92f96fb55b20c5a8f8`.
PRs #32 and #33 are merged. This evidence is a new run, not a reuse of the
historical Cloud Run or Docker results. Subsequent documentation/evidence commits
do not change application code; rerun the commands below against the final SHA.

## Results and scope

- Default four-service Compose: collector and indexer exited successfully; API
  and frontend are healthy. Real MiniLM indexed 505 courses / 541 chunks.
- Full API tests: 134 passed. Full model-training tests: 43 passed.
- Collector/deployment-script tests: 14 passed. Workflow tests: 2 passed.
- Frontend JavaScript tests: 19 passed; syntax checks passed.
- Real-data label audit passed. This verifies structure, not expert relevance.
- Expanded-catalog smoke: three queries passed through the frontend proxy using
  `linear-ms3-labels-v0.2-641ab3db15`, with catalog/model identity checks.
- Running API: degree rules and partial-plan validation work; blank search returns
  422, preserving a valid request ID and replacing an invalid ID.
- Optional workflow image built and compiled with `--network none`. Compilation
  uses placeholder images/identity, not a deployable cloud request.

[Evidence and manifest](evidence/final-local-20261114/manifest.json) record the
source SHA. Test suites use synthetic/hash embeddings where appropriate; the
Compose smoke separately exercises the real embedding model and trained ranker.
The workflow test emits one upstream KFP deprecation warning.

An initial Windows archive build failed because CRLF shell scripts reached Linux.
The final source sets `*.sh text eol=lf`. Archives below additionally disable
`core.autocrlf` so catalog bytes match their pinned hash. A host smoke invocation
also required Python UTF-8 mode on this Windows/Anaconda installation. Neither
failed attempt is counted as a successful validation.

No cloud authentication, Vertex submission, model retraining on the real dataset,
or Cloud Run redeployment was performed. The original Cloud Shell `run.sh` is
unchanged. New degree endpoints require an API redeployment to become available
in the cloud; Docker workflow tooling remains optional.

## Reproduce from a committed version (PowerShell)

Run from the repository root with Docker Desktop running. Record the SHA first.
Use a new output directory/project name for a separate run. Commands below use
ports 18000/18080 to avoid the normal local app ports. Check `$LASTEXITCODE` after
every native command; any nonzero exit means stop and investigate.

```powershell
git rev-parse HEAD
New-Item -ItemType Directory -Force artifacts/final-source, artifacts/final-verification
git -c core.autocrlf=false archive HEAD -o artifacts/final-source.tar
tar -xf artifacts/final-source.tar -C artifacts/final-source
$source = (Resolve-Path artifacts/final-source).Path
$out = (Resolve-Path artifacts/final-verification).Path
$env:BACKEND_PORT = '18000'
$env:FRONTEND_PORT = '18080'
docker compose -p wayfind-ms3-final -f artifacts/final-source/src/docker-compose.yml up -d --build
docker compose -p wayfind-ms3-final -f artifacts/final-source/src/docker-compose.yml ps -a
```

Build and run all Python suites in Linux. The runner copies committed source
inside the container and installs training/workflow dependencies into separate
virtual environments using their own frozen locks. It stops on the first failure.

```powershell
docker build -t wayfind-ms3-api-tests -f artifacts/final-source/src/api-service/Dockerfile.dev artifacts/final-source/src/api-service
Copy-Item artifacts/final-source/docs/ms3/evidence/final-local-20261114/run-tests.sh artifacts/final-verification/run-tests.sh
docker run --rm --user 0 --entrypoint /bin/sh --mount "type=bind,source=$source,target=/snapshot,readonly" --mount "type=bind,source=$out,target=/evidence" wayfind-ms3-api-tests /evidence/run-tests.sh
Get-ChildItem artifacts/final-verification/*tests.log | ForEach-Object { $_.Name; Get-Content $_ -Tail 5 }
docker build -t wayfind-ms3-frontend-tests -f artifacts/final-source/src/frontend-app/Dockerfile.dev artifacts/final-source/src/frontend-app
docker run --rm --entrypoint /bin/sh wayfind-ms3-frontend-tests -c 'npm test && npm run check'
```

Run smoke tests against the live Compose services and offline workflow compiler:

```powershell
python -X utf8 artifacts/final-source/src/frontend-app/scripts/smoke_expanded_catalog.py --backend http://127.0.0.1:18000 --frontend http://127.0.0.1:18080 --output artifacts/final-verification/expanded-smoke.json
Invoke-RestMethod http://127.0.0.1:18000/api/plan/rules
Invoke-RestMethod http://127.0.0.1:18000/api/plan/validate -Method Post -ContentType application/json -Body '{"courses":[{"course_id":"harvard:APCOMP 221","credits":4}]}'
docker build -t wayfind-ms3-workflow-final artifacts/final-source/src/ml-workflow
docker run --rm --network none --mount "type=bind,source=$out,target=/output" wayfind-ms3-workflow-final --compile-only --out /output/compiled
```

The one-course plan must report `violated` overall, `ethics: satisfied`, and
unresolved elective allocation as `unknown`. It must not claim degree approval.
Visit http://127.0.0.1:18080 to exercise the live UI. Stop this isolated stack with
`docker compose -p wayfind-ms3-final -f artifacts/final-source/src/docker-compose.yml down`.
