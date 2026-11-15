#!/usr/bin/env bash
set -euo pipefail
git -C /tmp config --global --add safe.directory /workspace
case "${1:-}" in
  --compile-only) shift; exec python /opt/workflow/compile_only.py "$@" ;;
  --submit) shift; exec bash /workspace/src/ml-workflow/run-container.sh --submit "$@" ;;
  "") exec bash ;;
  *) exec "$@" ;;
esac
