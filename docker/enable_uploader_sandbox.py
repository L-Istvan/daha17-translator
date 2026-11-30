"""Szűk, ellenőrzött buildpatch a rögzített upstream feltöltőhöz.

A csomag még nem kínál sandbox-paramétert. Minden Chromium-indítást
explicit sandboxosra állítunk; eltérő upstream kódnál a build leáll.
"""
from pathlib import Path
import videa_uploader

root = Path(videa_uploader.__file__).parent
for filename, original in (
    ('upload.py', 'playwright.chromium.launch(headless=headless)'),
    ('session.py', 'playwright.chromium.launch(headless=False)'),
):
    path = root / filename
    source = path.read_text()
    if source.count(original) != 1:
        raise RuntimeError(f'Nem a várt upstream böngészőindítás: {filename}')
    path.write_text(source.replace(original, original[:-1] + ', chromium_sandbox=True, channel="chromium")'))
