# Application revision validation — October 18, 2026

Local checks of the MS2 frontend extension, recorded while the revision was still uncommitted. The historical file manifest preserves that state; see [repository structure and submission status](repository-structure.md) for the subsequent folder move and submission preparation. These checks are not evidence of a public deployment or an independent peer clean-checkout run.

## Passed

- JavaScript syntax checks for the updated application and shortlist module.
- Four local Node tests: save/unsave behavior, separation of live and synthetic IDs, retention of original source records and dataset versions, and optional category handling with unsafe-link rejection.
- Docker image builds for frontend and backend. Indexing completed, the backend became healthy, and the frontend started. The backend reports **36 courses, 46 chunks**, model `all-MiniLM-L6-v2 (onnx)`, and dataset `sha256-09fc6649582f`.
- Live browser search for **Bayesian statistics**, using the PhD/research profile direction, returned five results headed by **STAT 120**, followed by STAT 220, STAT 111, APCOMP 209A, and APCOMP 209B.
- Saving STAT 120 and then searching for **Deep learning and computer vision** retained STAT 120 and its original dataset/source metadata in the shortlist.
- Synthetic service-error and retry states displayed correctly while retaining the saved live course. Retry repeated the failed request.
- Synthetic empty state displayed query guidance; its edit action focused the interests field.
- Saving SAMPLE-101 alongside a live course preserved its synthetic label. Removing it updated the count and returned focus to the shortlist heading.
- Refresh cleared the session-only shortlist and returned the interface to live mode.
- Desktop layout inspected at 1280 × 720. No browser console errors were reported in the final checked tab.
- The three-panel wireframe was rendered and visually inspected, including the later-phase roadmap boundary.

## Saved evidence

- [Backend health](application-evidence/backend-health.json)
- [Fresh live proxy response](application-evidence/bayesian-search.json)
- [Live UI screenshot](screenshots/application-live-search.jpg)
- [Course-card detail screenshot](screenshots/application-desktop-detail.jpg)
- [Wireframe PNG](application-wireframe.png) and [editable SVG](application-wireframe.svg)

The live proxy request was:

```json
{"query":"Interests: Bayesian statistics\nCareer goal: PhD / research","top_k":5}
```

The first indexer attempt encountered a local file-read `OSError: [Errno 5] Input/output error` while opening the bind-mounted CSV. Reading the source on the host succeeded and matched SHA-256 `09fc6649582ff140cab0e50a7fdfe555cf80c2b1d4de7758ad94b1e8e8d20b88`; the subsequent `docker compose up -d` completed. The CSV and indexing code were not changed to resolve this local read failure.

## Remaining checks and limits

- **Mobile visual verification remains open.** The browser viewport tool accepted a 390 × 844 request but the observed viewport stayed at 1280 × 720. No screenshot from that attempt is labeled as mobile evidence. The responsive CSS is implemented, but a real narrow browser/device check is still needed.
- Empty/error browser checks used deliberately synthetic fixtures; they are not tests of backend relevance thresholds or a live backend outage.
- The shortlist is temporary browser state. It does not persist across refresh, plan semesters, validate prerequisites, or enforce degree requirements.
- Source links and catalog categories are displayed as returned; this check does not certify the catalog's accuracy or future offerings.
- Retrieval acceptance is now recorded in [PR #18 results](retrieval-logs/acceptance-report.json), with all three mean metrics at 1.00. This is distinct from the browser checks above. Independent reproduction of the final changed pipeline still needs a recorded run.
- No public hosting, CI workflow, or deployment was added.
