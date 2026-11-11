#!/usr/bin/env bash
# Source from the other scripts. Values are explicit flags; never change gcloud's default project.
set -euo pipefail
: "${PROJECT_ID:?Set PROJECT_ID to your Google Cloud project ID}"
if [[ ! "$PROJECT_ID" =~ ^[a-z][a-z0-9-]{4,28}[a-z0-9]$ ]]; then
  echo "Invalid PROJECT_ID" >&2; exit 2
fi
command -v gcloud >/dev/null || { echo 'Run these scripts in Google Cloud Shell (gcloud required).' >&2; exit 2; }
REGION="${REGION:-us-central1}"
REPOSITORY="${REPOSITORY:-wayfind}"
SERVICE="${SERVICE:-wayfind-api}"
BUCKET="${BUCKET:-${PROJECT_ID}-wayfind}"
BUILD_SA="wayfind-build@${PROJECT_ID}.iam.gserviceaccount.com"
RUN_SA="wayfind-api@${PROJECT_ID}.iam.gserviceaccount.com"
PIPELINE_SA="wayfind-pipeline@${PROJECT_ID}.iam.gserviceaccount.com"
DEPLOY_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "$DEPLOY_DIR/../.." && pwd)"
