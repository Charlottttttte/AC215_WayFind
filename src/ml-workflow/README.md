# ML workflow tooling

**MS5: automated retraining with a validation gate.** `retrain.sh` runs preprocess -> train ->
cross-validate -> validate [-> promote] in the project's containers, locally or in the
`ML pipeline` GitHub workflow. Only models that pass the thresholds are promoted. See
[docs/ms5/ml-workflow.md](../../docs/ms5/ml-workflow.md).

## Containerized MS3 Vertex AI workflow tooling

This directory now provides a Docker tool environment for compiling and submitting
our existing preprocessing -> training -> evaluation pipeline. It does not run
training locally or deploy the API. Python dependencies are locked in uv.lock;
KFP remains 2.18.0. The Docker image uses versioned gcloud and uv base tags.

## Offline verification (PowerShell, from repository root)

Start Docker Desktop with its Linux engine. No GCP login is needed for these steps:

```powershell
docker build -t wayfind-workflow-tools:local src/ml-workflow
docker run --rm wayfind-workflow-tools:local gcloud version
docker run --rm --network none --mount "type=bind,source=$($PWD.Path),target=/workspace" wayfind-workflow-tools:local --compile-only
Get-Content artifacts/workflow-compile/request.json
```

The output contains three tasks, with train depending on preprocess and evaluate
on train. It contains placeholder images and identity and MUST NOT be submitted.
The network-disabled run demonstrates that compilation makes no cloud calls.
Output is written under ignored artifacts/, never into the model artifact folder.

Without Docker, verify the same compiler using local uv/Python:

```powershell
uv sync --frozen --project src/ml-workflow
uv run --frozen --project src/ml-workflow python src/ml-workflow/compile_only.py
uv run --frozen --project src/ml-workflow pytest -c src/ml-workflow/pyproject.toml src/ml-workflow/tests -q
```

## Linux / WSL / Cloud Shell Docker wrapper

```bash
bash src/ml-workflow/docker-shell.sh --compile-only
bash src/ml-workflow/docker-shell.sh
```

The shell wrapper builds the image and mounts the repository. For shell/submission
mode it mounts Git metadata read-only with explicit GIT_DIR/GIT_COMMON_DIR so linked
worktrees work as well as normal clones. It uses a dedicated host gcloud directory
(default ~/.config/wayfind-workflow-gcloud; override WORKFLOW_GCLOUD_CONFIG), not
credentials baked into an image. No Docker socket is mounted: image builds use
Cloud Build. Use the native PowerShell commands above for Windows offline checks;
the wrapper is intended for a Linux filesystem/environment, not Git Bash paths.

In the tool shell, authenticate with your own authorized team identity:

```bash
gcloud auth login --no-launch-browser
gcloud config set project ac215-508223
gcloud auth list
exit
```

This stores credentials in the dedicated host directory. Do not commit that
directory. Existing project service accounts/permissions must already be configured.

## Submit a real run (billable)

Commit workflow changes first: submission stages committed HEAD, not working-tree
edits. Check the account/project before submission. Then:

```bash
bash src/ml-workflow/docker-shell.sh --submit
```

PROJECT_ID, REGION, BUCKET and REPOSITORY overrides are forwarded by the wrapper.
Submission retains the existing GCS inputs, Cloud Build, digest-pinned step images,
Vertex submission, polling and evidence collection. It uses the Python environment
already installed in the tool image; a committed lock mismatch requires rebuilding.
No container runtime pip installation is performed. The launcher only trains and
evaluates: it does not replace the API's pinned model or redeploy Cloud Run.

The original Cloud Shell entrypoint remains byte-for-byte unchanged from main:

```bash
bash src/ml-workflow/run.sh
```

It retains the original temporary virtualenv and pinned KFP installation; uv is
not a new requirement for this existing path. The optional Docker submit path uses
`run-container.sh` and its baked, locked environment. Local offline compilation:
`uv run --frozen --project src/ml-workflow python src/ml-workflow/compile_only.py`.
The optional container submission path still needs cloud verification.

## Validation status for this change

Local Docker verification completed on November 14, 2026: image build, gcloud
version check, Python/KFP imports, and network-disabled compilation from a Windows
worktree all passed. The generated request has the expected three-stage dependency
chain and disabled caching. See [docker-verification.json](docker-verification.json).
The entrypoint configures Git from /tmp so offline compilation never tries to
resolve a host-specific worktree .git pointer. Mounted authentication, Linux wrapper
Git mounts and a real container-based Vertex submission remain unverified.
Historical cloud evidence does not validate those new submission paths.

# Existing pipeline behavior and cloud evidence

From a Git checkout containing the expanded catalog, v0.2 labels and PR #28, run the following in an authenticated Google Cloud Shell:

```bash
bash src/ml-workflow/run.sh
```

The defaults are project `ac215-508223`, region `us-central1`, bucket `ac215-508223-wayfind`, and Artifact Registry repository `wayfind`. The command uses the existing `wayfind-build` and `wayfind-pipeline` service accounts from the cloud deployment setup. The caller needs to submit builds and pipelines, act as the corresponding service accounts, and read and write the run's bucket objects. Each invocation creates two image builds and a new billable Vertex AI Pipeline run.

The launcher stages committed files from HEAD. It snapshots `data/ms3-labels-v0.2/labels.csv` and `data/ms4-course-dataset/catalog.csv` under a unique run ID, pins both images by digest, and runs John's label preprocessing, Shravya's training, and her held-out evaluation in order. Training uses its default offline W&B tracking when no key is configured.

The launcher prints the Vertex run link. If Cloud Shell disconnects after submission, open the link to check the existing run. In the bucket, open `pipeline-runs/<job>/`. The split manifest is under `splits/`, the trained model is `trained/model/ranker.json`, and the independent test report is `evaluation_report.json`. The run ID ends in a short Git commit and random suffix. The launcher saves the full job record, compiled definition, request, model, manifest, and evaluation report locally under `docs/ms3/pipeline/runs/<job>/` on success. API deployment is a separate step.
