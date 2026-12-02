"""A kiválasztott epizód nyilvános Videa-lejátszójának ellenőrzése."""

import base64
import json
from pathlib import Path
import re
import secrets
import string
from urllib.parse import urljoin
import xml.etree.ElementTree as ET

import requests
from yt_dlp.extractor.videa import VideaIE


SUCCESS_MESSAGE = 'IGEN FEL VAN MÁR TÖLTVE'


def player_xml(session, vcode):
    url = f'https://videa.hu/player?v={vcode}'
    response = session.get(url, timeout=30)
    response.raise_for_status()
    match = re.search(r'_xt\s*=\s*"([^"]+)"', response.text)
    if not match:
        raise RuntimeError('A Videa lejátszó nem adott ellenőrizhető adatokat.')
    # A telepített yt-dlp Videa-kivonatolójával azonos nonce és RC4 protokoll.
    nonce = match[1]
    left, tail = nonce[:32], nonce[32:]
    token = ''.join(tail[i - (VideaIE._STATIC_SECRET.index(left[i]) - 31)]
                    for i in range(32))
    seed = ''.join(secrets.choice(string.ascii_letters + string.digits) for _ in range(8))
    response = session.get('https://videa.hu/player/xml',
                           params={'v': vcode, '_s': seed, '_t': token[:16]}, timeout=30)
    response.raise_for_status()
    xml = response.text
    if not xml.startswith('<?xml'):
        xml = VideaIE.rc4(base64.b64decode(xml),
                         token[16:] + seed + response.headers['x-videa-xs'])
    return ET.fromstring(xml)


def check_episode_upload(*, episode, directory='.'):
    """Csak olvas: a helyi epizódazonosítót élő lejátszóadatokkal ellenőrzi."""
    if not isinstance(episode, int) or isinstance(episode, bool) or episode < 1:
        raise ValueError('Az epizódszám pozitív egész legyen.')
    state_path = Path(directory).expanduser() / f'Daha17_{episode}_1080p.videa.json'
    if not state_path.is_file():
        raise RuntimeError(f'A(z) {episode}. részhez nincs Videa-feltöltési mentés.')
    state = json.loads(state_path.read_text(encoding='utf-8'))
    vcode = state.get('vcode', '')
    if state.get('status') != 'complete' or not isinstance(vcode, str) or not re.fullmatch(r'[A-Za-z0-9]{16}', vcode):
        raise RuntimeError('Nincs sikeresen mentett Videa-feltöltés.')
    if Path(state.get('file', {}).get('path', '')).name != f'Daha17_{episode}_1080p.mp4':
        raise RuntimeError('A feltöltési mentés másik epizódhoz tartozik.')
    with requests.Session() as session:
        root = player_xml(session, vcode)
        if root.find('video') is None or not any(
                (source.text or '').strip() for source in root.findall('./video_sources/video_source')):
            raise RuntimeError('A Videa-videó még nem játszható le vagy nem elérhető.')
        tracks = [track for track in root.findall('./subtitles/subtitle')
                  if track.get('title', '').strip().casefold() == 'magyar' and track.get('src')]
        if not tracks:
            raise RuntimeError('A magyar felirat még nem jelent meg a Videa lejátszójában.')
        url = urljoin('https://videa.hu', tracks[0].get('src'))
        response = session.get(url, timeout=30)
        response.raise_for_status()
        from subtitleTranslation import parse_subtitle
        text = response.content.decode('utf-8-sig').replace('\r\n', '\n')
        # A Videa az eredetileg SRT-ként feltöltött sávot WebVTT-ként szolgálja ki.
        if text.startswith('WEBVTT\n'):
            text = text.split('\n\n', 1)[-1]
            text = re.sub(r'(\d{2}:\d{2}:\d{2})\.(\d{3})', r'\1,\2', text)
        if not parse_subtitle(text):
            raise RuntimeError('A Videa magyar felirata üres.')
    return SUCCESS_MESSAGE
