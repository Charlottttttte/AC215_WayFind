# Pinned serving model

The default Compose stack and every deploy image use `artifacts/ranker.json` with John's MS4
catalog, `data/ms4-course-dataset/catalog.csv`. The API rebuilds the index during image
construction and checks catalog and model compatibility before serving.

## Only validated models are deployed (MS5)

`artifacts/validation.json` is the model's validation record: every check of the
[validation gate](../../docs/ms5/ml-workflow.md#the-validation-gate-metrics-and-thresholds), its
measured value and threshold, the SHA-256 of `ranker.json` and of the thresholds file, and a link
to the run evidence under `docs/ms5/training/runs/`. Neither file is edited by hand: both are written
by `wayfind_training.promote`, which refuses a model that failed the gate.

Before deploying, run the deploy gate (standard library only, no setup):

```sh
python3 src/model-training/wayfind_training/deploy_gate.py
```

It fails if the record is missing or failed, belongs to a different `ranker.json`, was made under
different thresholds, or if the model was trained on a different catalog than the one in the repo.
The `Model deploy gate` workflow runs it on every pull request and push.

## Current model

The model version, metrics and evidence path are in `artifacts/validation.json`.
At the time of writing it is `linear-ms3-labels-v0.2-ddf24139ee` (catalog `ms4-sha256-fb5ee6d6b8a8bf4f`):
the MS3 model (`linear-ms3-labels-v0.2-641ab3db15`, catalog `catalog-sha256-875a4d311718`) retrained
on the MS4 catalog, with identical test metrics and identical served results.

See the [MS5 ML workflow](../../docs/ms5/ml-workflow.md), the
[MS4 catalog switch](../../docs/ms4/inference-architecture.md#versions-that-must-match),
the [MS3 evaluation](../../docs/ms3/training/README.md) and the
[deployment instructions](../deployment/README.md).
