# Pinned MS3 serving artifact

The actual trained JSON model is packaged at `artifacts/ranker.json` for local
Compose and Cloud Run. It is byte-identical to the trained model produced by
Tavish's successful Vertex pipeline using Shravya's training code:
`docs/ms3/pipeline/runs/wayfind-20261112-201414-6f87975-5258/ranker.json`.

- Model: `linear-ms3-labels-v0.1-e0c44f31f1`
- Artifact SHA-256: `e89ee2e5006fcb46e97859c8f8cc38ded3bda31c9227109f91fbd5030771ded2`
- Label dataset: `ms3-labels-v0.1`
- Course dataset: `sha256-09fc6649582f`
- Training code: `6f87975ac08a3af127fb526205ffc57a1d2f8af2`
- Serving: 20 candidates above cosine 0.25, then trained reranking and `top_k`.

No training data, weights or model version was invented by API integration. The
training implementation was supplied in [Shravya's PR #24](https://github.com/Charlottttttte/AC215_WayFind/pull/24),
and this exact output in [Tavish's PR #25](https://github.com/Charlottttttte/AC215_WayFind/pull/25).
The model's full feature extraction and JSON loader remain in her shared
`wayfind_retrieval/ranker.py`. Akshaya's `serving_ranker.py` verifies course data,
retrieval settings, artifact identity and finite outputs, then calls that loader
and reranker. See the [API handoff](../../docs/ms3/api-integration.md).

This artifact is pinned, not selected dynamically from a mutable GCS directory.
After a newly trained model is accepted, copy its actual JSON here, update its
expected version/checksum in the demo commands, rebuild and rerun the acceptance
checks. No read access to the training project's GCS bucket is needed to serve
this already supplied artifact.

The trained ranker did not reliably beat the baseline on held-out provisional
LLM labels. See [the training results](../../docs/ms3/training/README.md).
