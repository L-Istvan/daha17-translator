"""Verziózott, géppel olvasható fáziseredmények a hívók és az ütemező számára."""

from datetime import datetime
import json
from pathlib import Path
from uuid import uuid4
from zoneinfo import ZoneInfo

from translationStorage import atomic_json


STAGES = {
    1: ('video_download', '------- 1. Videó ----------'),
    2: ('subtitle_download', '--------- 2. Török felirat ----------'),
    3: ('subtitle_translation', '-------- 3. Magyar fordítás --------'),
    4: ('videa_upload', '4. Videa-feltöltés'),
    5: ('videa_check', '5. Videa-ellenőrzés'),
    6: ('reddit_post', '6. Reddit-posztolás'),
}


def now():
    return datetime.now(ZoneInfo('Europe/Budapest')).isoformat(timespec='seconds')


class PipelineState:
    def __init__(self, directory, episode, requested, *, max_batches, safe):
        if not isinstance(episode, int) or isinstance(episode, bool) or episode < 1:
            raise ValueError('Az epizódszám pozitív egész legyen.')
        directory = Path(directory).expanduser()
        if not directory.is_dir():
            raise ValueError(f'A célmappa nem létezik vagy nem könyvtár: {directory}')
        self.path = directory / f'Daha17_{episode}_status.json'
        self.data = {'schema_version': 1, 'episode': episode, 'stages': {}}
        if self.path.exists():
            saved = json.loads(self.path.read_text(encoding='utf-8'))
            if (not isinstance(saved, dict) or saved.get('schema_version') != 1
                    or saved.get('episode') != episode or not isinstance(saved.get('stages'), dict)):
                raise ValueError(f'Ismeretlen vagy hibás állapotfájl: {self.path}')
            self.data = saved
        self.run_id = uuid4().hex
        for number, (key, _) in STAGES.items():
            if key not in self.data['stages'] or number in requested:
                self.data['stages'][key] = {'status': 'pending', 'run_id': self.run_id if number in requested else None}
        self.data['last_run'] = {
            'id': self.run_id, 'status': 'running', 'started_at': now(),
            'active_stage': None, 'requested_stages': [STAGES[n][0] for n in requested],
            'max_batches': max_batches, 'safe': safe,
        }
        self.save()

    def save(self):
        self.data['updated_at'] = now()
        atomic_json(self.path, self.data)

    def update(self, number, status, *, result=None, error=None):
        key = STAGES[number][0]
        previous = self.data['stages'][key]
        entry = {'status': status, 'run_id': self.run_id, 'updated_at': now()}
        if previous.get('run_id') == self.run_id and previous.get('started_at'):
            entry['started_at'] = previous['started_at']
        if status == 'running':
            entry['started_at'] = now()
        else:
            entry['finished_at'] = now()
        if result is not None:
            entry['result'] = result
        if error is not None:
            entry['error'] = error
        self.data['stages'][key] = entry
        self.data['last_run']['active_stage'] = key if status == 'running' else None
        self.save()

    def finish(self, status, exit_code):
        self.data['last_run'].update(status=status, exit_code=exit_code, finished_at=now(), active_stage=None)
        self.save()
