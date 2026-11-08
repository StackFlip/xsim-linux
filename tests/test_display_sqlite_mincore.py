import unittest
from unittest.mock import patch
from tools import measure_display_sqlite_mincore as observer
from tools import measure_bootstrap_springboard_mapdb as renderer
from tests import test_bootstrap_diagnostic_mode as signals


class SQLiteMincoreTests(unittest.TestCase):
    def test_return_rotation_and_validation_fit_hardware(self):
        cfg = observer.configuration(dict(pid=1, start='2'), 'springboard')
        active = {'ca_commit', 'applications_loaded'}
        for name in ['applications_loaded', 'mincore', 'mincore_return',
                     'mincore', 'mincore_return', 'tokenizer_validated']:
            self.assertIn(name, active)
            active.remove(name)
            spec = cfg['stages'][name]
            active.difference_update(spec.get('remove', []))
            active.update(spec.get('static_add', []))
            active.update(spec.get('add', []))
            self.assertLessEqual(len(active), 4)
        self.assertEqual(active, {'ca_commit'})
        script = renderer.render(cfg)
        self.assertIn('def tsd_errno()', script)
        self.assertIn('def mapping_row(', script)

    def test_exact_renderer_signals_trap_fault(self):
        with patch.object(signals, 'controller', renderer), patch.object(signals, 'render', renderer.render):
            signals.DiagnosticModeTests().test_engine_passes_rt_trap_fault_and_detaches()


if __name__ == '__main__':
    unittest.main()
