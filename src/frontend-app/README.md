# WayFind frontend and API integration

Owner: Akshaya. A plain HTML/CSS/JavaScript interface and Python standard-library
proxy connect profile input to course recommendations, original sources and a
session shortlist. Runtime has no npm installation/build step. Playwright and
ESLint are development-only dependencies.

## Start the complete application

From the repository root, with Docker running:

```sh
docker compose -f src/docker-compose.yml up -d --build
```

Open <http://127.0.0.1:8080>. API readiness is
<http://127.0.0.1:8000/api/status> and generated docs are
<http://127.0.0.1:8000/api/docs>. Collector and indexer finish automatically before
API/frontend startup. No cloud credentials or local `.env` are required.
First builds need internet for pinned packages/images and the MiniLM download.

For a separate verification stack, prefix the command with
`FRONTEND_PORT=8094 BACKEND_PORT=8014` and add `-p wayfind-ms4-check` after
`docker compose`. Stop that project with the same project/config arguments and
`down`. Do not remove another project's containers or volumes.

For frontend-only development, `python3 src/frontend-app/server.py` serves 8080
and forwards to local API 8000. Override the full endpoint using `SEARCH_API_URL`.
Compose uses `http://api-service:8000/api/search` inside its network; the browser
uses the same-origin `/api/search` proxy and needs no CORS setup.

## Student flow

Enter interests, submit, inspect a card's supporting context and sources, then
save/remove courses. Interests-only is the default. Profile context is optional
query text and does not enforce prerequisites, course level or degree eligibility.

Approval status is always visible, with decision evidence when available and
advisor confirmation instructions. Unknown approval stays unknown. Syllabus
references preserve their term/offering; drafts and historical syllabi carry
explicit limits. The same evidence appears on saved courses.

The current production catalog has no authoritative approval list, so approval
remains unknown for every course. Only isolated test fixtures simulate decisions.
Synthetic preview must be selected explicitly. Live failures never fall back to
sample results. The ordinary shortlist remains session-only; there is no
comparison, notes or download feature.

## Checks

See [MS4 testing instructions](../../docs/ms4/frontend-api-testing.md) for locked
API setup, browser installation and CI commands. From this directory:

```sh
npm ci
npm run lint
npm test
npm run check
npm run test:proxy
# After installing API dependencies and Playwright Chromium:
npm run test:e2e
# Against the complete running stack, with the real pinned model:
E2E_APP_URL=http://127.0.0.1:8080 npm run test:e2e:live
```

The fixture browser suite starts its own API/proxy automatically, on 18765/18080.
It does not require Docker or internet/model downloads during execution. The live
suite separately proves the real model path and saves screenshots/video/trace.

[API contract](API_CONTRACT.md) · [Runtime diagram and evidence](../../docs/ms4/api-frontend-integration.md)
· [Testing and CI handoff](../../docs/ms4/frontend-api-testing.md)

## MS5 deployment integration

The frontend image also supports a deployed backend. Configure `SEARCH_API_URL`
with the internal Kubernetes search endpoint; the browser still uses `/api/search`
on the public app origin. Keep backend credentials out of browser code.
`SEARCH_STATUS_URL` optionally overrides the backend readiness endpoint (default:
`/api/status` on the search URL's origin). URLs must be absolute HTTP(S), without
credentials, query parameters or fragments. Invalid configuration fails startup.

`/healthz` checks frontend process liveness. `/readyz` checks backend/index
readiness with a two-second upstream timeout; it returns 503 on failure, while
liveness remains 200. `/api/status` exposes only allowlisted release metadata
through the frontend. These routes do not establish recommendation quality or
formal approval.

The [MS5 integration handoff](../../docs/ms5/frontend-api-integration.md) includes
deployment probes, release checks, evidence collection and CI integration. Once
the local or public full app is running:

```sh
E2E_APP_URL=http://127.0.0.1:8080 npm run test:e2e:hosted
```

For the current HTTP showcase, use `E2E_APP_URL=http://34.66.36.194` and
`E2E_ALLOW_HTTP=1` with generic queries only. Desktop/mobile public journeys
passed; the complete suite requires the new readiness routes to be deployed.
HTTPS origins work without the opt-in. Tests exercise the real API,
desktop/mobile cards, sources, shortlist and client-side failure/retry. The
optional expected-version variables pin a release without hard-coding MS4's
model into future retraining. The new workflow requires all release identifiers.
