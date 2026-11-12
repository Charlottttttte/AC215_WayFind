#!/usr/bin/env bash
# One-time, rerunnable setup for Vertex AI training in an existing project with billing.
# Creates only what training needs: APIs, an Artifact Registry repo, a bucket, and
# least-privilege service accounts for the image build and the job.
set -euo pipefail
source "$(dirname "$0")/common.sh"

gcloud services enable aiplatform.googleapis.com artifactregistry.googleapis.com cloudbuild.googleapis.com \
  storage.googleapis.com secretmanager.googleapis.com logging.googleapis.com iam.googleapis.com --project="$PROJECT_ID"

gcloud artifacts repositories describe "$REPOSITORY" --location="$REGION" --project="$PROJECT_ID" >/dev/null 2>&1 ||
  gcloud artifacts repositories create "$REPOSITORY" --repository-format=docker --location="$REGION" --project="$PROJECT_ID"

gcloud storage buckets describe "gs://$BUCKET" --project="$PROJECT_ID" >/dev/null 2>&1 ||
  gcloud storage buckets create "gs://$BUCKET" --location="$REGION" --uniform-bucket-level-access \
    --public-access-prevention --project="$PROJECT_ID"

for name in wayfind-training wayfind-build; do
  gcloud iam service-accounts describe "$name@$PROJECT_ID.iam.gserviceaccount.com" --project="$PROJECT_ID" >/dev/null 2>&1 ||
    gcloud iam service-accounts create "$name" --project="$PROJECT_ID"
done

# Cloud Build runs as its own SA: read staged source from the bucket, push images, write logs.
gcloud storage buckets add-iam-policy-binding "gs://$BUCKET" --member="serviceAccount:$BUILD_SA" \
  --role=roles/storage.objectViewer --quiet >/dev/null
gcloud artifacts repositories add-iam-policy-binding "$REPOSITORY" --location="$REGION" --project="$PROJECT_ID" \
  --member="serviceAccount:$BUILD_SA" --role=roles/artifactregistry.writer --quiet >/dev/null
gcloud projects add-iam-policy-binding "$PROJECT_ID" --member="serviceAccount:$BUILD_SA" \
  --role=roles/logging.logWriter --condition=None --quiet >/dev/null

# The job reads inputs and writes the model under this bucket, and writes logs. Nothing else.
gcloud storage buckets add-iam-policy-binding "gs://$BUCKET" --member="serviceAccount:$TRAINING_SA" \
  --role=roles/storage.objectAdmin --quiet >/dev/null
gcloud projects add-iam-policy-binding "$PROJECT_ID" --member="serviceAccount:$TRAINING_SA" \
  --role=roles/logging.logWriter --condition=None --quiet >/dev/null

# Optional: let the job read the W&B key. Create the secret first (see README), then rerun.
if gcloud secrets describe "$WANDB_SECRET" --project="$PROJECT_ID" >/dev/null 2>&1; then
  gcloud secrets add-iam-policy-binding "$WANDB_SECRET" --member="serviceAccount:$TRAINING_SA" \
    --role=roles/secretmanager.secretAccessor --project="$PROJECT_ID" --quiet >/dev/null
  echo "Training SA can read secret $WANDB_SECRET"
else
  echo "No secret '$WANDB_SECRET': Vertex runs will log to W&B offline (sync later)."
fi
printf 'Setup complete. Project=%s Region=%s Bucket=gs://%s SA=%s\n' "$PROJECT_ID" "$REGION" "$BUCKET" "$TRAINING_SA"
