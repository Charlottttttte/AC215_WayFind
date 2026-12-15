# ML workflow: automated retraining with a validation gate

Owner: Shravya. This page covers how the course reranker is retrained when its data or code
changes, which metrics and thresholds decide whether a model may be deployed, and how the
repository makes sure that only a model that passed reaches deployment.

The model itself (a pairwise linear reranker over five features from frozen MiniLM embeddings)
is described in [the training README](../../src/model-training/README.md). Serving is described in
[inference architecture](../ms4/inference-architecture.md).

## What happens when data or code changes

```mermaid
flowchart LR
    change["PR or push changes labels,<br/>catalog, or model code"] --> unit["Unit tests<br/>(gate, promotion, training)"]
    unit --> pre["1 Preprocess<br/>John's label container"]
    pre --> train["2 Train + test evaluation<br/>training container"]
    train --> cv["3 Grouped<br/>cross-validation"]
    cv --> gate{"4 Validation gate<br/>16 checks"}
    gate -- fail --> stop["Job fails:<br/>model is never promoted"]
    gate -- pass --> same{"5 Same as the<br/>deployed model?"}
    same -- yes --> ok["Job passes:<br/>deployment is current"]
    same -- no --> promo["Promotion bundle:<br/>ranker.json + validation.json<br/>+ evidence"]
    promo --> merge["Committed in the PR<br/>(or bot PR) and merged"]
    merge --> deploygate{"Deploy gate<br/>on every PR / push"}
    deploygate -- pass --> deploy["Deploy after merge to main"]
```

| Stage | Runs in | Command | Output |
| --- | --- | --- | --- |
| 1. Preprocess | `src/data-processor/ms3-labels` image | `preprocess.py --labels … --courses … --dataset-version …` | Grouped `train/validation/test.jsonl` + `split_manifest.json` with file hashes |
| 2. Train + evaluate | `src/model-training` image | `wayfind_training.train` | `model/ranker.json`, `training_report.json`, `evaluation_report.json` (held-out test, used once) |
| 3. Cross-validate | same image | `wayfind_training.crossval` with the settings training selected | `crossval_report.json` (90 queries, 31 scenario groups) |
| 4. Validate | same image | `wayfind_training.validate` | `validation_report.json`; exit 1 on any failed check |
| 5. Promote / check | same image | `wayfind_training.promote` (`--check` only compares) | `src/model-deploy/artifacts/{ranker,validation}.json`, `docs/ms5/training/runs/<tag>/`, refreshed regression baseline |

All five stages are one script, [`src/ml-workflow/retrain.sh`](../../src/ml-workflow/retrain.sh), used
both by CI and locally. It builds the same two images the Vertex AI pipeline uses, mounts the
repository read-only, and needs only Docker. Nothing is billed.

## Triggers

[`.github/workflows/ml-pipeline.yml`](../../.github/workflows/ml-pipeline.yml) runs on pull requests and
pushes to `main` that touch anything which changes the trained model:

| Path | Why it retrains |
| --- | --- |
| `data/ms3-labels-*/**` | New or corrected relevance labels |
| `data/ms4-course-dataset/catalog.csv` | New courses or text: features and the index change, and the API refuses a model trained on another catalog |
| `src/data-processor/ms3-labels/**` | Splitting or label validation changed |
| `src/model-training/**` | Training, evaluation, gate code or thresholds changed |
| `src/api-service/wayfind_retrieval/{chunking,config,data,embeddings,evaluate,index,ranker,search}.py` | Shared feature, retrieval and metric code that training and serving both use |
| `src/model-deploy/**` | Someone changed the deployed model or its record: check it is still what the pipeline produces |

It can also be started by hand (`workflow_dispatch`) or called from another workflow
(`workflow_call`), for example a data-update workflow. Retraining is deterministic (Newton's
method from zero weights, grouped hash-based splits), so a run on unchanged inputs reproduces the
deployed model, up to ONNX float noise of about 1e-7.

## The validation gate: metrics and thresholds

