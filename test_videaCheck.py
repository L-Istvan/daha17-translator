import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import xml.etree.ElementTree as ET

import main
from videaCheck import check_episode_upload, SUCCESS_MESSAGE


class VideaCheckTests(unittest.TestCase):
    def test_burned_receipt_takes_precedence_and_pending_upload_never_uses_legacy(self):
        for status in ('complete', 'uploaded'):
            with self.subTest(status=status), tempfile.TemporaryDirectory() as tmp:
                directory = Path(tmp)
                (directory / 'Daha17_25_1080p.videa.json').write_text(json.dumps({
                    'status': 'complete', 'vcode': 'oldvideoabcd1234',
                    'file': {'path': '/old/Daha17_25_1080p.mp4'}}))
                (directory / 'Daha17_25_1080p.hu.videa.json').write_text(json.dumps({
                    'status': status, 'vcode': 'newvideoabcd1234',
                    'file': {'path': '/data/Daha17_25_1080p.hu.mp4'}}))
                root = ET.fromstring('<root><video /><video_sources><video_source>https://video</video_source></video_sources></root>')
                with patch('videaCheck.player_xml', return_value=root) as player:
                    if status == 'complete':
                        self.assertEqual(check_episode_upload(episode=25, directory=tmp), SUCCESS_MESSAGE)
                        self.assertEqual(player.call_args.args[1], 'newvideoabcd1234')
                    else:
                        with self.assertRaises(RuntimeError):
                            check_episode_upload(episode=25, directory=tmp)
                        player.assert_not_called()

    def test_available_video_is_sufficient_and_unavailable_video_still_fails(self):
        cases = [
            ('<video />', '<video_sources><video_source>https://video</video_source></video_sources>', '<subtitles><subtitle title="Magyar" src="/subtitle" /></subtitles>', True),
            ('<video />', '<video_sources />', '<subtitles><subtitle title="Magyar" src="/subtitle" /></subtitles>', False),
            ('<video />', '<video_sources><video_source>https://video</video_source></video_sources>', '<subtitles />', True),
            ('<video />', '<video_sources><video_source>https://video</video_source></video_sources>', '', True),
            ('<video />', '<video_sources><video_source>  </video_source></video_sources>', '', False),
            ('', '<video_sources><video_source>https://video</video_source></video_sources>', '', False),
        ]
        for video, sources, subtitles, success in cases:
            with self.subTest(video=video, sources=sources, subtitles=subtitles), tempfile.TemporaryDirectory() as tmp:
                state = {'status': 'complete', 'vcode': 'abcdefghijkl1234', 'file': {'path': '/old/Daha17_25_1080p.mp4'}}
                (Path(tmp) / 'Daha17_25_1080p.videa.json').write_text(json.dumps(state))
                root = ET.fromstring(f'<root>{video}{sources}{subtitles}</root>')
                with patch('videaCheck.player_xml', return_value=root), patch('videaCheck.requests.Session') as factory:
                    if success:
                        self.assertEqual(check_episode_upload(episode=25, directory=tmp), SUCCESS_MESSAGE)
                    else:
                        with self.assertRaises(RuntimeError):
                            check_episode_upload(episode=25, directory=tmp)
                    factory.return_value.__enter__.return_value.get.assert_not_called()

    def test_video_without_player_subtitle_allows_reddit_phase(self):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / 'Daha17_26_1080p.videa.json').write_text(json.dumps({
                'status': 'complete', 'vcode': 'abcdefghijkl1234',
                'file': {'path': '/data/Daha17_26_1080p.mp4'}}))
            root = ET.fromstring('<root><video /><video_sources><video_source>https://video</video_source></video_sources></root>')
            with patch('videaCheck.player_xml', return_value=root), patch('main.publish_episode', return_value='reddit-url') as post:
                self.assertEqual(main.run_pipeline(episode=26, directory=tmp, check_only=True, reddit=True), 0)
                post.assert_called_once_with(episode=26, directory=tmp)
            data = json.loads((Path(tmp) / 'Daha17_26_status.json').read_text())
            self.assertEqual(data['stages']['videa_check']['status'], 'completed')
            self.assertEqual(data['stages']['videa_check']['result']['scope'], 'video')
            self.assertEqual(data['stages']['reddit_post']['status'], 'completed')

    def test_missing_episode_never_uses_latest_upload(self):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / 'latest_upload.json').write_text('{"episode": 24, "url": "old"}')
            with self.assertRaises(RuntimeError):
                check_episode_upload(episode=25, directory=tmp)

    def test_check_only_skips_all_previous_phases_and_reports_failure(self):
        for error in (None, RuntimeError('A videó még nem elérhető')):
            with tempfile.TemporaryDirectory() as tmp, patch('main.check_episode_upload', return_value=SUCCESS_MESSAGE, side_effect=error), patch('main.download_video') as download:
                self.assertEqual(main.run_pipeline(episode=25, directory=tmp, check_only=True), 1 if error else 0)
                download.assert_not_called()
                log = (Path(tmp) / 'pipeline.log').read_text()
                self.assertIn('5. Videa-ellenőrzés', log)
                self.assertEqual(SUCCESS_MESSAGE in log, error is None)
