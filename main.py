"""Videó → felirat → fordítás → Videa-feltöltés → ellenőrzés → opcionális Reddit-poszt."""

import argparse
from datetime import datetime
import json
import os
from pathlib import Path
import sys
import tempfile
from zoneinfo import ZoneInfo

from rotatingLog import append_log
from dotenv import load_dotenv
from videa_uploader import upload_video

from downloader import run as download_video, latest_episode
from downloadSubtitle import download_subtitle
from subtitleTranslation import translate_episode_subtitle
from subtitleBurn import burn_subtitles
from videaCheck import check_episode_upload
from redditPhase import publish_episode
from pipelineState import PipelineState, STAGES
from pipelineLock import AlreadyRunning, exclusive_lock

episode = None
max_batches = None
upload_to_videa = True


def videa_metadata(episode):
    title = f'Daha 17 {episode} rész magyar felirattal'
    return {
        'title': title,
        'description': (f'{title}. Török sorozat magyar feliratos epizódja.\n\n'
                        'Magyar felirat: AI segítségével fordítva.'),
        'tags': [title, f'Daha 17 {episode} rész', f'Daha 17 {episode}'],
    }


def videa_session_options():
    configured = os.getenv('VIDEA_SESSION_PATH')
    if configured:
        return {'session_path': Path(configured).expanduser()}
    legacy = Path(__file__).resolve().with_name('.videa-session.json')
    config_home = Path(os.environ.get('XDG_CONFIG_HOME', Path.home() / '.config')).expanduser()
    default = config_home / 'videa-uploader' / 'session.json'
    # A CLI és a korábbi alkalmazás is menthet munkamenetet. A régi fájl puszta
    # jelenléte nem írhatja felül a videa-uploader login friss mentését.
    candidates = [path for path in (default, legacy) if path.is_file()]
    selected = max(candidates, key=lambda path: path.stat().st_mtime_ns) if candidates else default
    return {'session_path': selected}


def record_status(directory, stage, status, reason):
    timestamp = datetime.now(ZoneInfo("Europe/Budapest")).isoformat(timespec="seconds")
    reason = str(reason).replace("\n", " ")
    line = f"{timestamp} | {status} | {stage} | {reason}"
    print(line, flush=True)
    try:
        append_log(Path(directory).expanduser() / "pipeline.log", line)
    except OSError as error:
        print(f"A pipeline.log nem írható: {error}", file=sys.stderr)


def save_latest_upload(directory, episode, url):
    destination = Path(directory).expanduser() / 'latest_upload.json'
    data = {'episode': episode, 'url': url}
    # Az olvasó projekt mindig teljes JSON-t lásson.
    with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8',
                                     dir=destination.parent, delete=False) as file:
        temporary = Path(file.name)
        try:
            json.dump(data, file, ensure_ascii=False, indent=2)
            file.write('\n')
        except BaseException:
            temporary.unlink(missing_ok=True)
            raise
    try:
        temporary.replace(destination)
    finally:
        temporary.unlink(missing_ok=True)


def run_pipeline(*, episode=None, directory=".", max_batches=6, upload=False, safe=False, check_only=False, reddit=False, reddit_headless=None, allow_older=False):
    try:
        with exclusive_lock(Path(directory).expanduser() / '.pipeline.lock'):
            if allow_older and episode is None:
                raise ValueError('Korábbi rész kézi feldolgozásához konkrét --episode szükséges.')
            if not allow_older and not (check_only and episode is not None):
                newest = latest_episode()
                if episode is not None and episode < newest:
                    raise ValueError(f'A(z) {episode}. rész régebbi a legújabb {newest}. résznél. '
                                     'Nem indul el. Tudatos archív feldolgozáshoz --allow-older szükséges.')
                if episode is None:
                    episode = newest
                record_status(directory, 'Pipeline', 'EPIZÓD', f'Ellenőrzött legújabb rész: {newest}; cél: {episode}.')
            return _run_pipeline(episode=episode, directory=directory, max_batches=max_batches,
                                 upload=upload, safe=safe, check_only=check_only, reddit=reddit,
                                 reddit_headless=reddit_headless)
    except AlreadyRunning as error:
        record_status(directory, 'Pipeline', 'LEÁLLT', error)
        return 75
    except (OSError, ValueError, RuntimeError) as error:
        record_status(directory, 'Pipeline', 'LEÁLLT', error)
        return 1


