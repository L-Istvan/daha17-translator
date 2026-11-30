#!/bin/sh
# A VPS-en, a projekt gyökeréből futtatandó; titkos értéket nem ír ki.
set -eu
if [ "$(stat -c '%a:%u' .env)" != "600:$(id -u)" ] || [ -L .env ] || [ ! -f .env ]; then
    echo 'A .env legyen saját tulajdonú, normál fájl, 600 jogosultsággal.' >&2
    exit 1
fi
case $(docker info --format '{{json .SecurityOptions}}') in
    *'"name=rootless"'*) ;;
    *) echo 'Rootless Docker Engine szükséges.' >&2; exit 1 ;;
esac
docker compose config --quiet
docker compose run --rm daha17 python /app/containerCheck.py
