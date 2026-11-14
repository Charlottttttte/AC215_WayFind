## Expanded MS3 course identity

For `data/serving-catalog/catalog.csv`, `course_id` and `canonical_course_id` are
school-qualified IDs such as `brown:ECON 1650`. `subject_catalog` is the display
code (`ECON 1650`), and `school` is the institution (`Brown University`). Cards,
saved courses and their accessible button labels show both code and institution.
The shortlist keys on canonical identity and keeps live/preview records separate.
Multiple offerings of one canonical course share a shortlist item; identical codes
at two schools are distinct courses.

`source_course_id` and `course_id_type` preserve the original identifier;
`offering_ids` lists canonical offering IDs merged into this course.
`harvard_course_id` is populated only for numeric Harvard identifiers, never MIT
or Brown catalog codes. Legacy single-school datasets without canonical IDs keep
their original catalog-code `course_id`; missing institution metadata is displayed
as unknown. Ambiguous legacy identities fail loading rather than merge schools.

Current model: `linear-ms3-labels-v0.2-641ab3db15`; catalog:
`catalog-sha256-875a4d311718`. API model/data compatibility checks still apply.
The index manifest now includes `course_schema_version: 2`: Compose rebuilds old
indexes automatically, and Cloud Run requires a newly built image.

> Current MS3 model contract: `model_version` is the actual trained ranker ID;
> `ranker_version` remains an alias. The UI prefers `model_version`, displays it,
> and retains it on saved courses. The native `ranker_artifact_sha256` is the
> SHA-256 of the exact `ranker.json` bytes. Default requests use the trained model;
> explicit comparison mode reports `ranking_mode: embedding` and null model IDs.

> MS3 routes: the browser now submits to `/api/search`; the API exposes
> `/api/status`, `/api/docs`, and `/api/openapi.json`. `/search` and `/health`
> remain compatibility routes. The request is unchanged; the current identity fields above supersede the historical response below.

# Search contract: MS2 compatibility and MS3 reranking

## MS3 additions

The request and existing course fields remain compatible. The startup-loaded trained JSON
ranker reranks 20 candidates before returning at most `top_k` courses.
The response adds:

```json
{
  "ranking_mode": "reranked",
  "model_version": "linear-ms3-labels-v0.2-641ab3db15",
  "ranker_version": "linear-ms3-labels-v0.2-641ab3db15",
  "ranker_training_data_version": "<actual training label version>",
  "ranker_artifact_sha256": "<SHA-256 of exact ranker.json bytes>"
}
```

Each course additionally includes `ranker_score`. The existing `score` remains
embedding cosine similarity; model scores are separate and are not probabilities.
Without a configured model, `ranking_mode` is `embedding` and all ranker fields
are null. A configured but unusable model returns 503, never baseline results.

Public error codes are `RANKER_UNAVAILABLE` (loading/configuration failure) and
`RANKER_PREDICTION_FAILED` (scoring failure or invalid scores). The proxy preserves
these codes with generic text. The frontend explicitly displays the failure.
`X-Request-ID` links a response to application logs and is forwarded by the proxy.

The frontend displays the ranker version and retains each saved course's original
model provenance across later searches. Legacy APIs without model metadata show
“Ranker version not reported.” Missing metadata does not imply a trained model.

See the [MS3 API handoff and smoke instructions](../../docs/ms3/api-integration.md).

## Historical MS2 contract and verification

