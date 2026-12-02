#!/bin/sh
set -eu
umask 077
for argument in "$@"; do
    if [ "$argument" = --headed ]; then
        export REDDIT_HEADLESS=false
    fi
done
if [ "${1:-}" = python ]; then
    case "${2:-}" in
        main.py|scheduler.py) python /app/containerCheck.py ;;
    esac
fi
case "${REDDIT_HEADLESS:-true}" in
    false|False|FALSE|0|no|No|NO)
        exec xvfb-run -a --server-args="-screen 0 1280x720x24 -nolisten tcp" "$@"
        ;;
esac
exec "$@"
