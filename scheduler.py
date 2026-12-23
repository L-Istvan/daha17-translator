"""Heti szerda 08:00-s vezérlés: kétórás keresés, majd órás ellenőrzés 48 óráig."""

import argparse
from datetime import datetime, time, timedelta, timezone
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import time as clock
from zoneinfo import ZoneInfo

from pipelineLock import AlreadyRunning, exclusive_lock
from rotatingLog import append_log
from translationStorage import atomic_json
from downloader import latest_episode

BUDAPEST = ZoneInfo('Europe/Budapest')
SEARCH_HOURS = 2
CHECK_HOURS = 1
VERIFY_HOURS = 48


def current_time():
    return datetime.now(BUDAPEST)


def after_hours(value, hours):
    # A 48 óra eltelt időt jelent, óraátállításkor is.
    return (value.astimezone(timezone.utc) + timedelta(hours=hours)).astimezone(BUDAPEST)


def weekly_start(value, *, next_week=False):
    local = value.astimezone(BUDAPEST)
    monday = local.date() - timedelta(days=local.weekday())
    start = datetime.combine(monday + timedelta(days=2), time(8), BUDAPEST)
    if next_week and start <= local:
        start += timedelta(days=7)
    return start


def timestamp(value):
    result = datetime.fromisoformat(value)
    if result.tzinfo is None:
        raise ValueError('Időzóna nélküli időpont az állapotfájlban.')
    return result


