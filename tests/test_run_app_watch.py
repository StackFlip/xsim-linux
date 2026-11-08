import unittest
from pathlib import Path
from tools.run_app_watch import gate, command, PREFIX


class AppWatchRunTests(unittest.TestCase):
    def test_gate_refuses_load_and_concurrent_work(self):
        gate(5.9, '1 S sleep infinity\n2 Z python3 -m unittest')
        for load, rows in [(6, ''), (0, '2 S python3 -m unittest'),
                           (0, '3 S python3 tools/measure_example.py'),
                           (0, '4 S python3 tools/observe_example.py')]:
            with self.assertRaises(RuntimeError):
                gate(load, rows)

    def test_command_is_owner_and_prefix_explicit_and_bounded(self):
        args = command(Path('/tmp/fixture'), 'five')
        self.assertIn('xsim-native', args)
        self.assertIn('DPREFIX=' + str(PREFIX), args)
        self.assertIn('timeout', args)
        self.assertEqual(args[-2:], ['/Volumes/SystemRoot/tmp/fixture', 'five'])


class DisplayWatchSelectionTests(unittest.TestCase):
    def test_display_rejects_unqualified_snapshot_before_container_access(self):
        import json
        import tempfile
        from unittest.mock import patch
        from tools import run_app_watch as runner
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            work = root / 'kernel-display-role2-provider-20261108-r1'
            work.mkdir()
            (work / 'qualified-build.json').write_text(json.dumps({'snapshot_sha256': 'expected'}))
            with patch('sys.argv', ['run', '--role2', '--display']), \
                    patch.object(runner, 'DATA', root), patch.object(runner, 'sha', return_value='wrong'), \
                    patch.object(runner.subprocess, 'check_output') as execute, \
                    patch.object(runner, 'WORK'), patch.object(runner, 'PREFIX'), \
                    patch.object(runner, 'PROVIDER'), patch.object(runner, 'EVIDENCE'):
                with self.assertRaisesRegex(RuntimeError, 'qualified build'):
                    runner.main()
                execute.assert_not_called()


class RestoreHashTests(unittest.TestCase):
    def test_restore_requires_exact_bytes(self):
        import tempfile
        from tools.run_app_watch import verify_restored, sha
        with tempfile.TemporaryDirectory() as directory:
            backup = Path(directory)
            (backup / 'provider').write_bytes(b'original')
            line = (sha(backup / 'provider') + '  /installed/provider\n').encode()
            verify_restored(line, {'provider': '/installed/provider'}, backup)
            with self.assertRaisesRegex(RuntimeError, 'hash mismatch'):
                verify_restored(b'wrong  /installed/provider\n', {'provider': '/installed/provider'}, backup)
