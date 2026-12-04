# MS4 API, frontend and end-to-end integration

Owner: Akshaya. This work builds on merged main `f482feb586b29404b3547b62505232069f4b1ee2`
(PRs #38–40): Shravya's ranking stability and catalog/model handoff, and John's
versioned metadata. The working branch is `akshaya/ms4-api-frontend-integration`.
The verification record identifies the tested source baseline and file hashes.
CI integration is now merged; see [CI](ci.md). The consolidated
[design](application-design.md), [acceptance](acceptance.md) and
[submission guide](submission.md) document the shared handoff.

## Implemented user flow

A student enters interests and optionally supplies background, direction and
completed courses as query context. The browser calls its local Python proxy,
which validates and forwards the request to FastAPI. MiniLM/Chroma propose
candidates and the pinned ranker orders them. Cards preserve the school-qualified
identity, catalog context and original sources. Students can inspect evidence
and keep courses in a session-only shortlist.

The interface includes visible loading, no-match and failure states. Repeat
submissions are disabled during loading. Empty results clear old cards and offer
an edit action. Retry repeats the original request even if the form has since
changed. Errors preserve the shortlist, and show a safe request ID when available.
Malformed results and model failures never become sample recommendations.

## Approval and uncertainty

John's current catalog has 527 offering rows, 505 courses and 541 indexed chunks.
Every course has unknown approval because Duy's authoritative approval list has
not been supplied. The API and UI preserve that state. Retrieval similarity,
verified aliases and syllabus availability never create approval evidence.

A sourced, dated decision can display as “Listed as approved” or “Listed as not
approved,” with its evidence and advisor-confirmation instructions. A missing,
invalid or conflicting decision remains unknown. Test approvals are explicitly
simulated; their status never looks like an actual approval. The scope notice
above results distinguishes course discovery from formal degree approval.
The shortlist does not validate a degree plan.

Syllabus evidence remains attached to its recorded offering/term. Unknown,
local-draft and historical evidence have distinct wording. Historical syllabi
are separate from current offering availability. Verified aliases require
matching identity/source provenance. Both result cards and saved courses use the
same formatter and preserve missing schedule/credit/source notices.

This integration reads the metadata in John's built catalog. It does not modify
the catalog builder, import approval lists, retrain the model or change the labels.
`course_schema_version: 3` rebuilds old indexes to retain the new metadata while
keeping the CSV, embedding text and trained feature definitions unchanged.

## Runtime sequence

Collector and indexer run during initialization. They complete successfully before
the API/frontend become healthy and do not rerun on each form submission.

```mermaid
sequenceDiagram
    actor Student
    participant UI as Browser UI
    participant Proxy as Frontend Python proxy
    participant API as FastAPI
    participant Retrieval as MiniLM / Chroma
    participant Ranker as Startup-loaded ranker
    Note over API,Ranker: Startup checks index, catalog and model compatibility
    Student->>UI: Enter interests and optional profile context
    UI->>UI: Validate query; show loading; disable repeat submit
    UI->>Proxy: POST /api/search {query, top_k}
    Proxy->>Proxy: Validate shape, type and size; assign request ID
    Proxy->>API: Forward fixed endpoint + X-Request-ID
    alt Invalid request
        API-->>Proxy: 422 with safe field errors
        Proxy-->>UI: 422 + X-Request-ID
        UI-->>Student: Visible validation error
    else Valid request
        API->>Retrieval: Embed query and retrieve candidate passages
        Retrieval-->>API: Course candidates + catalog metadata
        API->>Ranker: Rank candidates
        alt Retrieval or model failure
            API-->>Proxy: 503, no silent fallback
            Proxy-->>UI: Safe failure + X-Request-ID
            UI-->>Student: Error and retry; shortlist preserved
        else Search succeeds
            Ranker-->>API: Ordered candidates
            API->>API: Merge duplicate identities; attach course evidence
            API-->>Proxy: 200 results + model/data versions
            Proxy-->>UI: Same-origin JSON + X-Request-ID
            alt No matches
                UI-->>Student: Empty state and edit-interests action
            else Courses returned
                UI-->>Student: Cards, approval uncertainty and original sources
                Student->>UI: Inspect sources and save/remove a course
                UI->>UI: Retain original identity/evidence in session memory
            end
        end
    end
```

The [API contract](../../src/frontend-app/API_CONTRACT.md) lists endpoints,
request/response shapes, new metadata fields, compatibility and error behavior.
The existing partial plan-check API is separate and does not confer formal approval.

## Code organization

| Component | Files |
| --- | --- |
| CSV metadata loading and conservative merge | `src/api-service/wayfind_retrieval/metadata.py`, `data.py` |
| Typed API evidence and input validation | `src/api-service/wayfind_retrieval/api.py` |
| Automatic old-index invalidation | `src/api-service/wayfind_retrieval/index.py` |
| Same-origin HTTP proxy | `src/frontend-app/server.py` |
| Request/response normalization | `src/frontend-app/src/api.mjs` |
| Shared approval/evidence presentation rules | `src/frontend-app/src/metadata.mjs` |
| Form, cards, states, evidence and shortlist rendering | `src/frontend-app/src/app.js`, `index.html`, `src/style.css` |
| Browser fixture server and journeys | `src/frontend-app/tests/e2e/` |

## Run and demonstrate

From a clean checkout, with Docker running:

```sh
docker compose -f src/docker-compose.yml up -d --build
docker compose -f src/docker-compose.yml ps -a
```

Open <http://127.0.0.1:8080>. API readiness:
<http://127.0.0.1:8000/api/status>; generated docs:
<http://127.0.0.1:8000/api/docs>. No cloud credentials or manual `.env` are needed.
First image builds need internet to download dependencies and MiniLM.

A short demonstration:

1. Keep synthetic preview off. Enter economics background and interests
   `financial econometrics and time series`. Leave profile-context opt-in off
   to show that interests form the default request.
2. Submit. Show institution, original course context and source links. Explain
   that the model matches course descriptions rather than approving degree credit.
3. Show “Approval unknown” and inspect syllabus/alias evidence. Missing data stays
   unknown. Historical syllabi do not establish a future offering.
4. Save a course. Show that the original institution, approval uncertainty and
   model/data provenance remain with the saved card.
5. In browser network tools, show `POST /api/search` and `X-Request-ID`. Match it
   to the API log. Request logs omit query text.

The recorded run uses isolated ports 8094/8014 and project `wayfind-ms4-check` so
existing worktrees/stacks remain intact. Its Docker inputs were copied to a
regular `/tmp` directory because workspace bind mounts have previously produced
filesystem errors. The retained source checksums identify the exact inputs.
The first concurrent MiniLM download timed out; a serial retry succeeded. No
production fallback or cloud deployment was added.

## Verified evidence

Verification on December 2, 2026 (ET):

| Check | Result |
| --- | --- |
| API/backend suite | 203 passed; one separate real-model regression deselected; 95.96% coverage |
| Frontend unit checks | 28 passed, syntax validation passed |
| Proxy HTTP suite | 8 passed |
| Chromium user journeys | 13 passed against isolated local API/proxy, with explicitly documented mocks for rare response states |
| Actual model browser demonstration | 1 passed against the containerized local app |
| Lint | ESLint; scoped Python Ruff E4/E7/E9/F checks |
| Default Compose initialization | Collector/indexer exit 0; API/frontend healthy |

[Validation summary and exact source hashes](evidence/api-frontend/validation.json)
· [Live request/response](evidence/api-frontend/live-search.json)
· [Test instructions and CI](frontend-api-testing.md)

![Local profile form](screenshots/local-profile.png)

![Live recommendations and approval uncertainty](screenshots/local-recommendations.png)

![Saved course retains evidence](screenshots/local-shortlist.png)

[Short recorded local API demo](screenshots/local-api-demo.webm).

## Handoff and limits

### Criteria check for this contribution

| MS4 area | Evidence/status |
| --- | --- |
| Local API/frontend interaction | Real-model browser test and recorded demo |
| Loading, empty and error states | Automated browser journeys and proxy tests |
| Runtime design and contract | Sequence diagram above; current API contract |
| Screenshots and demonstration | Three screenshots and the linked local demo |
| Automated module tests and coverage | Passing suites; 95.96% backend coverage |
| CI and shared submission | Merged CI and consolidated design/acceptance; final publication checklist in [submission](submission.md) |

Tavish integrated clean-start, lint, unit, proxy and browser checks into GitHub
Actions with coverage gating and uploaded reports. Ming consolidated the
[application design](application-design.md), [acceptance](acceptance.md) and
[submission guide](submission.md), incorporating the existing diagram and evidence. John owns future approval
imports and metadata corrections. Shravya owns model compatibility, regression
quality and ranking changes.

The browser fixture suite uses deterministic hashing for correctness, not real
recommendation quality. Two browser cases mock rare response states explicitly.
The separate live check uses real MiniLM and the pinned artifact but tests one
profile and does not establish general relevance or eligibility. The later [baseline CI run](ci.md) passed, but it does not establish deploy-on-merge,
full cloud deployment, load testing or formal approval. Publication on `milestone4`
and Canvas confirmation remain tracked in the [submission checklist](submission.md).
