#!/usr/bin/env bash
# Build the training image with Cloud Build and run one Vertex AI custom training job.
#
#   PROJECT_ID=<project> src/model-training/vertex/submit.sh          # submit and wait
#   PROJECT_ID=<project> NO_WAIT=1 src/model-training/vertex/submit.sh
#
# Inputs are versioned: John's preprocessor is rerun on the committed labels + course CSV
# (deterministic output; hashes land in split_manifest.json), uploaded under the label
# version, and read by the job through Vertex AI's /gcs FUSE mount. Outputs go to
# gs://$BUCKET/models/$TAG and a copy of the job record goes to docs/ms3/training/runs/$TAG.
set -euo pipefail
source "$(dirname "$0")/common.sh"

COMMIT="$(git -C "$REPO_ROOT" rev-parse HEAD)"
DIRTY=0; [[ -z "$(git -C "$REPO_ROOT" status --porcelain --untracked-files=no)" ]] || DIRTY=1
[[ "$DIRTY" == 0 ]] || echo "WARNING: uncommitted changes; the run will be recorded as dirty." >&2
TAG="$(date -u +%Y%m%d-%H%M%S)-${COMMIT:0:7}"
IMAGE="$REGION-docker.pkg.dev/$PROJECT_ID/$REPOSITORY/training:$TAG"
EVIDENCE="$REPO_ROOT/docs/ms3/training/runs/$TAG"
STAGE="$(mktemp -d)"; trap 'rm -rf "$STAGE"' EXIT
mkdir -p "$EVIDENCE"

# 1. Versioned inputs.
python3 "$REPO_ROOT/src/data-processor/ms3-labels/preprocess.py" \
  --labels "$REPO_ROOT/data/$LABEL_VERSION/labels.csv" --courses "$REPO_ROOT/data/scraped_sheet1.csv" \
  --out "$STAGE/splits" --dataset-version "$LABEL_VERSION" >/dev/null
