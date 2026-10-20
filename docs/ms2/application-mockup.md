# 5. Application mock-up and working skeleton

Building on the Milestone 1 Waypoint proposal, WayFind now implements the first part of the student journey: **profile → course discovery → a shortlist for an advising conversation**. The interface retains the original background, completed-course, career-direction, and interest inputs while replacing the proposed full roadmap with a focused, working retrieval experience for Milestone 2.

![Milestone 1 to Milestone 2 application wireframe](application-wireframe.svg)

[PNG version for slides](application-wireframe.png)

## How the Milestone 1 design evolved

| Milestone 1 design | Milestone 2 implementation | What follows later |
| --- | --- | --- |
| Onboarding with background, completed courses, career goal, and interests | Working profile form with three goal tracks, example interests, required-input validation, and a visible summary of the submitted interests | Interpretation of goals and structured preference handling |
| Three-semester roadmap with course nodes and explanations | Course cards show returned descriptions, supporting passages, catalog category when available, source links, retrieval dates, and unknown fields | Semester assignment, prerequisites, audited degree constraints, and trained relevance ranking |
| Select a course to understand its recommendation | Expandable supporting context and links to the returned sources | Planner explanations and constraint-specific reasoning |
| Progress and feedback trigger replanning | Save and remove courses from a session-only shortlist; saved records retain their source and dataset version | Completed-course tracking, locked choices, minimal-change replanning, and persistent profiles |
| Faculty recommendations linked to the roadmap | Represented only in the future-design wireframe | Verified faculty identities, publication evidence, and mentor recommendations |

The main design refinement is to make the implemented interaction explicit and usable: students can inspect what retrieval returned, review evidence, and retain interesting courses without mistaking those results for a validated degree plan. No TF feedback is claimed unless recorded separately.

## Working UI and backend interaction

1. A student supplies interests and optionally adds background and completed courses, then selects a career direction.
2. The browser combines the profile into the existing query format and sends `POST /search` with `{query, top_k: 5}` to the frontend server.
3. The Python frontend server forwards the request to the configured retrieval service. In root Compose, this is `http://backend:8000/search`.
4. The backend retrieves matching course passages from its versioned vector index and returns courses, context, source URLs, and dataset metadata.
5. The frontend preserves the returned result order, displays source-backed course cards, and lets the student save or remove a course from the session shortlist.

The shortlist is browser memory only: it makes no persistence claim, is cleared on refresh, and does not alter the backend index or generate a degree plan. Live and synthetic records are stored separately and synthetic records remain labeled even after another live search.

```mermaid
sequenceDiagram
    actor Student
    participant UI as Browser UI
    participant Proxy as Frontend Python server
    participant API as Retrieval backend
    participant Index as Versioned course index
    Student->>UI: Enter profile and interests
    UI->>Proxy: POST /search (query, top_k)
    Proxy->>API: Forward request
    API->>Index: Retrieve matching passages
    Index-->>API: Course matches and metadata
    API-->>Proxy: Results, context, sources, version
    Proxy-->>UI: JSON response
    UI-->>Student: Course cards and evidence
    Student->>UI: Save or remove course
    Note over UI: Shortlist lives only in this browser session
```

## Interaction states

- **Initial:** Input form, example interests, and instructions explaining where results appear.
- **Loading:** A progress message and placeholder cards; duplicate submissions are prevented.
- **Results:** Descriptions, source passages, course category if provided, source links, and save controls.
- **Empty:** Broader-query suggestions and an action that returns focus to the interests field.
- **Error:** A visible error and retry of the exact failed request; saved courses remain intact.
- **Synthetic preview:** Explicitly selected sample records for UI demonstrations, clearly labeled on results and saved entries. Live failures never silently switch to samples.
- **Responsive layout:** A two-column desktop workspace becomes a single-column mobile flow; status updates are announced through live regions and controls support keyboard focus.

## Run and demonstrate

From the repository root:

```sh
docker compose up -d --build
```

Open <http://127.0.0.1:8080>. Keep synthetic preview unchecked, choose **Bayesian statistics**, and select **Explore courses**. Inspect a supporting passage and source link, save a returned course, run a different search, and confirm the saved course remains in the shortlist. Remove it to demonstrate the reverse interaction.

Use **Preview options** separately to demonstrate empty and error states. These fixtures are interface examples, not evidence of retrieval quality. Local state tests can be run with:

```sh
node --test src/frontend-app/tests/shortlist.test.mjs
```

The [API contract](../../src/frontend-app/API_CONTRACT.md), [frontend setup](../../src/frontend-app/README.md), and [earlier integration evidence](integration-report.md) describe the component boundary and prior full-stack run. Fresh validation of this revision is recorded in [application-validation.md](application-validation.md).

Public hosting and deployment are deferred. This deliverable follows the course's [Milestone 2 application requirement](https://harvard-iacs.github.io/2026-AC215/milestone2/): an extended mock-up plus a minimal working UI/backend interaction, with later features kept at the design stage.
