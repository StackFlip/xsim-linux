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

    def test_committed_export_rejects_changed_product_byte_and_allows_only_named_overrides(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            for name in suite.OWN:
                (root/name).parent.mkdir(parents=True, exist_ok=True)
                (root/name).write_text('validation wrapper')
            product = root/'product.py'
            product.write_text('committed')
            expected = {'product.py': suite.suite.sha(product)}
            self.assertEqual(suite.verify_committed(root, expected)['mismatches'], [])
            product.write_text('live WIP')
            with self.assertRaisesRegex(ValueError, 'committed export mismatch'):
                suite.verify_committed(root, expected)

    def test_scope_is_explicit_corrected_commit(self):
        self.assertEqual(suite.BASE, '44acdea0a27b0c8adb9f8797fb2b1cec2ae897cf')

    def test_committed_symlink_uses_git_link_bytes(self):
        import hashlib
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            for name in suite.OWN:
                (root/name).parent.mkdir(parents=True, exist_ok=True)
                (root/name).write_text('wrapper')
            (root/'CLAUDE.md').write_text('instructions')
            (root/'AGENTS.md').symlink_to('CLAUDE.md')
            expected = {'AGENTS.md': hashlib.sha256(b'CLAUDE.md').hexdigest()}
            self.assertEqual(suite.verify_committed(root, expected)['mismatches'], [])

    def test_work_path_reserves_space_for_real_unix_fixture_sockets(self):
        suite.validate_work_path(Path('/mnt/DATA/xsim-linux-cache/nr2s'))
        with self.assertRaisesRegex(ValueError, 'short private DATA'):
            suite.validate_work_path(Path('/mnt/DATA/xsim-linux-cache/native-stable-full-suite-20261028-r2/attempt-2'))

    def test_discovery_summary_uses_outer_result_after_nested_fixture_failure(self):
        match = suite.discovery_match('Ran 4 tests in 5.333s\nFAILED (failures=1)\nRan 1122 tests in 953.346s\nFAILED (failures=1)')
        self.assertEqual((int(match[1]), float(match[2])), (1122, 953.346))
        self.assertIsNone(suite.discovery_match('interrupted'))
