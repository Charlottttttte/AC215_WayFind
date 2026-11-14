# Expanded catalog: loader, API and frontend integration

This update builds on merged main `1a87a9a` (PRs #27–30). John supplied the
canonical catalog and labels, Shravya supplied the v0.2 model, and Tavish supplied
the expanded Vertex/Cloud Run run. This change connects that handoff to
institution-aware retrieval, API results, course cards and shortlists.

## Data and model

- Catalog: `data/serving-catalog/catalog.csv`, 527 offering rows, 505 distinct
  canonical courses, three institutions, 541 indexed chunks; 17 courses lack descriptions.
- Dataset version: `catalog-sha256-875a4d311718`.
- CSV SHA-256: `828a72049065b0801396bb1c660fbf4ef5aa7a88579101495fcf4ce4e40f749e`.
- Pinned model: `linear-ms3-labels-v0.2-641ab3db15`, labels `ms3-labels-v0.2`.
- Artifact SHA-256: `61b9561be2b86b35e2888120425e3d6c21c9c0140b8749edb767cda1a05f3cb8`.

Retrieval and training now retain `canonical_course_id` as their course identity.
`subject_catalog` remains the readable code used in embedding headers, so changing
the identifier does not alter the text used to train v0.2. Title/document features,
model weights and source CSV bytes are unchanged. School-qualified chunk IDs and
index metadata distinguish institutions. A versioned index schema forces old
metadata to rebuild, even when the CSV hash has not changed.

The API returns `school`, `subject_catalog`, `canonical_course_id`, original
`source_course_id`/`course_id_type` and merged `offering_ids`. Numeric Harvard IDs
are no longer populated with MIT or Brown catalog codes. Offerings merge only
within one canonical identity; conflicting school/code metadata fails loading.
Legacy single-school CSVs retain catalog-code IDs. Training retains canonical
labels and translates legacy codes only when their institution is unambiguous.
All 112 exported v0.2 queries (466 judged rows) resolve to current serving IDs.

Cards, accessible save/remove labels and saved courses show code plus institution.
The shortlist uses canonical identity and retains original sources, dataset,
model version and artifact digest across searches. It remains session-only.
Finance and economics/econometrics are now direction choices, used only with the
existing profile-context opt-in. Interests-only search remains the default.
Catalog coverage text names all three institutions and does not imply enrollment
or Harvard degree eligibility.

## Verified locally

The normal four-service Compose stack was built from this source and started with
fresh data/index volumes on backend 8012 and frontend 8092. The collector and
processor exited successfully, and API/frontend health checks passed. Real MiniLM
and the pinned native JSON ranker were used; synthetic preview was off.

| Check | Result |
| --- | --- |
| API/retrieval suite | 111 passed; 95% line coverage |
| JavaScript suite and syntax | 19 passed; syntax checks passed |
| Training suite, including offline W&B | 27 passed |
| Collection and deployment compatibility suites | 14 passed |
| Real-model searches through frontend proxy | 3 passed; full responses saved below |
| Browser save/remove and second search | Passed; school, sources, dataset and model retained |
| Whitespace validation | `git diff --check` passed |

Tests include a deliberately duplicated `ECON 101` code at two institutions,
offering deduplication, old-index invalidation, ambiguous legacy identity rejection,
embedding-text compatibility, and the exact catalog/model hash pairing. Unit tests
use an offline hashing embedder. The separate smoke uses the actual MiniLM model.
The W&B test dependency was installed inside a disposable test container; no user
credentials or tracking run were needed. Sources were copied byte-for-byte to a
regular `/tmp` directory for Docker bind mounts, avoiding local filesystem I/O
errors; no product fallback was added.

[Saved live responses](expanded-catalog-smoke.json):

| Query | Observed examples |
| --- | --- |
| `finance or econometrics` | Mathematical Econometrics I/II, Applied Econometrics, Econometric Methods, Econometrics I |
| `financial econometrics and time series` | Brown Financial Econometrics; MIT Time Series Analysis |
| `I want courses on corporate finance and valuation` | MIT Corporate Finance; Brown Advanced Topics in Corporate Finance |

These are targeted integration/relevance regressions. They do not establish broad
recommendation quality, prerequisites, degree eligibility or offering availability.
The training team's broader evaluation and limitations remain in
[the training report](training/README.md).

![Live financial econometrics card with school and model](screenshots/expanded-economics.png)

![Saved courses retain institution and source/model provenance](screenshots/shortlist-without-flair.png)

The result cards now use plain-language verification notices. Source identifier
flags remain in API metadata, not student warnings. The original shortlist is
retained; the proposed comparison/notes/download extension was removed.

## Reproduce

From the repository root:

```sh
docker compose -f src/docker-compose.yml up -d --build
# Wait for the API and frontend to become healthy.
python3 src/frontend-app/scripts/smoke_expanded_catalog.py \
  --backend http://127.0.0.1:8000 --frontend http://127.0.0.1:8080 \
  --output artifacts/expanded-catalog-smoke.json
```

## Verified on Cloud Run

The published integration commit `5a6f27ac1232308ac6fe83fcbe8ba79721210e9b`
was built and deployed to `wayfind-api-00005-zvz` with 100% traffic.
[The new run](runs/20261114-053848-18c53f/) includes the immutable image digest, allowlisted
source checksums, authenticated trained search, request-correlated logs and
canonical identity assertions. Earlier team evidence remains historical.

The service is private. The TF has service-only invocation permission; this is
policy verification rather than impersonation or a test of their own login.
[Fresh local test evidence](evidence/expanded-submission/validation.json) records
all 171 passing tests and three frontend-proxy real-model searches.
