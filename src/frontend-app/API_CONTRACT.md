# WayFind API and frontend contract

Owner: Akshaya. This contract describes the local/deployable application. Earlier
MS2/MS3 screenshots and reports are historical. The [MS4 integration record](../../docs/ms4/api-frontend-integration.md)
contains the runtime diagram, current verification and demo.

## Routes

| Route | Owner/process | Purpose |
| --- | --- | --- |
| `GET /` | Frontend/proxy, default localhost:8080 | Course search interface |
| `GET /health` | Frontend/proxy | Confirms the frontend process serves requests; does not prove API readiness |
| `GET /healthz` | Frontend/proxy | Frontend process liveness alias |
| `GET /readyz` | Frontend/proxy | 200 only when the configured backend reports a populated index and a ready/disabled ranker; otherwise 503 |
| `GET /api/status` | Frontend/proxy | Allowlisted backend release metadata; 503 if backend readiness cannot be established |
| `POST /api/search` | Browser to frontend, then configured `SEARCH_API_URL` | Same-origin course search |
| `POST /api/search` | FastAPI, default localhost:8000 | Validated retrieval and ranking |
| `GET /api/status` | FastAPI | Index, model and dataset readiness/version metadata |
| `GET /healthz` | FastAPI | Process liveness |
| `GET /api/docs`, `GET /api/openapi.json` | FastAPI | Interactive docs and generated schema |
| `GET /api/plan/rules`, `POST /api/plan/validate` | Existing backend component | Partial degree-rule checks; not used by this course-search UI |

Backend `/search` and `/health`, and proxy `/search`, remain compatibility aliases.
The frontend does not forward arbitrary API paths, browser credentials or URLs.
The browser never needs a Docker service hostname or cloud credential.

For deployment, `SEARCH_API_URL` is the full internal backend search URL.
`SEARCH_STATUS_URL` defaults to `/api/status` on that URL's origin and can be
overridden for another ingress path. Both are operator configuration only and
reject embedded credentials, query strings and fragments. GET query parameters
cannot override the upstream. Status calls use a two-second timeout and a 16 KiB
response limit. Public status omits unknown fields and raw upstream errors.
Readiness failures use 503 with `code: BACKEND_NOT_READY`. Frontend liveness
continues to return 200 during backend outages, avoiding needless frontend
restarts. Readiness is a backend health check, not a model-quality release gate;
the MS5 hosted tests additionally require an active ranker and release identity.

## Search request

```json
{"query":"financial econometrics and time series","top_k":5}
```

`query` must be a nonblank string, at most 4,000 characters before trimming.
`top_k` defaults to 5 and accepts integers 1–20. Booleans, numeric strings and
extra properties are rejected. Both the proxy and API enforce these rules.
The proxy also limits the request body to 16 KiB and requires JSON content type.

Interests alone form the default query. With the profile-context checkbox enabled,
the UI builds labeled interests/background/direction/completed-course text.
These are query terms, not eligibility filters or instructions to remove completed
courses. Combined profile text must also fit the 4,000-character limit.

## Search response

The API returns dataset/embedding/ranker versions, artifact SHA-256, ranking mode,
and an ordered `results` array. Empty arrays are successful no-match responses.
The UI retains the order. `model_version` identifies the actual ranker and
`ranker_version` is its compatibility alias. `score` is cosine similarity;
`ranker_score` is a relative model score, not a probability.

Course fields include `course_id`, `canonical_course_id`, `subject_catalog`,
`school`, `offering_ids`, `title`, `term`, `description`, supporting `context`,
`source_urls`, `retrieved_at` and `missing_or_uncertain_fields`.
School-qualified IDs distinguish the same display code at different institutions.

MS4 adds this evidence shape (illustrative values, not an approval decision):

```json
{
  "approval": {
    "status":"unknown", "source":"", "date":"", "notes":"", "record_type":"unknown"
  },
  "verified_aliases": [],
  "alias_provenance": [],
  "syllabi": [
    {"offering_id":"harvard:EXAMPLE 101|2026 Fall", "term":"2026 Fall",
     "status":"unknown", "reference":"", "source":"", "notes":""}
  ],
  "historical_syllabi": []
}
```

- `approval.status`: `approved`, `not_approved`, or `unknown`. Known decisions need
  an explicit source and ISO decision date. Invalid/missing decisions or conflicts
  across offerings become unknown. A `fixture` record type is always labeled as
  a simulated approval in the UI. The production catalog currently has **505
  courses with unknown approval** because an authoritative approval list is absent.
- The UI labels evidenced decisions “Listed as approved” or “Listed as not approved”
  and always asks for advisor confirmation. An approval record does not approve
  the student's complete plan or establish applicability to every program.
- `verified_aliases` contains only aliases accompanied by matching canonical ID
  and source provenance. `also_listed_as` is the ranker's separate returned
  catalog-identity grouping; it does not confer approval or verified alias status.
- `syllabi` preserves each offering/term and `available`, `local_draft` or `unknown`
  status. A draft does not verify an official syllabus. Availability for one
  recorded offering is not extended to other or future terms.
- `historical_syllabi` contains reference/term pairs and remains separate from
  current availability. Historical evidence does not change approval status.

Missing metadata defaults conservatively. Both results and saved courses display
approval uncertainty and use the same evidence formatter. The shortlist stores
original source/model/data metadata in browser memory for this session; refresh
clears it. It is not a validated degree plan.

Index schema **3** adds the evidence fields to `courses.json`. Old indexes rebuild
automatically through normal local initialization. Catalog bytes, embedding text,
trained features and the pinned model are unchanged by this integration.

## Failure contract

| Condition | Status/behavior |
| --- | --- |
| Invalid fields, blank/oversized query, unsupported extras | 422 before retrieval |
| Malformed JSON | Backend 422; proxy 400 |
| Wrong content type or oversized wire body at proxy | 415 or 413 |
| No matching candidates | 200 with `results: []`; visible edit-interests action |
| Configured ranker unavailable or prediction failure | 503, `RANKER_UNAVAILABLE` or `RANKER_PREDICTION_FAILED`; no baseline/preview fallback |
| Unreachable/slow upstream | Proxy 503; browser displays failure and retry |
| Invalid/oversized upstream response | Proxy 502, or visible client response-validation error |

`X-Request-ID` correlates responses/logs and appears in UI errors when available.
Valid IDs use 1–64 letters/digits/underscores/hyphens; invalid ones are replaced.
Validation errors omit raw inputs so private profiles are not echoed. The proxy
never forwards raw upstream errors, browser authorization, or arbitrary fields.
The browser aborts after 15 seconds; proxy upstream timeout is 12 seconds.

Loading disables repeat submissions and sets `aria-busy`. Failures clear stale
results, preserve the profile/shortlist and offer an exact-request retry. Preview
is explicit and labeled; a live failure never enables it. Text uses `textContent`.
Evidence links accept HTTP(S) without embedded credentials. This checks URL
format, not the truth of an approval or a source.

## Current checked-in model handoff

Current model: `linear-ms3-labels-v0.2-ddf24139ee`; dataset: `ms4-sha256-fb5ee6d6b8a8bf4f`.
The model artifact's compatibility block and `/api/status` are the authority for
runtime identity. The [module testing guide](../../docs/ms4/frontend-api-testing.md)
provides validation and browser commands for CI.
The [MS5 handoff](../../docs/ms5/frontend-api-integration.md) describes hosted
tests, release-specific identity checks and remaining public deployment evidence.
