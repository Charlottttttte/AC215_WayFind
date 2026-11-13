#!/bin/sh
set -eu
if [ "${1:-frontend_server}" = frontend_server ]; then
    exec python server.py
fi
exec "$@"
