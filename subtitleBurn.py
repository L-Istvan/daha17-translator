"""Magyar SRT ráégetése külön MP4-be, újrahasználható helyi mentéssel."""

import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import tempfile

from subtitleTranslation import parse_subtitle
from translationStorage import atomic_json


VIDEO_OPTIONS = ['-c:v', 'libx264', '-preset', 'medium', '-crf', '18',
                 '-pix_fmt', 'yuv420p', '-c:a', 'copy', '-movflags', '+faststart']
SUBTITLE_FILTER = "subtitles=subtitle.srt:force_style='FontName=DejaVu Sans,FontSize=24,Outline=2,Shadow=0,MarginV=20'"


def file_identity(path):
    info = path.stat()
    return {'path': str(path), 'size': info.st_size, 'mtime_ns': info.st_mtime_ns}


def burn_subtitles(video, subtitle):
    video = Path(video).expanduser().resolve()
    subtitle = Path(subtitle).expanduser().resolve()
    if not video.is_file() or not video.stat().st_size:
        raise ValueError(f'A feliratozandó videó hiányzik vagy üres: {video}')
    text = subtitle.read_text(encoding='utf-8-sig')
    parse_subtitle(text)
    output = video.with_name(video.stem + '.hu.mp4')
    receipt = output.with_suffix('.burn.json')
    inputs = {'video': file_identity(video),
              'subtitle_sha256': hashlib.sha256(text.encode('utf-8')).hexdigest(),
              'filter': SUBTITLE_FILTER, 'options': VIDEO_OPTIONS}
    if output.is_file() and receipt.is_file():
        saved = json.loads(receipt.read_text(encoding='utf-8'))
        if (saved.get('inputs') == inputs and saved.get('output') == file_identity(output)
                and output.stat().st_size):
            print(f'A ráégetett feliratos videó már elkészült, kihagyva: {output}', flush=True)
            return output
    # Egy feltöltéshez tartozó fájl azonossága újraindításkor is maradjon meg.
    upload_receipt = output.with_suffix('.videa.json')
    if upload_receipt.exists() or upload_receipt.with_name(upload_receipt.name + '.lock').exists():
        raise RuntimeError(f'A feliratos videó megváltozott vagy nincs érvényes ráégetési mentése. '
                           f'Ellenőrizd a korábbi feltöltést: {upload_receipt}')
    ffmpeg = shutil.which('ffmpeg')
    if ffmpeg is None:
        raise RuntimeError('A felirat ráégetéséhez telepíteni kell az FFmpeg programot (libass és libx264 támogatással).')
    print(f'Magyar felirat ráégetése: {output}', flush=True)
    # Rögzített, egyszerű SRT-név: a felhasználói útvonal nem kerül a filterszövegbe.
    with tempfile.TemporaryDirectory(prefix='.subtitle-burn-', dir=output.parent) as temporary:
        work = Path(temporary)
        (work / 'subtitle.srt').write_text(text, encoding='utf-8')
        pending = work / 'video.mp4'
        try:
            subprocess.run([ffmpeg, '-nostdin', '-hide_banner', '-y', '-xerror',
                            '-i', str(video), '-map', '0:v:0', '-map', '0:a?',
                            '-vf', SUBTITLE_FILTER, '-sn', *VIDEO_OPTIONS, str(pending)],
                           cwd=work, check=True)
        except subprocess.CalledProcessError as error:
            raise RuntimeError(f'A felirat ráégetése sikertelen (kilépési kód: {error.returncode}).') from error
        if not pending.is_file() or not pending.stat().st_size:
            raise RuntimeError('A felirat ráégetése nem hozott létre videót.')
        if file_identity(video) != inputs['video'] or subtitle.read_text(encoding='utf-8-sig') != text:
            raise RuntimeError('A videó vagy a felirat megváltozott a ráégetés közben.')
        pending.replace(output)
    atomic_json(receipt, {'inputs': inputs, 'output': file_identity(output)})
    return output
