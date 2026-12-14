#!/usr/bin/env bash
set -euo pipefail
[[ "$GITHUB_EVENT_NAME" == push && "$GITHUB_REF" == refs/heads/main ]]
current(){ gh api "repos/$GITHUB_REPOSITORY/commits/main" --jq .sha; }
latest=$(current)
if [[ $latest != "$GITHUB_SHA" ]]; then echo "Superseded by $latest. No rollout."; exit 0; fi
gcloud auth configure-docker "$REGISTRY" --quiet
declare -A old next
for app in api web; do
  image="$BASE/ms5-$app:$GITHUB_SHA"
  docker push "$image"
  digest=$(gcloud artifacts docker images describe "$image" --project=ac215-508223 --format='value(image_summary.digest)')
  [[ $digest =~ ^sha256:[0-9a-f]{64}$ ]]
  next[$app]="$BASE/ms5-$app@$digest"
done
gcloud container clusters get-credentials wayfind-ms5 --region=us-central1 --project=ac215-508223
k(){ kubectl -n wayfind "$@"; }
image_of(){ k get deployment "$1" -o jsonpath='{.spec.template.spec.containers[0].image}'; }
for app in api web; do
  old[$app]=$(image_of "$app")
  [[ -n ${old[$app]} ]]
done
ip=$(k get service web -o jsonpath='{.status.loadBalancer.ingress[0].ip}')
[[ $ip =~ ^[0-9]+\.[0-9]+\.[0-9]+\.[0-9]+$ ]]
latest=$(current)
if [[ $latest != "$GITHUB_SHA" ]]; then echo "Superseded by $latest. No rollout."; exit 0; fi
updated=()
rollback(){
  status=$?
  trap - EXIT
  if ((status != 0)); then
    echo "::error::Rollout failed. Attempting to restore prior images."
    set +e
    for app in "${updated[@]}"; do
      if [[ $(image_of "$app") == "${next[$app]}" ]]; then
        k set image "deployment/$app" "$app=${old[$app]}" || echo "::error::Restore $app manually"
      fi
    done
  fi
  exit "$status"
}
trap rollback EXIT
for app in api web; do
  updated+=("$app")
  k set image "deployment/$app" "$app=${next[$app]}"
  ready=no
  for i in {1..90}; do
    if k get deployment "$app" -o json | python3 -c '
import json,sys
d=json.load(sys.stdin)
s=d["status"]
n=d["spec"]["replicas"]
sys.exit(0 if n>0 and s.get("observedGeneration",0)>=d["metadata"]["generation"] and all(s.get(key,0)==n for key in ("replicas","updatedReplicas","availableReplicas","readyReplicas")) and d["spec"]["template"]["spec"]["containers"][0]["image"]==sys.argv[1] else 1)' "${next[$app]}"; then
      ready=yes
      break
    fi
    sleep 8
  done
  [[ $ready == yes ]]
done
curl -fsS --retry 3 --retry-all-errors --max-time 20 "http://$ip/" -o /dev/null
curl -fsS --retry 3 --retry-all-errors --max-time 30 -H 'Content-Type: application/json' \
  -d '{"query":"machine learning and statistical inference","top_k":3}' "http://$ip/api/search" -o "$RUNNER_TEMP/wayfind-result.json"
python3 - "$RUNNER_TEMP/wayfind-result.json" <<'PY'
import sys,json
x=json.load(open(sys.argv[1]))
if not x.get("results") or x.get("ranking_mode")!="reranked":
    sys.exit("No live ranked results")
print("LIVE SEARCH PASSED", x.get("model_version"))
PY
trap - EXIT
echo "Deployed $GITHUB_SHA to http://$ip" | tee -a "$GITHUB_STEP_SUMMARY"
printf 'app_url=http://%s\n' "$ip" >> "$GITHUB_OUTPUT"
