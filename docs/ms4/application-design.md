# MS4 application design

Owner: Ming. Implementation baseline: `2238fa794ca0820e21d06b00de5cca24efd52ebb`.
This consolidates the implemented product; [acceptance](acceptance.md) maps behavior
to tests, and [submission](submission.md) maps the course requirements to evidence.

## Users, purpose and scope

WayFind helps Harvard Data Science master's students discover courses and inspect
the evidence behind recommendations before an advising discussion. A student
enters interests, optionally includes background/direction/completed-course context,
reviews ranked course cards, opens sources and maintains a session shortlist.

The delivered product is course discovery. It does not generate a three-semester
roadmap, remove completed courses, enforce prerequisites or schedules, recommend
faculty, or perform locked-course/minimal-change replanning. A separate partial
degree-combination API is inherited from MS3; the shortlist does not invoke it.
All real catalog approval states are currently unknown. Similarity, aliases and
historical syllabi cannot establish academic eligibility.

## Interface and primary flow

The [MS2 design](../ms2/application-mockup.md) is the historical starting point.

![MS2 wireframe](../ms2/application-wireframe.png)

1. **Profile:** enter interests. Optional context is included only when selected.
   Blank input stays local; a valid submission shows loading and disables repeat submission.
2. **Recommendations:** inspect school, course code, source passage, model/data
   identity and uncertainty notices. An empty response clears old cards and offers
   editing; a failed response shows a safe request ID and retry action.
3. **Shortlist:** save/remove courses while retaining their school-qualified IDs
   and original evidence. Another search or request failure preserves the list;
   refreshing the page clears it. There is no account or persistent student store.

![Current profile](screenshots/local-profile.png)
![Current recommendations](screenshots/local-recommendations.png)
![Current shortlist](screenshots/local-shortlist.png)

These are the retained December 2 integration screenshots, not new screenshots
captured while writing this document. See the [recorded demo](screenshots/local-api-demo.webm).

## Solution architecture

![Solution Architecture — Group 29, WayFind](architecture/wayfind-solution-architecture.png)

[Vector version (SVG)](architecture/wayfind-solution-architecture.svg).
The three layers distinguish people and their activities, executable components,
and persisted or session state. The complete student-facing flow runs locally;
the authenticated Cloud Run backend is a separate deployment. Model selection
and packaging are explicit handoffs, not automatic deployment after training.

## Data flow

```mermaid
flowchart LR
    Sources[Versioned source catalog and evidence] --> Quality[Data quality and approval validation]
    Quality --> Catalog[MS4 catalog: 505 courses]
    Catalog --> Collector[Container: validate and stage snapshot]
    Collector --> Index[Container: chunk, MiniLM embed, Chroma index]
    Labels[Provisional labels and grouped splits] --> Train[Offline training and evaluation]
    Catalog --> Train
    Train --> Artifact[Pinned JSON ranker]
    Index --> API[FastAPI: retrieve, rank, merge duplicates]
    Artifact --> API
    Browser[Browser: profile, cards, shortlist] --> Proxy[Python same-origin proxy]
    Proxy --> API
    API --> Proxy
    Proxy --> Browser
    API --> Logs[Request ID and model/data provenance logs]
```

Data quality preparation and training happen outside the search request. Compose
validates/stages the committed snapshot, builds or reuses the index, and starts
the API followed by the frontend. It does not scrape or retrain on every startup.
The current catalog has 527 offering rows, 505 canonical courses and 541 chunks.

## Technical architecture and boundaries

![Technical Architecture — Group 29, WayFind](architecture/wayfind-technical-architecture.png)

[Vector version (SVG)](architecture/wayfind-technical-architecture.svg).
The diagram separates local Docker Compose from recorded Google Cloud services.
Local frontend HTTP uses port 8080 and forwards search to the API on port 8000.
Chroma runs inside the backend process. Cloud Run accepts authenticated HTTPS
and serves a separately packaged image on container port 8080. MS3 Vertex AI
pipeline evidence and the current MS4 local retrain are labeled separately.
These diagrams reflect code and retained run evidence; they do not claim a new
live cloud verification.

