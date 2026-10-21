# MS2 scope and presentation preparation

## Implemented scope

MS2 delivers versioned snapshot validation/staging, course normalization and chunking, MiniLM embeddings, embedded Chroma retrieval, FastAPI, and a local form-to-API UI with context, sources and a temporary shortlist. See [application design](application-mockup.md) and [UI validation](application-validation.md).

**Agentic search is a later extension.** Autonomous tool selection, multi-step search, LLM query rewriting and answer generation are not implemented in MS2. Trained reranking, degree/prerequisite validation, semester planning, mentor matching and hosting are also deferred. The shortlist is temporary selection state, not a validated plan.

## Acceptance results reviewed

[PR #18](https://github.com/Charlottttttte/WayFind-ac215/pull/18) evaluates Bayesian inference, transformer QA, capstone, networking, and parallel computing. [Report](retrieval-logs/acceptance-report.json): mean Hit@5, MRR and NDCG@5 = 1.00, no missing expected IDs. q1 places both expected courses first; q2–q5 place their expected course first.

These are easy description-paraphrase cases with incomplete labels for other returned courses. They do not prove all top-five results are useful, finance coverage, or five complete UI flows. The report was rerun on `8838a42`, dataset `sha256-09fc6649582f`; it is historical evidence, not a new run of the collector changes.

## Updated course requirements, checked October 19

Source: [official MS2 page](https://harvard-iacs.github.io/2026-AC215/milestone2/). Layout follows the [milestone2 template](https://github.com/dlops-io/project-setup-template/tree/milestone2); unused components remain marked future work.

- Submit the full `milestone2` commit hash on Canvas by October 20, 2026, 10 PM Eastern.
- Prepare a 10–15 minute presentation, about 10 minutes group Q&A and about five minutes per student (3–4 questions in separate breakouts).
- Rubric: repository 2, presentation 2, group Q&A 2, individual Q&A 3, execution/flair 1.
- Show a wireframe and working basic UI/backend interaction; placeholders may cover later features. Local instance evidence is acceptable.

Every member should explain their contribution, other components, AI-assisted code, component run commands, design choices, tests and debugging. Practice snapshot vs live collection, hashes, service dependencies, embeddings vs reranking, provenance, proxy routing, acceptance limitations and shortlist vs planning. The default local pipeline uses no cloud credentials; never display secrets when discussing future cloud configuration.

Record a fresh run of the final revision and its full hash before submission. Preserve historical run identities; documentation or collector commits change the final submission hash.
