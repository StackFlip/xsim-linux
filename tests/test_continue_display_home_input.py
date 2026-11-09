import signal
import unittest
from unittest.mock import patch
from tools import continue_display_home_input as task

class ContinuationTests(unittest.TestCase):
    def test_reused_pid_never_signalled(self):
        before=dict(pid=5,start='7')
        with patch.object(task,'lifetime',return_value=dict(pid=5,start='8')),patch.object(task.os,'kill') as kill:
            with self.assertRaises(RuntimeError):task.checked_signal(before,signal.SIGSTOP)
            kill.assert_not_called()

    def test_existing_observer_requires_same_lifetime(self):
        before=dict(pid=5,start='7')
        with patch.object(task,'lifetime',return_value=before):
            self.assertIsNone(task.ExistingObserver(before).poll())
        with patch.object(task,'lifetime',side_effect=FileNotFoundError):
            self.assertEqual(task.ExistingObserver(before).poll(),1)
