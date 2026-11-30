#!/bin/sh
set -eu
umask 077
if [ "${1:-}" = python ] && [ "${2:-}" = main.py ]; then
    python /app/containerCheck.py
fi
exec "$@"