def _run_pipeline(*, episode, directory, max_batches, upload, safe, check_only, reddit, reddit_headless):
    stage = 1
    state = None

    def start(number):
        nonlocal stage
        stage = number
        state.update(stage, 'running')

    def completed(value):
        if stage in (1, 2, 3):
            result = {'path': str(value)}
            if stage == 3:
                result['partial'] = max_batches is not None
        elif stage in (4, 6):
            result = {'url': str(value)}
        else:
            result = {'verified': True, 'scope': 'video', 'message': str(value)}
        state.update(stage, 'completed', result=result)
        record_status(directory, STAGES[stage][1], "KÉSZ", value)

    def check_and_post():
        # ---------- 5. fázis: Videa-videó elérhetőségének ellenőrzése ----------
        start(5)
        completed(check_episode_upload(episode=episode, directory=directory))

        # ---------- 6. fázis: Reddit-posztolás (opcionális) ----------
        if reddit:
            start(6)
            options = {} if reddit_headless is None else {'headless': reddit_headless}
            completed(publish_episode(episode=episode, directory=directory, **options))

    def failed(error, interrupted=False):
        record_status(directory, STAGES[stage][1], "LEÁLLT",
                      'Felhasználói megszakítás (Ctrl+C).' if interrupted else f'{type(error).__name__}: {error}')
        code = 130 if interrupted else 1
        if state is not None:
            try:
                status = 'interrupted' if interrupted else 'failed'
                state.update(stage, status, error={'code': type(error).__name__, 'message': str(error)})
                state.finish(status, code)
            except Exception as save_error:
                print(f'Az állapotfájl nem menthető: {save_error}', file=sys.stderr)
        return code

    try:
        load_dotenv(Path(__file__).resolve().with_name('.env'), override=False)
        requested = [5] if check_only else [1, 2, 3] + ([4, 5] if upload else [])
        if reddit:
            requested.append(6)
        state = PipelineState(directory, episode, requested, max_batches=max_batches, safe=safe)
        if check_only:
            check_and_post()
            state.finish('completed', 0)
            return 0
        if reddit and not upload:
            start(6)
            raise ValueError('A Reddit-posztoláshoz Videa-feltöltés vagy check_only=True szükséges.')
        if upload and max_batches is not None:
            start(4)
            raise ValueError('A tesztfordítás után nincs automatikus feltöltés. Teljes futáshoz max_batches=None szükséges.')

        # ---------- 1. fázis: Videó letöltése ----------
        start(1)
        video = download_video(directory=directory, target_episode=episode, exact_episode=True, safe=safe)
        if video is None:
            raise RuntimeError(f"A(z) {episode}. rész nem elérhető vagy nem azonosítható az oldalon.")
        completed(video)

        # ---------- 2. fázis: Török felirat letöltése ----------
        start(2)
        subtitle = download_subtitle(episode=episode, directory=directory, raise_errors=True)
        if subtitle is None:
            raise RuntimeError("A török felirat nem érhető el vagy a letöltése sikertelen.")
        completed(subtitle)

        # ---------- 3. fázis: Magyar felirat fordítása ----------
        start(3)
        translated = translate_episode_subtitle(
            episode=episode,
            directory=directory,
            model="gpt-6-sol",
            batch_size=100,
            max_batches=max_batches,
            start_number=1,
            context_blocks=10,
            lookahead_blocks=5,
            memory_path="series_memory.json",
            cache_policy="auto",
            raise_errors=True,
        )
        if translated is None:
            raise RuntimeError("A magyar fordítás nem készült el.")
        completed(translated)

        # ---------- 4. fázis: Magyar felirat ráégetése és Videa-feltöltés ----------
        if upload:
            start(4)
            record_status(directory, STAGES[stage][1], "INDUL", 'Magyar felirat ráégetése')
            subtitled_video = burn_subtitles(video, translated)
            session_options = videa_session_options()
            record_status(directory, STAGES[stage][1], "INDUL", f'Belépési munkamenet: {session_options["session_path"]}')
            url = upload_video(subtitled_video, **videa_metadata(episode),
                               headless=True,
                               timeout_seconds=8 * 60 * 60,
                               email=os.getenv('VIDEA_EMAIL') or None,
                               password=os.getenv('VIDEA_PASSWORD') or None,
                               **session_options)
            save_latest_upload(directory, episode, url)
            completed(url)

            # Az 5–6. fázist a fenti check_and_post() futtatja.
            check_and_post()
        state.finish('completed', 0)
    except KeyboardInterrupt as error:
        return failed(error, interrupted=True)
    except Exception as error:
        return failed(error)
    return 0


def cli(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("-safe", "--safe", action="store_true",
                        help="A teljes videó és hang ellenőrzése FFmpeggel.")
    parser.add_argument("--episode", type=int, default=episode,
                        help="Konkrét rész; alapból a legújabb. Régebbi feldolgozáshoz --allow-older is kell.")
    parser.add_argument("--allow-older", action="store_true",
                        help="Tudatos archív feldolgozás engedélyezése; konkrét --episode szükséges.")
    parser.add_argument("--directory", default=".",
                        help="A már létező adatkönyvtár útvonala.")
    parser.add_argument("--check-videa", action="store_true",
                        help="Csak az 5. fázis: Videa-videó elérhetőségének ellenőrzése.")
    parser.add_argument("--post-reddit", action="store_true",
                        help="Sikeres Videa-ellenőrzés után Reddit-poszt publikálása (6. fázis).")
    parser.add_argument("--headed", action="store_true",
                        help="A Reddit-poszter látható Chromiumot használ; Dockerben Xvfb-n fut.")
    args = parser.parse_args(argv)
    if args.episode is not None and args.episode < 1:
        parser.error("Az epizódszám pozitív egész legyen.")
    if args.allow_older and args.episode is None:
        parser.error('--allow-older mellé konkrét --episode szükséges.')
    return run_pipeline(episode=args.episode, directory=args.directory, max_batches=max_batches,
                                 upload=upload_to_videa, safe=args.safe, check_only=args.check_videa,
                                 reddit=args.post_reddit, reddit_headless=False if args.headed else None,
                                 allow_older=args.allow_older)


if __name__ == "__main__":
    raise SystemExit(cli())
