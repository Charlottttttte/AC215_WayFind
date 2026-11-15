#!/usr/bin/env bash
# Linux/WSL/Cloud Shell wrapper, including linked Git worktrees.
set -euo pipefail
root=$(git -C "$(dirname "$0")" rev-parse --show-toplevel)
image=${WORKFLOW_IMAGE:-wayfind-workflow-tools:local}
docker build -t "$image" "$root/src/ml-workflow"
args=(--rm --mount "type=bind,source=$root,target=/workspace" --workdir /workspace)
if [[ -t 0 && -t 1 ]]; then args+=(-it); fi
if [[ "${1:-}" != --compile-only ]]; then
  common=$(git -C "$root" rev-parse --path-format=absolute --git-common-dir)
  metadata=$(git -C "$root" rev-parse --absolute-git-dir)
  args+=(--mount "type=bind,source=$common,target=/git-common,readonly"
         --mount "type=bind,source=$metadata,target=/git-worktree,readonly"
         -e GIT_COMMON_DIR=/git-common -e GIT_DIR=/git-worktree -e GIT_WORK_TREE=/workspace)
  config=${WORKFLOW_GCLOUD_CONFIG:-$HOME/.config/wayfind-workflow-gcloud}
  mkdir -p "$config"
  args+=(--mount "type=bind,source=$config,target=/gcloud" -e CLOUDSDK_CONFIG=/gcloud)
fi
for name in PROJECT_ID REGION BUCKET REPOSITORY; do
  if [[ -v $name ]]; then args+=(-e "$name"); fi
done
exec docker run "${args[@]}" "$image" "$@"
