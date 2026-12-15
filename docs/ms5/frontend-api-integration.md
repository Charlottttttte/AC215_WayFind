# MS5 frontend/API integration — Akshaya

The [public GKE app](http://34.66.36.194/) exposes frontend readiness and
release identity. See [verification by date](validation.md) for the successful
post-release checks and [deployment guide](../../ms5/README.md) for operations.

## Deployment contract

Build the existing `src/frontend-app/Dockerfile`, expose port **8080**, and set:

| Setting | Value / behavior |
| --- | --- |
| `HOST` | `0.0.0.0` (already in image) |
| `PORT` | `8080` (already in image) |
| `SEARCH_API_URL` | Full internal API endpoint, e.g. `http://api-service:8000/api/search`; use the actual Kubernetes Service name |
| `SEARCH_STATUS_URL` | Optional. Defaults to `/api/status` on the search URL's origin; set explicitly if a gateway adds a path prefix |
| Public ingress | Route `/` and frontend-owned `/api/search`, `/api/status` to the frontend Service; preserve `X-Request-ID` |

Use an app origin at `/`. The current showcase uses **HTTP**, with explicit
`E2E_ALLOW_HTTP=1` / workflow `allow_http=true` for testing generic queries.
HTTPS remains the default test policy; a custom domain is not required by the
MS5 rubric. Browser assets and API calls
are same-origin; never put a Kubernetes DNS name or cloud token in JavaScript.
Search/status endpoints must be reachable from the frontend Pod without browser
credentials. This proxy does not implement Cloud Run identity tokens. Do not
point it at the old private Cloud Run URL without a separate authenticated
service-to-service design.

The API's existing model/data initialization and compatible artifact mount must
complete before frontend readiness succeeds. Index/model contents and compatible
release identifiers remain the backend owners' responsibility.

Suggested frontend Pod probes (adapt inside Tavish's Deployment):

```yaml
startupProbe:
  httpGet: {path: /healthz, port: 8080}
  periodSeconds: 5
  failureThreshold: 12
  timeoutSeconds: 3
livenessProbe:
  httpGet: {path: /healthz, port: 8080}
  periodSeconds: 10
  timeoutSeconds: 3
readinessProbe:
  httpGet: {path: /readyz, port: 8080}
  periodSeconds: 10
  timeoutSeconds: 4
  failureThreshold: 3
```

`/healthz` proves the frontend process responds. `/readyz` calls the configured
backend status with a two-second timeout and checks positive course/chunk counts,
dataset identity and ranker readiness. During a backend outage it returns 503;
liveness still returns 200 so Kubernetes need not restart a healthy frontend.
The compatibility baseline (`ranker_status: disabled`) can be ready locally;
MS5 release tests explicitly require **reranked** serving and a model hash.

`GET /api/status` exposes allowlisted release metadata through the same frontend
origin. Unknown fields, upstream exception text and credentials are not exposed.
The browser cannot choose proxy destinations. Invalid URL configuration fails
startup. This is readiness, not an evaluation-quality or degree-approval gate.

## Runtime sequence

```mermaid
sequenceDiagram
    actor Student
    participant Browser
    participant Frontend as Public frontend / proxy
    participant API as Internal FastAPI Service
    participant Retrieval as MiniLM + Chroma + ranker
    Student->>Browser: Background, direction, interests
    Browser->>Browser: Validate; build interests query (optional profile context)
    Browser->>Frontend: POST /api/search {query, top_k}
    Frontend->>Frontend: Validate JSON; assign X-Request-ID
    Frontend->>API: Fixed SEARCH_API_URL + request ID
    API->>Retrieval: Embed, retrieve, rerank, merge cross-listings
    Retrieval-->>API: Ordered course IDs and context
    API-->>Frontend: Courses, sources, approval evidence, model/data identity
    Frontend-->>Browser: Validated JSON + request ID
    Browser-->>Student: Cards, uncertainty, evidence links, session shortlist
    Note over Browser: Failure clears stale cards; preserves input/shortlist; exact-request retry
```

## Tests and CI handoff

PR CI (`.github/workflows/ms4.yml`) runs frontend unit/proxy/fixture browser
checks, the real-model Compose journey and the complete three-test hosted suite
against that isolated Compose stack. The hosted JUnit report is saved separately.
PRs do not depend on a mutable public deployment.

From `src/frontend-app`, with the actual full application running:

```sh
npm ci
npx playwright install chromium
E2E_APP_URL=http://127.0.0.1:8080 npm run test:e2e:hosted
```

For the public deployment, use its actual origin and pin all three identifiers
from Shravya/Tavish's promoted release record:

```sh
export E2E_APP_URL=https://YOUR_PUBLIC_APP_HOST
export E2E_EXPECTED_MODEL_VERSION=YOUR_RELEASE_MODEL_VERSION
export E2E_EXPECTED_DATASET_VERSION=YOUR_RELEASE_DATASET_VERSION
export E2E_EXPECTED_ARTIFACT_SHA256=YOUR_RELEASE_RANKER_SHA256
npm run test:e2e:hosted
```

The HTTPS example above is a placeholder. For the current HTTP deployment:

```sh
E2E_APP_URL=http://34.66.36.194 E2E_ALLOW_HTTP=1 npm run test:e2e:hosted -- --grep 'desktop|mobile'
```

Use only generic profile/query text on the temporary HTTP site. This command
checks the two browser journeys. Use the complete suite for readiness and
API checks. Pin release variables as above for a specific release. Local checks
without expected-version variables prove internal runtime consistency; they
cannot establish that the intended promoted release is deployed.

The three new hosted tests verify:

1. Exposed liveness/readiness/status; input rejection and request IDs; real
   search with nonempty, unique school-qualified course IDs, source context,
   model hash and consistent dataset/model versions.
2. Desktop profile submission → API response → matching ordered course cards,
   source URLs, approval uncertainty, session shortlist, visible error/retry.
3. The same journey at a 390-pixel mobile viewport without horizontal overflow.

The error step explicitly aborts only the test browser's search request; it does
not take down a shared deployment. Actual upstream failure/recovery is exercised
by local HTTP proxy tests. The API test independently checks the readiness routes.
Browser tests never substitute a synthetic response
for the successful hosted search. They accept future evidenced approvals and
new compatible model/data releases without MS4-specific approval assumptions.
They check source link rendering/format, not external website availability or
recommendation quality. Fixed-query quality evaluation remains Shravya's scope.

`.github/workflows/ms5-app-verification.yml` supports manual dispatch and
`workflow_call`; inputs are `app_url`, `model_version`, `dataset_version`,
`artifact_sha256`, plus optional `allow_http` (false by default; true for the
current showcase). The existing GKE workflow now calls it automatically **after successful rollout**,
using the actual load-balancer URL and the model/data/hash identifiers from the
released commit. Superseded rollouts emit no URL and skip this verification. It uploads HTML/JUnit, screenshots,
videos/traces and `deployment-verification.json` even on failure. It neither
deploys nor automatically rolls back. Keep deployment dependent on the PR
checks, the model-quality gate and Tavish's Kubernetes rollout verification.

For a recording of the real desktop student flow, the hosted suite supports:

```sh
RECORD_DEMO=1 E2E_APP_URL=https://YOUR_PUBLIC_APP_HOST npm run test:e2e:hosted -- --grep 'desktop'
```

The test recording includes a labeled client-only error/retry at the end; trim
that portion for a success-only demo. Use [the script](blog-video-contribution.md)
for narration. Raw browser clips are contributions to Ming's final 6-minute
team video, not a finished submission.

## Evidence

See [validation](validation.md) for this checkout's actual checks and limitations,
and [coverage gaps](backend-coverage-gaps.md) for the measured API test scope.
The API contract is [maintained alongside the frontend](../../src/frontend-app/API_CONTRACT.md).

The rollout passes model, dataset and artifact identifiers to browser verification.
See [model evaluation](ml-workflow.md) for ranking quality and
[known limitations](known-limitations.md) for what these tests cannot establish.
