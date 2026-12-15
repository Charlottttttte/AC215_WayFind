# WayFind deployment guide (MS5)

Students can open the [temporary public demo](http://34.66.36.194/) or
[run locally](../README.md#start-the-local-application) without cloud access.
The public load balancer exposes the web frontend. Its same-origin proxy calls
the internal FastAPI service. Use generic examples on HTTP; see
[known limitations](../docs/ms5/known-limitations.md).

## Verify the running app

From Bash, use the current web address (the IP may change after reprovisioning).
For local Compose, substitute `http://127.0.0.1:8080`.

```bash
APP=http://34.66.36.194
curl -fsS "$APP/healthz"
curl -fsS "$APP/readyz"
curl -fsS "$APP/api/status"
curl -fsS "$APP/api/search" -H 'Content-Type: application/json' \
  -d '{"query":"financial econometrics and time series","top_k":5}'
```

Expect HTTP 200, a ready ranker and nonempty course results. Health only
checks the frontend. If readiness fails, check API startup and connectivity.
Compare the model version, artifact SHA-256 and dataset version with the
intended release. In a browser, open a course source and save a course.
See [release evidence](../docs/ms5/validation.md).

## Routine releases to the existing cluster

1. Review the change in a pull request. For model changes follow the
   [retraining and promotion guide](../docs/ms5/ml-workflow.md). Do not
   substitute an unvalidated training output for the committed ranker.
2. After merge, inspect **WayFind MS4** in GitHub Actions. Despite the name,
   [this workflow](../.github/workflows/ms4.yml) deploys MS5 on pushes to
   `main` only. Seven test jobs and the committed-model gate must pass.
   PRs and manual workflow runs do not deploy.
3. The job builds both images, authenticates through Google Workload Identity
   Federation as the configured CD service account and publishes to Artifact
   Registry. [release.sh](release.sh) skips superseded commits and updates
   the existing `api` and `web` deployments by digest in namespace `wayfind`.
4. Check both **Deploy WayFind to GKE** and **Verify the deployed application**.
   The release script attempts to restore previous images on rollout or smoke
   test failure. A later browser job failure does not trigger that rollback.
   Inspect the failing job, compare live identity and rerun the checks above.

## Initial provisioning or manual recovery

Use an authorized Google Cloud Shell from the repository root. This is a
project-specific setup: project `ac215-508223`, region `us-central1`, Autopilot
cluster `wayfind-ms5`. It reuses the `wayfind-build` service account,
`ac215-508223-wayfind` bucket and `wayfind` registry repository. Nodes need
image read access. Automatic releases also require the workflow identity
binding and permissions to publish images and update the existing cluster.

Use a clean, reviewed commit. Manual commands bypass Actions dependencies;
check CI and run the model gate first. Run each command separately and stop
on failure. Cloud resources incur costs. Keep the same commit through deploy.

```bash
bash ms5/wayfind.sh check
python3 src/model-training/wayfind_training/deploy_gate.py
bash ms5/wayfind.sh build
bash ms5/wayfind.sh cluster
bash ms5/wayfind.sh deploy
```

The deploy step tests a live search. Verify the reported URL from another
device and update links and QR codes if the address changed. Use
`bash ms5/wayfind.sh diagnose` for pod, service and event details or
`bash ms5/wayfind.sh verify` to repeat the live check. These scripts can
refresh files under `docs/ms5/showcase/`; review changes before committing.

### If the model gate reports a hash mismatch on Windows

The gate compares exact bytes. Check `git ls-files --eol` for the reported
files. If Git stores LF but the working copy uses CRLF, repeat the check
in Cloud Shell or a fresh checkout that preserves LF:

```bash
git clone -c core.autocrlf=false https://github.com/Charlottttttte/AC215_WayFind.git wayfind-lf
cd wayfind-lf
python3 src/model-training/wayfind_training/deploy_gate.py
```

Compare the same commit in both checkouts. If the mismatch persists, stop
and investigate the artifact, catalog and thresholds before deploying.

## Reproduce manual API scaling

With the same cloud access, check [one ready replica](../docs/ms5/showcase/before.txt),
run `bash ms5/wayfind.sh up` and verify [three](../docs/ms5/showcase/scaled.txt).
Run `bash ms5/wayfind.sh down` to [restore one](../docs/ms5/showcase/restored.txt).
Both commands check search. Here `down` leaves the website running.

## After the team retires the demo

Only for the dedicated cluster created here. Check for other workloads with `KUBECONFIG="$HOME/.wayfind-ms5-kubeconfig" kubectl get deployments -A`. Once the team no longer needs the link and you have verified no other workloads depend on the cluster, remove the web Service with `KUBECONFIG="$HOME/.wayfind-ms5-kubeconfig" kubectl -n wayfind delete service web`. Wait for load balancer cleanup. Then run `gcloud container clusters delete wayfind-ms5 --region=us-central1 --project=ac215-508223` and review the confirmation. Check the console for remaining charges, including image and build storage. Keep shared repositories, buckets and service accounts intact.
