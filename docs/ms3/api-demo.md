# Akshaya's MS3 API demo

1. Show `/api/status`: `model_version: linear-ms3-labels-v0.2-641ab3db15`,
   course dataset `catalog-sha256-875a4d311718`, label dataset `ms3-labels-v0.2`, and the
   JSON artifact hash. `ranker_status` must be `ready`, mode `reranked`.
2. In the UI keep synthetic preview off, enter financial econometrics and time series and submit.
   Show real course cards, original sources/context and the model version.
3. Save a course and make another search. Its original model/data provenance
   remains with the saved card. This is a session shortlist, not a degree plan.
4. Show the recorded trained smoke JSON with `top_k: 3`, `ranker_score`, original
   cosine `score`, model/data versions and `X-Request-ID`.
5. Find the same request ID in the application log. Match model version,
   artifact digest and result course IDs. Explain query text is omitted.
6. Show the API tests for native loader invocation, malformed inputs, empty
   results and model-loading/prediction errors. A configured model failure is
   explicit 503; it does not silently switch to the baseline.

Default local demo: UI <http://127.0.0.1:8080>; API <http://127.0.0.1:8000>.
The isolated evidence run uses UI 8092/API 8012. A locally running self-contained
Cloud Run image is not proof of a live Google Cloud deployment.

Cloud deployment and reviewer access are recorded in
[the current submission guide](submission.md). Cloud evidence is separate from
the local UI demo; a normal browser fetch does not supply a Cloud Run identity
token. Show canonical course IDs, readable codes and institutions on the updated
API, and use the matching revision's smoke response and application log.

My contribution: serving integration with Shravya's loader/model, validation,
model-aware responses/UI/shortlist, private structured logs and request IDs,
API/frontend tests, model-aware deployment checks, and reproducible demo evidence.
John owns label preparation, Shravya owns model/training/evaluation/W&B, and Tavish
owns cloud infrastructure and pipeline orchestration.

Quality caveat: the ranker did not reliably beat the baseline on held-out LLM
labels. Describe integration and reproducibility, not a proven quality gain.
