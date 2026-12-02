#!/usr/bin/env bash
# Run from a Git checkout that includes PR #24 and this workflow.
set -euo pipefail
cd "$(git rev-parse --show-toplevel)"
project=${PROJECT_ID:-ac215-508223}
region=${REGION:-us-central1}
bucket=${BUCKET:-$project-wayfind}
repo=${REPOSITORY:-wayfind}
commit=$(git rev-parse HEAD)
job="wayfind-$(date -u +%Y%m%d-%H%M%S)-${commit:0:7}-$RANDOM"
prefix="gs://$bucket/pipeline-runs/$job"
evidence="docs/ms3/pipeline/runs/$job"
build_sa="projects/$project/serviceAccounts/wayfind-build@$project.iam.gserviceaccount.com"
pipeline_sa="wayfind-pipeline@$project.iam.gserviceaccount.com"
stage=$(mktemp -d)
trap 'rm -rf "$stage"' EXIT
mkdir -p "$evidence"
git archive "$commit" src/model-training src/api-service/wayfind_retrieval src/data-processor/ms3-labels src/ml-workflow data/ms3-labels-v0.2/labels.csv data/ms4-course-dataset/catalog.csv | tar -x -C "$stage"
workflow="$stage/src/ml-workflow"
train="$stage/src/model-training"
pre="$stage/src/data-processor/ms3-labels"
registry="$region-docker.pkg.dev/$project/$repo"
build=(gcloud builds submit --project="$project" --region="$region" --service-account="$build_sa" --gcs-source-staging-dir="gs://$bucket/build-source")
python3 -m venv "$stage/venv"
"$stage/venv/bin/pip" -q install "kfp==2.18.0"
mkdir "$stage/build"
cp -R "$stage/src" "$stage/build/"
gcloud storage cp "$stage/data/ms4-course-dataset/catalog.csv" "$stage/data/ms3-labels-v0.2/labels.csv" "$prefix/inputs/"
"${build[@]}" "$pre" --config="$workflow/preprocess-build.yaml" --substitutions="_IMAGE=$registry/preprocess:$job"
"${build[@]}" "$stage/build" --config="$train/vertex/cloudbuild.yaml" --substitutions="_IMAGE=$registry/training:$job,_GIT_COMMIT=$commit,_GIT_DIRTY=0"
digest() {
    gcloud artifacts docker images describe "$1:$job" --project="$project" --format='value(image_summary.digest)'
}
"$stage/venv/bin/python" "$workflow/pipeline.py" --bucket "$bucket" --job "$job" --service-account "$pipeline_sa" --out "$evidence" \
    --preprocess-image "$registry/preprocess@$(digest "$registry/preprocess")" \
    --training-image "$registry/training@$(digest "$registry/training")"
api="https://$region-aiplatform.googleapis.com/v1/projects/$project/locations/$region/pipelineJobs"
call_vertex() {
    curl --silent --show-error --fail-with-body -H "Authorization: Bearer $(gcloud auth print-access-token)" -H 'Content-Type: application/json' "$@"
}
if ! call_vertex -X POST "$api?pipelineJobId=$job" --data-binary "@$evidence/request.json" > "$evidence/submission.json"; then
    cat "$evidence/submission.json" >&2
    exit 1
fi
echo "Submitted $job. Outputs: $prefix"
echo "Console: https://console.cloud.google.com/vertex-ai/pipelines/runs/detail/$region/$job?project=$project"
while true; do
    call_vertex "$api/$job" > "$evidence/job.json"
    state=$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["state"])' "$evidence/job.json")
    echo "$state"
    case "$state" in
        PIPELINE_STATE_SUCCEEDED) break ;;
        PIPELINE_STATE_FAILED|PIPELINE_STATE_CANCELLED|PIPELINE_STATE_PAUSED) echo "See $evidence/job.json"; exit 1 ;;
    esac
    sleep 30
done
gcloud storage cp "$prefix/splits/split_manifest.json" "$prefix/trained/model/ranker.json" "$prefix/evaluation_report.json" "$evidence/"
echo "Evidence: $evidence"
echo "Model for API deployment: $prefix/trained/model/ranker.json"
