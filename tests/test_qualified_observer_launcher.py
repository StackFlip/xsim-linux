"""Receipt refusals must precede even the controller's first sentinel write."""
import copy
import importlib
import json
import os
from pathlib import Path
import py_compile
import sys
import tempfile
import time
import types
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'tools'))
import launch_qualified_observer as launcher

BASE = Path('/mnt/DATA/xsim-linux-cache/pacing-improvements-20261025-r2/tests')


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

    def cached_source(self, path, source):
        path.write_text(source)
        original = path.stat()
        cache = Path(py_compile.compile(str(path), doraise=True))
        return original, cache, cache.read_bytes()

    def replace_same_metadata(self, path, source, original):
        self.assertEqual(len(source.encode()), original.st_size)
        path.write_text(source)
        os.utime(path, ns=(original.st_atime_ns, original.st_mtime_ns))
        self.assertEqual(path.stat().st_mtime_ns, original.st_mtime_ns)

    def qualify_with_controller(self, label, test, dependencies=(), success=False):
        self.inner = self.work/(label+'.json')
        extra = ['--qualify', '--test', str(test)]
        for path in dependencies:
            extra += ['--dependency', str(path)]
        self.assertEqual(self.launch('suite-v1', extra), 0 if success else 2)
        self.assertEqual(self.inner.exists(), success)
        self.assertEqual(self.sentinel.exists(), success)
        if success:
            proof = launcher.validate('suite-v1', self.inner, [self.source], dependencies, [test])
            self.assertEqual(proof['tests_run'], 1)
            self.sentinel.unlink()
        else:
            self.assertIn('FAIL:', self.inner.with_suffix('.stderr').read_text())

    def test_current_test_bytes_override_stale_bytecode_and_loaded_tests(self):
        for preloaded in (False, True):
            with self.subTest(preloaded=preloaded):
                name = 'test_cached_' + self.work.name + str(preloaded)
                test = self.work/(name+'.py')
                passing = ('import unittest\nfrom pathlib import Path\n'
                           'class Fixture(unittest.TestCase):\n def test_current(self):\n'
                           '  Path('+repr(str(self.source))+').read_bytes()\n'
                           '  self.assertEqual(1, 1)\n')
                failing = passing.replace('assertEqual(1, 1)', 'assertEqual(1, 2)')
                original, cache, cached = self.cached_source(test, passing)
                self.addCleanup(sys.modules.pop, name, None)
                with patch.object(sys, 'path', [str(self.work), *sys.path]):
                    old = importlib.import_module(name) if preloaded else None
                    self.replace_same_metadata(test, failing, original)
                    self.qualify_with_controller('test-fail-'+str(preloaded), test)
                    self.assertEqual(cache.read_bytes(), cached)
                    if old is not None:
                        self.assertIs(sys.modules[name], old)
                    else:
                        self.assertNotIn(name, sys.modules)
                    # A stale *failing* cache must not block current passing bytes.
                    _, cache, cached = self.cached_source(test, failing)
                    self.replace_same_metadata(test, passing, original)
                    self.qualify_with_controller('test-pass-'+str(preloaded), test, success=True)
                    self.assertEqual(cache.read_bytes(), cached)
                    if old is not None:
                        self.assertIs(sys.modules[name], old)

    def test_declared_python_imports_override_caches_and_restore_package_identity(self):
        for preloaded in (False, True):
            for target in ('observer', 'dependency'):
                with self.subTest(preloaded=preloaded, target=target):
                    name = 'qualified_' + self.work.name + str(preloaded) + target
                    package = self.work/name
                    package.mkdir()
                    (package/'__init__.py').write_text('')
                    observer = package/'observer.py'
                    dependency = package/'dependency.py'
                    observer_body = 'from . import dependency\nVALUE = 1\n'
                    dependency_body = 'VALUE = 1\n'
                    observer.write_text(observer_body)
                    dependency.write_text(dependency_body)
                    self.source = observer
                    test = self.work/('test_'+name+'.py')
                    test.write_text('import sys, unittest\nfrom '+name+' import observer, dependency\n'
                                    'class Fixture(unittest.TestCase):\n def test_imports(self):\n'
                                    '  self.assertIs(observer, sys.modules[observer.__name__])\n'
                                    '  self.assertEqual(observer.__package__, '+repr(name)+')\n'
                                    '  self.assertIs(observer.dependency, dependency)\n'
                                    '  self.assertEqual(observer.VALUE, 1)\n'
                                    '  self.assertEqual(dependency.VALUE, 1)\n')
                    changed = observer if target == 'observer' else dependency
                    passing = observer_body if target == 'observer' else dependency_body
                    original, cache, cached = self.cached_source(changed, passing)
                    for module in (name, name+'.observer', name+'.dependency', test.stem):
                        self.addCleanup(sys.modules.pop, module, None)
                    with patch.object(sys, 'path', [str(self.work), *sys.path]):
                        old = importlib.import_module(name+'.observer') if preloaded else None
                        old_dependency = sys.modules.get(name+'.dependency')
                        self.replace_same_metadata(changed, passing.replace('VALUE = 1', 'VALUE = 2'), original)
                        label = str(preloaded)+'-'+target
                        self.qualify_with_controller('input-fail-'+label, test, [dependency])
                        self.assertEqual(cache.read_bytes(), cached)
                        self.replace_same_metadata(changed, passing, original)
                        self.qualify_with_controller('input-pass-'+label, test, [dependency], success=True)
                        if old is not None:
                            self.assertIs(sys.modules[name+'.observer'], old)
                            self.assertIs(sys.modules[name].observer, old)
                            self.assertIs(sys.modules[name+'.dependency'], old_dependency)
                            self.assertIs(sys.modules[name].dependency, old_dependency)
                        else:
                            self.assertNotIn(name+'.observer', sys.modules)
                            self.assertNotIn(name+'.dependency', sys.modules)
                            self.assertFalse(hasattr(sys.modules[name], 'observer'))
                            self.assertFalse(hasattr(sys.modules[name], 'dependency'))

    def test_explicit_source_loaders_execute_declared_bytes_and_restore_loader(self):
        dependency = self.work/'dependency.py'
        self.source.write_text('VALUE = 1\n')
        dependency.write_text('VALUE = 1\n')
        test = self.work/('test_explicit_'+self.work.name+'.py')
        test.write_text('import importlib.util, unittest\n'
                        'class Fixture(unittest.TestCase):\n def test_sources(self):\n'
                        '  for name, path in '+repr([('observer', str(self.source)), ('dependency', str(dependency))])+':\n'
                        '   spec = importlib.util.spec_from_file_location(name, path)\n'
                        '   module = importlib.util.module_from_spec(spec)\n'
                        '   spec.loader.exec_module(module)\n'
                        '   self.assertEqual(module.__name__, name)\n'
                        '   self.assertEqual(module.VALUE, 1)\n')
        original_loader = importlib.machinery.SourceFileLoader.get_code
        for target in (self.source, dependency):
            with self.subTest(target=target):
                original, cache, cached = self.cached_source(target, 'VALUE = 1\n')
                self.replace_same_metadata(target, 'VALUE = 2\n', original)
                self.qualify_with_controller('explicit-fail-'+target.stem, test, [dependency])
                self.assertIs(importlib.machinery.SourceFileLoader.get_code, original_loader)
                self.assertEqual(cache.read_bytes(), cached)
                self.replace_same_metadata(target, 'VALUE = 1\n', original)
                self.qualify_with_controller('explicit-pass-'+target.stem, test, [dependency], success=True)
                self.assertIs(importlib.machinery.SourceFileLoader.get_code, original_loader)

    def test_registered_direct_and_explicit_loaders_restore_entry_module_state(self):
        dependency = self.work/'registered_dependency.py'
        self.source.write_text('VALUE = 1\n')
        dependency.write_text('VALUE = 1\n')
        for mode in ('direct', 'explicit'):
            for preloaded in (False, True):
                with self.subTest(mode=mode, preloaded=preloaded):
                    label = mode+str(preloaded)
                    names = ['registered_'+label+'_'+p.stem+'_'+self.work.name
                             for p in (self.source, dependency)]
                    originals = {}
                    for name, path in zip(names, (self.source, dependency)):
                        self.addCleanup(sys.modules.pop, name, None)
                        if preloaded:
                            original = types.ModuleType(name)
                            original.__file__ = str(path)
                            original.VALUE = 99
                            sys.modules[name] = original
                            originals[name] = original
                    test = self.work/('test_registered_'+label+'_'+self.work.name+'.py')
                    test.write_text('import importlib.util, importlib.machinery, sys, unittest\n'
                                    'class Fixture(unittest.TestCase):\n def test_registered(self):\n'
                                    '  for name, path in '+repr(list(zip(names, map(str, (self.source, dependency)))))+':\n'
                                    '   if '+repr(mode)+' == "direct":\n'
                                    '    module = importlib.machinery.SourceFileLoader(name, path).load_module()\n'
                                    '   else:\n'
                                    '    spec = importlib.util.spec_from_file_location(name, path)\n'
                                    '    module = importlib.util.module_from_spec(spec)\n'
                                    '    sys.modules[name] = module\n'
                                    '    spec.loader.exec_module(module)\n'
                                    '   self.assertIs(sys.modules[name], module)\n'
                                    '   self.assertEqual(module.VALUE, 1)\n')
                    before_loader = importlib.machinery.SourceFileLoader.get_code
                    before_path, before_meta = sys.path[:], sys.meta_path[:]
                    for phase, value in (('pass', 1), ('fail', 2), ('repeat', 1)):
                        self.source.write_text('VALUE = '+str(value)+'\n')
                        self.qualify_with_controller('registered-'+label+'-'+phase, test,
                                                     [dependency], success=value == 1)
                        for name in names:
                            if preloaded:
                                self.assertIs(sys.modules[name], originals[name])
                                self.assertEqual(originals[name].VALUE, 99)
                            else:
                                self.assertNotIn(name, sys.modules)
                        self.assertIs(importlib.machinery.SourceFileLoader.get_code, before_loader)
                        self.assertEqual(sys.path, before_path)
                        self.assertEqual(sys.meta_path, before_meta)