**Status: implemented and verified locally through the frontend on 2026-10-18; independent peer verification remains outstanding.** [API service](../api-service/README.md#api) serves this shape at `POST /search`. `course_id` is the catalog code (e.g. `APCOMP 209A`); the numeric Harvard ID is the extra field `harvard_course_id`. `dataset_version` is the ingestion snapshot ID when the CSV provides one, otherwise `sha256-<12 hex>` of the input file. Blank or oversized queries and out-of-range `top_k` return 422; retrieval failures return 503 `{"error": "Search service unavailable"}`. The optional `requirement_area` string is displayed as a catalog category, without implying degree eligibility. Other extra fields (`embedding_model`, `score`, `chunk_id`, `harvard_course_id`) are ignored by the UI.

## Request

Browser → frontend server: `POST /api/search`, `Content-Type: application/json`.
Frontend server → configured `SEARCH_API_URL`: same method and JSON fields.

```json
{
  "query": "interpretable ML",
  "top_k": 5
}
```

The frontend requires nonblank interests and searches that text by default.
Only when **Include my background, direction and completed courses in the search**
is selected does it send a labeled profile query, for example
`Interests: interpretable ML\nDirection: Responsible & Human-Centered AI\nBackground: Statistics and Python\nCompleted courses: APCOMP 209A`.
Direction choices reflect the indexed course subjects rather than validated
career paths. “Still exploring” adds no direction text. “Other” uses the optional
custom description; changing back to a listed area excludes any stale custom
text. Direction and custom text do not enter interests-only requests.
Profile values are query text, not filters, a course-level assessment or an
instruction to exclude completed courses. The proxy requires a nonblank query
and integer `top_k` from 1 to 20; it limits request size to 16 KiB. No
browser-provided URL, authorization header, or extra field is forwarded.

## Response

```json
{
  "dataset_version": "<actual snapshot identifier>",
  "results": [
    {
      "course_id": "<stable ID from the dataset>",
      "title": "<course title>",
      "term": "<term recorded in the dataset>",
      "description": "<course description>",
      "context": "<passage returned by retrieval>",
      "source_urls": ["https://example.com/replace-with-actual-source"],
      "retrieved_at": "<source retrieval date>",
      "missing_or_uncertain_fields": ["<unresolved field or condition>"]
    }
  ]
}
```

`results` is required; `[]` means no matches. Each result requires nonempty string `course_id` and `title`. Other fields are optional: missing values display as unknown. Context must be retrieved evidence, not a frontend-written relevance explanation. Keep original retrieval order. If the data pipeline stores semicolon-delimited strings, the backend adapter must convert sources and uncertainty fields to arrays. Reconcile numeric course IDs versus catalog codes with John and Shravya before live verification.

The frontend permits only absolute HTTP(S) source URLs without embedded credentials. It displays all text via `textContent`. This is format validation, not verification of source truth or course eligibility.

## Failures and limits

The browser aborts after 15 seconds. The proxy uses a 12-second upstream timeout and a 2 MB response limit. Invalid request JSON returns 400; unsupported content type 415; invalid request size 413. Upstream HTTP errors/invalid responses return 502, and unavailable services/timeouts/rate limits return 503. The UI shows a retry message and preserves form input without exposing raw backend errors or returning mock data.

## Integration gate

- [x] Shravya agrees on endpoint, method, fields, IDs, timeout expectations, and error semantics. Typical latency is 40–200 ms, well under the 12-second proxy timeout.
- [ ] Tavish confirms shared-network backend service name and port.
- [ ] John supplies the snapshot ID and source metadata that the API returns.
- [x] Run Ming's five acceptance queries against the real pipeline and save input/output plus failures ([results](../../docs/ms2/retrieval-evidence.md#acceptance-queries)).
- [ ] Another team member reproduces the UI-to-retrieval flow from a clean checkout.

## Student-facing verification notices

The API's `missing_or_uncertain_fields` remains unchanged. A shared frontend
`courseNotices` formatter presents plain-language notices on result cards. Term/offering flags are grouped as
“Semester and scheduling details haven’t been verified. Check the course source.”
Scheduling-only gaps do not imply that the recorded semester is missing.
Missing instructor, credit, degree-requirement, description and source-link
information and section-dependent schedules retain separate useful notices.
`course_id_is_catalog_code` and `course_id_not_numeric_harvard_id` describe valid
source identifiers and do not produce student warnings. Unrecognized flags
produce a generic verification notice; their raw values remain available in the
API record. No absence of warnings establishes course availability or eligibility.
