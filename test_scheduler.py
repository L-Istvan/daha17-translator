"""Heti vezérlés időutazó tesztórával, hálózat és valódi publikálás nélkül."""
from datetime import datetime
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import main
from pipelineLock import AlreadyRunning, exclusive_lock
from scheduler import BUDAPEST, Scheduler, after_hours, timestamp, weekly_start
from translationStorage import atomic_json


class SchedulerTests(unittest.TestCase):
    def test_new_scheduler_initializes_from_latest_without_fixed_episode(self):
        self.latest.return_value = 30
        other = self.directory / 'new'
        other.mkdir()
        fresh = Scheduler(other, now=lambda: self.time)
        fresh.initialize(None)
        self.assertEqual(fresh.state['episode'], 30)

    def test_stale_saved_episode_is_replaced_with_latest_before_processing(self):
        self.latest.return_value = 30
        with patch.object(self.scheduler, 'execute', return_value=1) as execute:
            self.scheduler.tick()
            execute.assert_called_once()
        self.assertEqual(self.scheduler.state['episode'], 30)
        command = self.scheduler.command()
        self.assertEqual(command[command.index('--episode') + 1], '30')

    def test_latest_network_failure_waits_instead_of_processing_old_episode(self):
        self.latest.side_effect = OSError('network unavailable')
        with patch.object(self.scheduler, 'execute') as execute:
            self.scheduler.tick()
            execute.assert_not_called()
        self.assertEqual(timestamp(self.scheduler.state['next_run_at']), after_hours(self.time, 2))

    def test_uploaded_episode_verification_is_completed_without_switching_video(self):
        self.summary(uploaded=True)
        self.latest.return_value = 30
        self.scheduler.tick(lambda: 1)
        self.assertEqual(self.scheduler.state['episode'], 26)
        self.latest.assert_not_called()

    def setUp(self):
        latest = patch('scheduler.latest_episode', return_value=26)
        self.latest = latest.start()
        self.addCleanup(latest.stop)
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.directory = Path(self.temp.name)
        self.time = datetime(2026, 12, 2, 8, tzinfo=BUDAPEST)  # Szerda.
        self.scheduler = Scheduler(self.directory, 26, headed=True, now=lambda: self.time)
        self.scheduler.initialize(26)

    def summary(self, *, uploaded=False, checked=False, posted=False, error=None, upload_time=None):
        stages = {}
        if uploaded:
            stages['videa_upload'] = {'status': 'completed', 'finished_at': (upload_time or self.time).isoformat()}
        if checked:
            stages['videa_check'] = {'status': 'completed', 'finished_at': self.time.isoformat()}
        if posted:
            stages['reddit_post'] = {'status': 'completed', 'finished_at': self.time.isoformat()}
        if error:
            stages['reddit_post' if checked else 'videa_check'] = {'status': 'failed', 'error': {'message': error}}
        atomic_json(self.directory / f'Daha17_{self.scheduler.state["episode"]}_status.json',
                    {'schema_version': 1, 'episode': self.scheduler.state['episode'], 'stages': stages})

    def test_not_started_before_wednesday_morning(self):
        for when in (datetime(2026, 11, 30, 12, tzinfo=BUDAPEST),
                     datetime(2026, 12, 1, 23, tzinfo=BUDAPEST),
                     datetime(2026, 12, 2, 7, 59, tzinfo=BUDAPEST)):
            with self.subTest(time=when):
                self.time = when
                with patch.object(self.scheduler, 'execute') as execute:
                    self.scheduler.tick()
                    execute.assert_not_called()

    def test_missing_episode_retries_every_two_hours(self):
        with patch.object(self.scheduler, 'execute', return_value=1) as execute:
            self.scheduler.tick()
            self.assertEqual(self.scheduler.state['status'], 'searching')
            self.assertEqual(timestamp(self.scheduler.state['next_run_at']), after_hours(self.time, 2))
            self.time = after_hours(self.time, 1)
            self.scheduler.tick()
            self.assertEqual(execute.call_count, 1)
            self.time = after_hours(self.time, 1)
            self.scheduler.tick()
            self.assertEqual(execute.call_count, 2)
            self.assertIsNone(self.scheduler.state['deadline_at'])
            self.assertEqual(self.scheduler.state['episode'], 26)

    def test_upload_changes_interval_and_retries_only_five_and_six(self):
        def upload():
            self.summary(uploaded=True, error='Feldolgozás alatt')
            return 1
        self.scheduler.tick(upload)
        self.assertEqual(self.scheduler.state['status'], 'verifying')
        self.assertEqual(timestamp(self.scheduler.state['next_run_at']), after_hours(self.time, 1))
        self.assertEqual(timestamp(self.scheduler.state['deadline_at']), after_hours(self.time, 48))
        self.assertIn('--check-videa', self.scheduler.command())
        self.assertIn('--post-reddit', self.scheduler.command())
        self.assertIn('--headed', self.scheduler.command())
        deadline = self.scheduler.state['deadline_at']
        self.time = after_hours(self.time, 1)
        self.scheduler.tick(lambda: 1)
        self.assertEqual(self.scheduler.state['deadline_at'], deadline)

    def test_deadline_stops_without_another_attempt_or_episode_increment_and_logs_cause(self):
        self.summary(uploaded=True, checked=True, error='Lejárt Reddit-belépés')
        self.scheduler.tick(lambda: 1)
        self.time = after_hours(self.time, 48)
        with patch.object(self.scheduler, 'execute') as execute:
            self.scheduler.tick()
            execute.assert_not_called()
        self.assertEqual(self.scheduler.state['status'], 'stopped')
        self.assertEqual(self.scheduler.state['episode'], 26)
        self.assertIsNone(self.scheduler.state['next_run_at'])
        self.assertIn('Lejárt Reddit-belépés', self.scheduler.state['stop_reason'])
        log = (self.directory / 'scheduler.log').read_text()
        self.assertIn('LEÁLLT', log)
        self.assertIn('reddit_post', log)
        self.assertIn('Lejárt Reddit-belépés', log)
        self.time = after_hours(self.time, 7 * 24)
        with patch.object(self.scheduler, 'execute') as execute:
            self.scheduler.tick()
            execute.assert_not_called()

    def test_both_five_and_six_required_before_next_week(self):
        self.summary(uploaded=True, checked=True)
        self.scheduler.tick(lambda: 1)
        self.assertEqual(self.scheduler.state['episode'], 26)
        self.time = after_hours(self.time, 1)
        def posted():
            self.summary(uploaded=True, checked=True, posted=True)
            return 0
        self.scheduler.tick(posted)
        self.assertEqual(self.scheduler.state['episode'], 27)
        self.assertEqual(self.scheduler.state['status'], 'waiting')
        self.assertEqual(timestamp(self.scheduler.state['next_run_at']), datetime(2026, 12, 9, 8, tzinfo=BUDAPEST))
        self.assertEqual(self.scheduler.state['last_cycle']['episode'], 26)
        self.time = datetime(2026, 12, 8, 23, tzinfo=BUDAPEST)
        with patch.object(self.scheduler, 'execute') as execute:
            self.scheduler.tick()
            execute.assert_not_called()
        self.time = datetime(2026, 12, 9, 8, tzinfo=BUDAPEST)
        with patch.object(self.scheduler, 'execute', return_value=1) as execute:
            self.scheduler.tick()
            execute.assert_called_once()
            self.assertNotIn('--check-videa', self.scheduler.command())
            self.assertEqual(self.scheduler.state['episode'], 27)

    def test_existing_completed_episode_is_not_posted_again_even_after_deadline(self):
        self.summary(uploaded=True, checked=True, posted=True, upload_time=after_hours(self.time, -72))
        with patch.object(self.scheduler, 'execute') as execute:
            self.scheduler.tick()
            execute.assert_not_called()
        self.assertEqual(self.scheduler.state['episode'], 27)

    def test_restart_after_next_wednesday_does_not_wait_an_extra_week(self):
        self.summary(uploaded=True, checked=True, posted=True)
        self.time = datetime(2026, 12, 9, 10, tzinfo=BUDAPEST)
        self.scheduler.tick(lambda: self.fail('Kész részt újra feldolgozott'))
        self.assertEqual(timestamp(self.scheduler.state['next_run_at']), datetime(2026, 12, 9, 8, tzinfo=BUDAPEST))
        with patch.object(self.scheduler, 'execute', return_value=1) as execute:
            self.scheduler.tick()
            execute.assert_called_once()
            self.assertEqual(self.scheduler.state['episode'], 27)

    def test_restart_keeps_episode_next_run_and_deadline(self):
        self.summary(uploaded=True, error='Nem kész')
        self.scheduler.tick(lambda: 1)
        saved = self.scheduler.state.copy()
        restarted = Scheduler(self.directory, 99, now=lambda: self.time)
        restarted.initialize(99)
        self.assertEqual(restarted.state, saved)
        with patch.object(restarted, 'execute') as execute:
            restarted.tick()
            execute.assert_not_called()

    def test_deadline_survives_restart_after_downtime(self):
        self.summary(uploaded=True, error='Hiányzó felirat')
        self.scheduler.tick(lambda: 1)
        self.time = after_hours(self.time, 50)
        restarted = Scheduler(self.directory, now=lambda: self.time)
        restarted.initialize(26)
        restarted.tick(lambda: self.fail('Határidő után elindult'))
        self.assertEqual(restarted.state['status'], 'stopped')

    def test_deadline_is_capped_when_last_retry_takes_longer(self):
        self.summary(uploaded=True, error='Nem kész', upload_time=after_hours(self.time, -47.5))
        self.scheduler.tick(lambda: 1)
        self.assertEqual(self.scheduler.state['next_run_at'], self.scheduler.state['deadline_at'])

    def test_late_upload_gets_its_own_48_hours(self):
        self.time = datetime(2026, 12, 5, 13, tzinfo=BUDAPEST)
        self.summary(uploaded=True, error='Nem kész')
        self.scheduler.tick(lambda: 1)
        self.assertEqual(timestamp(self.scheduler.state['deadline_at']), datetime(2026, 12, 7, 13, tzinfo=BUDAPEST))

    def test_resume_requires_explicit_request_and_gives_same_episode_a_new_window(self):
        self.summary(uploaded=True, error='Nem kész', upload_time=after_hours(self.time, -49))
        self.scheduler.tick(lambda: 1)
        self.assertEqual(self.scheduler.state['status'], 'stopped')
        self.scheduler.resume()
        self.assertEqual(self.scheduler.state['episode'], 26)
        self.assertEqual(self.scheduler.state['status'], 'verifying')
        self.assertEqual(timestamp(self.scheduler.state['deadline_at']), after_hours(self.time, 48))
        with self.assertRaises(ValueError):
            self.scheduler.resume()

    def test_corrupt_state_and_corrupt_summary_are_not_overwritten(self):
        self.scheduler.path.write_text('{broken')
        with self.assertRaises(ValueError):
            self.scheduler.load()
        self.assertEqual(self.scheduler.path.read_text(), '{broken')
        path = self.directory / 'Daha17_26_status.json'
        path.write_text('{broken')
        with self.assertRaises(ValueError):
            self.scheduler.tick(lambda: self.fail('Sérült állapot mellett elindult'))
        self.assertEqual(path.read_text(), '{broken')

    def test_locks_prevent_duplicate_scheduler_and_manual_pipeline_runs(self):
        with exclusive_lock(self.directory / '.scheduler.lock'):
            with self.assertRaises(AlreadyRunning), exclusive_lock(self.directory / '.scheduler.lock'):
                pass
        with exclusive_lock(self.directory / '.pipeline.lock'), patch('main._run_pipeline') as run:
            self.assertEqual(main.run_pipeline(directory=self.directory), 75)
            run.assert_not_called()
        # Leállás után a lockfájl megmaradhat, de a zár felszabadul.
        with exclusive_lock(self.directory / '.pipeline.lock'):
            pass

    def test_weekly_clock_is_budapest_and_deadline_measures_48_elapsed_hours_across_dst(self):
        start = datetime(2026, 10, 24, 8, tzinfo=BUDAPEST)
        end = after_hours(start, 48)
        self.assertEqual(end.timestamp() - start.timestamp(), 48 * 3600)
        next_start = weekly_start(start, next_week=True)
        self.assertEqual((next_start.weekday(), next_start.hour), (2, 8))
        self.assertEqual(next_start.utcoffset().total_seconds(), 3600)

    def test_subprocess_enforces_deadline_during_fifth_or_sixth_phase(self):
        self.summary(uploaded=True, error='Nem kész')
        self.scheduler.observe_upload(self.scheduler.summary()['stages'])
        self.time = after_hours(self.time, 48)
        with patch('scheduler.subprocess.Popen') as popen, patch.object(self.scheduler, 'stop_child') as stop:
            child = popen.return_value.__enter__.return_value
            child.poll.return_value = None
            self.assertEqual(self.scheduler.execute(), 124)
            stop.assert_called_once_with(child)

    def test_running_child_is_polled_with_sleep_and_upload_is_persisted_immediately(self):
        with patch('scheduler.subprocess.Popen') as popen, patch('scheduler.clock.sleep') as sleep:
            child = popen.return_value.__enter__.return_value
            child.poll.side_effect = [None, None, 1]
            child.returncode = 1
            def wait(seconds):
                self.assertEqual(seconds, 5)
                self.summary(uploaded=True, error='Feldolgozás alatt')
            sleep.side_effect = wait
            self.assertEqual(self.scheduler.execute(), 1)
            self.assertEqual(sleep.call_count, 2)
            saved = json.loads(self.scheduler.path.read_text())
            self.assertEqual(timestamp(saved['deadline_at']), after_hours(self.time, 48))
