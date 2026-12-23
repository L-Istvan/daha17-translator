"""Daha 17 epizód letöltése a Kanal D oldaláról, Dailymotion FHD forrásból.

A feldolgozás fő lépései:
1. Ellenőrzi a célmappát, majd lekéri az epizódoldalt és kiolvassa a rész számát.
   A target_episode minimum: az ennél újabb epizódot is elfogadja.
2. Háttérben futó Chromium böngészővel az epizód Kanal D-oldalán indítja el
   a beágyazott lejátszót, majd megkeresi és ellenőrzi az FHD HLS manifestet.
3. A yt-dlp letölti a videót, és FFmpeggel MP4-be csomagolja újrakódolás nélkül.
4. Elutasítja az üres fájlt, majd FFmpeggel végigdekódolja a videót és a hangot;
   csak sikeres ellenőrzés után jelzi késznek a letöltést.

A main.py a run() függvényt hívja exact_episode=True értékkel, és közösen
naplózza a hibákat. A run() a kész fájl útvonalát adja vissza, vagy None-t,
ha nincs megfelelő epizód; hiba esetén kivételt dob. A külön használható
dowloadEpisod() a hibákat kilépési kóddá alakítja.
Meglévő MP4-et nem ír felül. Telepítés és futtatás: README.md.
"""

import re
import shutil
import subprocess
import sys
from pathlib import Path
import time
from urllib.parse import urldefrag, urljoin, urlparse
import requests
from bs4 import BeautifulSoup
from playwright.sync_api import Error as PlaywrightError, TimeoutError as PlaywrightTimeoutError, sync_playwright

URL = "https://www.kanald.com.tr/daha-17/bolumler/daha-17-son-bolum"
TARGET_EPISODE = None  # Alapból az oldalról azonosított legújabb rész.
EPISODES_URL = "https://www.kanald.com.tr/daha-17/bolumler"


def find_episode_page(target_episode):
    """A kért részt az oldal tényleges epizódlinkjei közül választja ki."""
    response = requests.get(EPISODES_URL, timeout=20)
    response.raise_for_status()
    soup = BeautifulSoup(response.text, "html.parser")
    title = rf"Daha\s*17\s+{target_episode}\.\s*Bölüm\b"
    if target_episode == 1:
        title = rf"(?:{title}|Daha\s*17\s+İlk\s+Bölüm\b)"
    for link in soup.find_all("a", href=True):
        label = " ".join([link.get_text(" ", strip=True), link.get("title", ""),
                          link.get("aria-label", ""),
                          *(image.get("alt", "") for image in link.find_all("img"))])
        url = urljoin(EPISODES_URL, link["href"])
        parsed = urlparse(url)
        if (parsed.hostname in ("www.kanald.com.tr", "kanald.com.tr")
                and parsed.path.startswith("/daha-17/bolumler/") and re.search(title, label, re.I)):
            return url
    print(f"A(z) {target_episode}. rész nem található az epizódlistában.")
    return None


def check_episode(soup, target_episode=TARGET_EPISODE):
    title = soup.find("h1")

    if not title:
        print("Nem található az epizód címe.")
        return None

    text = title.get_text(" ", strip=True)
    match = re.search(r"Daha\s*17\s+(\d+)\.\s*Bölüm", text, re.I)

    if not match:
        print(f"Nem sikerült azonosítani az epizódot: {text}")
        return None

    episode = int(match.group(1))

    if target_episode is not None and episode < target_episode:
        print(f"Még nincs {target_episode}. rész. Legutóbbi: {episode}.")
        return None

    print(f"Elérhető a {episode}. rész!")
    return episode


def latest_episode(page_url=URL):
    """Nincs rögzített epizódszám vagy visszaesés egy régi fájlra."""
    response = requests.get(page_url, timeout=20)
    response.raise_for_status()
    episode = check_episode(BeautifulSoup(response.text, 'html.parser'), 1)
    if episode is None:
        raise RuntimeError('A legújabb rész száma nem azonosítható a Kanal D oldalán.')
    return episode


def is_fhd_manifest(url):
    parsed = urlparse(url)
    return (
        parsed.scheme == "https"
        and (parsed.hostname or "").endswith(".dmcdn.net")
        and "/h264_aac_fhd/" in parsed.path
        and parsed.path.endswith("/manifest.m3u8")
    )


