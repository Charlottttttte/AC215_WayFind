# MS4 submission and evidence guide

Owner: Ming. Prepared December 3, 2026. Code baseline:
`2238fa794ca0820e21d06b00de5cca24efd52ebb`; MS3 comparison baseline: `bfc9b6d`.
This is the consolidated handoff, not a claim that Canvas submission occurred.

## Requirement-to-evidence map

The [official MS4 requirements](https://harvard-iacs.github.io/2026-AC215/milestone4/)
ask for application design, an integrated local containerized application, CI,
automated tests and at least 50% API/backend coverage. Cloud scaling and continuous
deployment belong to MS5. The team has requested late submission. The agreed deadline is handled with
course staff; this guide does not claim an approved extension or Canvas receipt.

| Deliverable | Repository evidence | Status / qualification |
| --- | --- | --- |
| Design: UI, architecture, flow/sequence, API and organization | [Application design](application-design.md), [inference detail](inference-architecture.md) | Consolidated here; includes historical wireframe and current screenshots |
| Local frontend/API and model | [Integration](api-frontend-integration.md), [contract](../../src/frontend-app/API_CONTRACT.md), [demo](screenshots/local-api-demo.webm) | Recorded real-model user flow; not automatic degree planning |
| Containerized single-command startup | [Compose](../../src/docker-compose.yml), component Dockerfiles, CI compose job | Successful baseline CI builds and searches on a clean runner |
| Build/lint/test CI | [Workflow](../../.github/workflows/ms4.yml), [baseline run](https://github.com/Charlottttttte/AC215_WayFind/actions/runs/47037790344) | All six jobs succeeded at baseline SHA; verify the eventual submission SHA separately |
| Unit/integration/system tests and coverage | [Testing instructions](frontend-api-testing.md), [model tests](model-testing.md), [record](evidence/api-frontend/validation.json) | Recorded 95.96% API/backend coverage; CI enforces 50% |
| Product acceptance | [Acceptance scenarios](acceptance.md) | Traceable to tests; no new user-study claim |
| Additional cloud evidence | [MS4 Cloud Run](evidence/cloud-run/README.md) | Authenticated backend revision 00007; not public full-app deployment |

## Start and inspect

Requirements: Git, running Docker Desktop/Engine with Compose, and network access
for first-build dependencies/models. No cloud credentials or mandatory `.env`
editing is needed for the default local app. From the repository root:

```sh
docker compose -f src/docker-compose.yml up -d --build
docker compose -f src/docker-compose.yml ps -a
```

Open `http://127.0.0.1:8080` for the UI, `http://127.0.0.1:8000/api/status`
for model readiness and `http://127.0.0.1:8000/api/docs` for the API contract.
Collector/processor are successful one-shot jobs, not permanently running servers.
Use live search, inspect sources and save a course. See A1–A10 in acceptance.

For startup diagnosis, run `docker compose -f src/docker-compose.yml logs --no-color`.
Stop with `docker compose -f src/docker-compose.yml down` (volumes are retained).
The full test commands and CI artifact names are in [testing](frontend-api-testing.md)
and [CI](ci.md).

## What changed since MS3

PRs #38–43 add ranking/duplicate stability checks, enriched course evidence and
data validation, an MS4-compatible retrained artifact, metadata-aware cards and
shortlist, browser state tests, six CI jobs and new cloud verification.
The 505-course count, provisional label set and held-out metrics are unchanged.
The retrain was local with W&B disabled, not a new Vertex run. MS3's Vertex/W&B
records remain historical. See [training comparison](training/runs/20261202-64b9027/README.md).

## Final publication checklist

- [x] Consolidate design, acceptance and evidence navigation in this change.
- [x] Verify baseline main `2238fa7` has successful API, data, training, regression,
  frontend and Compose CI jobs; retained run URL above.
- [x] Merge the design and acceptance documents with Group 29 architecture diagrams (PR #44).
- [ ] Verify all six CI jobs on the selected final submission commit.
- [ ] Publish/update `milestone4` to the agreed final commit and verify its full
  40-character SHA with `git rev-parse origin/milestone4` after fetching.
- [ ] Submit that exact SHA on Canvas and retain submission confirmation.
- [ ] Prepare the team's presentation separately from this repository's submission documents.

The submission branch is `milestone4`; Canvas confirmation remains external to
this repository. Do not submit the baseline SHA merely because it appears in this
document: fetch the published branch and use its exact final SHA. The checklist
is a submission-time procedure, not a receipt for actions completed on Canvas.

## Ownership and outstanding boundaries

Ming owns the consolidated scope/design, acceptance and submission narrative here.
John owns course data/evidence preparation; Shravya owns ranking/training and
model tests; Akshaya owns frontend/API integration and browser tests; Tavish owns
CI and deployment. All members should understand the full flow.

Authoritative approval data, complete planning/replanning, faculty recommendations,
real-student validation, load/scaling evidence and final MS5 deployment remain
outside this completed MS4 implementation. Their absence must stay visible in
presentation claims and any later scope agreement with the TF.
