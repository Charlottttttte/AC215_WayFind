# WayFind frontend

Owner: Akshaya. This component implements the proposal's profile form and a course-results screen for the MS2 retrieval slice. It uses plain HTML/CSS/JavaScript with a Python standard-library server, so there is no JavaScript build or runtime dependency installation. The Python server serves public assets and proxies requests to Shravya's retrieval API; it does not perform retrieval itself.

## MS3 layout and development

The default MS3 app now serves Shravya's real trained ranker. Course results and
saved cards display its `model_version`. The course snapshot, original sources
and uncertainty remain visible. The local trained-model API is verified; fresh
cloud acceptance is blocked by account permissions. See the
[current integration evidence](../../docs/ms3/api-integration.md).

`index.html` is at component root and JavaScript/CSS modules are under `src/`.
The Python server's allowlist keeps the browser asset URLs stable. A separate
`Dockerfile.dev`, development entrypoint and `docker-shell.sh` support source
mounts and Node/npm tests without installing runtimes on the host. The default
Dockerfile remains the minimal local app/proxy image. See the
[MS3 setup guide](../../docs/ms3/repository-structure.md).

## Run locally

Requires Python 3.12+ and [uv](https://docs.astral.sh/uv/). From this directory:

```sh
uv run --frozen server.py
```

Open http://127.0.0.1:8080. Equivalent dependency-free fallback: `python3 server.py`.

By default the server forwards `POST /api/search` to `http://127.0.0.1:8000/api/search`. Override the full endpoint URL:

```sh
SEARCH_API_URL=http://127.0.0.1:8000/api/search PORT=8080 uv run --frozen server.py
```

Enter interests and choose **Explore courses**. Live mode is the default. Under **Preview options**, explicitly select **Use synthetic sample results** to exercise successful, empty, and failed UI states without a backend. The preview fixtures are invented records named SAMPLE-101 and SAMPLE-202, not Harvard courses; they are independent of the query and are not retrieval evidence. Live errors never fall back to mock results.

## Run the component container

From this directory, with Docker Desktop/Engine running:

```sh
docker compose up --build
```

Open http://127.0.0.1:8080. Compose reads `.env` if present; `.env.example` shows optional settings. The default backend is on the host at `http://host.docker.internal:8000/api/search`. On Linux, the Compose `host-gateway` mapping supplies that hostname. Stop with `docker compose down`.

For Tavish's root Compose pipeline, use build context `./src/frontend-app`, container port `8080`, and set `SEARCH_API_URL=http://api-service:8000/api/search`. Containers must share a network. Confirm the actual service name and port with the backend owner. The browser calls same-origin `/api/search`, so it does not resolve Docker hostnames or require CORS configuration.

The container has pinned Python/uv image tags, a committed uv lockfile, a non-root user, and a `/health` endpoint. Health confirms only that the frontend serves requests, not that retrieval is available. This standard-library server is intended for the local MS2 demo, not an internet production deployment.

## Milestone 2 scope

Run the frontend locally or with Docker for this milestone. Public hosting and deployment are deferred to a later milestone.

The [application design and wireframe](../../docs/ms2/application-mockup.md) map the Milestone 1 proposal to the working MS2 flow. Students can use example interests, inspect expandable supporting context, and save/remove returned courses in a session-only shortlist. Refreshing clears the shortlist; source and dataset metadata are retained on each saved record, and synthetic records remain labeled. An empty state returns focus to the interests field; retry resends the exact failed request without clearing saved courses.

Run the local shortlist/response checks with `node --test tests/shortlist.test.mjs` from this directory. These are local checks; this change does not add GitHub CI or deployment.

## API and data boundary

See [API_CONTRACT.md](API_CONTRACT.md). The frontend contract is documented alongside the [retrieval backend](../api-service/README.md); see the [integration report](../../docs/ms2/integration-report.md) for the recorded local interaction. The UI preserves the result order and displays returned context, source URLs, dataset version, retrieval date, and uncertainty. Missing metadata stays visibly unknown; it is not inferred.

Search uses the interests text by default. Selecting **Include my background, direction and completed courses in the search** combines those fields into a labeled query; they are not enforced as filters. Completed courses do not automatically exclude matches, and a degree does not filter introductory courses. The limited data science snapshot may omit a requested subject entirely, so the UI explains that returned courses can teach related methods without covering the subject. Degree validation, prerequisite checking, roadmap generation and mentor matching remain outside this frontend. See [MS3 serving integration](../../docs/ms3/api-integration.md) and [the finance/econometrics diagnostic](../../docs/ms3/frontend-search-quality.md).

The optional direction selector offers AI & Machine Learning, Statistics &
Statistical Modeling, Applied Data Science, Data Engineering & Computing Systems,
Scientific Computing & Mathematical Modeling, Algorithms & Computer Science
Foundations, Responsible & Human-Centered AI, and Data Visualization. Coverage
varies; visualization has only one dedicated course in the current snapshot.
“Still exploring” is the default and adds no direction to a contextual query.
“Other” reveals an optional description; a custom direction does not promise
catalog coverage. The former Quant Finance preset is removed. Example-interest
buttons select the corresponding subject area. These are frontend choices,
not a new backend taxonomy or validated academic sequences.

## Manual verification

Manual checks: submit a whitespace-only query; run all three synthetic scenarios; retry after error; deselect synthetic mode and verify a backend-unavailable error; repeat at a narrow viewport. Confirm inputs remain editable, old results clear, status is announced, and unsafe source schemes cannot become links.

See [VERIFICATION.md](VERIFICATION.md) for the earlier frontend observations and [the integration report](../../docs/ms2/integration-report.md) for the team’s recorded container run.

## Expanded catalog and institution-aware cards

The full `src/docker-compose.yml` pipeline stages `data/serving-catalog/catalog.csv`
and loads the pinned v0.2 ranker. Cards and saved courses show the school and
catalog code. Canonical IDs prevent courses at different institutions from
colliding. Finance and econometrics direction choices are optional query context,
not filters or validated career/degree paths.

Run the real-model regression from the repository root after Compose is healthy:

```sh
python3 src/frontend-app/scripts/smoke_expanded_catalog.py \
  --backend http://127.0.0.1:8000 --frontend http://127.0.0.1:8080 \
  --output artifacts/expanded-catalog-smoke.json
```

See [the integration record](../../docs/ms3/expanded-catalog-integration.md) for
local verification, screenshots, model identity and the cloud rebuild boundary.