def request_fhd_quality(page):
    """A lejátszó saját API-jával választ 1080p-t, ha már felkínálja.

    https://developers.dailymotion.com/reference/web-sdk-player-methods
    Az automatikus 720p lejátszás nem feltétlenül kér le FHD manifestet.
    """
    try:
        return page.evaluate("""async () => {
            if (typeof window.dailymotion?.getPlayer !== 'function') return false;
            let timer;
            let expired = false;
            try {
                return await Promise.race([
                    (async () => {
                        const player = await window.dailymotion.getPlayer();
                        const state = await player.getState();
                        const qualities = (state.videoQualitiesList || []).map(String);
                        if (expired || !qualities.includes('1080')) return false;
                        await player.setQuality('1080');
                        return true;
                    })(),
                    new Promise(resolve => {
                        timer = setTimeout(() => { expired = true; resolve(false); }, 1500);
                    })
                ]);
            } catch (_) {
                return false;
            } finally {
                clearTimeout(timer);
            }
        }""") is True
    except PlaywrightError:
        # A SDK vagy a frame még betöltődhet; a keresési ciklus újrapróbálja.
        return False


def start_kanald_player(page):
    try:
        page.get_by_role("button", name="İzin ver", exact=True).click(timeout=10000)
    except PlaywrightTimeoutError:
        # Már elfogadott vagy meg nem jelenő hozzájárulási ablak.
        pass
    page.locator('.player-container[data-pq-type="Dailymotion"]').click(timeout=15000)


def find_manifest(soup, page_url=URL):
    container = soup.select_one('.player-container[data-pq-type="Dailymotion"]')
    if container is None or not container.get("data-id"):
        raise RuntimeError("Az epizód Dailymotion-lejátszója nem található.")

    candidates = []
    manifest_errors = set()

    def remember(url):
        url = urldefrag(url)[0]
        if is_fhd_manifest(url) and url not in candidates:
            candidates.append(url)

    def inspect_response(response):
        parsed = urlparse(response.url)
        host = parsed.hostname or ""
        if not response.ok:
            if (parsed.path.endswith(".m3u8")
                    and (host.endswith(".dmcdn.net") or host == "cdndirector.dailymotion.com")):
                manifest_errors.add((host, response.status))
            return
        remember(response.url)
        # Az FHD címet már a mesterlista is tartalmazza, akkor is,
        # ha az automatikus minőségválasztás kisebb felbontást indít.
        if response.ok and urlparse(response.url).path.endswith(".m3u8"):
            try:
                body = response.text()
            except PlaywrightError:
                return
            if body.lstrip("\ufeff \t\r\n").startswith("#EXTM3U"):
                for line in body.splitlines():
                    line = line.strip()
                    if line and not line.startswith("#"):
                        remember(urljoin(response.url, line))

    print(f"Dailymotion FHD manifest keresése a Kanal D oldalán: {page_url}", flush=True)
    with sync_playwright() as p:
        browser = p.chromium.launch(
            headless=True,
            chromium_sandbox=True,
            channel="chromium",
            args=["--autoplay-policy=no-user-gesture-required"],
        )
        try:
            # A HeadlessChrome azonosítóval a szolgáltató szűkebb
            # minőségi listát adhat. A böngésző továbbra is ablak nélkül fut.
            context = browser.new_context(user_agent=(
                "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
                f"(KHTML, like Gecko) Chrome/{browser.version} Safari/537.36"
            ))
            page = context.new_page()
            page.on("response", inspect_response)
            # A Kanal D hozza létre a beágyazást a saját sütijeivel és
            # lejátszóbeállításaival; nem nyitunk külön Dailymotion-oldalt.
            page.goto(page_url, wait_until="domcontentloaded", timeout=60000)
            if not candidates:
                start_kanald_player(page)
            deadline = time.monotonic() + 60
            quality_requested = False
            reload_at = None
            reloaded = False
            while not candidates and time.monotonic() < deadline:
                if not quality_requested and request_fhd_quality(page):
                    quality_requested = True
                    reload_at = time.monotonic() + 10
                    print("A beágyazott lejátszóban 1080p minőség kiválasztva.", flush=True)
                if candidates:
                    break
                if quality_requested and not reloaded and time.monotonic() >= reload_at:
                    # A lejátszó minőségválasztását ugyanabban a kontextusban
                    # őrizzük meg; frissítés után is csak FHD URL-t fogadunk el.
                    print("Az FHD manifest még nem érkezett meg; Kanal D-oldal frissítése egyszer.", flush=True)
                    page.reload(wait_until="domcontentloaded", timeout=15000)
                    reloaded = True
                    quality_requested = False
                    if not candidates:
                        start_kanald_player(page)
                page.wait_for_timeout(500)

            if not candidates:
                if manifest_errors:
                    failures = "; ".join(f"{host}: HTTP {status}" for host, status in sorted(manifest_errors))
                    raise RuntimeError(
                        f"A Kanal D beágyazott lejátszójának manifestkérése hibás: {failures}. "
                        "60 másodpercen belül nem érkezett FHD manifest; "
                        "az 1080p elérhetősége nem állapítható meg."
                    )
                raise RuntimeError(
                    "60 másodpercen belül nem érkezett Dailymotion FHD manifest "
                    "a Kanal D beágyazott lejátszójából. "
                    "Nem észlelhető /h264_aac_fhd/ cím; ez önmagában nem bizonyítja az 1080p hiányát."
                )

            url = candidates[0]
            manifest = context.request.get(url, timeout=30000)
            if not manifest.ok or not manifest.text().lstrip("\ufeff \t\r\n").startswith("#EXTM3U"):
                raise RuntimeError(f"Az FHD manifest nem érhető el (HTTP {manifest.status}).")
            print("\nDailymotion FHD manifest URL:")
            print(url)
            return url
        finally:
            browser.close()


