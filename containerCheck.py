"""Offline konténerellenőrzés: jogosultságok és tényleges Chromium sandbox.

Nem hív API-t, nem nyit külső weboldalt és nem ír ki titkos értéket.
"""
import os
from pathlib import Path
import re
import stat
import subprocess
import sys
import tempfile
from importlib.metadata import distribution, version
import json

from playwright.sync_api import sync_playwright


def private_path(path, mode, *, directory=False):
    info = path.lstat()
    expected_type = stat.S_ISDIR if directory else stat.S_ISREG
    if not expected_type(info.st_mode) or info.st_uid != os.getuid() or stat.S_IMODE(info.st_mode) != mode:
        raise RuntimeError(f'Hibás tulajdonos/típus/jogosultság: {path}; elvárt mód: {mode:o}')


def check():
    if (os.getuid(), os.getgid()) != (1000, 1000):
        raise RuntimeError('A konténernek UID/GID 1000:1000 felhasználóval kell futnia.')
    status = dict(line.split(':', 1) for line in Path('/proc/self/status').read_text().splitlines() if ':' in line)
    if int(status['CapEff'].strip(), 16) or status['NoNewPrivs'].strip() != '1' or status['Seccomp'].strip() != '2':
        raise RuntimeError('Hiányzó capability/no-new-privileges/seccomp korlátozás.')
    for directory in (Path('/data'), Path('/session')):
        private_path(directory, 0o700, directory=True)
        with tempfile.TemporaryFile(dir=directory):
            pass
    session = Path('/session/session.json')
    if session.exists() or session.is_symlink():
        private_path(session, 0o600)
    elif not (os.environ.get('VIDEA_EMAIL') and os.environ.get('VIDEA_PASSWORD')):
        raise RuntimeError('Nincs session/session.json vagy Videa belépési adat.')
    reddit_session = Path('/session/reddit-session.json')
    if reddit_session.exists() or reddit_session.is_symlink():
        private_path(reddit_session, 0o600)
    subprocess.run([sys.executable, '-m', 'pip', 'check'], check=True)
    for requirement in Path('/app/requirements.lock').read_text().splitlines():
        if '==' in requirement and not requirement.startswith('#'):
            package, expected = requirement.split('==', 1)
            actual = version(package)
            if actual != expected:
                raise RuntimeError(f'Eltérő csomagverzió: {package}')
            print(f'{package}=={actual}', flush=True)
    for package in ('videa-uploader', 'reddit-poster'):
        installed = distribution(package)
        origin = json.loads(installed.read_text('direct_url.json') or '{}')
        expected_commit = next(line.rsplit('@', 1)[1] for line in Path('/app/requirements.lock').read_text().splitlines()
                               if line.startswith(package + ' @ '))
        if origin.get('vcs_info', {}).get('commit_id') != expected_commit:
            raise RuntimeError(f'A {package} nem a rögzített Git-commitból származik.')
        print(f'{package} commit: {expected_commit}', flush=True)
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=True, chromium_sandbox=True, channel="chromium",
                                             args=["--enable-automation"])
        try:
            page = browser.new_page()
            page.goto('chrome://sandbox')
            report = ' '.join(page.locator('body').inner_text().split())
            print('Chromium sandbox:', report, flush=True)
            if not re.search(r'(?:namespace sandbox|pid namespaces)\s+yes', report, re.I):
                raise RuntimeError('A Chromium namespace sandboxja nem igazolható.')
            if not re.search(r'seccomp-bpf sandbox\s+yes', report, re.I):
                raise RuntimeError('A Chromium seccomp-BPF sandboxja nem aktív.')
            command = browser.new_browser_cdp_session().send('Browser.getBrowserCommandLine')['arguments']
            if '--no-sandbox' in command or '--disable-seccomp-filter-sandbox' in command:
                raise RuntimeError('Tiltott sandbox-kikapcsoló böngészőargumentum.')
            print(f'Chromium {browser.version}: sandbox OK', flush=True)
        finally:
            browser.close()


if __name__ == '__main__':
    try:
        check()
    except Exception as error:
        print(f'Konténerellenőrzés sikertelen: {error}\n'
              'A biztonsági beállítások változatlanok. Ne adj hozzá capability-t, '
              'ne kapcsold ki a sandboxot/seccompot; előbb vizsgáld meg a VPS korlátozásait.', file=sys.stderr)
        raise SystemExit(1)