DATA_URI="gs://$BUCKET/data/$LABEL_VERSION"
gcloud storage cp "$STAGE"/splits/* "$DATA_URI/splits/" --project="$PROJECT_ID" --quiet
gcloud storage cp "$REPO_ROOT/data/scraped_sheet1.csv" "$DATA_URI/courses/scraped_sheet1.csv" --project="$PROJECT_ID" --quiet
cp "$STAGE/splits/split_manifest.json" "$EVIDENCE/split_manifest.json"

# 2. Image: upload only the build inputs, never the whole working tree.
mkdir -p "$STAGE/src/api-service" "$STAGE/src/model-training"
cp -R "$REPO_ROOT/src/api-service/wayfind_retrieval" "$STAGE/src/api-service/"
cp -R "$REPO_ROOT/src/model-training/wayfind_training" "$REPO_ROOT/src/model-training/Dockerfile" \
  "$REPO_ROOT/src/model-training/pyproject.toml" "$REPO_ROOT/src/model-training/uv.lock" "$STAGE/src/model-training/"
find "$STAGE/src" -type d -name __pycache__ -prune -exec rm -rf {} +
rm -rf "$STAGE/splits"
gcloud builds submit "$STAGE" --project="$PROJECT_ID" --region="$REGION" --config="$VERTEX_DIR/cloudbuild.yaml" \
  --substitutions="_IMAGE=$IMAGE,_GIT_COMMIT=$COMMIT,_GIT_DIRTY=$DIRTY" \
  --service-account="projects/$PROJECT_ID/serviceAccounts/$BUILD_SA" \
  --gcs-source-staging-dir="gs://$BUCKET/build-source" --format=json > "$EVIDENCE/build.json"
DIGEST="$(gcloud artifacts docker images describe "$IMAGE" --project="$PROJECT_ID" --format='value(image_summary.digest)')"
IMAGE_BY_DIGEST="${IMAGE%:*}@$DIGEST"
echo "$IMAGE_BY_DIGEST" > "$EVIDENCE/image.txt"

# 3. Job spec (JSON is valid YAML for --config).
WANDB_ENV=""  # Vertex AI rejects empty env values, so optional ones are added only when set
[[ -z "${WANDB_ENTITY:-}" ]] || WANDB_ENV=",{\"name\":\"WANDB_ENTITY\",\"value\":\"$WANDB_ENTITY\"}"
# W&B server, e.g. https://api.forge.coreweave.com for accounts not on api.wandb.ai
[[ -z "${WANDB_BASE_URL:-}" ]] || WANDB_ENV="$WANDB_ENV,{\"name\":\"WANDB_BASE_URL\",\"value\":\"$WANDB_BASE_URL\"}"
if gcloud secrets describe "$WANDB_SECRET" --project="$PROJECT_ID" >/dev/null 2>&1; then
  WANDB_ENV="$WANDB_ENV,{\"name\":\"WANDB_API_KEY_SECRET\",\"value\":\"projects/$PROJECT_ID/secrets/$WANDB_SECRET/versions/latest\"}"
fi
cat > "$EVIDENCE/job-spec.yaml" <<EOF
{
  "workerPoolSpecs": [{
    "machineSpec": {"machineType": "$MACHINE_TYPE"},
    "replicaCount": 1,
    "containerSpec": {
      "imageUri": "$IMAGE_BY_DIGEST",
      "args": ["wayfind_training.train",
               "--splits", "/gcs/$BUCKET/data/$LABEL_VERSION/splits",
               "--courses", "/gcs/$BUCKET/data/$LABEL_VERSION/courses/scraped_sheet1.csv",
               "--out", "/tmp/wayfind-run",
               "--export-dir", "/gcs/$BUCKET/models/$TAG",
               "--run-name", "vertex-$TAG"],
      "env": [{"name": "WANDB_PROJECT", "value": "${WANDB_PROJECT:-wayfind-ranker}"},
              {"name": "WANDB_RUN_GROUP", "value": "vertex"}$WANDB_ENV]
    }
  }],
  "serviceAccount": "$TRAINING_SA"
}
EOF

# 4. Submit.
JOB="$(gcloud ai custom-jobs create --project="$PROJECT_ID" --region="$REGION" \
  --display-name="wayfind-ranker-$TAG" --config="$EVIDENCE/job-spec.yaml" --format='value(name)')"
echo "$JOB" > "$EVIDENCE/job-name.txt"
echo "Submitted $JOB"
echo "Logs: gcloud ai custom-jobs stream-logs $JOB --region=$REGION --project=$PROJECT_ID"
[[ -z "${NO_WAIT:-}" ]] || exit 0

# 5. Wait, then keep the job record and outputs next to the code that produced them.
while true; do
  STATE="$(gcloud ai custom-jobs describe "$JOB" --region="$REGION" --project="$PROJECT_ID" --format='value(state)')"
  case "$STATE" in
    JOB_STATE_SUCCEEDED) break ;;
    JOB_STATE_FAILED|JOB_STATE_CANCELLED|JOB_STATE_EXPIRED)
      gcloud ai custom-jobs describe "$JOB" --region="$REGION" --project="$PROJECT_ID" --format=json > "$EVIDENCE/job.json"
      echo "Job ended in $STATE; see $EVIDENCE/job.json and the logs command above" >&2; exit 1 ;;
  esac
  echo "$(date -u +%H:%M:%S) $STATE"; sleep 30
done
gcloud ai custom-jobs describe "$JOB" --region="$REGION" --project="$PROJECT_ID" --format=json > "$EVIDENCE/job.json"
gcloud storage cp -r "gs://$BUCKET/models/$TAG/model" "gs://$BUCKET/models/$TAG/training_report.json" \
  "gs://$BUCKET/models/$TAG/evaluation_report.json" "$EVIDENCE/" --project="$PROJECT_ID" --quiet
# The W&B run (offline unless the secret exists) stays local and gitignored; upload with `wandb sync`.
mkdir -p "$EVIDENCE/wandb"
gcloud storage cp -r "gs://$BUCKET/models/$TAG/wandb/offline-run-*" "$EVIDENCE/wandb/" --project="$PROJECT_ID" --quiet || true
gcloud logging read "resource.type=ml_job AND resource.labels.job_id=${JOB##*/} AND NOT textPayload:provisioning" \
  --project="$PROJECT_ID" --limit=1000 --order=asc --format='value(timestamp,jsonPayload.message,textPayload)' > "$EVIDENCE/job-logs.txt" || true
echo "Model: gs://$BUCKET/models/$TAG/model/ranker.json"
echo "Evidence: $EVIDENCE"
