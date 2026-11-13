#!/usr/bin/env bash
set -euo pipefail
component_dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
cd "$component_dir/.."
compose=(docker compose -f docker-compose.yml -f compose.dev.yaml)
if [ "$#" -eq 0 ]; then set -- /bin/sh; fi
"${compose[@]}" build frontend-app
exec "${compose[@]}" run --rm --no-deps frontend-app "$@"
