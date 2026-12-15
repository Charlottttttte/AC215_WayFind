# WayFind: known limitations

## Before choosing a course

- **Catalog coverage.** Search covers a versioned snapshot of 505 courses, not
  every catalog or the latest term. A missing result does not mean a course is
  unavailable. Check the linked listing for current details.
- **Academic approval.** Approval is unknown for the catalog entries. Neither
  a recommendation nor a historical syllabus establishes eligibility. Confirm
  requirements with an advisor. The [partial validator](../ms3/degree-validator.md)
  checks a separately submitted course set; saving a course does not run it.
- **Planning.** Completed courses provide context and can still appear in results.
  WayFind does not enforce prerequisites or schedules, generate semester plans
  or match students with faculty.
- **Session state.** The shortlist survives a new search but disappears on
  refresh. Copy course numbers and links before leaving the page.

## Interpreting results

The ranker uses provisional LLM relevance labels. Grouped cross-validation
showed a gain, but held-out NDCG@5 was **0.6081** versus **0.6376** for the
embedding baseline. Passing the [validation checks](ml-workflow.md) does not
establish better recommendations for every student. Broader course coverage,
human relevance judgments and student feedback are priorities for evaluation.

## Operating the demo

The [showcase deployment](../../ms5/README.md) uses temporary public HTTP.
Use generic examples only. If it is offline, [run locally](../../README.md#start-the-local-application).
The recorded change from one to three API replicas and back demonstrates
manual scaling, not automatic scaling or a measured concurrent-user capacity.
