import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import xml.etree.ElementTree as ET

import main
from videaCheck import check_episode_upload, SUCCESS_MESSAGE


class VideaCheckTests(unittest.TestCase):
    def test_live_video_and_subtitle_are_both_required(self):
        cases = [
            ('<video_sources><video_source>https://video</video_source></video_sources>', '<subtitles><subtitle title="Magyar" src="/subtitle" /></subtitles>', True),
            ('<video_sources />', '<subtitles><subtitle title="Magyar" src="/subtitle" /></subtitles>', False),
            ('<video_sources><video_source>https://video</video_source></video_sources>', '<subtitles />', False),
        ]
        for sources, subtitles, success in cases:
            with self.subTest(success=success, sources=sources), tempfile.TemporaryDirectory() as tmp:
                state = {'status': 'complete', 'vcode': 'abcdefghijkl1234', 'file': {'path': '/old/Daha17_25_1080p.mp4'}}
                (Path(tmp) / 'Daha17_25_1080p.videa.json').write_text(json.dumps(state))
                root = ET.fromstring(f'<root><video />{sources}{subtitles}</root>')
                with patch('videaCheck.player_xml', return_value=root), patch('videaCheck.requests.Session') as factory:
                    response = factory.return_value.__enter__.return_value.get.return_value
                    response.content = b'WEBVTT\n\n1\n00:00:01.000 --> 00:00:02.000\nHello\n'
                    if success:
                        self.assertEqual(check_episode_upload(episode=25, directory=tmp), SUCCESS_MESSAGE)
                        response.raise_for_status.assert_called_once()
                    else:
                        with self.assertRaises(RuntimeError):
                            check_episode_upload(episode=25, directory=tmp)

    def test_missing_episode_never_uses_latest_upload(self):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / 'latest_upload.json').write_text('{"episode": 24, "url": "old"}')
            with self.assertRaises(RuntimeError):
                check_episode_upload(episode=25, directory=tmp)

    def test_check_only_skips_all_previous_phases_and_reports_failure(self):
        for error in (None, RuntimeError('A felirat még hiányzik')):
            with tempfile.TemporaryDirectory() as tmp, patch('main.check_episode_upload', return_value=SUCCESS_MESSAGE, side_effect=error), patch('main.download_video') as download:
                self.assertEqual(main.run_pipeline(directory=tmp, check_only=True), 1 if error else 0)
                download.assert_not_called()
                log = (Path(tmp) / 'pipeline.log').read_text()
                self.assertIn('5. Videa-ellenőrzés', log)
                self.assertEqual(SUCCESS_MESSAGE in log, error is None)
