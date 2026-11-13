# Akshaya's MS3 work and the AC215 lectures

Reviewed November 12, 2026 against the actual lecture PDFs on Ed, the local
implementation, and the [MS3 requirements](https://harvard-iacs.github.io/2026-AC215/milestone3/).
This guide explains the existing implementation; it does not establish a fresh
test run, cloud deployment, or publication.

## What my part delivers

I connect a student's profile to the team's trained course ranker through a
documented API, display the returned courses and their sources, preserve model
and data identity, and test the complete local request flow. Shravya supplies
the trained ranker; John supplies the data and labels; Tavish supplies cloud
deployment and workflow orchestration. Integrating their code does not make
those components my individual work.

| Lecture and verified material | Application in my work | Code and evidence |
| --- | --- | --- |
| [9: Testing](https://edstem.org/us/courses/97373/lessons/166034), PDF pp. 21-26, 58-68, 95-98: explicit request/response contracts, normal/invalid/edge inputs, fixtures, coverage, separate real-model smoke | Pydantic request validation, API/ranker/proxy integration tests, frontend tests, and a separate MiniLM/native-ranker smoke | `src/api-service/wayfind_retrieval/api.py`, `src/api-service/tests/`, `src/frontend-app/tests/`, `src/api-service/scripts/smoke_reranker.py` |
| [10: Networking and authentication](https://edstem.org/us/courses/97373/lessons/166035), PDF pp. 11-13, 24-29: ports, service identities, authentication versus IAM authorization | Browser calls the frontend's own origin; its server forwards to the configured backend. Cloud verification uses an authorized identity without storing tokens in browser JavaScript or Git | `src/frontend-app/server.py`, `src/frontend-app/.env.example`, authenticated smoke script |
| [12: App design](https://edstem.org/us/courses/97373/lessons/166037), PDF pp. 5, 14, 20-23, 55-56: user flow, execution components, state, component directories, tests in containers | Profile -> search -> course cards -> temporary shortlist; separate API/frontend components and development containers; explicit model/index storage | `src/frontend-app/index.html`, `src/frontend-app/src/`, `src/docker-compose.yml`, `src/compose.dev.yaml` |
| [14: Serverless deployment](https://edstem.org/us/courses/97373/lessons/166039), PDF pp. 7-9, 13-17: HTTP services versus finite jobs, tested images, identity, stateless instances and cold starts | Integrate Tavish's Cloud Run image with the exact ranker and index; verify model identity through the API. Collector/indexer are finite local jobs; the API is a long-running HTTP service | `src/deployment/Dockerfile`, `src/api-service/wayfind_retrieval/cloud.py`, `src/deployment/deploy.sh` |
| [17: Evaluation and monitoring](https://edstem.org/us/courses/97373/lessons/166042), PDF pp. 14, 37-38, 56-57: distinguish data quality, model performance and system health; prevent training-serving skew | Validate model/data/settings compatibility, reuse the training owner's inference code, return model versions, and log request IDs, result IDs and latency without raw profiles | `src/api-service/wayfind_retrieval/serving_ranker.py`, `src/api-service/wayfind_retrieval/api.py`, `src/api-service/scripts/verify_smoke_logs.py` |
| [18a: APIs](https://edstem.org/us/courses/97373/lessons/166043/slides/1073665), PDF pp. 25-28, 34-45: HTTP/JSON, FastAPI, ports and containerized API entrypoint | `POST /api/search` validates a query and returns ranked course JSON; `/api/status`, `/healthz` and `/api/docs` support inspection | `src/api-service/api/service.py`, `src/api-service/wayfind_retrieval/api.py`, `src/frontend-app/API_CONTRACT.md` |
| [18b: Frontend](https://edstem.org/us/courses/97373/lessons/166043/slides/1074108), PDF pp. 16-27, 30-38: HTML/CSS/JavaScript, browser requests and rendering; React for component reuse | JavaScript searches interests by default, optionally adds profile context, requests JSON and renders live course cards with source links, errors and loading states. The shortlist retains the original result provenance | `src/frontend-app/src/api.mjs`, `src/frontend-app/src/app.js`, `src/frontend-app/src/shortlist.mjs` |

## Deliberate adaptations I should be able to explain

- **Plain JavaScript is a taught approach.** Lecture 18b first builds a simple
  frontend, then introduces React. Our single-page form and result view reuse
  JavaScript modules. React is an example technology, not an explicit MS3 rubric
  requirement; the template's sample stack does not require a rewrite of a
  working UI.
- **Fetch replaces Axios.** Both send HTTP requests and consume JSON. Our
  same-origin Python proxy adds a server-side forwarding step compared with
  the lecture's direct browser-to-API example. `SEARCH_API_URL` is a server
  setting, not a URL a visitor controls.
- **Embedded Chroma replaces a separate database container.** Local Compose
  shares a saved index; the Cloud Run image contains a validated index and model.
  It does not train or mutate the course corpus on a search request. A new data
  snapshot requires deliberate reindexing, model compatibility checks and a new
  image. This trades dynamic updates for a small, self-contained deployment.
- **Tests and quality evaluation answer different questions.** Fixture tests
  check software behavior; real-model smoke checks that components work
  together. Neither establishes useful recommendations for every student.
  The supplied held-out evaluation does not demonstrate an improvement over
  the retrieval baseline; see [the integration report](api-integration.md).

## Completion boundaries and next steps

1. **Local API/frontend integration is implemented.** Saved evidence records
   105 backend tests, 12 frontend tests, 7 deployment-script checks and real-model
   container smoke runs. See [the evidence report](api-integration.md#tests-and-running-system-evidence)
   for scope and source hashes. The final rerun is recorded in [submission checks](evidence/submission/).
2. **Cloud acceptance is a separate check.** Brown's project invitation is now
   accepted and exact trained-model search and correlated logs passed on revision
   `wayfind-api-00003-vmj`. The earlier 403
   evidence is historical. See [the latest integration update](nov12-team-update.md)
   for exact pipeline-model deployment and matching Cloud Logging evidence.
   A locally passing Cloud Run image alone is not a deployed test.
3. **A private cloud API requires an authentication plan for the frontend.**
   Changing `SEARCH_API_URL` alone is insufficient: the existing frontend proxy
   does not mint Cloud Run identity tokens. The authenticated smoke script can
   verify the API once authorized. A deployed frontend would need a separately
   authorized server identity and token handling; browser code must not contain
   a cloud token or service-account key. Frontend hosting is not part of this
   change.
4. **Logging is the implemented monitoring foundation.** Data/model compatibility
   checks and request logs exist. Live metric aggregation, alerting, drift
   detection, outcome tracking and a model-feedback loop are not implemented.
   The MS3 minimum is accessible logs with documented monitoring; the broader
   Lecture 17 monitoring toolkit is not established by that minimum.
5. **Local tests are not automatic PR checks.** The previously removed CI/CD is
   not restored by this work. Lecture 9 supplies the testing approach; automatic
   GitHub checks and deployment gates remain separate work if the team chooses
   to restore them. No Vercel deployment is needed for this scope.
6. **The automated ML workflow is now integrated.** Tavish's merged PR #25
   supplies preprocessing, training and evaluation orchestration with recorded
   successful stage states. It still uses the original course snapshot; the new
   finance catalog is a separate dataset/model integration task.

## A short explanation for the meeting

“My work applies the API and frontend lectures to WayFind. I turn the profile
into a JSON search request, connect FastAPI to Shravya's trained ranker, and
display real course results with sources and model versions. I use the testing
lecture's fixture-based checks plus a separate real-model smoke test, and add
request logs for debugging. The local integration is verified in our saved
evidence; the exact pipeline model's cloud response and logs are checked
separately from the local tests.”

Lecture PDFs remain in the personal study folder outside this repository. This
document contains original project-specific notes and Ed links, not copies of
the course slides.
