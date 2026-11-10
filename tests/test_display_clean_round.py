import tempfile
from pathlib import Path
import unittest
from unittest.mock import patch
from tools import display_notify_timing as observer
from tools.display_clean_cadence import cadence
from tools.display_preferences_watch import identities
from tests import test_bootstrap_diagnostic_mode as signals


class CleanRoundTests(unittest.TestCase):
    def test_exact_renderer_signals_trap_fault(self):
        with patch.object(signals, 'controller', observer), patch.object(signals, 'render', observer.render):
            signals.DiagnosticModeTests().test_engine_passes_rt_trap_fault_and_detaches()

    def test_slots_and_rpc_sites(self):
        cfg=observer.configuration(dict(pid=17,start='2'),'springboard')
        self.assertEqual(len(cfg['initial']),4)
        self.assertEqual(cfg['stages']['send']['vm'],0x7b95)
        self.assertEqual(cfg['stages']['reply']['vm'],0x7b9a)
        self.assertFalse(cfg['profile_threads'])

    def test_cadence_requires_repetition_and_main_thread(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'log'
            p.write_text('\n'.join(f'2026-11-10 12:{i//6:02}:{i%6*10:02}.000001 SpringBoard[17:17] line' for i in range(12)))
            self.assertTrue(cadence(p)['reproduced'])
            p.write_text(p.read_text().replace('[17:17]','[17:18]'))
            self.assertFalse(cadence(p)['reproduced'])

    def test_notifyd_is_sampled_before_preferences(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'census'
            p.write_text('{"event":"exec-observed","pid":5,"images":{"/usr/sbin/notifyd":"sha"}}')
            self.assertEqual(identities(p)['notifyd']['pid'],5)

    def test_notify_stop_is_separate_from_display_lifecycle(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            with patch.object(observer.display, 'ROOT', root), patch.object(observer.display, 'select_lifecycle'), patch.object(observer, 'identities', return_value={'SpringBoard': {'pid': 17}}), patch.object(observer.display.lifecycle, 'observe') as observe:
                observer.main()
            self.assertEqual(observe.call_args.kwargs['stop_path'], root/'notify-stop')
            self.assertNotEqual(observe.call_args.kwargs['stop_path'], root/'observer-stop')
