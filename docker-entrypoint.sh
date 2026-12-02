#!/bin/sh
set -eu
umask 077
for argument in "$@"; do
    if [ "$argument" = --headed ]; then
        export REDDIT_HEADLESS=false
    fi
done
if [ "${1:-}" = python ] && [ "${2:-}" = main.py ]; then
    python /app/containerCheck.py
fi
case "${REDDIT_HEADLESS:-true}" in
    false|False|FALSE|0|no|No|NO)
        exec xvfb-run -a --server-args="-screen 0 1280x720x24 -nolisten tcp" "$@"
        ;;
esac
exec "$@"
