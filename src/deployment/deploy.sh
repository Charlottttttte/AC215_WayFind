#!/usr/bin/env bash
set -euo pipefail
source "$(dirname "$0")/common.sh"
TAG="$(date -u +%Y%m%d-%H%M%S)-$(python3 -c 'import secrets; print(secrets.token_hex(3))')"
IMAGE="$REGION-docker.pkg.dev/$PROJECT_ID/$REPOSITORY/backend:$TAG"
EVIDENCE="$REPO_ROOT/docs/ms3/runs/$TAG"
mkdir -p "$EVIDENCE"
# Stage only required build inputs. Do not upload arbitrary local files or secrets.
STAGE="$(mktemp -d)"
trap 'rm -rf "$STAGE"' EXIT
mkdir -p "$STAGE/src/api-service" "$STAGE/src/data-collector/scripts" "$STAGE/src/deployment" "$STAGE/src/model-deploy/artifacts" "$STAGE/data/ms4-course-dataset"
cp "$REPO_ROOT/src/api-service/pyproject.toml" "$REPO_ROOT/src/api-service/uv.lock" "$STAGE/src/api-service/"
cp -R "$REPO_ROOT/src/api-service/wayfind_retrieval" "$STAGE/src/api-service/"
find "$STAGE" -type d -name __pycache__ -prune -exec rm -rf {} +
cp "$REPO_ROOT/src/data-collector/scripts/prepare_snapshot.py" "$STAGE/src/data-collector/scripts/"
cp "$DEPLOY_DIR/Dockerfile" "$STAGE/src/deployment/"
cp "$REPO_ROOT/data/ms4-course-dataset/catalog.csv" "$STAGE/data/ms4-course-dataset/"
cp "$REPO_ROOT/src/model-deploy/artifacts/ranker.json" "$STAGE/src/model-deploy/artifacts/"
MODEL_VERSION="$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["model_version"])' "$STAGE/src/model-deploy/artifacts/ranker.json")"
ARTIFACT_SHA256="$(python3 -c 'import hashlib,sys; print(hashlib.sha256(open(sys.argv[1],"rb").read()).hexdigest())' "$STAGE/src/model-deploy/artifacts/ranker.json")"
COURSE_VERSION="$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["metadata"]["course_dataset_version"])' "$STAGE/src/model-deploy/artifacts/ranker.json")"
(cd "$STAGE" && find . -type f -print0 | sort -z | xargs -0 sha256sum) > "$EVIDENCE/source-sha256.txt"
cp "$DEPLOY_DIR/cloudbuild.yaml" "$EVIDENCE/cloudbuild.yaml"
gcloud builds submit "$STAGE" --project="$PROJECT_ID" --region="$REGION" \
  --config="$DEPLOY_DIR/cloudbuild.yaml" --substitutions="_IMAGE=$IMAGE" \
  --service-account="projects/$PROJECT_ID/serviceAccounts/$BUILD_SA" \
  --gcs-source-staging-dir="gs://$BUCKET/build-source" --format=json > "$EVIDENCE/build.json"
# Deploy by immutable digest, not a mutable image tag.
DIGEST="$(gcloud artifacts docker images describe "$IMAGE" --project="$PROJECT_ID" --format='value(image_summary.digest)')"
[[ "$DIGEST" == sha256:* ]] || { echo 'Could not resolve built image digest' >&2; exit 1; }
IMMUTABLE_IMAGE="${IMAGE%:*}@$DIGEST"
printf '%s\n' "$IMMUTABLE_IMAGE" > "$EVIDENCE/image.txt"
gcloud run deploy "$SERVICE" --project="$PROJECT_ID" --region="$REGION" \
  --image="$IMMUTABLE_IMAGE" --service-account="$RUN_SA" --port=8080 \
  --cpu=1 --memory=2Gi --min-instances=0 --max-instances=1 --concurrency=4 --timeout=120 \
  --startup-probe='httpGet.path=/health,httpGet.port=8080,initialDelaySeconds=0,periodSeconds=10,timeoutSeconds=5,failureThreshold=24' \
  --no-allow-unauthenticated --quiet
# For reruns, prevent an old public binding from remaining unnoticed.
if gcloud run services get-iam-policy "$SERVICE" --project="$PROJECT_ID" --region="$REGION" --format=json | python3 -c 'import json,sys; p=json.load(sys.stdin); sys.exit(0 if any("allUsers" in b.get("members",[]) for b in p.get("bindings",[])) else 1)'; then
  echo 'WARNING: existing service has public access; review IAM before sharing.' >&2
fi
gcloud run services describe "$SERVICE" --project="$PROJECT_ID" --region="$REGION" --format=json > "$EVIDENCE/service.json"
URL="$(gcloud run services describe "$SERVICE" --project="$PROJECT_ID" --region="$REGION" --format='value(status.url)')"
printf '%s\n' "$URL" > "$EVIDENCE/url.txt"
python3 "$REPO_ROOT/src/api-service/scripts/smoke_reranker.py" --url "$URL" --authenticated \
  --query "I want courses on corporate finance and valuation" --expected-ranker-version "$MODEL_VERSION" --expected-dataset-version "$COURSE_VERSION" \
  --expected-artifact-sha256 "$ARTIFACT_SHA256" --output "$EVIDENCE/smoke.json"
REQUEST_ID="$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["request_id"])' "$EVIDENCE/smoke.json")"
LOG_VERIFIED=false
for attempt in 1 2 3 4 5 6; do
  gcloud logging read "resource.type=cloud_run_revision AND resource.labels.service_name=$SERVICE AND (jsonPayload.request_id=\"$REQUEST_ID\" OR textPayload:\"$REQUEST_ID\")" \
    --project="$PROJECT_ID" --freshness=15m --limit=30 --format=json > "$EVIDENCE/logs.json"
  if python3 "$REPO_ROOT/src/api-service/scripts/verify_smoke_logs.py" \
    --smoke "$EVIDENCE/smoke.json" --logs "$EVIDENCE/logs.json" --output "$EVIDENCE/log-verification.json"; then
    LOG_VERIFIED=true
    break
  fi
  sleep 5
done
[[ "$LOG_VERIFIED" == true ]] || { echo 'Deployment responded, but correlated cloud logs are not verified. Repeat the log check.' >&2; exit 1; }
printf 'Deployment and smoke test passed. URL: %s\nEvidence: %s\n' "$URL" "$EVIDENCE"
