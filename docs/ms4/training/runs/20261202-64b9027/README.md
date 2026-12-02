# MS4 retrain on John's catalog

The MS3 ranker retrained on `data/ms4-course-dataset/catalog.csv` so that it passes the API's
catalog compatibility check. Labels, splits, features and settings are unchanged.

- Code: commit `64b9027`, clean checkout. Machine: Apple M4, local (not Vertex AI). W&B disabled.
- Catalog: `ms4-sha256-fb5ee6d6b8a8bf4f` (SHA-256 `db7ee290…8565`). Labels: `ms3-labels-v0.2`.
- Model: `linear-ms3-labels-v0.2-ddf24139ee`, deployed as `src/model-deploy/artifacts/ranker.json`.

| | MS3 model (Vertex, MS3 catalog) | This run |
| --- | --- | --- |
| Test split SHA-256 | `2131c755…9627` | same |
| Test nDCG@5, ranker / baseline | 0.6081 / 0.6376 | same |
| Grouped CV nDCG@5, baseline → ranker | 0.628 → 0.681 | same |
| Largest weight difference | | 1.5 × 10⁻⁷ |

Reproduce from the repository root's `src/model-training`:

```sh
python3 ../data-processor/ms3-labels/preprocess.py --labels ../../data/ms3-labels-v0.2/labels.csv \
  --courses ../../data/ms4-course-dataset/catalog.csv --out /tmp/wayfind-splits --dataset-version ms3-labels-v0.2
WANDB_MODE=disabled PYTHONPATH=../api-service uv run python -m wayfind_training.train \
  --splits /tmp/wayfind-splits --courses ../../data/ms4-course-dataset/catalog.csv --out /tmp/wayfind-run
WANDB_MODE=disabled PYTHONPATH=../api-service uv run python -m wayfind_training.crossval \
  --splits /tmp/wayfind-splits --courses ../../data/ms4-course-dataset/catalog.csv --l2 0.01 --out /tmp/crossval.json
```

Files: `model/ranker.json`, `training_report.json`, `evaluation_report.json` (held-out test),
`crossval_report.json`, `split_manifest.json`, `train-log.txt`.
