"""Aux-only routing and complete exported byte inventory."""
from pathlib import Path
import tempfile
import unittest
from tools import run_native_test_suite as suite


class NativeSuiteTests(unittest.TestCase):
    def test_route_binds_label_imports_and_program_to_export(self):
        source = Path('/frozen/source')
        command = suite.route(['exec', '--env', 'PYTHONPATH=/workspace:/workspace/tests',
                               'xsim-bootstrap', '/usr/bin/python3', '-B', '/workspace/tools/fixture.py'], source)
        self.assertIn('xsim-native-aux', command)
        self.assertNotIn('xsim-bootstrap', command)
        self.assertIn('PYTHONPATH=/frozen/source:/frozen/source/tests', command)
        self.assertEqual(command[-1], '/frozen/source/tools/fixture.py')
        self.assertIn(suite.PYTHON, command)

    def test_real_pid_namespace_fixture_is_permitted_without_mounts(self):
        result = suite.route(['exec', 'xsim-bootstrap', 'unshare', '--pid', '--fork', 'python3', '-c', 'pass'], Path('/frozen'))
        self.assertIn('xsim-native-aux', result)
        from tools.bootstrap_pid_counter import READ_COUNTER
        self.assertIn('xsim-native-aux', suite.route(['exec', 'xsim-bootstrap', 'python3', '-B', '-c', READ_COUNTER, '1', '1'], Path('/frozen')))
        with self.assertRaises(ValueError):
            suite.route(['exec', 'xsim-bootstrap', 'unshare', '--mount', 'true'], Path('/frozen'))

    def test_refuses_other_owners_runtime_mount_and_server(self):
        for args in (['start', 'xsim-native-aux'], ['exec', 'xsim-display', 'true'],
                     ['exec', 'xsim-native', 'true'], ['exec', 'xsim-native-aux', 'darling', 'shell'],
                     ['exec', 'xsim-bootstrap', 'sh', '-c', 'mount /dev/foo /tmp/foo'],
                     ['exec', 'xsim-bootstrap', 'systemctl', 'restart', 'darlingserver']):
            with self.subTest(args=args), self.assertRaises(ValueError):
                suite.route(args, Path('/frozen'))

    def test_inventory_includes_new_untracked_program_config_and_test(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            for name in ('new.py', 'new.json', 'test_new.py', 'native.c'):
                (root/name).write_text(name)
            self.assertEqual(set(suite.manifest(root)), {'new.py', 'new.json', 'test_new.py', 'native.c'})
            before = suite.manifest(root)
            (root/'new.json').write_text('changed')
            self.assertNotEqual(before, suite.manifest(root))
