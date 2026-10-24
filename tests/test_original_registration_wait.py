"""Registration must precede capture for the exact replay and parent."""
import json
from pathlib import Path
import tempfile
import threading
import time
import unittest

from tools.wait_original_registration import wait_for_registered


class OriginalRegistrationWaitTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.events = Path(self.temp.name) / 'events.jsonl'
        self.stop = Path(self.temp.name) / 'stop'
        self.parent = dict(pid=123, starttime='456')
        self.since = time.time() - 1
        self.row = dict(event='original-registered', round_id='round-34',
                        parent=self.parent, unix_time=time.time(), extra='preserved')

    def wait(self, **overrides):
        args = dict(round_id='round-34', parent=self.parent,
                    not_before=self.since, timeout=.15, poll_interval=.002)
        args.update(overrides)
        return wait_for_registered(self.events, self.stop, **args)

    def delayed(self, function):
        def writer():
            time.sleep(.025)
            function()
        thread = threading.Thread(target=writer)
        thread.start()
        self.addCleanup(thread.join)

    def test_worker_before_delayed_registration_preserves_complete_event(self):
        self.delayed(lambda: self.events.write_text(json.dumps(self.row) + '\n'))
        self.assertEqual(self.wait(), self.row)

    def test_partial_json_and_complete_json_without_newline_wait(self):
        self.events.write_text(json.dumps(self.row)[:20])
        def finish():
            self.events.write_text(json.dumps(self.row))
            time.sleep(.025)
            with self.events.open('a') as stream:
                stream.write('\n')
        self.delayed(finish)
        tick = time.monotonic()
        self.assertEqual(self.wait(), self.row)
        self.assertGreaterEqual(time.monotonic() - tick, .045)

    def test_wrong_round_parent_and_stale_events_cannot_arm(self):
        rows = [dict(self.row, round_id='round-33'),
                dict(self.row, parent=dict(pid=123, starttime='455')),
                dict(self.row, parent=dict(pid=124, starttime='456')),
                dict(self.row, unix_time=self.since - 1),
                dict(self.row, unix_time=float('nan')),
                dict(self.row, unix_time=time.time() + 100)]
        self.events.write_text('\n'.join(map(json.dumps, rows)) + '\n')
        with self.assertRaisesRegex(TimeoutError, 'deadline expired'):
            self.wait(timeout=.03)
        self.delayed(lambda: self.events.write_text(json.dumps(self.row) + '\n'))
        self.assertEqual(self.wait(), self.row)

    def test_malformed_or_nonobject_rows_are_total(self):
        self.events.write_text('{bad}\n[]\nnull\n' + json.dumps(self.row) + '\n')
        self.assertEqual(self.wait(), self.row)

    def test_expiry_is_bounded_and_expired_matching_event_cannot_arm(self):
        tick = time.monotonic()
        with self.assertRaisesRegex(TimeoutError, 'deadline expired'):
            self.wait(timeout=.025)
        self.assertLess(time.monotonic() - tick, .2)
        self.events.write_text(json.dumps(self.row) + '\n')
        with self.assertRaises(TimeoutError):
            self.wait(timeout=0)

    def test_stop_before_or_during_wait(self):
        self.stop.touch()
        self.events.write_text(json.dumps(self.row) + '\n')
        with self.assertRaisesRegex(RuntimeError, 'controller stopped'):
            self.wait()
        self.stop.unlink()
        self.events.unlink()
        self.delayed(self.stop.touch)
        with self.assertRaisesRegex(RuntimeError, 'controller stopped'):
            self.wait()

    def test_invalid_identity_or_bounds_fail_explicitly(self):
        for args in (dict(parent=dict(pid=0, starttime='1')),
                     dict(timeout=float('inf')), dict(poll_interval=0)):
            with self.subTest(args=args), self.assertRaises(ValueError):
                self.wait(**args)
