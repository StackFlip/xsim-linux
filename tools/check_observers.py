#!/usr/bin/env python3
"""Check affected observer tests from the Git index, without stashing work.

--install activates the tracked hook after review; existing hooks are preserved.
"""
import argparse
import ast
import io
import json
from contextlib import contextmanager
import time
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import unittest

BASE = Path(os.environ.get('XSIM_CHECK_WORKDIR', '/mnt/DATA/xsim-linux-cache/pacing-improvements-20261025-r1'))
CORE = {'test_parent_startup_observer', 'test_bootstrap_shutdown_tail',
        'test_qualified_observer_launcher', 'test_observer_readiness', 'test_observer_hook'}
MAINTENANCE = {'tools/launch_qualified_observer.py', 'tools/observer_readiness.py',
               'tools/check_observers.py', '.githooks/pre-commit'}
SOURCE_SUFFIXES = ('.py', '.c', '.h', '.cc', '.cpp', '.hpp', '.S')


def git(root, *args):
    return subprocess.check_output(['git', '-C', str(root), *args])


def extract_staged_archive(tar, export):
    """Keep canonical cache evidence links without weakening source extraction."""
    external = []
    members = []
    cache = Path('/mnt/DATA/xsim-linux-cache')
    for member in tar.getmembers():
        target = Path(member.linkname)
        if (member.issym() and member.name.startswith('.cache/evidence/')
                and Path(member.name).name == 'large' and target.is_absolute()
                and target.resolve().is_relative_to(cache)):
            external.append(member)
        else:
            members.append(member)
    tar.extractall(export, members=members, filter='data')
    # Add external links last, so archive writes can never traverse them.
    for member in external:
        path = export / member.name
        if not path.parent.resolve().is_relative_to(export.resolve()):
            raise ValueError('evidence link parent escaped export')
        path.parent.mkdir(parents=True, exist_ok=True)
        path.symlink_to(member.linkname)


def changed_paths(data):
    """Parse --name-status -z, including both sides of copies and renames."""
    fields = data.split(b'\0')
    if fields[-1] != b'':
        raise ValueError('staged paths must be NUL-delimited')
    fields.pop()
    paths = set()
    while fields:
        status = fields.pop(0).decode('ascii')
        count = 2 if status[:1] in ('R', 'C') else 1
        if not re.fullmatch(r'(?:[AMDTUXB]|[RC][0-9]+)', status) or len(fields) < count:
            raise ValueError('malformed staged path record')
        for _ in range(count):
            paths.add(os.fsdecode(fields.pop(0)))
    return paths


def dependencies(files):
    """Local imports and literal source paths used by this repository's tests."""
    modules = {Path(p).stem: p for p in files if p.endswith('.py')}
    graph = {}
    for path, content in files.items():
        text = content.decode(errors='replace')
        refs = set()
        if path.endswith('.py'):
            tree = ast.parse(text, filename=path)
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    refs.update(modules[n.name.split('.')[-1]] for n in node.names if n.name.split('.')[-1] in modules)
                elif isinstance(node, ast.ImportFrom) and node.module:
                    name = node.module.split('.')[-1]
                    if name in modules:
                        refs.add(modules[name])
                    refs.update(modules[n.name] for n in node.names if n.name in modules)
        # importlib paths, GDB templates and subprocess adapters are literal
        # basenames here, even when their directories are assembled with Path.
        refs.update(p for p in files if Path(p).name in text)
        graph[path] = refs - {path}
    return graph


def select(paths, files):
    # Documentation-only commits do not parse sources or start qualification.
    if not any(p.startswith(('tools/', 'tests/')) or p in MAINTENANCE for p in paths):
        return []
    graph = dependencies(files)
    observers = {p for p in files if p.startswith('tools/') and
                 any(s in Path(p).name for s in ('observ', 'trace', 'parent_signal_route'))}
    selected = set()
    for path in files:
        if not path.startswith('tests/test_') or not path.endswith('.py'):
            continue
        closure, pending = set(), [path]
        while pending:
            item = pending.pop()
            if item not in closure:
                closure.add(item)
                pending.extend(graph.get(item, ()))
        if closure & observers and closure & paths:
            selected.add(Path(path).stem)
    # The bounded in-server recorder is qualified through its host harness.
    if paths & {"tools/reduce_call_timing.py", "tools/compile_timing_server.py",
                "tests/test_call_timing.py"}:
        selected.add("test_call_timing")
    if paths & MAINTENANCE or any(Path(p).stem in CORE for p in paths):
        selected.update(n for n in CORE if 'tests/' + n + '.py' in files)
    return sorted(selected)


