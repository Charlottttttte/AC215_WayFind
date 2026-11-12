# Cloud Run deployment

On November 5 the MS2 course search API passed a live search on two Cloud Run revisions. See the [verified run](../../docs/ms3/cloud-run.md).

## Defaults

| Setting | Value |
|---|---|
| Region | `us-central1` |
| Image repository / service | `wayfind` / `wayfind-api` |
| Storage bucket | `${PROJECT_ID}-wayfind` |
| Runtime | 1 CPU, 2 GiB, concurrency 4 |
| Scaling | 0 minimum, 1 maximum revision instance |
| Access | Authenticated; no public access granted |
| Data | Only `data/scraped_sheet1.csv` |

Override `REGION`, `REPOSITORY`, `BUCKET`, or `SERVICE` consistently if needed.
Scaling limits are not spending caps: builds, storage and requests can cost money.

## Design

The root-context Dockerfile validates the existing snapshot using the collector,
installs the frozen dependency lock, and builds the real MiniLM/Chroma index at
image-build time. The image contains course data, the MiniLM cache and the index.
Each instance has its own disposable copy; Chroma's directory is writable by
the non-root application user. There is no external database or Compose volume.

Startup checks the index against the dataset hash, embedding identity and chunk
settings. Missing/stale artifacts fail startup rather than rebuilding silently.
The HTTP `/health` startup probe waits for the API. Original Compose behavior
is unchanged. API search logs now include dataset version, query length, course
IDs and latency without logging full query text.

Images are deployed by immutable digest. Source checksums and the dataset hash
identify inputs. Base-image/build-tool tags are versioned but not digest-pinned;
independent builds are not claimed byte-for-byte identical. Reusing the recorded
image digest uses exactly the original image.

## Execution and IAM

In Google Cloud Shell, from the repo root:

```bash
export PROJECT_ID='your-actual-project-id'
bash src/deployment/bootstrap.sh
bash src/deployment/deploy.sh
```

The project must exist with billing linked. Scripts do not create projects,
change billing, create keys or modify gcloud's default project. Bootstrap enables
APIs and creates resources if absent. The active operator needs resource-creation
and IAM permissions, plus permission to act as the build/API service accounts.
A new personal project's creator normally has this via Owner; organization
policies can restrict it. Do not give everyone Owner just to call the API.

`wayfind-build` receives repository Writer, bucket Object Viewer and project
Logs Writer. `wayfind-api` needs no extra roles: all its artifacts are packaged.
`wayfind-pipeline` receives Vertex AI User, bucket Object Admin and repository
Reader for later integration. No pipeline exists yet. Enabling services also
creates normal Google-managed service agents. IAM can take time to propagate.

Deployment uploads an allowlisted tree, saves build/source/image/configuration
and smoke evidence in `docs/ms3/runs/<timestamp>-<random>/`, and fails on errors.
The smoke check requires real MiniLM, nonempty results, source links, matching
versions, and 422 rejection of blank input. It is not a relevance evaluation or
proof of reranker invocation. Log export may initially be empty due to delay.

## Reviewer access and repeat smoke check

```bash
URL="$(gcloud run services describe wayfind-api --project="$PROJECT_ID" --region=us-central1 --format='value(status.url)')"
python3 src/deployment/smoke_test.py --url "$URL" --authenticated --output docs/ms3/recheck.json
```

After confirming a staff Google account, grant only service invocation:

```bash
gcloud run services add-iam-policy-binding wayfind-api \
  --project="$PROJECT_ID" --region=us-central1 \
  --member='user:STAFF_GOOGLE_ACCOUNT_EMAIL' --role=roles/run.invoker
```

The reviewer signs into gcloud as that account and runs the smoke script with
the supplied URL. A normal browser visit does not supply the required identity
token. If reviewers need logs, grant `roles/logging.viewer` separately at project
level; it permits reading project logs, not only this service's logs. Organization
policies may restrict external accounts. No staff access has been granted here.

## Logs and fresh-revision check

```bash
gcloud logging read 'resource.type=cloud_run_revision AND resource.labels.service_name=wayfind-api' \
  --project="$PROJECT_ID" --freshness=1h --limit=100 --format=json
```

Match request time, dataset version and result IDs to the retained response;
the packaged manifest identifies the index. Platform HTTP logs complement the
application logs. No dashboard, alerts or uptime monitoring are configured.

To test a fresh revision using the same image, take the immutable reference from
a successful run's `image.txt`:

```bash
IMAGE='REGION-docker.pkg.dev/PROJECT/wayfind/backend@sha256:ACTUAL_DIGEST'
gcloud run deploy wayfind-api --image="$IMAGE" --project="$PROJECT_ID" \
  --region=us-central1 --update-env-vars="WAYFIND_RESTART_CHECK=$(date -u +%s)"
python3 src/deployment/smoke_test.py --url "$URL" --authenticated --output docs/ms3/restart-check.json
```

Retain that revision's logs and response. This checks fresh startup, not every
possible platform restart scenario.

## Local verification

```bash
cd src/api-service
uv sync --frozen
uv run pytest -q
cd ../..
docker build -f src/deployment/Dockerfile -t wayfind-ms3-smoke .
docker run --rm -p 127.0.0.1:8080:8080 wayfind-ms3-smoke
# Another terminal:
python3 src/deployment/smoke_test.py --url http://127.0.0.1:8080
```

## Reference documentation

- https://docs.cloud.google.com/run/docs/configuring/services/containers
- https://docs.cloud.google.com/run/docs/configuring/healthchecks
- https://docs.cloud.google.com/build/docs/securing-builds/configure-user-specified-service-accounts
- https://docs.cloud.google.com/sdk/gcloud/reference/builds/submit
- https://docs.cloud.google.com/sdk/gcloud/reference/run/deploy
