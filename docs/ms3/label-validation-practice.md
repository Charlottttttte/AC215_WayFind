# Label validation and API practice

Base: `6fd49b2`. This is an assisted implementation for Ming to inspect, run,
explain, and revise with John/Shravya/Akshaya before claiming ownership or merging.
No dataset, pinned model, cloud deployment, or production API behavior is changed.

## 1. Data task

The raw CSV preprocessor already checks catalog references, canonical identity,
status/relevance consistency, duplicate pairs, and scenario grouping. The training
JSONL loader had separate gaps: integer coercion accepted booleans/floats; review
status was ignored; repeated pairs could overwrite grades; legacy catalogs did
not validate references. Canonical/legacy aliases could also overwrite one grade.
The patch rejects those cases, preserves reviewed zero grades, and checks groups.
Pairwise training now gives explicit zero-grade negatives full comparison weight;
only absent (unjudged) candidates get the configured weak-comparison weight.

Run in PowerShell from this checkout:

```powershell
python src/model-training/scripts/audit_labels.py
Set-Location src/model-training
uv sync --frozen
uv run pytest tests/test_labels_fit.py -q
Set-Location ../..
git diff -- src/model-training
```

Expected audit: 1,542 candidate rows, 112 queries, 37 split groups; 466 provisional
judgments and 1,076 unjudged pairs. Exported rows: train 306, validation 102, test
58. All 466 exported course IDs/grades must equal the original judged rows.
No human-reviewed judgments or explicit zero grades occur in this version.
The audit runs the actual CSV preprocessor and JSONL training reader in a temporary
directory. It does not download embeddings, fit a model, or start a cloud job.
SHA-256 values describe local bytes: Windows CRLF checkout conversion can differ
from Git blob hashes and the pinned cloud artifact's expected LF catalog bytes.
Do not deploy this Windows checkout without checking the deployment hash contract.

Learning exercise: locate the strict type check, status check, alias map and pair
weight decision. Explain why `int(True)` and `int(1.5)` are unsafe here. Explain
why an explicitly reviewed zero differs from a missing dictionary key. In a test
fixture (not production data), alter an ID, use `unjudged` with grade 0, or duplicate
a pair; predict the error, run the test, and compare the actual result.

This does not remove weak negative assumptions: training still compares judged
items against unjudged candidates at reduced weight, and ranking evaluation still
assigns zero gain to unjudged courses. Structural correctness is not label accuracy.

## 2. API task

```powershell
Set-Location src/api-service
uv sync --frozen
uv run pytest tests/test_request_validation.py -v
Set-Location ../..
```

The tests send real HTTP requests through FastAPI's TestClient, using the actual
request schema and request-ID middleware. A retriever stand-in avoids a vector DB
for a test whose purpose is to prove retrieval is NOT called on invalid input.
This is not a cloud or model-quality integration test.

Trace: POST /api/search -> middleware -> Pydantic query validation -> HTTP 422 ->
middleware adds X-Request-ID. A valid client request ID survives; an invalid or
overlong ID is replaced with a generated 32-character hex ID. The blank-query test
fails immediately if the retriever is called. Read these tests alongside
`src/api-service/wayfind_retrieval/api.py`.

Hands-on extension: add a test for invalid `top_k` using the same fixture and
explain why the result is 422 rather than 503. Ask Akshaya to review the contract.

## Verification and remaining check

Recorded locally: 28 label/fit tests passed; 3 API request-validation tests passed;
the full v0.2 label audit succeeded. Broader training integration tests produced
4 passes and 11 failures, all at Chroma index directory rename on Windows
(WinError 5, staging -> active). Existing API tests also failed at that setup step.
Docker's Linux engine was unavailable. These are NOT a full-suite pass.
Before merging, run the existing complete training/API suites in the team's
working Linux/container environment and review any failures.

## 3. Degree constraints: implemented partial validator

The non-thesis validator is implemented in `wayfind_retrieval/degree.py`, with
versioned source-transcribed rules in `degree_rules.json`. See
[the API examples, verification and limits](degree-validator.md).

GET /api/plan/rules exposes the policy snapshot. POST /api/plan/validate checks
the proposed counted course set. It reports satisfied, violated or unknown for
each supported check. Thesis, caller-provided approvals, elective allocation and
automatic planning are not implemented. Twenty degree-validator tests pass locally.
The rules still require program-advisor review; this cannot certify graduation.

Review handoff: John/Shravya review label identity and training semantics;
Akshaya reviews the API contract; Tavish reruns full suites in Linux and rebuilds
the API image after merge if these endpoints should be deployed. No reranker
retraining is required to deploy the degree validator.