class Scheduler:
    def __init__(self, directory, episode=None, *, headed=False, safe=False, now=current_time):
        self.directory = Path(directory).expanduser().resolve()
        if not self.directory.is_dir():
            raise ValueError('A célmappának léteznie kell.')
        if episode is not None and (isinstance(episode, bool) or not isinstance(episode, int) or episode < 1):
            raise ValueError('Az epizódszám pozitív egész legyen.')
        self.now, self.headed, self.safe = now, headed, safe
        self.path = self.directory / 'scheduler_state.json'
        self.state = None

    def load(self):
        # A hívó a teljes vezérlő életére tartja a .scheduler.lock fájlzárat.
        if self.path.exists():
            data = json.loads(self.path.read_text(encoding='utf-8'))
            if (not isinstance(data, dict) or data.get('schema_version') != 1
                    or type(data.get('episode')) is not int or data['episode'] < 1
                    or data.get('status') not in ('waiting', 'searching', 'verifying', 'stopped')):
                raise ValueError('Hibás vagy ismeretlen scheduler_state.json; nem írom felül.')
            for key in ('next_run_at', 'deadline_at', 'upload_completed_at'):
                if data.get(key) is not None:
                    timestamp(data[key])
            if data['status'] != 'stopped' and data.get('next_run_at') is None:
                raise ValueError('Hiányzó következő indítás az ütemező mentéséből.')
            self.state = data

    def initialize(self, episode):
        self.load()
        if self.state is None:
            if episode is None:
                episode = latest_episode()
            self.state = {
                'schema_version': 1, 'episode': episode, 'status': 'waiting',
                'next_run_at': weekly_start(self.now()).isoformat(),
                'upload_completed_at': None, 'deadline_at': None, 'last_error': None,
                'policy': {'timezone': 'Europe/Budapest', 'weekday': 'wednesday', 'time': '08:00',
                           'search_hours': SEARCH_HOURS, 'check_hours': CHECK_HOURS, 'verification_hours': VERIFY_HOURS},
            }
            self.save()

    def save(self):
        self.state['updated_at'] = self.now().isoformat()
        atomic_json(self.path, self.state)

    def log(self, status, message):
        message = str(message).replace('\n', ' ')
        line = f'{self.now().isoformat(timespec="seconds")} | {status} | {self.state["episode"] if self.state else "?"}. rész | {message}'
        print(line, flush=True)
        append_log(self.directory / 'scheduler.log', line)

    def summary(self):
        path = self.directory / f'Daha17_{self.state["episode"]}_status.json'
        if not path.exists():
            return {}
        data = json.loads(path.read_text(encoding='utf-8'))
        if (not isinstance(data, dict) or data.get('schema_version') != 1
                or data.get('episode') != self.state['episode'] or not isinstance(data.get('stages'), dict)):
            raise ValueError(f'Hibás epizódállapot: {path.name}')
        return data

    def observe_upload(self, stages):
        upload = stages.get('videa_upload', {})
        if upload.get('status') == 'completed' and self.state.get('upload_completed_at') is None:
            completed = timestamp(upload['finished_at'])
            self.state.update(upload_completed_at=completed.isoformat(),
                              deadline_at=after_hours(completed, VERIFY_HOURS).isoformat(), status='verifying')
            self.state['next_run_at'] = min(after_hours(self.now(), CHECK_HOURS),
                                            timestamp(self.state['deadline_at'])).isoformat()
            self.save()
            self.log('FELTÖLTVE', f'Óránkénti ellenőrzés; határidő: {self.state["deadline_at"]}')

    def settle(self, summary):
        stages = summary.get('stages', {})
        # A már sikeresen befejezett részt késői újraindításkor sem állítjuk hibára.
        if all(stages.get(key, {}).get('status') == 'completed' for key in ('videa_check', 'reddit_post')):
            finished = max(timestamp(stages[key]['finished_at']) if stages[key].get('finished_at') else self.now()
                           for key in ('videa_check', 'reddit_post'))
            self.log('KÉSZ', 'Az 5. és 6. fázis complete; ezen a héten nincs több próbálkozás.')
            self.state['last_cycle'] = {'episode': self.state['episode'], 'status': 'completed',
                                       'finished_at': finished.isoformat()}
            self.state.update(episode=self.state['episode'] + 1, status='waiting',
                              next_run_at=weekly_start(finished, next_week=True).isoformat(),
                              upload_completed_at=None, deadline_at=None, last_error=None)
            self.save()
            return True
        self.observe_upload(stages)
        deadline = self.state.get('deadline_at')
        if deadline and self.now() >= timestamp(deadline):
            missing = [key for key in ('videa_check', 'reddit_post') if stages.get(key, {}).get('status') != 'completed']
            errors = [f'{key}: {value["error"].get("message", "ismeretlen hiba")}'
                      for key, value in stages.items() if isinstance(value, dict) and value.get('error')]
            reason = (f'Lejárt a feltöltés utáni {VERIFY_HOURS} óra. Befejezetlen: {", ".join(missing)}. '
                      f'Utolsó hiba: {"; ".join(errors) or self.state.get("last_error") or "Nincs visszaigazolt befejezés."}')
            self.state.update(status='stopped', next_run_at=None, stopped_at=self.now().isoformat(), stop_reason=reason)
            self.save()
            self.log('LEÁLLT', reason)
            return True
        return False

    def command(self):
        command = [sys.executable, str(Path(__file__).with_name('main.py')), '--directory', str(self.directory),
                   '--episode', str(self.state['episode']), '--post-reddit']
        if self.state.get('upload_completed_at'):
            command.append('--check-videa')
        if self.headed:
            command.append('--headed')
        if self.safe:
            command.append('--safe')
        return command

    @staticmethod
    def stop_child(child):
        # A teljes folyamatcsoportot leállítjuk (böngésző, yt-dlp, FFmpeg is).
        if child.poll() is None:
            try:
                os.killpg(child.pid, signal.SIGINT)
            except ProcessLookupError:
                return
            try:
                child.wait(timeout=30)
            except subprocess.TimeoutExpired:
                try:
                    os.killpg(child.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
                child.wait()

    def execute(self):
        with subprocess.Popen(self.command(), cwd=Path(__file__).parent, start_new_session=True) as child:
            try:
                while child.poll() is None:
                    # A teljes futás közben is elmentjük a feltöltési határidőt.
                    self.observe_upload(self.summary().get('stages', {}))
                    if self.state.get('deadline_at') and self.now() >= timestamp(self.state['deadline_at']):
                        self.stop_child(child)
                        return 124
                    delay = 5
                    if self.state.get('deadline_at'):
                        delay = max(0, min(delay, (timestamp(self.state['deadline_at']) - self.now()).total_seconds()))
                    clock.sleep(delay)
                return child.returncode
            except BaseException:
                self.stop_child(child)
                raise

    def tick(self, runner=None):
        if self.state['status'] == 'stopped':
            return
        if self.now() < timestamp(self.state['next_run_at']):
            return
        summary = self.summary()
        if self.settle(summary):
            return
        if self.state.get('upload_completed_at') is None:
            try:
                newest = latest_episode()
            except (OSError, ValueError, RuntimeError) as error:
                self.state.update(last_error=f'A legújabb rész nem ellenőrizhető: {error}',
                                  next_run_at=after_hours(self.now(), SEARCH_HOURS).isoformat())
                self.save()
                self.log('VÁRAKOZIK', self.state['last_error'])
                return
            if newest > self.state['episode']:
                previous = self.state['episode']
                self.state.update(episode=newest, last_error=None)
                self.save()
                self.log('EPIZÓD', f'{previous}. rész helyett a legújabb elérhető {newest}. rész indul.')
                if self.settle(self.summary()):
                    return
        checking = self.state.get('upload_completed_at') is not None
        self.state.update(status='verifying' if checking else 'searching', last_attempt_at=self.now().isoformat())
        # Megszakítás után is megmarad, mikor szabad újrapróbálni.
        self.state['next_run_at'] = after_hours(self.now(), CHECK_HOURS if checking else SEARCH_HOURS).isoformat()
        self.save()
        self.log('INDUL', '5–6. fázis ellenőrzése.' if checking else 'Teljes feldolgozás (1–6. fázis).')
        code = (runner or self.execute)()
        self.state['last_exit_code'] = code
        summary = self.summary()
        stages = summary.get('stages', {})
        errors = [f'{key}: {value["error"].get("message", "ismeretlen hiba")}'
                  for key, value in stages.items() if isinstance(value, dict) and value.get('error')]
        if code:
            self.state['last_error'] = f'Kilépési kód {code}. ' + ('; '.join(errors) or 'Lásd: pipeline.log és a konténer naplója.')
        if self.settle(summary):
            return
        hours = CHECK_HOURS if self.state.get('upload_completed_at') else SEARCH_HOURS
        next_run = after_hours(self.now(), hours)
        if self.state.get('deadline_at'):
            next_run = min(next_run, timestamp(self.state['deadline_at']))
        self.state['next_run_at'] = next_run.isoformat()
        self.save()
        self.log('VÁRAKOZIK', f'Következő próba: {next_run.isoformat()}. {self.state.get("last_error") or "Az 5–6. fázis még nem complete."}')

    def resume(self):
        if self.state['status'] != 'stopped':
            raise ValueError('Csak stopped állapotú ütemező folytatható --resume kapcsolóval.')
        self.state.update(status='verifying' if self.state.get('upload_completed_at') else 'searching',
                          next_run_at=self.now().isoformat(), last_error=None)
        if self.state.get('upload_completed_at'):
            self.state['deadline_at'] = after_hours(self.now(), VERIFY_HOURS).isoformat()
        self.state.pop('stop_reason', None)
        self.state.pop('stopped_at', None)
        self.save()
        self.log('FOLYTATÁS', 'Kézi újraengedélyezés ugyanahhoz a részhez; új 48 órás ellenőrzési keret.')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--directory', default='.', help='A tartós adatkönyvtár.')
    parser.add_argument('--episode', type=int, help='Kezdő célszám; alapból a legújabb elérhető rész. Újabb rész esetén automatikusan előrelép.')
    parser.add_argument('--headed', action='store_true', help='Reddit headed Chromium; Dockerben Xvfb.')
    parser.add_argument('--safe', action='store_true', help='Teljes videóellenőrzés továbbadása a pipeline-nak.')
    parser.add_argument('--once', action='store_true', help='Egy ellenőrzés, majd kilépés (külső timerhez).')
    parser.add_argument('--resume', action='store_true', help='Határidő miatt leállított rész kézi folytatása.')
    parser.add_argument('--status', action='store_true', help='Csak a mentett ütemezőállapot kiírása; nem indít feldolgozást.')
    args = parser.parse_args()
    scheduler = None
    try:
        scheduler = Scheduler(args.directory, args.episode, headed=args.headed, safe=args.safe)
        if args.status:
            print((scheduler.path).read_text(encoding='utf-8'))
            return 0
        with exclusive_lock(scheduler.directory / '.scheduler.lock'):
            scheduler.initialize(args.episode)
            if args.resume:
                scheduler.resume()
            scheduler.log('ÜTEMEZŐ', f'Következő indítás: {scheduler.state["next_run_at"]}; állapot: {scheduler.state["status"]}.')
            while True:
                scheduler.tick()
                if args.once:
                    break
                remaining = ((timestamp(scheduler.state['next_run_at']) - scheduler.now()).total_seconds()
                             if scheduler.state['next_run_at'] else 60)
                clock.sleep(max(1, min(60, remaining)))
            return 2 if scheduler.state['status'] == 'stopped' else 0
    except AlreadyRunning as error:
        print(error, file=sys.stderr)
        return 75
    except KeyboardInterrupt:
        if scheduler and scheduler.state:
            scheduler.log('MEGSZAKÍTVA', 'Az ütemező leállt; állapota megmaradt, újraindításkor folytatja.')
        return 130
    except Exception as error:
        if scheduler:
            scheduler.log('LEÁLLT', f'{type(error).__name__}: {error}')
        else:
            print(f'{type(error).__name__}: {error}', file=sys.stderr)
        return 1


if __name__ == '__main__':
    def terminate(signum, frame):
        raise KeyboardInterrupt()
    signal.signal(signal.SIGTERM, terminate)
    raise SystemExit(main())
