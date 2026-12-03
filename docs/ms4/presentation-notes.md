# MS4 presentation and Q&A notes

Owner: Ming. Use with [application design](application-design.md),
[acceptance](acceptance.md) and [submission](submission.md).
This is the source narrative and rehearsal script, not a completed slide deck.

## Fifteen-minute team walkthrough

| Time | Suggested speaker | Show and explain |
| --- | --- | --- |
| 0:00–2:00 | Ming | Student problem; discovery → evidence → shortlist. Contrast the proposal's future roadmap with today's implemented scope. Show historical wireframe and current UI. |
| 2:00–4:00 | John | 527 offering rows / 505 courses; source provenance, syllabus scope and verified aliases. All actual approvals remain unknown. |
| 4:00–6:30 | Shravya | MiniLM candidates → five-feature linear ranker → twin merge. Show artifact compatibility and honest held-out baseline comparison. |
| 6:30–10:00 | Akshaya | Live search, source inspection and save/remove; show model/data versions. Explain loading, empty and retry behavior using labeled fixture evidence where necessary. |
| 10:00–12:30 | Tavish | Six successful CI jobs; backend coverage, separate regression and clean Compose browser search. Explain authenticated Cloud Run and the MS5 deployment boundary. |
| 12:30–15:00 | Ming | Acceptance/evidence map, reproducibility command, limitations and remaining publication steps; invite questions. |

## Demo script

1. Before the meeting, run the single Compose command in the submission guide.
   Confirm `/api/status` reports the committed MS4 catalog and ready ranker.
2. Open the local UI and keep synthetic preview disabled. Search
   `financial econometrics and time series`; do not promise an exact result order.
3. Point out school/code, source passage, approval uncertainty and model/data identity.
4. Open one original source; save a course; search again and show the retained
   shortlist. Remove it. Explain that refreshing clears session memory.
5. Show the recorded browser report for controlled empty/failure cases. Label
   fixture/mock cases explicitly; do not describe them as real upstream failures.
6. Open the baseline CI run from the submission guide and show all six jobs plus
   the retained coverage/browser/startup artifacts.

If the local runtime fails during the meeting, show the retained December 2 video
and state its date. Do not switch to synthetic results and call them live inference.

## Questions every member should be ready to answer

- **What is new since MS3?** Evidence-rich metadata, duplicate handling, stronger
  inference/regression tests, browser acceptance coverage and automated clean builds.
- **Did the model improve?** No held-out improvement is established: NDCG@5 is
  0.6081 for the ranker and 0.6376 for baseline. The MS4 retrain aligns catalog
  identity; it preserves labels, features and metrics.
- **Why use a small native ranker?** It is reproducible on the small provisional
  label set, shares feature extraction with serving and fits CPU inference.
- **Are these approved degree courses?** No. Approval data is missing; search
  similarity and syllabi do not grant approval. The partial validator cannot
  certify an entire degree and is separate from the shortlist.
- **What prevents stale models/indexes?** Catalog/model compatibility and index
  schema/chunk fingerprints; incompatible configured models fail readiness/search.
- **What does coverage prove?** Execution of tested backend lines, not semantic
  correctness, real-student usefulness or load capacity. CI gates at 50%; the
  recorded integration achieved 95.96% across API and retrieval code.
- **Is CI also deployment?** No. CI builds/lints/tests. Cloud Run is separately
  recorded and authenticated; Kubernetes and deploy-on-merge are MS5 work.
- **Where is student data stored?** The shortlist is browser memory, cleared on
  refresh; logs omit raw queries/grades. There is no persistent student account store.
- **What is unfinished?** Automatic semester planning/replanning, authoritative
  approval mapping, faculty recommendations and end-user/load evaluation.

For questions about implementation, navigate to the exact component/test links
in application-design and acceptance instead of attributing understanding solely
to the component's owner.
