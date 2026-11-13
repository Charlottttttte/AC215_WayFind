#!/usr/bin/env bash
set -euo pipefail
component_dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
cd "$component_dir/.."
if [ "$#" -eq 0 ]; then set -- /bin/sh; fi
docker compose build data-processor
exec docker compose run --rm --no-deps data-processor "$@"
