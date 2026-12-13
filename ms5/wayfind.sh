#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
P=ac215-508223
R=us-central1
C=wayfind-ms5
N=wayfind
D=docs/ms5/showcase
BASE=$R-docker.pkg.dev/$P/wayfind
TAG=$(git rev-parse --short=12 HEAD)
mkdir -p "$D"
gc(){ gcloud "$@" --project="$P"; }
connect(){
  export KUBECONFIG="$HOME/.wayfind-ms5-kubeconfig"
  gc container clusters get-credentials "$C" --region="$R"
}
k(){ kubectl -n "$N" "$@"; }
check(){
  echo "Project $P, region $R, cluster $C, Git revision $TAG"
  gcloud auth list --filter=status:ACTIVE --format='value(account)'
  gc projects describe "$P" --format='value(projectId)'
  gc artifacts repositories describe wayfind --location="$R" --format='value(name)'
  gc storage buckets describe "gs://$P-wayfind" --format='value(name)'
  gc iam service-accounts describe "wayfind-build@$P.iam.gserviceaccount.com" --format='value(email)'
  for file in src/deployment/Dockerfile src/frontend-app/server.py src/model-deploy/artifacts/ranker.json data/ms4-course-dataset/catalog.csv; do
    git cat-file -e "HEAD:$file"
  done
  echo "Inputs found. Build, cluster and public IP permissions still need to be tested."
}
build(){
  STAGE=$(mktemp -d)
  trap 'rm -rf "$STAGE"' EXIT
  git archive HEAD src/api-service/{pyproject.toml,uv.lock,wayfind_retrieval} src/data-collector/scripts/prepare_snapshot.py src/deployment/Dockerfile data/ms4-course-dataset/catalog.csv src/model-deploy/artifacts/ranker.json src/frontend-app/{Dockerfile,pyproject.toml,uv.lock,server.py,index.html,src} | tar -x -C "$STAGE"
  cat > "$STAGE/build.yaml" <<YAML
steps:
- name: gcr.io/cloud-builders/docker
  args: ['build','-t','$BASE/ms5-api:$TAG','-f','src/deployment/Dockerfile','.']
- name: gcr.io/cloud-builders/docker
  args: ['build','-t','$BASE/ms5-web:$TAG','src/frontend-app']
images: ['$BASE/ms5-api:$TAG','$BASE/ms5-web:$TAG']
options:
  logging: CLOUD_LOGGING_ONLY
timeout: 2400s
YAML
  gc builds submit "$STAGE" --region="$R" --config="$STAGE/build.yaml" \
    --service-account="projects/$P/serviceAccounts/wayfind-build@$P.iam.gserviceaccount.com" \
    --gcs-source-staging-dir="gs://$P-wayfind/build-source" --suppress-logs --format='value(id)' | tee "$D/build-id.txt"
  echo "Build complete for $TAG"
}
cluster(){
  gc services enable container.googleapis.com
  names=$(gc container clusters list --region="$R" --format='value(name)')
  if ! grep -Fxq "$C" <<<"$names"; then
    gc container clusters create-auto "$C" --region="$R" --labels=purpose=wayfind-ms5
  else
    [[ "$(gc container clusters describe "$C" --region="$R" --format='value(resourceLabels.purpose)')" == wayfind-ms5 ]] || { echo "Unrecognized existing cluster. Stop."; exit 1; }
  fi
  connect
  kubectl create namespace "$N" --dry-run=client -o yaml | kubectl apply -f -
  echo "Cluster ready"
}
digest(){
  local value
  value=$(gc artifacts docker images describe "$BASE/ms5-$1:$TAG" --format='value(image_summary.digest)')
  [[ $value =~ ^sha256:[a-f0-9]{64}$ ]] || return 1
  echo "$BASE/ms5-$1@$value"
}
deploy(){
  connect
  kubectl get namespace "$N"
  api=$(digest api)
  web=$(digest web)
  python3 ms5/render.py "$api" "$web" > "$D/resources.json"
  k apply -f "$D/resources.json"
  for name in api web; do k rollout status deployment/"$name" --timeout=15m; done
  git rev-parse HEAD > "$D/revision.txt"
}
verify(){
  for i in {1..90}; do
    ip=$(k get svc web -o jsonpath='{.status.loadBalancer.ingress[0].ip}')
    if [[ -n $ip ]] && curl -fsS --max-time 5 "http://$ip/" -o /dev/null 2>/dev/null; then
      echo "http://$ip" | tee "$D/url.txt"
      curl -fsS --max-time 30 --retry 3 --retry-all-errors -H 'Content-Type: application/json' \
        -d '{"query":"machine learning and statistical inference","top_k":3}' "http://$ip/api/search" -o "$D/search.json"
      python3 - "$D/search.json" <<'PY'
import json,sys
x=json.load(open(sys.argv[1]))
if not x.get("results") or x.get("ranking_mode")!="reranked":
    sys.exit("Search failed or trained model missing")
print("LIVE SEARCH PASSED",x.get("model_version"))
for row in x["results"]: print(row["course_id"],row["title"])
PY
      return
    fi
    sleep 5
  done
  echo "No working public address yet. Run diagnose."; return 1
}
snap(){
  { date -u; k get deployments; k get pods; k get svc; } | tee "$D/$1.txt"
}
scale(){
  echo "kubectl -n wayfind scale deployment/api --replicas=$1" | tee "$D/$2-command.txt"
  k scale deployment/api --replicas="$1"
  k rollout status deployment/api --timeout=15m
  for i in {1..60}; do
    count=$(k get pods -l app=api -o name | wc -l)
    if [[ $count == "$1" ]]; then snap "$2"; return; fi
    sleep 3
  done
  echo "Pod count has not settled yet"; return 1
}
case "${1:-}" in
 check) check ;;
 build) build ;;
 cluster) cluster ;;
 deploy) deploy; verify; snap before ;;
 verify) connect; verify; snap current ;;
 up) connect; scale 3 scaled; verify ;;
 down) connect; scale 1 restored; verify ;;
 diagnose) connect; k get pods,svc; k get events --sort-by=.metadata.creationTimestamp | tail -25 ;;
 *) echo "Choose check, build, cluster, deploy, verify, up, down or diagnose"; exit 2 ;;
esac
