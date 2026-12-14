# MS5 frontend/API validation

Updated **December 13, 2026 (America/New_York)**. Local checks below were
recorded December 12. New public browser evidence is recorded separately.

## Public GKE verification — December 13

Tavish merged [PR #47](https://github.com/Charlottttttte/AC215_WayFind/pull/47)
and [PR #48](https://github.com/Charlottttttte/AC215_WayFind/pull/48). The reviewed
main commit is `fce5b58f3bd0e698f353ce22d4d3ba9a5d493a74`; the local integration
branch has been fast-forwarded to include it while preserving these edits. Its
[CI and GKE deployment run](https://github.com/Charlottttttte/AC215_WayFind/actions/runs/49179146923)
completed successfully, including the actual deployment job.

At **http://34.66.36.194/**, two release-pinned browser tests passed: desktop
and mobile profile submission, ordered sourced cards, metadata, shortlist and
client network-failure/retry. Search returned the checked-in ranker/data versions
and request IDs. ESLint and five release-workflow preflight cases also passed.
Only generic example text was sent to this temporary HTTP site.

`/healthz` returned 200. The new frontend `/readyz` and `/api/status` returned
404 because this local contribution is not deployed yet. Therefore this is
**two browser journeys, not a passing full three-test hosted suite**. The
independent readiness/API test must run after publication and deployment.

Evidence: [verification record](evidence/public-20261213/verification.json),
[browser log](evidence/public-20261213/browser.log),
[JUnit](evidence/public-20261213/browser-junit.xml),
[desktop clip](evidence/public-20261213/desktop-demo.webm),
[mobile clip](evidence/public-20261213/mobile-demo.webm). The clips are silent
raw recordings; the error segment is an explicitly simulated browser disconnect.

## Archived local checks — December 12

Changes are in local branch `akshaya/ms5-api-frontend-integration`, based on final
MS4 main `a582ef8597ee2ed4646bdeab479f3a37d79dbabb`, then fast-forwarded to the
MS5 deployment main `fce5b58`. Publication and current CI status are tracked in
the integration PR and GitHub Actions.

| Check | Result |
| --- | --- |
| ESLint + JavaScript syntax checks | Pass |
| JavaScript unit tests | 28 passed |
| Proxy HTTP tests | 14 passed, including six new readiness/configuration tests |
| Existing fixture browser journeys | 13 passed |
| API tests | 203 passed; one slow regression test deselected by default |
| API/backend line coverage | 95.96%; 70% threshold passed locally |
| New real-model exposed-API/browser checks | 3 passed: API, desktop and mobile |
| Built frontend container | Build passed; exposed-API and desktop checks also passed over internal container DNS |
| Python lint (`ruff`, existing rule selection) | Pass |
| Workflow validation | YAML parsed, required input contract checked, extracted release preflight executed; missing version, insecure public origin and malformed hash rejected |
| Git whitespace check | Pass |

The December 12 evidence predates publication. The shared workflow now enforces
70% API coverage, runs the hosted suite against Compose on PRs, and calls the
release-pinned browser workflow after automatic GKE rollout on main. Current
GitHub run status is separate from the archived local results below.

## Real local stack and provenance

The frontend ran from the updated source at `http://127.0.0.1:8095`, forwarding
to `http://127.0.0.1:8015/api/search` in an isolated Docker API container.
It used the existing cached API image and catalog, with a separate writable
copy of the saved Chroma index. Chroma's SQLite runtime requires writes even
when only searching; the original MS4 index volume was kept read-only during
copying and was not modified by this check.

The temporary validation source was compared byte-for-byte with the workspace:
**68 runtime/test/config/data files matched**. The cached API image's **17
runtime Python/JSON files also matched**, so the cached image did not hide
source drift. See [source hashes](evidence/local/source-sha256.json).

The frontend was also built from its unchanged Dockerfile with the new source
and run on port 8096. It connected to the API over a dedicated Docker network
using `SEARCH_API_URL=http://wayfind-ms5-api-check:8000/api/search`; exposed-API
and desktop browser tests both passed. This separately checks the deployable
frontend image, not just host-Python development serving. Test processes and
containers were stopped after verification; earlier milestone stacks were not
modified. The copied test index remains separate from the original.

| Runtime identity | Verified value |
| --- | --- |
| API image ID | `sha256:c9cd17e1e77194d20411c947233aa6948a6db864ebe72af6feb9ce4936e21be3` |
| Courses / chunks | 505 / 541 |
| Dataset version | `ms4-sha256-fb5ee6d6b8a8bf4f` |
| Catalog SHA-256 | `db7ee290bdcb3150c28082a91e25ac6dc729535bb831e6b2c440194f92428565` |
| Embedding model | `all-MiniLM-L6-v2 (onnx)` |
| Ranker version | `linear-ms3-labels-v0.2-ddf24139ee` |
| Ranker SHA-256 | `20a0a97fbdaf87dd35b84061b2515303bd6b6531f7baee1eb872d7e6d75bce30` |

The new tests were run with **all three expected release variables set** to
these checked-in identities. They are not a new trained model or dataset.
The fixed example returned sourced economics/time-series courses; that single
working example is not an evaluation of overall recommendation quality.

## Reviewable evidence

- [API response and runtime identity](evidence/local/deployment-verification.json)
- [Three real-model checks / JUnit](evidence/local/real-model-browser-junit.xml)
- [Real-model test log](evidence/local/hosted-local.log)
- [Frontend image build](evidence/local/frontend-build.log),
  [container integration checks](evidence/local/container-browser.log)
- [HD desktop recording check](evidence/local/desktop-hd-recording.log)
- [Fixture browser log](evidence/local/fixture-browser.log)
- [Proxy tests](evidence/local/proxy.log)
- [JavaScript tests](evidence/local/js-tests.log)
- [API test/coverage log](evidence/local/api-tests.log)
- [Coverage gaps and untested functions](backend-coverage-gaps.md)
- [Desktop profile](evidence/local/desktop-profile.png),
  [recommendations](evidence/local/desktop-recommendations.png),
  [shortlist](evidence/local/desktop-shortlist.png)
- [Mobile profile](evidence/local/mobile-profile.png),
  [recommendations](evidence/local/mobile-recommendations.png),
  [shortlist](evidence/local/mobile-shortlist.png)
- [Desktop browser clip](evidence/local/desktop-real-model.webm) and
  [mobile browser clip](evidence/local/mobile-real-model.webm)

Browser clips are silent, local test recordings; the retry segment uses a
deliberately interrupted browser request. They are not the final narrated
six-minute MP4. The desktop clip is captured at 1440 × 1000 for editing.

## Still needed

1. Publish the frontend/API contribution through review and require passing PR
   checks before merging.
2. After its image deploys, run the complete release-pinned hosted suite against
   `http://34.66.36.194` with `E2E_ALLOW_HTTP=1`; the new routes must return 200.
3. The browser workflow is connected to post-rollout checks (`allow_http=true`
   for this site). Frontend Kubernetes readiness probe examples remain available
   to Tavish as an infrastructure improvement.
4. Narrate/edit the recorded public app segment with Ming for the final video.

Shravya's retraining/model-gate PR #46 remains open as of this check. It does not
block the verified frontend journey because the served ranker is unchanged; its
merge/deployment gating remains a separate team requirement.
