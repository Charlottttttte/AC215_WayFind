# Model training: course reranker (MS3)

Owner: Shravya. Data comes from John's label preprocessor (`src/data-processor/ms3-labels`). The labels
are LLM-generated and provisional (see [the evidence page](../../docs/ms3/training/README.md#what-this-means)).
API integration belongs to Akshaya and the Vertex AI pipeline and Cloud Run deployment belong to Tavish.

## What is trained and why

MS2 ranks courses by one number: the cosine similarity between the query and the
best-matching description chunk (frozen `all-MiniLM-L6-v2`). MS3 adds a **learned
reranker** on top of that retrieval:

```
query ─► Retriever (MS2, unchanged) ─► top 20 candidates ─► Reranker ─► top k
```

The reranker is a **pairwise linear model** (a linear RankNet) over five features that
reuse the frozen embeddings. We don't fine-tune MiniLM because the current v0.2 dataset has only 466 judged
pairs (the original v0.1 dataset had 210).

The MS3 model was trained on John's multi-school catalog (`data/serving-catalog/catalog.csv`, 505
courses) and `ms3-labels-v0.2`. For MS4 it was retrained on John's MS4 catalog
(`data/ms4-course-dataset/catalog.csv`: the same courses plus alias, syllabus and approval columns),
with identical test metrics; see [the catalog switch](../../docs/ms4/inference-architecture.md#versions-that-must-match). Those labels name courses by school (`harvard:APCOMP 209A`), and
training and retrieval now retain those same canonical IDs. `labels.catalog_aliases`
translates catalog-only legacy labels only when their institution is unambiguous.
The recorded v0.2 run used the older catalog-code mapping; embedding text and
feature definitions are unchanged by the identity update.

| Feature | Meaning |
|---|---|
| `chunk_cos` | the MS2 baseline score (best chunk cosine) |
| `title_cos` | cosine(query, course title) |
| `doc_cos` | cosine(query, title + full summary) |
| `lex_title`, `lex_doc` | share of the query's content words found in the title / summary |

An optional `interaction` feature set adds the 384 element-wise products of the query
and course embeddings. The grid search tries it, and it overfits (training pair accuracy ≈ 1.0, lower
validation NDCG).

**Loss.** For each query, every (better course, worse course) pair adds
`log(1 + exp(-(s_better - s_worse)))`. The labels have grade 2 = strong match, 1 = useful,
and *unjudged*. A grade-2-over-grade-1 pair has weight 1. A judged-over-unjudged pair is
only an assumption (an unjudged course might be relevant), so it gets a smaller tunable weight
(`--unjudged-weights`), and unjudged courses are never treated as verified negatives.
Newton's method from zero weights solves it exactly, with no learning rate, sampling or
random init, so **the same inputs always give the same `model_version`**.

**Selection.** The grid covers feature set × L2 strength × unjudged weight. Each grid point is fit on
*train*, scored by NDCG@5 on *validation*, and the best one is refit on train + validation. *Test*
is used exactly once, after selection. John's splits are grouped by scenario, so paraphrases of
one student need never cross splits (the loader re-checks this).

**Evaluation.** Baseline and reranker get the **same candidate list**: the serving
retriever's top 20 above the 0.25 threshold. The MS2 metric functions are reused
unchanged (`wayfind_retrieval.evaluate`: Hit@k, MRR over the top k, binary NDCG@k, with label
1 or 2 counting as relevant). Unjudged courses count as not relevant, which makes absolute
numbers pessimistic but keeps the comparison fair. Because the paraphrases of one scenario are correlated, the
report adds a 95% bootstrap interval for the ranker − baseline difference that resamples
**scenario groups** (`--seed` controls it).

## Validation gate and promotion (MS5)

Every retrained model goes through `wayfind_training.validate` (thresholds in
[`validation_thresholds.json`](validation_thresholds.json)) and can reach deployment only via
`wayfind_training.promote`, which refuses a failed model. `wayfind_training.deploy_gate` checks the
committed model before any deploy. The whole chain runs in containers with
`bash src/ml-workflow/retrain.sh` and in CI on every relevant change. See
[docs/ms5/ml-workflow.md](../../docs/ms5/ml-workflow.md).

## Results

See [docs/ms3/training/README.md](../../docs/ms3/training/README.md) for the recorded Vertex AI
run, W&B evidence, and the honest reading of the numbers.

## Run locally

From this folder (needs `uv`, no GPU; about 8 min on the 505-course catalog, mostly the 384-dim grid points):

```sh
uv sync
# 1. Labels -> deterministic grouped splits (John's preprocessor)
python3 ../data-processor/ms3-labels/preprocess.py --labels ../../data/ms3-labels-v0.2/labels.csv \
  --courses ../../data/ms4-course-dataset/catalog.csv --out /tmp/wayfind-splits --dataset-version ms3-labels-v0.2
# 2. Train + evaluate (W&B offline unless you are logged in; see below)
PYTHONPATH=../api-service uv run python -m wayfind_training.train \
  --splits /tmp/wayfind-splits --courses ../../data/ms4-course-dataset/catalog.csv --out /tmp/wayfind-run
# 3. Re-evaluate any saved model on any split
PYTHONPATH=../api-service uv run python -m wayfind_training.evaluate --model /tmp/wayfind-run/model \
  --split /tmp/wayfind-splits/test.jsonl --courses ../../data/ms4-course-dataset/catalog.csv --out /tmp/eval.json
```

Outputs in `--out`:

| File | Contents |
|---|---|
| `model/ranker.json` | the model artifact (see contract below) |
| `training_report.json` | config, data and code provenance, every grid point, the selection, validation and test summaries, and the W&B run id |
| `evaluation_report.json` | test comparison with per-query rankings, label coverage and the bootstrap interval |
| `wandb/` | the W&B run (offline runs: upload with `wandb sync <dir>`) |

Grouped cross-validation over train + validation (a second check besides the small test split; it doesn't touch test):
`PYTHONPATH=../api-service uv run python -m wayfind_training.crossval --splits /tmp/wayfind-splits --courses ../../data/ms4-course-dataset/catalog.csv --l2 0.01 --out /tmp/crossval.json`.
It also reports a `finance` slice (queries whose ID or scenario starts with `finance-`; change it with `--slice NAME PREFIX`).

Feature ablation (which of the five features help; see the [evidence page](../../docs/ms3/training/README.md#feature-ablation-which-signals-help)):
`PYTHONPATH=../api-service uv run python -m wayfind_training.ablation --splits /tmp/wayfind-splits --courses ../../data/ms4-course-dataset/catalog.csv --out /tmp/ablation`.

Tests (hashing embedder, offline, about 4 s): `uv run pytest --cov`. The shared loader's tests are
in `src/api-service/tests/test_ranker.py`.

## Experiment tracking (Weights & Biases)

Each training run logs its config (label dataset version, split-file hashes, course
dataset version, embedding model, git commit and dirty flag, seed, and the grid), one step per
grid point, the grid and test per-query tables, summary metrics, and the model files as a
versioned W&B **artifact** `wayfind-ranker` (metadata includes `model_version`).

| `WANDB_MODE` | Behaviour |
|---|---|
| unset, no key | `offline`: the run is stored in `<out>/wandb/offline-run-*`. Upload it later with `wandb sync`. |
| unset, key present | `online` |
| `disabled` | no tracking (used by the tests) |

Optional: `WANDB_PROJECT` (default `wayfind-ranker`), `WANDB_ENTITY`, `WANDB_RUN_GROUP`, and
`WANDB_BASE_URL` if your account is not on `api.wandb.ai` (`submit.sh` passes these to the job when set).

To log online: `uv run wandb login`, then rerun. On Vertex AI the key is never in the image
or job spec. It's stored in Secret Manager and read at run time by the job's service account:

```sh
printf %s "<your W&B key>" | gcloud secrets create wandb-api-key --data-file=- --project=$PROJECT_ID
PROJECT_ID=$PROJECT_ID vertex/setup.sh   # grants the training SA access to that secret
```

## Serverless training on Vertex AI

```sh
export PROJECT_ID=<gcp project with billing>
src/model-training/vertex/setup.sh    # once: APIs, Artifact Registry repo "wayfind", bucket
                                      # gs://$PROJECT_ID-wayfind, service account wayfind-training
src/model-training/vertex/submit.sh   # run from a clean commit
```

`submit.sh` does the following:
1. reruns John's preprocessor and uploads the splits and course CSV to
   `gs://$BUCKET/data/<label version>/`;
2. builds this folder's `Dockerfile` with Cloud Build (MiniLM baked in, git commit as a
   build arg) and pins the job to the image **digest**;
3. creates a Vertex AI CustomJob (`n1-standard-4`, CPU only, running as the
   `wayfind-training` SA, which has object access only on that bucket plus log writing). The job reads inputs
   through the `/gcs` FUSE mount and exports outputs to `gs://$BUCKET/models/<tag>/`;
4. waits for the job, then copies the job record, model, reports and logs to
   `docs/ms3/training/runs/<tag>/`.

Logs: `gcloud ai custom-jobs stream-logs <job> --region=us-central1 --project=$PROJECT_ID`,
or Cloud Logging with the filter `resource.type="ml_job"`.

## Contract for serving (Akshaya) and the pipeline (Tavish)

**Artifact.** `ranker.json` (`format: wayfind-linear-ranker/v1`) holds feature names,
standardization mean and std, weights, `embedding_model`, `dataset_version` (labels), and
`model_version = linear-<label version>-<sha256 of weights+features>[:10]`, plus training
metadata. It's plain JSON (no pickle). Loading fails with `RankerLoadError` if the file is
missing or edited, or was trained with a different embedder or feature code.

**Loading and scoring** (`src/api-service/wayfind_retrieval/ranker.py`):

```python
from wayfind_retrieval.ranker import Reranker, RankerLoadError

# at startup, once (embeds the 36 course titles and summaries):
reranker = Reranker.from_path(Path(os.environ["WAYFIND_RANKER_PATH"]), embedder, retriever.courses)
# per request:
hits = retriever.search(query, 20)                 # candidates, as in MS2
ranked = reranker.rerank(query, hits, top_k)       # list[RankedHit(hit, ranker_score)]
reranker.model_version                             # include in the response
```

`hit.score` remains the MS2 cosine score, and `ranker_score` is the model's score. The model was
selected with 20 candidates and the 0.25 threshold, so serving should use the same values.

**Pipeline components.** One image with two entrypoints. Both read and write plain paths, so the
`/gcs/...` paths work from a Vertex AI Pipeline container component:

| Step | Container args |
|---|---|
| preprocess (John) | `src/data-processor/ms3-labels` image: `--labels … --courses … --out <splits> --dataset-version …` |
| train | `wayfind_training.train --splits <splits> --courses <csv> --out /tmp/run --export-dir <gcs dir>` |
| evaluate | `wayfind_training.evaluate --model <gcs dir>/model --split <splits>/test.jsonl --courses <csv> --out <gcs dir>/evaluation_report.json` |
