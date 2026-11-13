#!/bin/sh
set -eu
if [ "${1:-api_server}" = api_server ]; then
    exec uvicorn api.service:app --host "${HOST:-0.0.0.0}" --port "${PORT:-8000}" --reload \
        --reload-dir api --reload-dir wayfind_retrieval
fi
exec "$@"