def validate_download_directory(directory):
    path = Path(directory).expanduser().resolve()
    if not path.exists():
        raise ValueError(f"A letöltési mappa nem létezik: {path}")
    if not path.is_dir():
        raise ValueError(f"A letöltési hely nem mappa: {path}")
    return path


def download_episode(manifest_url, episode, directory, *, safe=True):
    directory = validate_download_directory(directory)
    output = directory / f"Daha17_{episode}_1080p.mp4"
    if output.exists():
        print(f"A videó már létezik, letöltés kihagyva: {output}")
        return validate_video(output, safe=safe)
    executable = shutil.which("yt-dlp")
    if executable is None:
        raise RuntimeError("A yt-dlp nem található. Telepítés: pip install yt-dlp")
    if shutil.which("ffmpeg") is None:
        raise RuntimeError("Az MP4 elkészítéséhez telepíteni kell az FFmpeg programot.")

    print(f"Letöltés ide: {output}", flush=True)
    try:
        subprocess.run([
            executable,
            "-N", "4",
            "--abort-on-unavailable-fragments",
            "--remux-video", "mp4",
            "--no-overwrites",
            "-P", str(directory),
            "-o", f"Daha17_{episode}_1080p.%(ext)s",
            "--", manifest_url,
        ], check=True)
    except subprocess.CalledProcessError as error:
        raise RuntimeError(f"A yt-dlp letöltés sikertelen (kilépési kód: {error.returncode}).") from error
    return validate_video(output, safe=safe)


def validate_video(output, *, safe=True):
    """A meglévő videót sem töltjük újra, de hibás fájllal nem folytatjuk."""
    if not output.is_file():
        raise RuntimeError(f"A letöltés után nem található az MP4: {output}")
    if output.stat().st_size == 0:
        raise RuntimeError(f"A letöltött MP4 üres: {output}")
    if not safe:
        return output
    ffmpeg = shutil.which("ffmpeg")
    if ffmpeg is None:
        raise RuntimeError("A videó ellenőrzéséhez telepíteni kell az FFmpeg programot.")
    print("Az MP4 épségének ellenőrzése...", flush=True)
    try:
        subprocess.run([
            ffmpeg, "-nostdin", "-v", "error", "-xerror",
            "-i", str(output), "-map", "0:v:0", "-map", "0:a?",
            "-f", "null", "-",
        ], check=True, capture_output=True)
    except subprocess.CalledProcessError as error:
        raise RuntimeError(f"A letöltött MP4 sérült vagy nem olvasható: {output}") from error
    print(f"Letöltés kész: {output}")
    return output


def run(directory=".", target_episode=TARGET_EPISODE, page_url=None, *, exact_episode=False, safe=True):
    if target_episode is not None and (isinstance(target_episode, bool) or not isinstance(target_episode, int) or target_episode < 1):
        raise ValueError("Az epizódszám pozitív egész legyen.")
    directory = validate_download_directory(directory)
    if target_episode is None:
        page_url = page_url or URL
        target_episode = latest_episode(page_url)
    output = directory / f"Daha17_{target_episode}_1080p.mp4"
    if output.exists():
        print(f"A videó már létezik, letöltés kihagyva: {output}")
        return validate_video(output, safe=safe)
    if page_url is None:
        page_url = find_episode_page(target_episode) if exact_episode else URL
        if page_url is None:
            return None
    response = requests.get(page_url, timeout=20)
    response.raise_for_status()
    soup = BeautifulSoup(response.text, "html.parser")
    episode = check_episode(soup, target_episode)
    if episode is None:
        return None
    if exact_episode and episode != target_episode:
        raise RuntimeError(f"A kért {target_episode}. rész helyett a(z) {episode}. rész érhető el az oldalon.")
    manifest_url = find_manifest(soup, page_url)
    return download_episode(manifest_url, episode, directory, safe=safe)


def dowloadEpisod(*, directory=".", target_episode=TARGET_EPISODE, page_url=URL):
    try:
        return run(directory=directory, target_episode=target_episode, page_url=page_url)
    except KeyboardInterrupt:
        print("\nLetöltés megszakítva.", file=sys.stderr)
        raise SystemExit(130)
    except Exception as error:
        print(f"Hiba történt: {error}", file=sys.stderr)
        raise SystemExit(1)
