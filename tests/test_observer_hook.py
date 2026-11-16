"""Path selection, preserved hooks and real staged/unstaged divergence."""
import os
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'tools'))
import check_observers as checker


class ObserverHookTests(unittest.TestCase):
    def test_canonical_large_evidence_link_is_added_after_source_extraction(self):
        import io
        import tarfile
        with tempfile.TemporaryDirectory(dir=checker.BASE) as tmp:
            root = Path(tmp)
            archive = io.BytesIO()
            with tarfile.open(fileobj=archive, mode='w') as tar:
                link = tarfile.TarInfo('.cache/evidence/sample/large')
                link.type = tarfile.SYMTYPE
                link.linkname = str(Path('/mnt/DATA/xsim-linux-cache/evidence-payload'))
                tar.addfile(link)
                file = tarfile.TarInfo('tools/sample.py')
                file.size = 4
                tar.addfile(file, io.BytesIO(b'pass'))
            archive.seek(0)
            with tarfile.open(fileobj=archive) as tar:
                checker.extract_staged_archive(tar, root)
            self.assertEqual((root/'tools/sample.py').read_text(), 'pass')
            self.assertEqual((root/'.cache/evidence/sample/large').readlink(), Path('/mnt/DATA/xsim-linux-cache/evidence-payload'))

    def test_source_absolute_link_still_refused(self):
        import io
        import tarfile
        archive = io.BytesIO()
        with tarfile.open(fileobj=archive, mode='w') as tar:
            link = tarfile.TarInfo('tools/unsafe')
            link.type = tarfile.SYMTYPE
            link.linkname = '/etc'
            tar.addfile(link)
        archive.seek(0)
        with tarfile.open(fileobj=archive) as tar:
            with self.assertRaises(tarfile.AbsoluteLinkError):
                checker.extract_staged_archive(tar, self.repo)

    def test_export_retains_failure_and_exception_but_removes_success(self):
        with tempfile.TemporaryDirectory() as base:
            with checker.export_directory(Path(base)) as (failed, outcome):
                (failed/'raw').write_text('failure stream')
                outcome['exit_code'] = 1
            self.assertEqual((failed/'raw').read_text(), 'failure stream')
            with self.assertRaisesRegex(RuntimeError, 'interrupted'):
                with checker.export_directory(Path(base)) as (interrupted, outcome):
                    raise RuntimeError('interrupted')
            self.assertTrue(interrupted.exists())
            with checker.export_directory(Path(base)) as (passed, outcome):
                outcome['exit_code'] = 0
            self.assertFalse(passed.exists())

    def test_nul_paths_include_both_rename_names_and_newlines(self):
        self.assertEqual(checker.changed_paths(b'R100\0tools/old observer.py\0tools/new\nobserver.py\0M\0docs/a.md\0'),
                         {'tools/old observer.py', 'tools/new\nobserver.py', 'docs/a.md'})
        for raw in (b'M\0tools/a.py', b'R100\0old\0', b'bad\0file\0'):
            with self.assertRaises(ValueError):
                checker.changed_paths(raw)

    def test_transitive_adapter_fixture_and_rename_selection(self):
        files = {'tools/sample_observer.py': b'import adapter\n', 'tools/adapter.py': b'import shared\n',
                 'tools/shared.py': b'VALUE = 1\n',
                 'tests/test_sample_observer.py': b'import sample_observer\nimport observer_fixture\n',
                 'tests/observer_fixture.py': b'# fixture\n',
                 'tests/test_unrelated.py': b'import unittest\n'}
        for path in ('tools/shared.py', 'tools/adapter.py', 'tests/observer_fixture.py', 'tests/test_sample_observer.py'):
            self.assertEqual(checker.select({path}, files), ['test_sample_observer'])
        paths = checker.changed_paths(b'R100\0tools/adapter.py\0docs/retired.md\0')
        self.assertEqual(checker.select(paths, files), ['test_sample_observer'])
        self.assertEqual(checker.select({'docs/anything.md'}, {'tools/broken.py': b'!syntax'}), [])

    def setUp(self):
        checker.BASE.mkdir(parents=True, exist_ok=True)
        self.temporary = tempfile.TemporaryDirectory(prefix='hook-test-', dir=checker.BASE)
        self.addCleanup(self.temporary.cleanup)
        self.repo = Path(self.temporary.name)
        self.git('init', '-q')
        self.git('config', 'user.name', 'Authored fixture')
        self.git('config', 'user.email', 'fixture@example.invalid')
        self.git('config', 'commit.gpgsign', 'false')
        (self.repo/'tools').mkdir()
        (self.repo/'tests').mkdir()
        (self.repo/'.githooks').mkdir()
        shutil.copyfile(ROOT/'tools/check_observers.py', self.repo/'tools/check_observers.py')
        shutil.copyfile(ROOT/'.githooks/pre-commit', self.repo/'.githooks/pre-commit')
        (self.repo/'.githooks/pre-commit').chmod(0o755)
        (self.repo/'tools/tiny_observer.py').write_text('VALUE = 7\n')
        (self.repo/'tests/test_tiny_observer.py').write_text(
            'from pathlib import Path\nimport unittest\nimport tiny_observer\n'
            'class Tiny(unittest.TestCase):\n'
            ' def test_staged_value(self):\n'
            '  self.assertEqual(tiny_observer.VALUE, 7)\n')
        (self.repo/'README.md').write_text('Authored hook fixture\n')
        self.git('add', '.')
        self.git('-c', 'core.hooksPath=/dev/null', 'commit', '-qm', 'fixture base')

    def git(self, *args):
        return subprocess.check_output(['git', '-C', str(self.repo), *args], stderr=subprocess.STDOUT)

    def check(self, env=None):
        return subprocess.run([sys.executable, '-B', 'tools/check_observers.py', '--staged'],
                              cwd=self.repo, env=env, capture_output=True, text=True)

    def test_archived_evidence_is_preserved_and_missing_siblings_are_linked(self):
        evidence = self.repo/'.cache/evidence'
        (evidence/'tracked').mkdir(parents=True)
        (evidence/'tracked/value').write_text('staged')
        self.git('add', '.cache/evidence/tracked/value')
        (evidence/'tracked/value').write_text('unstaged')
        (evidence/'historical').mkdir()
        (evidence/'historical/value').write_text('historical capture')
        (self.repo/'tests/test_tiny_observer.py').write_text(
            'from pathlib import Path\nimport unittest,tiny_observer\n'
            'class Tiny(unittest.TestCase):\n'
            ' def test_evidence(self):\n'
            '  root=Path(__file__).resolve().parents[1]/".cache/evidence"\n'
            '  self.assertEqual((root/"tracked/value").read_text(),"staged")\n'
            '  self.assertEqual((root/"historical/value").read_text(),"historical capture")\n')
        self.git('add', 'tests/test_tiny_observer.py')
        result = self.check()
        self.assertEqual(result.returncode, 0, result.stdout+result.stderr)
        self.assertEqual((evidence/'tracked/value').read_text(), 'unstaged')

    def test_host_gdb_does_not_force_container_context(self):
        if not shutil.which('gdb'):
            self.skipTest('host backend requires GDB')
        (self.repo/'tests/test_tiny_observer.py').write_text(
            'import os,unittest,tiny_observer\n'
            'class Tiny(unittest.TestCase):\n'
            ' def test_backend(self):\n'
            '  self.assertFalse(os.environ.get("XSIM_OBSERVER_TEST_CONTAINER"))\n'
            '  self.assertFalse(os.environ.get("XSIM_DISPLAY_CA_TEST_CONTAINER"))\n')
        self.git('add', 'tests/test_tiny_observer.py')
        env = dict(os.environ)
        for key in ('XSIM_OBSERVER_TEST_CONTAINER', 'XSIM_DISPLAY_CA_TEST_CONTAINER'):
            env.pop(key, None)
        result = self.check(env)
        self.assertEqual(result.returncode, 0, result.stdout+result.stderr)

    def test_explicit_container_context_is_preserved(self):
        (self.repo/'tests/test_tiny_observer.py').write_text(
            'import os,unittest,tiny_observer\n'
            'class Tiny(unittest.TestCase):\n'
            ' def test_backend(self):\n'
            '  self.assertEqual(os.environ["XSIM_OBSERVER_TEST_CONTAINER"], "selected-owner")\n'
            '  self.assertEqual(os.environ["XSIM_DISPLAY_CA_TEST_CONTAINER"], "selected-display")\n')
        self.git('add', 'tests/test_tiny_observer.py')
        env = dict(os.environ, XSIM_OBSERVER_TEST_CONTAINER='selected-owner',
                   XSIM_DISPLAY_CA_TEST_CONTAINER='selected-display')
        result = self.check(env)
        self.assertEqual(result.returncode, 0, result.stdout+result.stderr)

    def test_staged_context_skips_are_narrow_and_direct_qualification_stays_strict(self):
        reason = 'container qualification requires explicit XSIM_OBSERVER_TEST_CONTAINER'
        def source(skip_reason, passing=True, only_skip=False):
            return ('import unittest,tiny_observer\nclass Tiny(unittest.TestCase):\n'
                    + ('' if only_skip else ' def test_real(self):self.assertTrue('+repr(passing)+')\n')
                    + ' @unittest.skip('+repr(skip_reason)+')\n def test_context(self):pass\n')
        for skip_reason, passing, only_skip, expected in (
                (reason, True, False, 0), ('unexplained missing coverage', True, False, 1),
                (reason, True, True, 1), (reason, False, False, 1)):
            with self.subTest(reason=skip_reason, passing=passing, only_skip=only_skip):
                (self.repo/'tests/test_tiny_observer.py').write_text(source(skip_reason, passing, only_skip))
                self.git('add', 'tests/test_tiny_observer.py')
                result = self.check()
                self.assertEqual(result.returncode, expected, result.stdout+result.stderr)
        (self.repo/'tests/test_tiny_observer.py').write_text(source(reason))
        direct = subprocess.run([sys.executable, 'tools/check_observers.py', '--run', 'test_tiny_observer'],
                                cwd=self.repo, capture_output=True, text=True)
        self.assertEqual(direct.returncode, 1, direct.stdout+direct.stderr)
        self.assertIn('OK (skipped=1)', direct.stderr)

    def test_staged_export_ignores_broken_unstaged_source_and_catches_broken_index(self):
        source = self.repo/'tools/tiny_observer.py'
        source.write_text('VALUE = 7\n# staged change\n')
        self.git('add', 'tools/tiny_observer.py')
        source.write_text('VALUE = 99\n# unrelated unstaged change\n')
        before = self.git('diff')
        result = self.check()
        self.assertEqual(result.returncode, 0, result.stdout+result.stderr)
        self.assertIn('test_tiny_observer', result.stdout)
        self.assertEqual(self.git('diff'), before)
        self.git('add', 'tools/tiny_observer.py')
        source.write_text('VALUE = 7\n# worktree fixed but index still broken\n')
        result = self.check()
        self.assertEqual(result.returncode, 1, result.stdout+result.stderr)
        self.assertIn('99 != 7', result.stderr)
        retained = Path(next(line.removeprefix('Observer check: retained export ')
                             for line in result.stdout.splitlines()
                             if line.startswith('Observer check: retained export ')))
        self.assertEqual((retained/'stderr').read_text(), result.stderr)
        receipt = json.loads((retained/'receipt.json').read_text())
        self.assertEqual(receipt['exit_code'], 1)
        self.assertEqual(receipt['tree'], self.git('write-tree').strip().decode())
        self.assertEqual((retained/'tree/tools/tiny_observer.py').read_text(), 'VALUE = 99\n# unrelated unstaged change\n')
        self.assertEqual(source.read_text(), 'VALUE = 7\n# worktree fixed but index still broken\n')

    def test_c_source_and_header_select_real_staged_compilation(self):
        source = self.repo/'tools/native_trace.c'
        header = self.repo/'tools/trace_contract.h'
        valid = '#include "trace_contract.h"\nint main(void) { return VALUE; }\n'
        source.write_text(valid)
        header.write_text('#define VALUE 7\n')
        (self.repo/'tests/test_native_trace.py').write_text(
            'from pathlib import Path\nimport subprocess,tempfile,unittest\n'
            'class NativeTrace(unittest.TestCase):\n'
            ' def test_compiles_staged_source(self):\n'
            '  root=Path(__file__).resolve().parents[1]\n'
            '  with tempfile.TemporaryDirectory() as directory:\n'
            '   exe=Path(directory)/"fixture"\n'
            '   subprocess.run(["cc",str(root/"tools/native_trace.c"),"-o",str(exe)],check=True,capture_output=True)\n'
            '   self.assertEqual(subprocess.run([str(exe)]).returncode,7)\n')
        self.git('add', 'tools/native_trace.c', 'tools/trace_contract.h', 'tests/test_native_trace.py')
        self.git('-c', 'core.hooksPath=/dev/null', 'commit', '-qm', 'C fixture')
        source.write_text(valid+'/* staged */\n')
        self.git('add', 'tools/native_trace.c')
        source.write_text('broken unstaged C\n')
        result = self.check()
        self.assertEqual(result.returncode, 0, result.stdout+result.stderr)
        self.assertIn('test_native_trace', result.stdout)
        self.git('-c', 'core.hooksPath=/dev/null', 'commit', '-qm', 'staged C')
        source.write_text(valid+'/* staged */\n')
        header.write_text('#error broken staged header\n')
        self.git('add', 'tools/trace_contract.h')
        header.write_text('#define VALUE 7\n')
        result = self.check()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('test_native_trace', result.stdout)

    def test_install_in_temporary_checkout_then_docs_commit_bypasses_tests(self):
        installed = subprocess.run([sys.executable, '-B', 'tools/check_observers.py', '--install'],
                                   cwd=self.repo, capture_output=True, text=True)
        self.assertEqual(installed.returncode, 0, installed.stderr)
        self.assertIn('checkout-local', installed.stdout)
        self.assertEqual(self.git('config', '--local', '--get', 'core.hooksPath').strip(), b'.githooks')
        (self.repo/'tests/test_tiny_observer.py').write_text('raise RuntimeError("unstaged must not run")\n')
        (self.repo/'README.md').write_text('Documentation change\n')
        self.git('add', 'README.md')
        result = self.git('commit', '-qm', 'docs only')
        self.assertIn(b'documentation-only', result)
        self.assertNotIn(b'Ran ', result)
        self.assertIn(b'tests/test_tiny_observer.py', self.git('diff', '--name-only'))

    def test_install_preserves_other_configured_and_default_active_hooks(self):
        self.git('config', '--local', 'core.hooksPath', 'other-hooks')
        with self.assertRaisesRegex(ValueError, 'preserving other active'):
            checker.install(self.repo)
        self.assertEqual(self.git('config', '--get', 'core.hooksPath').strip(), b'other-hooks')
        self.git('config', '--local', '--unset', 'core.hooksPath')
        old = self.repo/'.git/hooks/pre-commit'
        old.write_text('#!/bin/sh\nexit 0\n')
        old.chmod(0o755)
        with self.assertRaisesRegex(ValueError, 'preserving existing active'):
            checker.install(self.repo)
        self.assertEqual(old.read_text(), '#!/bin/sh\nexit 0\n')

    def test_installed_hook_uses_staged_checker_and_fails_if_checker_is_missing(self):
        checker.install(self.repo)
        (self.repo/'tools/tiny_observer.py').write_text('VALUE = 9\n')
        self.git('add', 'tools/tiny_observer.py')
        (self.repo/'tools/check_observers.py').write_text('raise SystemExit(0)\n')
        result = subprocess.run(['git', '-C', str(self.repo), 'commit', '-qm', 'must refuse'], capture_output=True, text=True)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('9 != 7', result.stderr)
        self.git('rm', '--cached', 'tools/check_observers.py')
        result = subprocess.run([str(self.repo/'.githooks/pre-commit')], cwd=self.repo, capture_output=True)
        self.assertNotEqual(result.returncode, 0)

    def test_installed_hook_refuses_staged_python_syntax_error_anywhere(self):
        checker.install(self.repo)
        (self.repo/'scan.py').write_text('def scan():\n  return 1\n    extra = 2\n')
        self.git('add', 'scan.py')
        result = subprocess.run(['git', '-C', str(self.repo), 'commit', '-qm', 'must refuse'], capture_output=True, text=True)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('scan.py:3', result.stderr)

    def test_deleted_observer_still_selects_its_staged_consumer(self):
        self.git('rm', 'tools/tiny_observer.py')
        result = self.check()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('test_tiny_observer', result.stdout)
        self.assertIn('ModuleNotFoundError', result.stderr)

    def test_real_git_rename_selects_the_old_observer_consumer(self):
        (self.repo/'retired').mkdir()
        self.git('mv', 'tools/tiny_observer.py', 'retired/tiny.py')
        result = self.check()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('test_tiny_observer', result.stdout)
        self.assertIn('ModuleNotFoundError', result.stderr)

    def test_renamed_observer_updated_consumer_and_transitive_change_select_staged_test(self):
        (self.repo/'tools/shared.py').write_text('VALUE = 7\n')
        (self.repo/'tools/adapter.py').write_text('import shared\nVALUE = shared.VALUE\n')
        (self.repo/'tools/tiny_observer.py').write_text('import adapter\nVALUE = adapter.VALUE\n')
        self.git('add', 'tools')
        self.git('-c', 'core.hooksPath=/dev/null', 'commit', '-qm', 'fixture dependency chain')
        self.git('mv', 'tools/tiny_observer.py', 'tools/tiny.py')
        (self.repo/'tests/test_tiny_observer.py').write_text(
            'import unittest, tiny\nclass Tiny(unittest.TestCase):\n'
            ' def test_staged_value(self): self.assertEqual(tiny.VALUE, 7)\n')
        (self.repo/'tools/shared.py').write_text('VALUE = 99\n')
        self.git('add', 'tools/shared.py', 'tests/test_tiny_observer.py')
        self.assertIn(b'R100\ttools/tiny_observer.py\ttools/tiny.py',
                      self.git('diff', '--cached', '--name-status', '--find-renames'))
        # A repaired worktree must not conceal the indexed bad transitive input.
        (self.repo/'tools/shared.py').write_text('VALUE = 7\n# unstaged repair\n')
        before = [self.git(*args) for args in [('ls-files', '--stage', '-z'),
                                              ('diff', '--binary'), ('diff', '--cached', '--binary')]]
        result = self.check()
        self.assertEqual(result.returncode, 1, result.stdout+result.stderr)
        self.assertIn('test_tiny_observer', result.stdout)
        self.assertIn('99 != 7', result.stderr)
        self.assertEqual(before, [self.git(*args) for args in [('ls-files', '--stage', '-z'),
                                                             ('diff', '--binary'), ('diff', '--cached', '--binary')]])
        # With the indexed helper repaired, conflicting unstaged bytes stay unused.
        (self.repo/'tools/shared.py').write_text('VALUE = 7\n# staged repair\n')
        self.git('add', 'tools/shared.py')
        (self.repo/'tools/shared.py').write_text('VALUE = 99\n# unstaged failure\n')
        result = self.check()
        self.assertEqual(result.returncode, 0, result.stdout+result.stderr)
        self.assertIn('test_tiny_observer', result.stdout)
        self.assertEqual((self.repo/'tools/shared.py').read_text(), 'VALUE = 99\n# unstaged failure\n')

    def test_gdb_imports_staged_adapter_despite_observer_inserting_live_workspace(self):
        # This authored GDB argv double executes Python setup and source only.
        # Existing observer tests provide the real signal/trap/fault coverage.
        fakebin = self.repo/'fake-bin'
        fakebin.mkdir()
        fake = fakebin/'gdb'
        fake.write_text('#!' + sys.executable + '\nimport sys\nfrom pathlib import Path\n'
                        'args = sys.argv[1:]\n'
                        'for i, arg in enumerate(args[:-1]):\n'
                        ' if arg == "-iex": exec(args[i+1].removeprefix("python "))\n'
                        'exec(Path(args[args.index("-x")+1]).read_text())\n')
        fake.chmod(0o755)
        (self.repo/'tools/shared.py').write_text('VALUE = 7\n')
        (self.repo/'tools/tiny_observer.py').write_text(
            'import sys\nsys.path.insert(0, ' + repr(str(self.repo)) + ')\n'
            'from tools.shared import VALUE\nassert VALUE == 7, VALUE\n')
        (self.repo/'tests/test_tiny_observer.py').write_text(
            'from pathlib import Path\nimport subprocess, unittest\n'
            'class Tiny(unittest.TestCase):\n'
            ' def test_staged_value(self):\n'
            '  source = Path(__file__).resolve().parents[1]/"tools/tiny_observer.py"\n'
            '  result = subprocess.run(["gdb", "-q", "-nx", "-batch", "-x", str(source)], capture_output=True, text=True)\n'
            '  self.assertEqual(result.returncode, 0, result.stderr)\n')
        self.git('add', 'tools', 'tests')
        (self.repo/'tools/shared.py').write_text('VALUE = 99\n')
        env = dict(os.environ, PATH=str(fakebin)+os.pathsep+os.environ['PATH'])
        result = self.check(env)
        self.assertEqual(result.returncode, 0, result.stdout+result.stderr)
        self.assertEqual((self.repo/'tools/shared.py').read_text(), 'VALUE = 99\n')

    def test_container_python_does_not_write_bytecode_into_staged_export(self):
        fakebin = self.repo/'fake-bin'
        fakebin.mkdir()
        fake = fakebin/'docker'
        fake.write_text('#!' + sys.executable + '\nimport os, subprocess, sys\n'
                        'args = sys.argv[1:]; assert args[0] == "exec"\n'
                        'env = {"PATH": os.environ["PATH"]}; cwd = None; i = 1\n'
                        'while args[i].startswith("-"):\n'
                        ' option, value = args[i:i+2]; i += 2\n'
                        ' if option == "--env":\n'
                        '  key, text = value.split("=", 1); env[key] = text\n'
                        ' elif option == "--workdir": cwd = value\n'
                        ' else: assert option == "--user", option\n'
                        'assert args[i] == "xsim-bootstrap"\n'
                        'raise SystemExit(subprocess.run(args[i+1:], cwd=cwd, env=env).returncode)\n')
        fake.chmod(0o755)
        (self.repo/'tests/test_tiny_observer.py').write_text(
            'from pathlib import Path\nimport subprocess, sys, unittest\n'
            'class Tiny(unittest.TestCase):\n'
            ' def test_staged_value(self):\n'
            '  result = subprocess.run(["docker", "exec", "--user", "root", "xsim-bootstrap",\n'
            '   sys.executable, "-c", "from tools import tiny_observer; assert tiny_observer.VALUE == 7"],\n'
            '   capture_output=True, text=True)\n'
            '  self.assertEqual(result.returncode, 0, result.stdout+result.stderr)\n'
            '  self.assertFalse((Path(__file__).resolve().parents[1]/"tools/__pycache__").exists())\n')
        self.git('add', 'tests/test_tiny_observer.py')
        env = dict(os.environ, PATH=str(fakebin)+os.pathsep+os.environ['PATH'])
        result = self.check(env)
        self.assertEqual(result.returncode, 0, result.stdout+result.stderr)