def install(root):
    active = subprocess.run(['git', '-C', str(root), 'config', '--get', 'core.hooksPath'], capture_output=True, text=True)
    if active.returncode not in (0, 1):
        raise ValueError('cannot inspect active hooks')
    if active.returncode == 0:
        path = Path(active.stdout.strip()).expanduser()
        resolved = path if path.is_absolute() else root/path
        if resolved.resolve() != (root/'.githooks').resolve():
            raise ValueError('preserving other active core.hooksPath: ' + active.stdout.strip())
    else:
        hooks = Path(os.fsdecode(git(root, 'rev-parse', '--git-path', 'hooks')).strip())
        if not hooks.is_absolute():
            hooks = root/hooks
        existing = [str(p) for p in hooks.glob('*') if not p.name.endswith('.sample') and p.is_file() and os.access(p, os.X_OK)]
        if existing:
            raise ValueError('preserving existing active hooks: ' + ', '.join(existing))
    hook = root/'.githooks/pre-commit'
    if not hook.is_file() or not os.access(hook, os.X_OK):
        raise ValueError('tracked executable pre-commit hook required')
    subprocess.run(['git', '-C', str(root), 'config', '--local', 'core.hooksPath', '.githooks'], check=True)
    print('Activated checkout-local .githooks; observer tests use the staged tree.')


# These contexts are intentionally absent from the ordinary host suite. Other
# skips still refuse staged qualification, and direct observer qualification
# retains its zero-skip contract.
CONTEXT_SKIPS = frozenset({
    'container qualification requires explicit XSIM_OBSERVER_TEST_CONTAINER',
    'frozen server GDB type qualification requires explicit native container context',
    'fanotify actor PID qualification requires CAP_SYS_ADMIN; unprivileged fanotify reports PID 0',
    'fanotify open-event qualification requires CAP_SYS_ADMIN',
})


def run_export(root, modules, allow_context_skips=False):
    # This process lives inside the export. Child imports must stay there even
    # when the caller has an unstaged checkout on PYTHONPATH.
    sys.path[:0] = [str(root/'tests'), str(root/'tools'), str(root)]
    suite = unittest.defaultTestLoader.loadTestsFromNames(modules)
    result = unittest.TextTestRunner(verbosity=1).run(suite)
    unavailable = result.skipped if allow_context_skips else []
    allowed = all(reason in CONTEXT_SKIPS for _, reason in unavailable)
    return 0 if (result.testsRun > len(unavailable) and result.wasSuccessful()
                 and allowed and len(unavailable) == len(result.skipped)) else 1


@contextmanager
def export_directory(base):
    work = Path(tempfile.mkdtemp(prefix='staged-', dir=base))
    outcome = {}
    try:
        yield work, outcome
    finally:
        if outcome.get('exit_code') == 0:
            shutil.rmtree(work)
        else:
            print('Observer check: retained export ' + str(work), flush=True)


