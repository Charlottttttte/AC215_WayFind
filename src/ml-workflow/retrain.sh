#!/usr/bin/env bash
# Containerized retraining: preprocess -> train -> evaluate -> cross-validate -> validate [-> promote].
#
#   bash src/ml-workflow/retrain.sh             # train a candidate and apply the validation gate
#   bash src/ml-workflow/retrain.sh --promote   # also replace the deployed model if it passed and changed
#   bash src/ml-workflow/retrain.sh --check     # CI: fail unless the deployed model is what this run produces
#
# Needs Docker and git. The same two images as the Vertex AI pipeline do the work: John's label
# preprocessor and the training image. The committed repository is mounted read-only; outputs go to
# $OUT (default artifacts/retrain/<tag>, ignored by git). Nothing is billed: everything runs locally
# or on the CI runner. Inputs can be overridden with LABELS, LABEL_VERSION and CATALOG.
set -euo pipefail
MODE="${1:-}"
case "$MODE" in ""|--promote|--check) ;; *) echo "usage: $0 [--promote|--check]" >&2; exit 2 ;; esac

ROOT="$(git rev-parse --show-toplevel)"
cd "$ROOT"
LABELS="${LABELS:-data/ms3-labels-v0.2/labels.csv}"
LABEL_VERSION="${LABEL_VERSION:-ms3-labels-v0.2}"
CATALOG="${CATALOG:-data/ms4-course-dataset/catalog.csv}"
COMMIT="$(git rev-parse HEAD)"
DIRTY=0; git diff --quiet HEAD || DIRTY=1
[[ "$DIRTY" == 0 ]] || echo "WARNING: uncommitted changes; the run is recorded as dirty and cannot pass the gate." >&2
TAG="${TAG:-$(date -u +%Y%m%d-%H%M%S)-${COMMIT:0:7}}"
OUT="$(mkdir -p "${OUT:-artifacts/retrain/$TAG}" && cd "${OUT:-artifacts/retrain/$TAG}" && pwd)"
echo "Run $TAG -> $OUT"

docker build -q -t wayfind-preprocess:retrain src/data-processor/ms3-labels
docker build -q -f src/model-training/Dockerfile -t wayfind-training:retrain \
  --build-arg GIT_COMMIT="$COMMIT" --build-arg GIT_DIRTY="$DIRTY" .

REPO_RO=(-v "$ROOT:/workspace:ro" -v "$OUT:/out" -e WANDB_MODE="${WANDB_MODE:-disabled}")
train() { docker run --rm "${REPO_RO[@]}" wayfind-training:retrain "$@"; }
# The training container runs as root (Vertex AI needs that); hand its outputs back to the host user.
give_back() { docker run --rm -v "$OUT:/out" --entrypoint chown wayfind-training:retrain -R "$(id -u):$(id -g)" /out; }
trap give_back EXIT

echo "== 1/5 preprocess labels ($LABEL_VERSION)"
docker run --rm "${REPO_RO[@]}" wayfind-preprocess:retrain --labels "/workspace/$LABELS" \
  --courses "/workspace/$CATALOG" --out /out/splits --dataset-version "$LABEL_VERSION"

echo "== 2/5 train (grid search on validation, refit, one test evaluation)"
train wayfind_training.train --splits /out/splits --courses "/workspace/$CATALOG" --out /out/run --run-name "$TAG" \
  2>&1 | tee "$OUT/train-log.txt"

echo "== 3/5 grouped cross-validation with the selected settings"
read -r FEATURES L2 UNJUDGED < <(python3 -c 'import json,sys; s=json.load(open(sys.argv[1]))["selected"]; print(s["feature_set"], s["l2"], s["unjudged_weight"])' "$OUT/run/training_report.json")
train wayfind_training.crossval --splits /out/splits --courses "/workspace/$CATALOG" --index-dir /out/run/index \
  --feature-set "$FEATURES" --l2 "$L2" --unjudged-weight "$UNJUDGED" --out /out/run/crossval_report.json >/dev/null

echo "== 4/5 validation gate"
set +e
train wayfind_training.validate --run /out/run --splits /out/splits --courses "/workspace/$CATALOG" \
  --thresholds /workspace/src/model-training/validation_thresholds.json \
  --champion /workspace/src/model-deploy/artifacts/ranker.json
GATE=$?
set -e
[[ "$GATE" == 0 ]] || { echo "Validation failed: this model will not be deployed. See $OUT/run/validation_report.json" >&2; exit 1; }

echo "== 5/5 deployment status"
if [[ "$MODE" == "--promote" ]]; then
  give_back
  # Promotion only copies files, so it runs as the host user and leaves no root-owned files in the repo.
  docker run --rm --user "$(id -u):$(id -g)" -v "$ROOT:/workspace" -v "$OUT:/out" wayfind-training:retrain wayfind_training.promote \
    --run /out/run --splits /out/splits --tag "$TAG" \
    --deployed /workspace/src/model-deploy/artifacts/ranker.json --evidence-root /workspace/docs/ms5/training/runs
  cp "$OUT/train-log.txt" "docs/ms5/training/runs/$TAG/" 2>/dev/null || true
  if [[ -d "docs/ms5/training/runs/$TAG" ]]; then
    # The served-results regression baseline belongs to the deployed model: refresh it for the new one.
    (cd src/api-service && uv run --frozen python -m wayfind_retrieval.regression freeze --split "$OUT/splits/test.jsonl" \
      && uv run --frozen python -m wayfind_retrieval.regression record \
           --training-report "$ROOT/docs/ms5/training/runs/$TAG/evaluation_report.json")
    echo "Promoted. Review and commit: src/model-deploy/artifacts/ src/api-service/tests/regression/ docs/ms5/training/runs/$TAG/"
  fi
else
  set +e
  train wayfind_training.promote --run /out/run --splits /out/splits --check \
    --deployed /workspace/src/model-deploy/artifacts/ranker.json
  CURRENT=$?
  set -e
  if [[ "$MODE" == "--check" && "$CURRENT" != 0 ]]; then exit 1; fi
fi
