import json
from pathlib import Path
import tempfile
import unittest
from tools.display_notify_pause import pause_rows, relevant, stop_reason, target


class NotifyPauseTests(unittest.TestCase):
    def test_warning_capture_does_not_request_debug(self):
        from unittest.mock import patch
        from tools.display_notify_pause import configure_logging
        with tempfile.TemporaryDirectory() as directory:
            with patch.dict('os.environ', {'XSIM_PASSIVE_SERVER_LOG_LEVEL': 'warning'}):
                configure_logging(directory)
            self.assertEqual((Path(directory)/'server-log-level').read_text(), 'warning\n')

    def test_selection(self):
        self.assertTrue(target('/runtime/usr/sbin/notifyd'))
        self.assertFalse(target('/usr/bin/python observer.py'))
        self.assertTrue(relevant('[1.0] sending kmsg to pid 89', {89, 69926}))
        self.assertTrue(relevant('[1.0] timer fired', set()))
        self.assertFalse(relevant('[1.0] from PID 12', {89}))
        self.assertFalse(relevant('[1.0] Received call #60 from PID 12', {60}))
        self.assertTrue(relevant('[1.0] from PID 83239 (60)', {60}))

    def test_container_created_marker_is_not_retouched(self):
        from unittest.mock import Mock
        from tools.run_display_fixedroot import request_stop
        marker = Mock()
        marker.exists.return_value = True
        marker.touch.side_effect = PermissionError('root-owned marker')
        request_stop(marker)
        marker.touch.assert_not_called()
        marker.exists.return_value = False
        marker.touch.side_effect = None
        request_stop(marker)
        marker.touch.assert_called_once()

    def test_only_complete_main_thread_pauses(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root/'ui-logs').mkdir()
            path = root/'ui-logs/com.apple.SpringBoard.stderr.log'
            path.write_text('\n'.join(
                f'2026-11-10 12:00:{s:02d}.000000 SpringBoard[89:89] message'
                for s in (0, 10, 20)))
            self.assertEqual(len(pause_rows(path)), 2)
            self.assertIsNone(stop_reason(root))
            with path.open('a') as out:
                out.write('\n2026-11-10 12:00:25.000000 SpringBoard[89:99] worker')
                out.write('\n2026-11-10 12:00:30.000000 SpringBoard[89:89] main')
            self.assertIn('three complete', stop_reason(root))
            self.assertEqual(len(json.loads((root/'pause-gaps.json').read_text())), 3)
