#!/usr/bin/env bash
# Shared settings for the Vertex AI training scripts. Source, don't run.
# Names match src/deployment/common.sh so both work in the same project.
set -euo pipefail
: "${PROJECT_ID:?Set PROJECT_ID to your Google Cloud project ID}"
command -v gcloud >/dev/null || { echo 'gcloud is required (or use Cloud Shell)' >&2; exit 2; }
REGION="${REGION:-us-central1}"
REPOSITORY="${REPOSITORY:-wayfind}"
BUCKET="${BUCKET:-${PROJECT_ID}-wayfind}"
TRAINING_SA="wayfind-training@${PROJECT_ID}.iam.gserviceaccount.com"
BUILD_SA="wayfind-build@${PROJECT_ID}.iam.gserviceaccount.com"  # same name as src/deployment
WANDB_SECRET="${WANDB_SECRET:-wandb-api-key}"
LABEL_VERSION="${LABEL_VERSION:-ms3-labels-v0.2}"
COURSES_CSV="${COURSES_CSV:-data/ms4-course-dataset/catalog.csv}"  # relative to the repo root
MACHINE_TYPE="${MACHINE_TYPE:-n1-standard-4}"
VERTEX_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "$VERTEX_DIR/../../.." && pwd)"
