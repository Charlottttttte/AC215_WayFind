#!/usr/bin/env bash
# Existing project with billing linked; rerunnable. No creation or billing changes here.
set -euo pipefail
source "$(dirname "$0")/common.sh"
gcloud projects describe "$PROJECT_ID" --format='value(projectId)' >/dev/null
billing="$(gcloud billing projects describe "$PROJECT_ID" --format='value(billingEnabled)')"
[[ "${billing,,}" == true ]] || { echo 'Link billing/credits to the project in the console first.' >&2; exit 2; }
gcloud services enable run.googleapis.com artifactregistry.googleapis.com cloudbuild.googleapis.com \
  aiplatform.googleapis.com storage.googleapis.com secretmanager.googleapis.com \
  iam.googleapis.com logging.googleapis.com --project="$PROJECT_ID"
if ! gcloud artifacts repositories describe "$REPOSITORY" --location="$REGION" --project="$PROJECT_ID" >/dev/null 2>&1; then
  gcloud artifacts repositories create "$REPOSITORY" --repository-format=docker --location="$REGION" --project="$PROJECT_ID"
fi
if ! gcloud storage buckets describe "gs://$BUCKET" --project="$PROJECT_ID" >/dev/null 2>&1; then
  gcloud storage buckets create "gs://$BUCKET" --location="$REGION" --uniform-bucket-level-access --public-access-prevention --project="$PROJECT_ID"
fi
for name in wayfind-build wayfind-api wayfind-pipeline; do
  if ! gcloud iam service-accounts describe "$name@$PROJECT_ID.iam.gserviceaccount.com" --project="$PROJECT_ID" >/dev/null 2>&1; then
    gcloud iam service-accounts create "$name" --project="$PROJECT_ID"
  fi
done
# The API's artifacts are in the image. Its runtime identity needs no project roles.
gcloud artifacts repositories add-iam-policy-binding "$REPOSITORY" --location="$REGION" --project="$PROJECT_ID" \
  --member="serviceAccount:$BUILD_SA" --role=roles/artifactregistry.writer --quiet
gcloud storage buckets add-iam-policy-binding "gs://$BUCKET" --member="serviceAccount:$BUILD_SA" --role=roles/storage.objectViewer --quiet
gcloud projects add-iam-policy-binding "$PROJECT_ID" --member="serviceAccount:$BUILD_SA" --role=roles/logging.logWriter --condition=None --quiet
# Reserve a dedicated workflow identity. Actual component-specific roles come with integration.
gcloud projects add-iam-policy-binding "$PROJECT_ID" --member="serviceAccount:$PIPELINE_SA" --role=roles/aiplatform.user --condition=None --quiet
gcloud storage buckets add-iam-policy-binding "gs://$BUCKET" --member="serviceAccount:$PIPELINE_SA" --role=roles/storage.objectAdmin --quiet
gcloud artifacts repositories add-iam-policy-binding "$REPOSITORY" --location="$REGION" --project="$PROJECT_ID" \
  --member="serviceAccount:$PIPELINE_SA" --role=roles/artifactregistry.reader --quiet
printf 'Setup complete. Project=%s Region=%s Bucket=gs://%s\n' "$PROJECT_ID" "$REGION" "$BUCKET"
printf 'The operator needs permission to act as the build and API service accounts. A new project creator normally has this through Owner.\n'
