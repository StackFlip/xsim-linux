"""Qualify the receiving controller and private read-only directory view."""
from pathlib import Path
import unittest
from unittest.mock import patch

from tools import measure_bootstrap_applications_regular as controller
from tests import test_bootstrap_diagnostic_mode as signals


class ApplicationsRegularTests(unittest.TestCase):
    def test_static_call_chain_fits_four_hardware_slots(self):
        base = dict(images={'kernel': {}, 'original/CoreServicesInternal.framework/CoreServicesInternal': {}})
        with patch.object(controller, 'BASE_CONFIGURATION', return_value=base):
            cfg = controller.configuration(dict(pid=1, start='2'))
        active = set(cfg['initial'])
        for name in ('mi_lstat', 'mi_lstat_return', 'store_replace', 'atomic_swap',
                     'rename_raw', 'rename_raw_return', 'atomic_swap_return', 'store_replace_return'):
            self.assertIn(name, active)
            active.remove(name)
            active.update(cfg['stages'][name].get('static_add', []))
            self.assertLessEqual(len(active), 4)
        self.assertFalse(active)
        self.assertEqual(cfg['stages']['atomic_swap']['vm'], 0x2449b)
        self.assertEqual(cfg['stages']['rename_raw_return']['vm'], 0x447aa)
        self.assertEqual(cfg['stages']['mi_lstat_return']['vm'], 0x2488)

    def test_relocation_changes_owned_paths_and_keeps_apple_paths(self):
        data = dict(prefix=str(controller.OLD_PREFIX), overlay=str(controller.OLD/'overlay'),
                    original='/ios-mount-root/RuntimeRoot/Applications/Example.app/Info.plist')
        result = controller.relocate(data)
        self.assertEqual(result['prefix'], str(controller.PREFIX))
        self.assertEqual(result['overlay'], str(controller.PREPARED/'overlay'))
        self.assertEqual(result['original'], data['original'])
        self.assertEqual(data['prefix'], str(controller.OLD_PREFIX))

    def test_bind_is_read_only_and_reversed_in_the_same_namespace(self):
        descriptor = dict(source='/read-only/Applications', target='/owned/overlay/Applications')
        commands = controller.bind_commands(123, descriptor)
        self.assertEqual(commands[0], ['nsenter', '--target', '123', '--mount', '--',
            'mount', '--no-canonicalize', '--bind', descriptor['source'], descriptor['target']])
        self.assertEqual(commands[1][-2:], ['remount,bind,ro', descriptor['target']])
        self.assertEqual(controller.bind_commands(123, descriptor, True),
                         [['nsenter', '--target', '123', '--mount', '--', 'umount', descriptor['target']]])

    def test_reused_observer_passes_real_signals_fault_periodic_and_detach(self):
        with patch.object(signals, 'controller', controller), patch.object(signals, 'render', controller.render):
            for method in ('test_engine_passes_rt_trap_fault_and_detaches',
                           'test_periodic_samples_before_fault',
                           'test_stop_request_detaches_and_preserves_later_fault'):
                with self.subTest(method=method): getattr(signals.DiagnosticModeTests(), method)()


if __name__ == '__main__': unittest.main()
