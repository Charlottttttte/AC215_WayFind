# Finance/econometrics profile diagnostic

November 12, 2026. Reported input: background “masters in economics”, direction
“Quant finance”, interests “finance or econometrics”. Synthetic preview was off.

The [actual local API responses and catalog audit](evidence/finance-profile/search-comparison.json)
use the same pinned ranker and course dataset in both cases:

| Query construction | Top five course codes |
| --- | --- |
| Previous default: interests + career goal + background | STAT 220, APCOMP 209A, STAT 111, STAT 120, STAT 131 |
| New default: exact interests text | STAT 139, STAT 149, STAT 244, STAT 131, STAT 220 |

There are two separate problems:

1. **Catalog coverage.** The current CSV has 37 offering rows and 36 catalog
   codes. No title or description contains finance, financial, econometric or
   econometrics. That literal audit is not a semantic relevance assessment, but
   the catalog review also found no dedicated finance/econometrics courses.
   Regression and time-series courses can provide related methods; they do not
   establish coverage of asset pricing or financial econometrics. Returning five
   courses must not imply five direct subject matches.
2. **Query composition and ranking.** The combined profile embeds degree and
   career text together with the desired topic. In this case, STAT 139 falls
   below the model's fixed retrieval threshold for the combined query and cannot
   be selected by reranking. With the interests-only query, it is a candidate
   and the same trained ranker places it first. Comparing retrieval directly also
   showed the ranker moves STAT 131 from third to fifth for the combined query.
   These are observed effects for this example, not a claim about all profiles.

## Frontend change

- Default query is the trimmed interests text, with the existing `top_k: 5`.
- A clearly labeled checkbox opts into the previous full-profile query.
- Search summary identifies “Interests only” or “With profile context”.
- Form help explains that neither query mode checks academic level, prerequisites
  or completed-course exclusions. A master's background is not a level filter.
- Results explain that the limited data science snapshot can omit a subject and
  return courses teaching related methods.
- Sources, model/data provenance, API schema, trained weights, retrieval threshold
  and candidate limit are unchanged. No subject-specific boosts or generated
  course records were introduced.

Twelve frontend tests and JavaScript syntax checks pass, including the reported
profile's exact default payload, explicit full-profile opt-in, optional subject
directions and custom input. This is a
frontend regression check, not an acceptance score for recommendation quality.
The rebuilt local frontend was also checked in the browser with the reported
profile, preview off, and both query modes. The displayed ordering matches the
recorded API responses; see [the UI state](evidence/finance-profile/updated-ui.txt)
and [screenshot](evidence/finance-profile/updated-ui.jpg).
Those responses/screenshots record the earlier three-choice interface. A later
UI update replaces the presets with course-supported subject areas, defaults to
“Still exploring”, and allows an optional custom direction. Contextual queries
now label that text `Direction:`; the historical comparison above is unchanged.

## Remaining team work

Review and add authoritative finance/econometrics course records with the data
owner, then rebuild/version the index and retrain or validate an artifact
compatible with the new course snapshot. Do not append rows to this model's
serving CSV without those steps: its compatibility checks require the exact
training snapshot. Add varied finance/econometrics queries with reviewed relevance
judgments to evaluation; the user's report did not provide a desired-course gold
set. Include both topic-only and full-profile queries when testing the ranker.

The observed improvement in topical specificity does not resolve missing courses
or prove that the model is personalized to degree level or career suitability.
