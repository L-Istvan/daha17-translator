"""Török felirat közvetlen letöltése a CDN-ről."""

from pathlib import Path
import hashlib
import re
import sys

import requests
from rotatingLog import append_log
from subtitleTranslation import parse_subtitle


def prepare_source(content):
    """Csak érvényes SRT után álló egyetlen fájlvégi betűt hagy ki.

    A fordítói válaszok szigorú ellenőrzését nem módosítja. Hiányos időzített
    blokkot, közbenső hibát vagy önálló szövegsort nem próbál helyreállítani.
    """
    text = content.decode('utf-8-sig')
    try:
        parse_subtitle(text)
        return content, None
    except ValueError:
        parts = re.split(r'\n[ \t]*\n', text.replace('\r\n', '\n').replace('\r', '\n').strip())
        if len(parts) < 2 or len(parts[-1]) != 1 or not parts[-1].isalpha():
            raise
        cleaned = '\n\n'.join(parts[:-1]) + '\n'
        parse_subtitle(cleaned)
        return cleaned.encode('utf-8'), parts[-1]


def save_source(output, content, *, original=None, ignored=None):
    if original is not None:
        fingerprint = hashlib.sha256(original).hexdigest()[:12]
        backup = output.with_name(f'{output.name}.source-{fingerprint}.bak')
        if not backup.exists():
            backup.write_bytes(original)
            backup.chmod(0o600)
    temporary = output.with_suffix('.srt.part')
    temporary.write_bytes(content)
    temporary.replace(output)
    if ignored is not None:
        message = (f'FIGYELMEZTETÉS | Felirat automatikusan javítva: {output.name}; '
                   f'fájlvégi különálló {ignored!r} betű kihagyva. '
                   f'Az eredeti fájl megőrizve: {backup.name}')
        print(message, flush=True)
        append_log(output.parent / 'pipeline.log', message)


def download_subtitle(episode, directory, *, raise_errors=False):
    output = Path(directory).expanduser().resolve() / f"Daha17_{episode}_1080p.tr.srt"
    url = f"https://cdn.duhnet.tv/C13/2013kanald/dizi/daha17/doy{episode}.srt"
    try:
        if output.exists():
            original = output.read_bytes()
            content, ignored = prepare_source(original)
            if ignored is not None:
                save_source(output, content, original=original, ignored=ignored)
            print(f"A felirat már létezik, kihagyva: {output}")
            return output
        response = requests.get(url, timeout=30)
        response.raise_for_status()
        content, ignored = prepare_source(response.content)
        save_source(output, content, original=response.content if ignored is not None else None,
                    ignored=ignored)
    except KeyboardInterrupt:
        if raise_errors:
            raise
        raise SystemExit(130)
    except (requests.RequestException, OSError, ValueError) as error:
        if raise_errors:
            raise
        print(f"A felirat letöltése sikertelen: {error}", file=sys.stderr)
        return None
    print(f"Török felirat kész: {output}")
    return output
