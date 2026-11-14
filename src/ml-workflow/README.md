# MS3 training pipeline

From a Git checkout containing the expanded catalog, v0.2 labels and PR #28, run the following in an authenticated Google Cloud Shell:

```bash
bash src/ml-workflow/run.sh
```

The defaults are project `ac215-508223`, region `us-central1`, bucket `ac215-508223-wayfind`, and Artifact Registry repository `wayfind`. The command uses the existing `wayfind-build` and `wayfind-pipeline` service accounts from the cloud deployment setup. The caller needs to submit builds and pipelines, act as the corresponding service accounts, and read and write the run's bucket objects. Each invocation creates two image builds and a new billable Vertex AI Pipeline run.

The launcher stages committed files from HEAD. It snapshots `data/ms3-labels-v0.2/labels.csv` and `data/serving-catalog/catalog.csv` under a unique run ID, pins both images by digest, and runs John's label preprocessing, Shravya's training, and her held-out evaluation in order. Training uses its default offline W&B tracking when no key is configured.

The launcher prints the Vertex run link. If Cloud Shell disconnects after submission, open the link to check the existing run. In the bucket, open `pipeline-runs/<job>/`. The split manifest is under `splits/`, the trained model is `trained/model/ranker.json`, and the independent test report is `evaluation_report.json`. The run ID ends in a short Git commit and random suffix. The launcher saves the full job record, compiled definition, request, model, manifest, and evaluation report locally under `docs/ms3/pipeline/runs/<job>/` on success. API deployment is a separate step.
