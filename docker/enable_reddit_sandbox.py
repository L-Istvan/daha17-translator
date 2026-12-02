"""Explicit Chromium sandbox a telepített Reddit-csomaghoz az image-ben."""
from pathlib import Path
import reddit_poster

path = Path(reddit_poster.__file__).parent / 'poster.py'
source = path.read_text()
for original in ('playwright.chromium.launch(headless=headless)',
                 'playwright.chromium.launch(headless=False)'):
    if source.count(original) != 1:
        raise RuntimeError('Nem a várt reddit-poster böngészőindítás; a sandbox patch felülvizsgálandó.')
    source = source.replace(original, original[:-1] + ', chromium_sandbox=True, channel="chromium")')
path.write_text(source)