def staged(root, base=BASE):
    paths = changed_paths(git(root, 'diff', '--cached', '--name-status', '-z', '--find-renames'))
    if not any(p.startswith(('tools/', 'tests/')) or p in MAINTENANCE for p in paths):
        print('Observer check: documentation-only or unrelated staged paths; no tests.')
        return 0
    tree = git(root, 'write-tree').strip().decode()
    archive = git(root, 'archive', '--format=tar', tree)
    with tarfile.open(fileobj=io.BytesIO(archive)) as tar:
        files = {m.name: tar.extractfile(m).read() for m in tar.getmembers()
                 if m.isfile() and m.name.startswith(('tools/', 'tests/')) and
                 (m.name.endswith(SOURCE_SUFFIXES) or '.gdb' in m.name)}
    # A deleted/renamed observer still has consumers. Retain HEAD's dependency
    # names for selection, then execute only tests present in the staged tree.
    previous = {}
    head = subprocess.run(['git', '-C', str(root), 'rev-parse', '--verify', 'HEAD'], capture_output=True)
    if head.returncode == 0:
        with tarfile.open(fileobj=io.BytesIO(git(root, 'archive', '--format=tar', head.stdout.strip().decode()))) as tar:
            previous = {m.name: tar.extractfile(m).read() for m in tar.getmembers()
                        if m.isfile() and m.name.startswith(('tools/', 'tests/')) and
                        (m.name.endswith(SOURCE_SUFFIXES) or '.gdb' in m.name)}
    selected = set(select(paths, previous)) | set(select(paths, files))
    modules = sorted(m for m in selected if 'tests/' + m + '.py' in files)
    if not modules:
        print('Observer check: no affected observer tests.')
        return 0
    base.mkdir(parents=True, exist_ok=True)
    with export_directory(base) as (work, outcome):
        export = work/'tree'
        export.mkdir()
        with tarfile.open(fileobj=io.BytesIO(archive)) as tar:
            extract_staged_archive(tar, export)
        (export/'.cache').mkdir(exist_ok=True)
        (export/'.cache/large').symlink_to('/mnt/DATA/xsim-linux-cache')
        # Tests that read committed-run evidence resolve it from the checkout.
        if (root/'.cache/evidence').is_dir():
            evidence = export/'.cache/evidence'
            if evidence.is_dir():
                # Keep archived evidence authoritative; expose only absent
                # siblings needed by tests of historical captures.
                for source in (root/'.cache/evidence').iterdir():
                    target = evidence/source.name
                    if not target.exists() and not target.is_symlink():
                        target.symlink_to(source)
            else:
                evidence.symlink_to(root/'.cache/evidence')
        env = dict(os.environ, PYTHONDONTWRITEBYTECODE='1',
                   PYTHONPATH=os.pathsep.join(map(str, (export, export/'tests', export/'tools'))))
        # Match the ordinary host suite when host GDB is installed. An explicit
        # owner remains explicit; only a missing host backend needs the legacy
        # bootstrap fallback. Never force a stopped container onto host tests.
        if not shutil.which('gdb'):
            env.setdefault('XSIM_OBSERVER_TEST_CONTAINER', 'xsim-bootstrap')
            env.setdefault('XSIM_DISPLAY_CA_TEST_CONTAINER', 'xsim-bootstrap')
        for key in ('GIT_DIR', 'GIT_WORK_TREE', 'GIT_INDEX_FILE', 'GIT_PREFIX'):
            env.pop(key, None)
        # Existing tests sometimes use /workspace explicitly in their container
        # argv. Point those authored fixtures at this export, never the live tree.
        bindir = work/'bin'
        bindir.mkdir()
        # A few GDB sources insert /workspace themselves. Pin the namespace
        # package before sourcing them, without rewriting observer bytes.
        gdb_setup = ('python import sys, types; m = types.ModuleType("tools"); '
                     'm.__path__ = [' + repr(str(export/'tools')) + ']; sys.modules["tools"] = m')
        gdb = shutil.which('gdb')
        if gdb:
            (bindir/'gdb').write_text('#!' + sys.executable + '\nimport os, sys\n'
                'os.execv(' + repr(gdb) + ', [' + repr(gdb) + ', "-iex", ' + repr(gdb_setup) + ', *sys.argv[1:]])\n')
            (bindir/'gdb').chmod(0o755)
        docker = shutil.which('docker')
        if docker:
            guard = '''#!/usr/bin/env python3
import os, sys
args = sys.argv[1:]
if not args or args[0] != 'exec':
    raise SystemExit('observer check permits only synthetic docker exec')
i = 1
while i < len(args) and args[i].startswith('-'):
    i += 1 if args[i] in ('-i', '--interactive') else 2
if i >= len(args) or args[i] != 'xsim-bootstrap':
    raise SystemExit('observer check requires xsim-bootstrap fixtures')
args = [a.replace('/workspace', EXPORT) for a in args]
for n in range(i+1, len(args)):
    if os.path.basename(args[n]) == 'gdb':
        args[n+1:n+1] = ['-iex', GDB_SETUP]
        break
args[1:1] = ['--workdir', EXPORT, '--env', 'PYTHONDONTWRITEBYTECODE=1', '--env', 'PYTHONPATH=' + EXPORT + ':' + EXPORT + '/tools:' + EXPORT + '/tests']
os.execv(DOCKER, [DOCKER, *args])
'''
            guard = guard.replace('EXPORT', repr(str(export))).replace('DOCKER', repr(docker)).replace('GDB_SETUP', repr(gdb_setup))
            (bindir/'docker').write_text(guard)
            (bindir/'docker').chmod(0o755)
        env['PATH'] = str(bindir) + os.pathsep + env.get('PATH', '')
        roots = {'XSIM_OBSERVER_FIXTURE_EVIDENCE': 'fixtures', 'XSIM_LS_QUALIFICATION_ROOT': 'store',
                 'XSIM_SESSION_LOCK_TEST_ROOT': 'session-lock', 'XSIM_TRANSPORT_TEST_ROOT': 'transport',
                 'XSIM_SYSTEM_RECORD_TEST_ROOT': 'system-record', 'XSIM_TASK_OBSERVER_TEST_ROOT': 'task',
                 'XSIM_PARENT_UNLOAD_TEST_ROOT': 'parent-unload', 'XSIM_PARENT_STARTUP_TEST_ROOT': 'parent-startup',
                 'XSIM_PARENT_SIGNAL_ROUTE_TEST_ROOT': 'parent-route', 'XSIM_BUSY_QUALIFICATION_ROOT': 'busy',
                 'XSIM_INDIGO_MODEL_EVIDENCE': 'indigo', 'XSIM_SEMAPHORE_OBSERVER_EVIDENCE': 'semaphore',
                 'XSIM_SESSION_LOCK_QUALIFICATION_OUTPUT': 'session-lock-retained'}
        for key, directory in roots.items():
            if key in env:
                continue  # Retain explicitly qualified private-tmpfs fixtures.
            target = work/directory
            if key != 'XSIM_SEMAPHORE_OBSERVER_EVIDENCE':
                target.mkdir()
            env[key] = str(target)
        print('Observer check: staged tree ' + tree + ': ' + ', '.join(modules), flush=True)
        command = [sys.executable, '-B', str(export/'tools/check_observers.py'), '--run', *modules, '--allow-context-skips']
        started = time.monotonic()
        with (work/'stdout').open('wb') as out, (work/'stderr').open('wb') as err:
            result = subprocess.run(command, cwd=export, env=env, check=False, stdout=out, stderr=err)
        outcome.update(exit_code=result.returncode, command=command, environment=env,
                       elapsed_seconds=time.monotonic()-started, tree=tree, modules=modules)
        (work/'receipt.json').write_text(json.dumps(outcome, indent=2)+'\n')
        sys.stdout.write((work/'stdout').read_text())
        sys.stderr.write((work/'stderr').read_text())
    if git(root, 'write-tree').strip().decode() != tree:
        raise ValueError('index changed during observer qualification')
    return result.returncode


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument('--install', action='store_true')
    group.add_argument('--staged', action='store_true')
    group.add_argument('--run', nargs='+', metavar='MODULE')
    parser.add_argument('--allow-context-skips', action='store_true',
                        help='staged host suite only: permit named unavailable-context skips')
    args = parser.parse_args()
    if args.allow_context_skips and not args.run:
        parser.error('--allow-context-skips requires --run')
    try:
        if args.run:
            return run_export(Path(__file__).resolve().parents[1], args.run, args.allow_context_skips)
        root = Path(os.fsdecode(git(Path.cwd(), 'rev-parse', '--show-toplevel')).strip())
        if args.install:
            install(root)
            return 0
        return staged(root)
    except (ValueError, OSError, subprocess.CalledProcessError, SyntaxError) as error:
        print('observer check refused: ' + str(error), file=sys.stderr)
        return 2


if __name__ == '__main__':
    sys.exit(main())
