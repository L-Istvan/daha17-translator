"""Offline regressziók a konténer biztonsági előfeltételeihez."""
import json
from pathlib import Path
import runpy
import tempfile
import types
import unittest
from unittest.mock import patch

from containerCheck import private_path
from rotatingLog import append_log


class ContainerSecurityTests(unittest.TestCase):
    def test_reddit_build_patch_preserves_sandbox_and_rejects_changed_upstream(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'poster.py'
            path.write_text('playwright.chromium.launch(headless=headless)\nplaywright.chromium.launch(headless=False)')
            package = types.ModuleType('reddit_poster')
            package.__file__ = str(Path(directory) / '__init__.py')
            with patch.dict('sys.modules', {'reddit_poster': package}):
                script = str(Path(__file__).parent / 'docker/enable_reddit_sandbox.py')
                runpy.run_path(script)
                self.assertEqual(path.read_text().count('chromium_sandbox=True'), 2)
                with self.assertRaises(RuntimeError):
                    runpy.run_path(script)

    def test_log_rotation_keeps_two_backups_with_complete_json_records(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'usage.jsonl'
            for index in range(10):
                append_log(path, json.dumps({'index': index, 'text': 'árvíz'}), max_bytes=70)
            self.assertEqual(sorted(p.name for p in path.parent.iterdir()),
                             ['usage.jsonl', 'usage.jsonl.1', 'usage.jsonl.2'])
            values = [json.loads(p.read_text())['index'] for p in (path, Path(str(path) + '.1'), Path(str(path) + '.2'))]
            self.assertEqual(values, [9, 8, 7])

    def test_secret_permissions_and_symlinks_are_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'session.json'
            path.write_text('{}')
            path.chmod(0o600)
            private_path(path, 0o600)
            path.chmod(0o640)
            with self.assertRaises(RuntimeError):
                private_path(path, 0o600)
            link = path.with_name('link.json')
            path.chmod(0o600)
            link.symlink_to(path)
            with self.assertRaises(RuntimeError):
                private_path(link, 0o600)

    def test_upstream_patch_enables_sandbox_and_refuses_unexpected_source(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / 'upload.py').write_text('playwright.chromium.launch(headless=headless)')
            (root / 'session.py').write_text('playwright.chromium.launch(headless=False)')
            fake_package = types.ModuleType('videa_uploader')
            fake_package.__file__ = str(root / '__init__.py')
            with patch.dict('sys.modules', {'videa_uploader': fake_package}):
                runpy.run_path(str(Path(__file__).parent / 'docker/enable_uploader_sandbox.py'))
                for name in ('upload.py', 'session.py'):
                    self.assertIn('chromium_sandbox=True', (root / name).read_text())
                with self.assertRaises(RuntimeError):
                    runpy.run_path(str(Path(__file__).parent / 'docker/enable_uploader_sandbox.py'))
