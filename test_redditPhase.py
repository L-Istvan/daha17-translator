"""Reddit-integráció publikálás és hálózat nélkül."""
from contextlib import ExitStack
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import main
from redditPhase import publish_episode


class RedditPhaseTests(unittest.TestCase):
    def setUp(self):
        latest = patch('main.latest_episode', return_value=30)
        latest.start()
        self.addCleanup(latest.stop)

    def test_burned_upload_link_is_used_instead_of_legacy_upload(self):
        with tempfile.TemporaryDirectory() as tmp:
            for suffix, code in (('', 'oldvideoabcd1234'), ('.hu', 'newvideoabcd1234')):
                (Path(tmp) / f'Daha17_25_1080p{suffix}.videa.json').write_text(json.dumps({
                    'status': 'complete', 'vcode': code}))
            with patch.dict('os.environ', {'REDDIT_SUBREDDIT': 'test_sub'}), patch('reddit_poster.post_text') as post:
                publish_episode(episode=25, directory=tmp)
                self.assertIn('newvideoabcd1234', post.call_args.kwargs['text'])
                self.assertNotIn('oldvideoabcd1234', post.call_args.kwargs['text'])

    def test_headed_option_is_forwarded_after_successful_check(self):
        with tempfile.TemporaryDirectory() as tmp, patch('main.check_episode_upload', return_value='IGEN'), patch('main.publish_episode', return_value='reddit-url') as post:
            self.assertEqual(main.run_pipeline(episode=26, directory=tmp, check_only=True, reddit=True, reddit_headless=False), 0)
            post.assert_called_once_with(episode=26, directory=tmp, headless=False)

    def test_explicit_headed_overrides_environment(self):
        with tempfile.TemporaryDirectory() as tmp, patch.dict('os.environ', {'REDDIT_SUBREDDIT': 'test_sub', 'REDDIT_HEADLESS': 'true'}), patch('reddit_poster.post_text', return_value='reddit-url') as post:
            (Path(tmp) / 'Daha17_25_1080p.videa.json').write_text(json.dumps({'status': 'complete', 'vcode': 'abcdefghijkl1234'}))
            publish_episode(episode=25, directory=tmp, headless=False)
            self.assertFalse(post.call_args.kwargs['headless'])

    def test_selected_episode_controls_title_body_and_link(self):
        for episode in (26, 30):
            with self.subTest(episode=episode), tempfile.TemporaryDirectory() as tmp:
                state = {'status': 'complete', 'vcode': 'abcdefghijkl1234'}
                (Path(tmp) / f'Daha17_{episode}_1080p.videa.json').write_text(json.dumps(state))
                (Path(tmp) / 'latest_upload.json').write_text('{"episode": 25, "url": "wrong"}')
                with patch.dict('os.environ', {'REDDIT_SUBREDDIT': 'test_sub', 'REDDIT_STATE_DIR': '', 'REDDIT_HEADLESS': 'true'}), patch('reddit_poster.post_text', return_value='reddit-url') as post:
                    self.assertEqual(publish_episode(episode=episode, directory=tmp), 'reddit-url')
                    args = post.call_args.kwargs
                    self.assertEqual(args['title'], f'Daha 17 – {episode}. rész magyar felirattal')
                    self.assertIn(f'{episode}. részének', args['text'])
                    self.assertIn('https://videa.hu/player?v=abcdefghijkl1234', args['text'])
                    self.assertNotIn('wrong', args['text'])
                    self.assertEqual(args['state_dir'], Path(tmp) / 'reddit-state')

    def test_full_pipeline_publishes_only_after_fifth_phase(self):
        with tempfile.TemporaryDirectory() as tmp, ExitStack() as stack:
            calls = []
            for name in ('download_video', 'download_subtitle', 'translate_episode_subtitle', 'burn_subtitles', 'upload_video', 'check_episode_upload', 'publish_episode'):
                def success(*args, name=name, **kwargs):
                    calls.append(name)
                    return 'result'
                stack.enter_context(patch('main.' + name, side_effect=success))
            self.assertEqual(main.run_pipeline(episode=30, directory=tmp, max_batches=None, upload=True, reddit=True), 0)
            self.assertEqual(calls, ['download_video', 'download_subtitle', 'translate_episode_subtitle',
                                     'burn_subtitles', 'upload_video', 'check_episode_upload', 'publish_episode'])
            self.assertEqual(calls[-3:], ['upload_video', 'check_episode_upload', 'publish_episode'])

    def test_check_then_post_skips_downloads_and_checks_first(self):
        with tempfile.TemporaryDirectory() as tmp, patch('main.download_video') as download, patch('main.check_episode_upload', return_value='IGEN'), patch('main.publish_episode', return_value='reddit-url') as post:
            self.assertEqual(main.run_pipeline(episode=26, directory=tmp, check_only=True, reddit=True), 0)
            download.assert_not_called()
            post.assert_called_once_with(episode=26, directory=tmp)
            self.assertIn('KÉSZ | 6. Reddit-posztolás | reddit-url', (Path(tmp) / 'pipeline.log').read_text())

    def test_failed_check_prevents_post_and_reddit_error_is_sixth_phase(self):
        for check_error in (True, False):
            with tempfile.TemporaryDirectory() as tmp, patch('main.check_episode_upload', side_effect=RuntimeError('Nem kész') if check_error else None), patch('main.publish_episode', side_effect=RuntimeError('Reddit hiba')) as post:
                self.assertEqual(main.run_pipeline(episode=25, directory=tmp, check_only=True, reddit=True), 1)
                log = (Path(tmp) / 'pipeline.log').read_text()
                if check_error:
                    post.assert_not_called()
                    self.assertIn('LEÁLLT | 5.', log)
                else:
                    self.assertIn('LEÁLLT | 6.', log)

    def test_check_only_without_flag_never_posts(self):
        with tempfile.TemporaryDirectory() as tmp, patch('main.check_episode_upload'), patch('main.publish_episode') as post:
            self.assertEqual(main.run_pipeline(episode=25, directory=tmp, check_only=True), 0)
            post.assert_not_called()

    def test_missing_subreddit_fails_before_posting(self):
        with tempfile.TemporaryDirectory() as tmp, patch.dict('os.environ', {'REDDIT_SUBREDDIT': ''}), patch('reddit_poster.post_text') as post:
            (Path(tmp) / 'Daha17_25_1080p.videa.json').write_text(json.dumps({'status': 'complete', 'vcode': 'abcdefghijkl1234'}))
            with self.assertRaisesRegex(ValueError, 'REDDIT_SUBREDDIT'):
                publish_episode(episode=25, directory=tmp)
            post.assert_not_called()
