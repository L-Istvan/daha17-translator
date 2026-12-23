"""A gépi állapot szerződése és kapcsolata a valódi pipeline-vezérléssel."""
from contextlib import ExitStack
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import main
from pipelineState import PipelineState, STAGES


class PipelineStateTests(unittest.TestCase):
    def setUp(self):
        latest = patch('main.latest_episode', return_value=26)
        latest.start()
        self.addCleanup(latest.stop)

    def read(self, directory, episode=26):
        return json.loads((Path(directory) / f'Daha17_{episode}_status.json').read_text())

    def pipeline_mocks(self, stack):
        values = {'download_video': 'video.mp4', 'download_subtitle': 'tr.srt',
                  'translate_episode_subtitle': 'hu.srt', 'upload_video': 'https://videa.hu/player?v=abcdefghijkl1234',
                  'burn_subtitles': 'video.hu.mp4', 'check_episode_upload': 'IGEN FEL VAN MÁR TÖLTVE',
                  'publish_episode': 'https://www.reddit.com/r/test/comments/abc/'}
        return {name: stack.enter_context(patch('main.' + name, return_value=value)) for name, value in values.items()}

    def test_all_six_phases_have_stable_keys_and_machine_readable_results(self):
        with tempfile.TemporaryDirectory() as tmp, ExitStack() as stack:
            self.pipeline_mocks(stack)
            self.assertEqual(main.run_pipeline(episode=26, directory=tmp, max_batches=None, upload=True, reddit=True), 0)
            data = self.read(tmp)
            self.assertEqual((data['schema_version'], data['episode']), (1, 26))
            self.assertEqual(data['last_run']['status'], 'completed')
            self.assertEqual(data['last_run']['exit_code'], 0)
            self.assertIsNone(data['last_run']['active_stage'])
            self.assertEqual(len(data['stages']), 6)
            for entry in data['stages'].values():
                self.assertEqual(entry['status'], 'completed')
                self.assertEqual(entry['run_id'], data['last_run']['id'])
            self.assertTrue(data['stages']['videa_check']['result']['verified'])
            self.assertEqual(data['stages']['videa_check']['result']['scope'], 'video')
            self.assertFalse(data['stages']['subtitle_translation']['result']['partial'])
            self.assertIn('reddit.com', data['stages']['reddit_post']['result']['url'])
            self.assertIn('videa.hu', data['stages']['videa_upload']['result']['url'])

    def test_each_failure_preserves_completed_phases_and_leaves_later_phases_pending(self):
        names = ('download_video', 'download_subtitle', 'translate_episode_subtitle', 'burn_subtitles', 'check_episode_upload', 'publish_episode')
        for number, name in enumerate(names, 1):
            with self.subTest(stage=number), tempfile.TemporaryDirectory() as tmp, ExitStack() as stack:
                mocks = self.pipeline_mocks(stack)
                mocks[name].side_effect = RuntimeError('Teszt hiba')
                self.assertEqual(main.run_pipeline(episode=26, directory=tmp, max_batches=None, upload=True, reddit=True), 1)
                data = self.read(tmp)
                self.assertEqual(data['last_run']['status'], 'failed')
                for n, (key, _) in STAGES.items():
                    self.assertEqual(data['stages'][key]['status'], 'completed' if n < number else 'failed' if n == number else 'pending')
                error = data['stages'][STAGES[number][0]]['error']
                self.assertEqual(error, {'code': 'RuntimeError', 'message': 'Teszt hiba'})

    def test_restart_records_running_before_external_work_and_clears_old_success(self):
        with tempfile.TemporaryDirectory() as tmp:
            with patch('main.check_episode_upload', return_value='IGEN'):
                self.assertEqual(main.run_pipeline(episode=26, directory=tmp, check_only=True), 0)
            old = self.read(tmp)['last_run']['id']
            def check(**kwargs):
                data = self.read(tmp)
                self.assertNotEqual(data['last_run']['id'], old)
                self.assertEqual(data['last_run']['active_stage'], 'videa_check')
                self.assertEqual(data['stages']['videa_check']['status'], 'running')
                self.assertNotIn('result', data['stages']['videa_check'])
                raise KeyboardInterrupt()
            with patch('main.check_episode_upload', side_effect=check):
                self.assertEqual(main.run_pipeline(episode=26, directory=tmp, check_only=True), 130)
            data = self.read(tmp)
            self.assertEqual(data['stages']['videa_check']['status'], 'interrupted')
            self.assertEqual(data['last_run']['exit_code'], 130)

    def test_check_only_preserves_other_phases_from_previous_run_and_isolates_episodes(self):
        with tempfile.TemporaryDirectory() as tmp, ExitStack() as stack:
            self.pipeline_mocks(stack)
            main.run_pipeline(episode=26, directory=tmp, max_batches=None, upload=True, reddit=True)
            before = self.read(tmp)
            main.run_pipeline(episode=26, directory=tmp, check_only=True)
            after = self.read(tmp)
            self.assertEqual(before['stages']['reddit_post'], after['stages']['reddit_post'])
            self.assertNotEqual(after['stages']['reddit_post']['run_id'], after['last_run']['id'])
            main.run_pipeline(episode=30, directory=tmp, check_only=True)
            self.assertEqual(self.read(tmp), after)
            self.assertEqual(self.read(tmp, 30)['episode'], 30)

    def test_corrupt_json_stops_before_external_work_and_is_not_overwritten(self):
        with tempfile.TemporaryDirectory() as tmp, patch('main.download_video') as download:
            path = Path(tmp) / 'Daha17_26_status.json'
            path.write_text('{broken')
            self.assertEqual(main.run_pipeline(episode=26, directory=tmp), 1)
            download.assert_not_called()
            self.assertEqual(path.read_text(), '{broken')

    def test_atomic_write_failure_keeps_previous_json(self):
        with tempfile.TemporaryDirectory() as tmp:
            state = PipelineState(tmp, 26, [5], max_batches=None, safe=False)
            before = self.read(tmp)
            with patch('translationStorage.os.replace', side_effect=OSError('disk error')):
                with self.assertRaises(OSError):
                    state.update(5, 'running')
            self.assertEqual(self.read(tmp), before)
            self.assertEqual(list(Path(tmp).iterdir()), [state.path])