Metrics are the ones used since MS2, with binary relevance (label 1 or 2) at k = 5: **nDCG@5**
(main metric: are the relevant courses near the top), **Hit@5** (is at least one relevant course
shown) and **MRR** (rank of the first relevant course). Unjudged courses count as not relevant, so
absolute values are pessimistic; comparisons are fair because every system is scored the same way.
The **embedding baseline** is the MS2 ranking (cosine similarity only) over the same 20 candidates.

Thresholds are in [`validation_thresholds.json`](../../src/model-training/validation_thresholds.json)
(version `ms5-gate-v1`), each with its reason. Values for the deployed model
`linear-ms3-labels-v0.2-ddf24139ee`:

| Check | Rule | Deployed model | Why this threshold |
| --- | --- | --- | --- |
| `enough_test_queries` | ≥ 20 held-out queries | 22 | Fewer cannot support a decision |
| `enough_test_groups` | ≥ 5 scenario groups in test | 6 | Paraphrases of one scenario are correlated; groups are the real sample size |
| `label_coverage` | ≥ 0.60 of judged-relevant courses retrieved in the top 20 | 0.741 | Catches labels and catalog IDs drifting apart (a broken data update) |
| `test_ndcg@5_floor` | ≥ 0.55 | 0.608 | Absolute quality floor, below the current model so noise does not trip it |
| `test_hit@5_floor` | ≥ 0.75 | 0.818 | At least three in four queries show a relevant course |
| `test_mrr_floor` | ≥ 0.65 | 0.773 | The first relevant course is usually in the top two |
| `test_ndcg@5_vs_embedding_baseline` | ranker − baseline ≥ −0.05 on test | −0.030 | Non-inferiority: 22 test queries cannot show a gain (95% interval about [−0.09, +0.01]) |
| `crossval_ndcg@5_gain` | ranker − baseline ≥ +0.01 in grouped CV | +0.053 | The larger, more stable sample must show a real gain, or the ranker is not worth deploying |
| `test_ndcg@5_vs_deployed` | candidate − deployed ≥ −0.01 on the candidate's test split | 0.0 | Champion check: a retrain may not make things worse than what is live |

Seven **integrity** checks must also pass: the model file loads (hash and shape checks), all
reports describe this model, it was trained on the catalog that will be served, the test split
is the model's own held-out split, cross-validation used the selected settings, metrics use the
gate's k, and the code was committed (no uncommitted changes in the image).

**How the numbers were chosen.** The floors are set below the MS3/MS4 model's test results, so
they block broken models, not normal variation. The test split is small (22 queries in 6 groups),
so the gate does not ask the ranker to beat the baseline there; it asks for non-inferiority on
test and a real gain in grouped cross-validation, where the sample is four times larger. This is
the honest reading of our MS3 results: the ranker gains +0.053 nDCG@5 in cross-validation
(+0.108 on finance queries) but trails by 0.03 on the 22-query test split.

## How only validated models reach deployment

1. **Promotion refuses failed models.** `wayfind_training.promote` copies a model into
   `src/model-deploy/artifacts/` only if its `validation_report.json` passed and the model file
   has not changed since. It writes `validation.json` next to `ranker.json`, bound to it by SHA-256.
2. **The deploy gate checks the committed files.** [`deploy_gate.py`](../../src/model-training/wayfind_training/deploy_gate.py)
   (standard library only) fails if the record is missing or failed, belongs to a different
   `ranker.json`, was made under different thresholds, or the model was trained on a different
   catalog than the committed one. [`.github/workflows/model-gate.yml`](../../.github/workflows/model-gate.yml)
   runs it on every pull request and push, and [the GKE deployment job](../../.github/workflows/ms4.yml)
   requires it to pass before rollout.
3. **CI retrains to check the record is real.** A hand-edited record would pass the file check, so
   the ML pipeline retrains from scratch and fails unless the committed model is what the pipeline
   produces from the committed data and code (within 1e-6 on every weight).

When a change needs a new model (for example John adds courses), the pipeline job fails with
"the committed model is out of date" and uploads a `promotion` artifact containing the new
`ranker.json`, `validation.json`, regression baseline and evidence. Commit those files to the
pull request, or start the workflow by hand with `open_promotion_pr` to have it open the pull
request. After merge, `main` deploys a model that passed.

