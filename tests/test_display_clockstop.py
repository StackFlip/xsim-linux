import tempfile
import json
from pathlib import Path
import unittest
from unittest.mock import patch
from tools import measure_display_clockstop as observer
from tests import test_bootstrap_diagnostic_mode as signals


class ClockStopTests(unittest.TestCase):
    def test_three_boundaries_require_home_and_reset_on_presentation(self):
        gate = observer.ClockStop('/unused')
        self.assertIsNone(gate.consume({'sequence': 1}, '', 61))
        self.assertIsNone(gate.reason(999))
        self.assertIsNone(gate.consume({'sequence': 2}, 'Calendar Settings', 121))
        self.assertIsNone(gate.reason(299))
        self.assertIsNotNone(gate.reason(300))
        self.assertIsNone(gate.consume({'sequence': 3}, '', 300))
        self.assertIsNone(gate.reason(479))
        self.assertIsNotNone(gate.reason(480))

    def test_four_slots_and_dirty_abi(self):
        cfg = observer.configuration(dict(pid=1, start='2'), 'backboardd')
        self.assertEqual(len(cfg['initial']), 4)
        self.assertEqual(cfg['stages']['did_commit']['capture']['changed'], 'rsi & 255')
        self.assertTrue(cfg['stages']['update_tick']['once'])
        self.assertNotIn('next_address', cfg['stages']['update_tick'])
        self.assertEqual(cfg['stages']['update_return']['vm'], 0x28434a)
        self.assertEqual(cfg['stages']['update_return']['static_add'], ['update_tick'])
        self.assertIn('BP_HARDWARE_BREAKPOINT', observer.render(cfg))

    def test_unsaved_presentation_resets_quiet_interval(self):
        with tempfile.TemporaryDirectory() as tmp:
            gate = observer.ClockStop(tmp)
            gate.consume({'sequence': 2}, 'Calendar Settings', 121)
            Path(tmp, 'viewer-report.json').write_text(json.dumps({'sequence': '3'}))
            self.assertIsNone(gate.check(301))
            self.assertEqual(gate.quiet_since, 301)

    def test_full_path_arms_at_first_selected_owner_commit(self):
        with patch.dict('os.environ', XSIM_DISPLAY_CLOCK_OWNER='113'):
            cfg = observer.configuration(dict(pid=1, start='2'), 'backboardd')
        self.assertEqual(cfg['initial'], ['await_springboard'])
        gate = cfg['stages']['await_springboard']
        self.assertTrue(gate['once'])
        self.assertIn('== 113', gate['accept'])
        self.assertEqual(gate['static_add'],
                         ['commit_receive', 'did_commit', 'update_tick', 'renderer_entry'])

    def test_exact_renderer_signals_trap_fault(self):
        with patch.object(signals, 'controller', observer), patch.object(signals, 'render', observer.render):
            signals.DiagnosticModeTests().test_engine_passes_rt_trap_fault_and_detaches()