| Layer | Implementation and responsibility |
| --- | --- |
| Browser | HTML/CSS/JavaScript modules; rendering, input state, session-only shortlist and evidence display |
| Frontend server | Python HTTP server and fixed same-origin search proxy; validates requests and propagates safe request IDs |
| API | FastAPI/Pydantic; request/response contracts, health, retrieval orchestration and partial degree validation |
| Retrieval | Frozen ONNX MiniLM embeddings and embedded Chroma; best chunk per course, 20 candidate courses, cosine threshold 0.25 |
| Ranker | Startup-loaded native linear model using five shared training/serving features; validates artifact/index compatibility |
| Result shaping | Checks model output and merges same-school/title/description catalog twins after ranking, preserving other codes |
| Persistence | Versioned CSV/JSON artifacts and Docker volumes for staged data/index; no student database |
| Packaging and CI | Per-component Dockerfiles, Compose dependencies/health checks, GitHub Actions build/lint/test jobs |

This separation keeps rendering independent of inference and reuses feature code
between training and serving. The small native artifact avoids a separate model
server. Embedded Chroma is appropriate to this snapshot; distributed storage and
multi-replica index synchronization are not demonstrated by the local design.
See [inference architecture](inference-architecture.md) for compatibility fields,
index fingerprints and scoring details.

## Runtime sequence

```mermaid
sequenceDiagram
    actor Student
    participant UI as Browser
    participant Proxy as Python proxy
    participant API as FastAPI
    participant Model as Retriever and ranker
    Student->>UI: Submit interests and selected context
    UI->>UI: Validate and show loading
    UI->>Proxy: POST /api/search
    Proxy->>API: Validated payload and request ID
    API->>Model: Retrieve candidates and rerank
    alt Valid results
        Model-->>API: Ranked candidates
        API->>API: Validate output and merge twins
        API-->>Proxy: Results, evidence and version identifiers
        Proxy-->>UI: JSON and request ID
        UI-->>Student: Cards or explicit empty state
        Student->>UI: Inspect source and save course
    else Inference fails
        API-->>Proxy: Safe 503
        Proxy-->>UI: Error and request ID
        UI-->>Student: Retry original request; preserve shortlist
    end
```

Malformed requests return 422 before inference. A missing/incompatible configured
ranker makes readiness/search return 503; liveness remains 200. A configured
model failure never silently becomes embedding-only or sample recommendations.

## API contract summary

| Method and endpoint | Request | Response / boundary |
| --- | --- | --- |
| `GET /healthz` (API port 8000) | None | Liveness `{status, component}` |
| `GET /api/status` (API) | None | Readiness, model/data identity and index counts; 503 if ranker unavailable |
| `POST /api/search` (frontend proxy or API) | `{query: string, top_k: integer}`; nonblank query, max 4,000 chars; top_k 1–20, default 5 | Ranked results with canonical IDs, context, sources, scores, metadata and version identity; 422 invalid input, 503 inference failure |
| `GET /api/plan/rules` (API only) | None | Versioned partial degree-rule description |
| `POST /api/plan/validate` (API only) | Program, track, rules version and proposed counted courses | Per-check findings and overall status; incomplete plan can return 200 with violations; malformed input returns 422 |
| `GET /health` (frontend port 8080) | None | Frontend health |

Full shapes: [search contract](../../src/frontend-app/API_CONTRACT.md),
[partial validator](../ms3/degree-validator.md), and local
`http://127.0.0.1:8000/api/docs`. Degree endpoints are not frontend proxy routes.

## Code organization

| Directory | Responsibility |
| --- | --- |
| `src/frontend-app/` | UI, proxy, unit/proxy/Playwright tests and frontend container |
| `src/api-service/` | FastAPI entrypoint, shared retrieval/ranker/validator package and backend tests |
| `src/data-collector/` | Snapshot staging and optional collection tooling |
| `src/data-processor/` | Index container, label preprocessing and MS4 data quality checks |
| `src/model-training/`, `src/model-deploy/` | Reproducible training/evaluation and pinned serving artifact |
| `src/ml-workflow/`, `src/deployment/` | Vertex workflow and authenticated Cloud Run packaging |
| `data/`, `docs/ms4/`, `.github/workflows/ms4.yml` | Versioned inputs, evidence/design and automated validation |

## Quality, privacy and limitations

Logs retain request IDs, versions, course IDs and timings rather than raw student
queries or grades. Errors omit exception details and validation input values.
This is an implementation boundary, not a claim of a full security audit.

The MS4 model was retrained locally on the enriched catalog with unchanged labels,
splits and features. Held-out NDCG@5 remains 0.6081 for the ranker versus 0.6376
for the embedding baseline. Provisional LLM labels limit the quality conclusion;
regression stability is not evidence of advisor/student satisfaction. Cloud Run
remains authenticated. Load testing, public frontend hosting, Kubernetes scaling
and deploy-on-merge are not established by MS4 CI.