## Run it

From the repository root (Docker required; about an hour on a laptop, mostly the 384-feature grid points):

```sh
bash src/ml-workflow/retrain.sh             # candidate + gate; reports whether deployment is current
bash src/ml-workflow/retrain.sh --promote   # also promote it if it passed and differs
bash src/ml-workflow/retrain.sh --check     # exit 1 unless the deployed model is current (CI)
python3 src/model-training/wayfind_training/deploy_gate.py   # before any deploy
```

Override inputs with `LABELS=…`, `LABEL_VERSION=…` and `CATALOG=…`. Outputs go to
`artifacts/retrain/<tag>/` (ignored by git). Unit tests: `cd src/model-training && uv run pytest --cov`.

## Evidence

- **Deployed model:** `linear-ms3-labels-v0.2-ddf24139ee` passed all 16 checks without retraining
  (its file is unchanged). Record: `src/model-deploy/artifacts/validation.json`; evidence:
  [`training/runs/20261213-ms4-model/`](training/runs/20261213-ms4-model/README.md).
- **Unit tests:** 72 tests in `src/model-training` (97% line coverage), including one test per
  threshold showing that rule alone blocks a model, tampered and swapped model files, a changed
  catalog or thresholds file, and a candidate worse than the deployed model.
- **Fresh retrain in CI (passed).** On the push to `main` that merged this work
  ([run 49198370776](https://github.com/Charlottttttte/AC215_WayFind/actions/runs/49198370776)), the
  pipeline retrained from scratch on a 2-core GitHub runner in 51 minutes. It reproduced the deployed
  model (largest weight difference below 1e-6; the version hash differs only through float noise,
  `…641ab3db15` on x86 against `…ddf24139ee` on the Mac), passed all 16 checks with the same metrics,
  and found the deployment current (`action: none`). Reports:
  [`ci-evidence/run-49198370776/`](ci-evidence/run-49198370776/README.md).
- **Broken data update in CI (blocked).** Every judged label was moved to a random course with
  [`scripts/break_labels.py`](../../src/model-training/scripts/break_labels.py). The preprocessor
  accepted the file and training ran, but the gate failed the model on five checks and nothing was
  promoted:

  | Check | Broken model | Threshold |
  | --- | --- | --- |
  | `label_coverage` | 0.0 | ≥ 0.6 |
  | `test_ndcg@5_floor` | 0.0 | ≥ 0.55 |
  | `test_hit@5_floor` | 0.0 | ≥ 0.75 |
  | `test_mrr_floor` | 0.0 | ≥ 0.65 |
  | `crossval_ndcg@5_gain` | +0.004 | ≥ +0.01 |

  The two "relative" rules passed because the broken labels make the baseline score 0 as well. This
  is why the gate also has absolute floors and a data-coverage check.
- The pull request run ([49153739322](https://github.com/Charlottttttte/AC215_WayFind/actions/runs/49153739322))
  gave identical results.

## Limitations

- **Labels are LLM-generated and provisional** (MS3). The gate guards against regressions and
  broken data, but its quality numbers are only as good as those labels.
- **The test split is small.** 22 queries in 6 groups; that is why the decisive gain rule uses
  cross-validation. No finance query is in the test split.
- **Thresholds were set knowing the current model's results.** They are meant to block broken or
  worse models, not to prove the current one is good; tightening them needs more human labels.
- **The Vertex AI pipeline (`src/ml-workflow/run.sh`) is not gated by itself.** It produces a
  candidate in Cloud Storage; that candidate reaches deployment only through the same validate and
  promote steps. The CI path runs on the GitHub runner and is not billed.
- **Pull requests opened by the workflow token do not start other workflows** (a GitHub rule):
  close and reopen a bot promotion pull request to run its checks.
- **Branch protection is a repository setting.** Making "Deployed model passed validation" and the
  ML pipeline required checks on `main` is what turns the gate into a hard rule for merges.
