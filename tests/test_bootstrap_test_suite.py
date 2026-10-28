"""Configuration and command boundaries for full bootstrap validation."""
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from tools import run_bootstrap_test_suite as suite


class BootstrapSuiteTests(unittest.TestCase):
    def test_fixture_roots_and_semaphore_creation_contract(self):
        with tempfile.TemporaryDirectory(dir=suite.LARGE) as tmp:
            work = Path(tmp).resolve()
            with patch.dict(os.environ, {'XSIM_OBSERVER_TEST_CONTAINER': 'wrong', 'PYTHONPATH': '/wrong'}):
                env = suite.fixture_environment(work)
            self.assertEqual(env['XSIM_OBSERVER_TEST_CONTAINER'], 'xsim-bootstrap')
            self.assertEqual(env['XSIM_DISPLAY_CA_TEST_CONTAINER'], 'xsim-bootstrap')
            self.assertEqual(env['PYTHONPATH'], str(suite.ROOT)+':'+str(suite.ROOT/'tests'))
            for key in suite.ROOTS:
                path = Path(env[key])
                self.assertEqual(path, path.resolve())
                self.assertTrue(path.is_relative_to(work))
            self.assertFalse(Path(env['XSIM_SEMAPHORE_OBSERVER_EVIDENCE']).exists())

    def test_guard_routes_real_exec_and_rejects_other_owners_and_runtime(self):
        args = suite.docker_argv(['exec', '--user', 'root', 'xsim-bootstrap', 'gdb', '--batch'])
        self.assertEqual(args[0], 'exec')
        self.assertIn('PYTHONDONTWRITEBYTECODE=1', args)
        for argv in (['restart', 'xsim-bootstrap'], ['exec', 'xsim-native', 'true'],
                     ['exec', 'xsim-bootstrap', 'sh', '-c', 'darling shell'],
                     ['exec', '-e', 'DPREFIX=/wrong', 'xsim-bootstrap', 'true'],
                     ['exec', '--unknown', 'xsim-bootstrap', 'true']):
            with self.subTest(argv=argv), self.assertRaises(ValueError):
                suite.docker_argv(argv)

    def test_record_preserves_actual_failure_streams_and_environment(self):
        with tempfile.TemporaryDirectory(dir=suite.LARGE) as tmp:
            directory = Path(tmp)
            command = ['/usr/bin/python3', '-c', 'import sys; print("out"); print("err", file=sys.stderr); sys.exit(7)']
            receipt = suite.record(directory, 'synthetic', command, {'PATH': '/usr/bin'})
            self.assertEqual(receipt['exit_code'], 7)
            self.assertEqual(receipt['command'], command)
            self.assertEqual(receipt['environment'], {'PATH': '/usr/bin'})
            self.assertEqual(Path(receipt['stdout']).read_text(), 'out\n')
            self.assertEqual(Path(receipt['stderr']).read_text(), 'err\n')
            self.assertEqual(receipt['stderr_sha256'], suite.sha(receipt['stderr']))
            self.assertEqual(json.loads((directory/'synthetic.json').read_text()), receipt)

    def test_gdb_diagnostic_data_is_distinct_from_shell_execution(self):
        argv = ['exec', 'xsim-bootstrap', 'gdb', '-ex',
                'python saved = ["docker", "exec", "darlingserver"]']
        self.assertEqual(suite.docker_argv(argv)[-4:], argv[-4:])
        for expression in ('shell docker restart xsim-bootstrap', '! darling shell'):
            with self.subTest(expression=expression), self.assertRaises(ValueError):
                suite.docker_argv(['exec', 'xsim-bootstrap', 'gdb', '-ex', expression])

    def test_discovery_command_and_source_coverage(self):
        self.assertEqual(suite.COMMAND, ['python3', '-m', 'unittest', 'discover', '-s', 'tests'])
        # The staged hook exports sources without the checkout's Git metadata.
        # Exercise the inventory against a real, isolated index in either context.
        paths = ('tools/run_bootstrap_test_suite.py',
                 'tests/test_bootstrap_test_suite.py', 'native/filesystem.c')
        with tempfile.TemporaryDirectory(dir=suite.LARGE) as tmp:
            repository = Path(tmp)
            for name in paths:
                target = repository/name
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes((suite.ROOT/name).read_bytes())
            subprocess.run(['git', '-C', str(repository), 'init', '-q'], check=True)
            subprocess.run(['git', '-C', str(repository), 'add', '--', *paths], check=True)
            with patch.object(suite, 'ROOT', repository):
                pins = suite.pins()
        self.assertIn('tools/run_bootstrap_test_suite.py', pins)
        self.assertIn('tests/test_bootstrap_test_suite.py', pins)
        self.assertIn('native/filesystem.c', pins)
