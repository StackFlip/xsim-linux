import unittest
import tempfile
from pathlib import Path
from tools.display_launchd_death import stat_fields, stop_after_tap


class DeathStatTests(unittest.TestCase):
    def test_ui_shutdown_targets(self):
        from tools.display_launchd_death import target
        self.assertTrue(target('/runtime/Applications/Preferences.app/Preferences'))
        self.assertTrue(target('/runtime/System/Library/CoreServices/SpringBoard.app/SpringBoard'))
        self.assertFalse(target('/usr/bin/python sampler.py'))

    def test_wait_signal_and_exit(self):
        for status, result in ((11, -11), (6 | 128, -6), (7 << 8, 7)):
            fields = ['0']*50
            fields[0], fields[1], fields[19], fields[49] = 'Z', '42', '123', str(status)
            row = stat_fields('123 (name with ) paren) '+ ' '.join(fields))
            self.assertEqual(row['decoded_exit'], result)
            self.assertEqual(row['ppid'], 42)
            self.assertEqual(row['start_ticks'], '123')

    def test_live_is_not_an_exit(self):
        fields = ['0']*50
        fields[0] = 'S'
        self.assertIsNone(stat_fields('1 (live) '+' '.join(fields))['decoded_exit'])

    def test_tap_stops_without_second_input(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root/'tap.json').write_text('{}')
            stop_after_tap(root)
            self.assertTrue((root/'finish').exists())

    def test_passive_sampler_honors_interval_and_private_stop(self):
        import os
        from unittest.mock import patch
        from tools.display_launchd_death import sample
        with tempfile.TemporaryDirectory() as directory, tempfile.TemporaryDirectory() as proc:
            root = Path(directory)
            def stop(interval):
                self.assertEqual(interval, .5)
                (root/'census-stop').touch()
            with patch.dict(os.environ, XSIM_PROC_SAMPLE_INTERVAL='.5'), patch('tools.display_launchd_death.time.sleep', side_effect=stop):
                sample(root, Path(proc))
            self.assertTrue((root/'death-ready').exists())
