"""Receipt refusals must precede even the controller's first sentinel write."""
import copy
import json
from pathlib import Path
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'tools'))
import launch_qualified_observer as launcher

BASE = Path('/mnt/DATA/xsim-linux-cache/pacing-improvements-20261025-r1/tests')


class QualifiedObserverLauncherTests(unittest.TestCase):
    def setUp(self):
        BASE.mkdir(parents=True, exist_ok=True)
        self.temporary = tempfile.TemporaryDirectory(dir=BASE)
        self.addCleanup(self.temporary.cleanup)
        self.work = Path(self.temporary.name)
        self.source = self.work/'observer.py'
        self.source.write_text('# authored observer\n')
        self.inner = self.work/'receipt.json'
        self.outer = self.work/'completion.json'
        self.sentinel = self.work/'controller-started'
        self.record = dict(command=['gdb', '-q', '-x', str(self.source)], exit_code=0,
                           elapsed_seconds=1.2, observer_sha256=launcher.digest(self.source), fixture_exit=-11)
        self.inner.write_text(json.dumps(self.record))
        now = time.time()
        self.completion = dict(command=['python3', '-m', 'unittest', 'test_observer'], exit_code=0,
                               elapsed_seconds=2, started_unix_time=now-3, finished_unix_time=now-1)
        for name, value in (('stdout', ''), ('stderr', '.\n----------------------------------------------------------------------\nRan 1 test in 1.2s\n\nOK\n')):
            path = self.work/name
            path.write_text(value)
            self.completion[name] = str(path)
            self.completion[name+'_sha256'] = launcher.digest(path)
        self.outer.write_text(json.dumps(self.completion))

    def launch(self, contract='r41-v1', extra=()):
        args = ['--contract', contract, '--observer', str(self.source), '--receipt', str(self.inner)]
        if contract == 'r41-v1':
            args += ['--completion', str(self.outer)]
        args += list(extra) + ['--', sys.executable, '-c',
                              'from pathlib import Path; Path(' + repr(str(self.sentinel)) + ').touch()']
        return launcher.main(args)

    def test_r41_actual_schema_allows_controller_only_after_completion(self):
        self.assertEqual(self.launch(), 0)
        self.assertTrue(self.sentinel.exists())

    def test_r41_missing_malformed_failed_partial_and_mismatched_refuse_before_spawn(self):
        mutations = [dict(exit_code=False), dict(exit_code=1), dict(fixture_exit=True),
                     dict(fixture_exit=0), dict(observer_sha256='0'*64),
                     dict(command=['gdb', '-x', str(self.work/'other.py')]),
                     dict(command=['gdb']), dict(elapsed_seconds=float('nan'))]
        for change in mutations:
            with self.subTest(change=change):
                self.inner.write_text(json.dumps(dict(self.record, **change)))
                self.assertEqual(self.launch(), 2)
                self.assertFalse(self.sentinel.exists())
        for value in ('{', '{}'):
            self.inner.write_text(value)
            self.assertEqual(self.launch(), 2)
        self.inner.unlink()
        self.assertEqual(self.launch(), 2)
        self.assertFalse(self.sentinel.exists())

    def test_r41_outer_finalizer_without_success_cannot_authorize_setup(self):
        for change in (dict(exit_code=False), dict(exit_code=1), dict(finished_unix_time=True),
                       dict(finished_unix_time=time.time()+100), dict(stderr_sha256='0'*64)):
            self.outer.write_text(json.dumps(dict(self.completion, **change)))
            self.assertEqual(self.launch(), 2)
            self.assertFalse(self.sentinel.exists())
        self.outer.write_text(json.dumps({'finished_unix_time': time.time()}))
        self.assertEqual(self.launch(), 2)
        self.outer.unlink()
        self.assertEqual(self.launch(), 2)

    def test_r41_source_drift_and_incomplete_output_refuse(self):
        self.source.write_text('# changed\n')
        self.assertEqual(self.launch(), 2)
        self.source.write_text('# authored observer\n')
        for text in ('', 'Ran 1 test in 1s\n', 'Ran 1 test in 1s\n\nOK (skipped=1)\n'):
            Path(self.completion['stderr']).write_text(text)
            self.completion['stderr_sha256'] = launcher.digest(self.completion['stderr'])
            self.outer.write_text(json.dumps(self.completion))
            self.assertEqual(self.launch(), 2)
        self.assertFalse(self.sentinel.exists())

    def suite(self, body=None, used=True):
        name = 'test_qualification_' + self.work.name.replace('-', '_')
        test = self.work/(name+'.py')
        self.addCleanup(sys.modules.pop, name, None)
        dependency = self.work/'dependency.py'
        dependency.write_text('# authored dependency\n')
        reads = 'Path(' + repr(str(self.source)) + ').read_bytes(); Path(' + repr(str(dependency)) + ').read_bytes()'
        test.write_text('import unittest\nfrom pathlib import Path\nclass Fixture(unittest.TestCase):\n'
                        ' def test_observer(self):\n  ' + (reads if used else 'pass') + '\n  ' + (body or 'self.assertTrue(True)') + '\n')
        receipt = self.work/'suite.json'
        launcher.qualify(receipt, [self.source], [dependency], [test])
        return receipt, dependency, test

    def test_suite_v1_is_emitted_after_actual_synchronous_test(self):
        receipt, dependency, test = self.suite()
        self.inner = receipt
        extra = ['--dependency', str(dependency), '--test', str(test)]
        self.assertEqual(self.launch('suite-v1', extra), 0)
        proof = json.loads(receipt.read_text())
        self.assertEqual(proof['tests_run'], 1)
        self.assertIs(proof['completed'], True)

    def test_suite_failure_skip_unused_input_and_drift_never_publish_success(self):
        for body, used in [('self.fail("fixture failure")', True), ('self.skipTest("unqualified")', True),
                           ('pass', False), ('Path(' + repr(str(self.source)) + ').write_text("drift")', True)]:
            with self.subTest(body=body), self.assertRaises(ValueError):
                self.suite(body, used)
            self.assertFalse((self.work/'suite.json').exists())
            for p in self.work.glob('suite.*'):
                p.unlink()
            for name in list(sys.modules):
                if name.startswith('test_qualification_'+self.work.name.replace('-', '_')):
                    sys.modules.pop(name)

    def test_suite_receipt_false_integer_counts_changed_tests_or_dependencies_refuse(self):
        receipt, dependency, test = self.suite()
        proof = json.loads(receipt.read_text())
        for field, value in [('completed', False), ('completed', 1), ('tests_run', True),
                             ('failures', False), ('skips', 1), ('exit_code', False),
                             ('used_inputs', []), ('command', ['python3', '-m', 'unittest', 'other'])]:
            receipt.write_text(json.dumps(dict(proof, **{field:value})))
            with self.subTest(field=field), self.assertRaises(ValueError):
                launcher.validate('suite-v1', receipt, [self.source], [dependency], [test])
        receipt.write_text(json.dumps(proof))
        for path in (self.source, dependency, test):
            original = path.read_bytes()
            path.write_bytes(original+b'\n# drift\n')
            with self.assertRaisesRegex(ValueError, 'source drift'):
                launcher.validate('suite-v1', receipt, [self.source], [dependency], [test])
            path.write_bytes(original)
        with self.assertRaises(ValueError):
            launcher.validate('suite-v1', receipt, [self.source], [], [test])

    def test_empty_suite_and_partial_finalizer_refuse(self):
        self.inner.write_text(json.dumps(dict(contract='suite-v1', completed=False)))
        with patch.object(launcher.subprocess, 'run') as spawn:
            self.assertEqual(self.launch('suite-v1'), 2)
            spawn.assert_not_called()
        test = self.work/'test_empty.py'
        test.write_text('')
        self.addCleanup(sys.modules.pop, 'test_empty', None)
        with self.assertRaises(ValueError):
            launcher.qualify(self.work/'empty.json', [self.source], [], [test])
        self.assertFalse((self.work/'empty.json').exists())
