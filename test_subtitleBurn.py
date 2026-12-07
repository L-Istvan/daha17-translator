"""Ráégetés, újraindítás és hibák ellenőrzése külső szolgáltatások nélkül."""

import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from subtitleBurn import burn_subtitles


SRT = '1\n00:00:00,100 --> 00:00:00,900\nÁrvíztűrő tükörfúrógép\n'


class SubtitleBurnTests(unittest.TestCase):
    def inputs(self, directory):
        video = Path(directory) / 'Daha17_25_1080p.mp4'
        subtitle = video.with_suffix('.hu.srt')
        video.write_bytes(b'original-video')
        subtitle.write_text(SRT, encoding='utf-8')
        return video, subtitle

    def encode(self, command, **kwargs):
        Path(command[-1]).write_bytes(b'burned-video')

    def test_completed_output_is_reused_and_changed_subtitle_is_rebuilt(self):
        with tempfile.TemporaryDirectory() as tmp:
            video, subtitle = self.inputs(tmp)
            with patch('subtitleBurn.shutil.which', return_value='/usr/bin/ffmpeg'), patch('subtitleBurn.subprocess.run', side_effect=self.encode) as encode:
                output = burn_subtitles(video, subtitle)
                self.assertEqual(output.name, 'Daha17_25_1080p.hu.mp4')
                before = output.stat().st_mtime_ns
                self.assertEqual(burn_subtitles(video, subtitle), output)
                self.assertEqual(output.stat().st_mtime_ns, before)
                encode.assert_called_once()
                subtitle.write_text(SRT.replace('Árvíztűrő', 'Másik'), encoding='utf-8')
                burn_subtitles(video, subtitle)
                self.assertEqual(encode.call_count, 2)
            self.assertEqual(video.read_bytes(), b'original-video')

    def test_changed_output_or_source_is_rebuilt(self):
        for change in ('video', 'output'):
            with self.subTest(change=change), tempfile.TemporaryDirectory() as tmp:
                video, subtitle = self.inputs(tmp)
                with patch('subtitleBurn.shutil.which', return_value='/usr/bin/ffmpeg'), patch('subtitleBurn.subprocess.run', side_effect=self.encode) as encode:
                    output = burn_subtitles(video, subtitle)
                    (video if change == 'video' else output).write_bytes(b'changed')
                    burn_subtitles(video, subtitle)
                    self.assertEqual(encode.call_count, 2)

    def test_failed_or_interrupted_encoding_never_promotes_partial_file(self):
        for error in (subprocess.CalledProcessError(1, 'ffmpeg'), KeyboardInterrupt()):
            with self.subTest(error=type(error).__name__), tempfile.TemporaryDirectory() as tmp:
                video, subtitle = self.inputs(tmp)
                output = video.with_name(video.stem + '.hu.mp4')
                output.write_bytes(b'previous-output')
                def fail(command, **kwargs):
                    Path(command[-1]).write_bytes(b'partial')
                    raise error
                with patch('subtitleBurn.shutil.which', return_value='/usr/bin/ffmpeg'), patch('subtitleBurn.subprocess.run', side_effect=fail):
                    with self.assertRaises(KeyboardInterrupt if isinstance(error, KeyboardInterrupt) else RuntimeError):
                        burn_subtitles(video, subtitle)
                self.assertEqual(output.read_bytes(), b'previous-output')
                self.assertFalse(output.with_suffix('.burn.json').exists())
                self.assertFalse(list(Path(tmp).glob('.subtitle-burn-*')))

    def test_uploaded_file_is_not_overwritten_if_inputs_change(self):
        with tempfile.TemporaryDirectory() as tmp:
            video, subtitle = self.inputs(tmp)
            with patch('subtitleBurn.shutil.which', return_value='/usr/bin/ffmpeg'), patch('subtitleBurn.subprocess.run', side_effect=self.encode) as encode:
                output = burn_subtitles(video, subtitle)
                output.with_suffix('.videa.json').write_text('{}')
                burn_subtitles(video, subtitle)
                subtitle.write_text(SRT + '\n', encoding='utf-8')
                with self.assertRaisesRegex(RuntimeError, 'korábbi feltöltést'):
                    burn_subtitles(video, subtitle)
                encode.assert_called_once()

    def test_empty_subtitle_and_missing_ffmpeg_prevent_encoding(self):
        with tempfile.TemporaryDirectory() as tmp:
            video, subtitle = self.inputs(tmp)
            with patch('subtitleBurn.subprocess.run') as encode, patch('subtitleBurn.shutil.which', return_value=None):
                with self.assertRaisesRegex(RuntimeError, 'FFmpeg'):
                    burn_subtitles(video, subtitle)
                subtitle.write_text('', encoding='utf-8')
                with self.assertRaises(ValueError):
                    burn_subtitles(video, subtitle)
                encode.assert_not_called()

    @unittest.skipUnless(shutil.which('ffmpeg') and shutil.which('ffprobe'), 'FFmpeg/ffprobe szükséges')
    def test_real_burn_renders_hungarian_text_and_preserves_audio(self):
        with tempfile.TemporaryDirectory(prefix="felirat á'[,: ") as tmp:
            video, subtitle = self.inputs(tmp)
            subprocess.run(['ffmpeg', '-nostdin', '-v', 'error', '-y',
                            '-f', 'lavfi', '-i', 'color=black:s=640x360:r=10:d=1',
                            '-f', 'lavfi', '-i', 'sine=frequency=440:duration=1',
                            '-c:v', 'libx264', '-c:a', 'aac', str(video)], check=True)
            output = burn_subtitles(video, subtitle)
            info = json.loads(subprocess.check_output(['ffprobe', '-v', 'error', '-show_streams',
                                                       '-of', 'json', str(output)]))
            self.assertEqual([stream['codec_type'] for stream in info['streams']], ['video', 'audio'])
            self.assertEqual(info['streams'][1]['codec_name'], 'aac')
            frame = subprocess.check_output(['ffmpeg', '-nostdin', '-v', 'error', '-ss', '0.5',
                                             '-i', str(output), '-frames:v', '1',
                                             '-pix_fmt', 'gray', '-f', 'rawvideo', '-'])
            self.assertEqual(len(frame), 640 * 360)
            self.assertGreater(sum(pixel > 200 for pixel in frame[640 * 250:]), 100)
            with patch('subtitleBurn.subprocess.run', side_effect=AssertionError('Újrakódolás')):
                self.assertEqual(burn_subtitles(video, subtitle), output)
