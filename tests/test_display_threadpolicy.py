import unittest
from unittest.mock import patch
from tools import measure_display_threadpolicy as observer
from tests import test_bootstrap_diagnostic_mode as signals


class ThreadPolicyObservationTests(unittest.TestCase):
    def test_persistent_commit_has_no_thread_rotation(self):
        cfg = observer.configuration(dict(pid=1, start='2'), 'backboardd')
        self.assertEqual(cfg['initial'], ['commit_receive'])
        self.assertEqual(set(cfg['stages']), {'commit_receive'})
        self.assertFalse(cfg['stages']['commit_receive']['once'])
        self.assertFalse(cfg['profile_threads'])
        self.assertNotIn('static_add', cfg['stages']['commit_receive'])
        self.assertIn("if CONFIG.get('profile_threads', True): profile_sample()", observer.render(cfg))

    def test_exact_renderer_signals_trap_fault(self):
        with patch.object(signals, 'controller', observer), patch.object(signals, 'render', observer.render):
            signals.DiagnosticModeTests().test_engine_passes_rt_trap_fault_and_detaches()
