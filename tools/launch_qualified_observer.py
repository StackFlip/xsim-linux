#!/usr/bin/env python3
"""Validate completed observer qualification before starting a runtime controller.

Receipt contracts: the validators below and tests/test_qualified_observer_launcher.py.
"""
import argparse
import contextlib
import hashlib
import importlib
import importlib.abc
import importlib.machinery
import io
import json
import math
from pathlib import Path
import re
import subprocess
import sys
import time
import unittest


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def hashes(paths):
    resolved = [str(Path(p).resolve(strict=True)) for p in paths]
    if len(set(resolved)) != len(resolved):
        raise ValueError('duplicate qualification input')
    return {p: digest(p) for p in resolved}


def integer(value, expected=None):
    if type(value) is not int or (expected is not None and value != expected):
        raise ValueError('invalid integer result')
    return value


def finite(value):
    if type(value) not in (int, float) or not math.isfinite(value):
        raise ValueError('invalid time')
    return value


def completed(record):
    integer(record['exit_code'], 0)
    start = finite(record['started_unix_time'])
    finish = finite(record['finished_unix_time'])
    elapsed = finite(record['elapsed_seconds'])
    if not 0 < start <= finish <= time.time() or elapsed <= 0:
        raise ValueError('qualification has not completed')
    if abs(finish - start - elapsed) > 1:
        raise ValueError('qualification timing mismatch')
    for name in ('stdout', 'stderr'):
        if digest(record[name]) != record[name + '_sha256']:
            raise ValueError('qualification output hash mismatch')
    text = Path(record['stderr']).read_text()
    match = re.search(r'^Ran ([1-9][0-9]*) tests? in [0-9]+(?:\.[0-9]+)?s\n\nOK\s*\Z', text, re.M)
    if not match:
        raise ValueError('missing complete successful unittest output')
    return int(match[1])


def validate(contract, receipt, observers, dependencies=(), tests=(), completion=None):
    """Read-only gate. Every refusal happens before a controller subprocess."""
    current = dict(observers=hashes(observers), dependencies=hashes(dependencies), tests=hashes(tests))
    if not current['observers']:
        raise ValueError('exact observer sources required')
    record = json.loads(Path(receipt).read_text())
    if contract == 'r41-v1':
        if len(observers) != 1 or dependencies or tests or completion is None:
            raise ValueError('r41-v1 requires one observer and its outer completion')
        integer(record['exit_code'], 0)
        integer(record['fixture_exit'], -11)
        if finite(record['elapsed_seconds']) <= 0:
            raise ValueError('invalid inner duration')
        source, sha = next(iter(current['observers'].items()))
        command = record['command']
        if not isinstance(command, list) or not all(isinstance(a, str) for a in command):
            raise ValueError('invalid qualification command')
        selected = [str(Path(command[i+1]).resolve()) for i, a in enumerate(command[:-1]) if a == '-x']
        if command.count('-x') != 1 or selected != [source] or record['observer_sha256'] != sha:
            raise ValueError('qualified -x source mismatch')
        outer = json.loads(Path(completion).read_text())
        if outer['command'][1:3] != ['-m', 'unittest']:
            raise ValueError('missing outer unittest command')
        completed(outer)
    elif contract == 'suite-v1':
        if completion is not None or record['contract'] != contract or record['completed'] is not True:
            raise ValueError('missing final suite success')
        if record['inputs'] != current or not current['tests']:
            raise ValueError('qualification input mismatch or source drift')
        count = integer(record['tests_run'])
        if count <= 0 or completed(record) != count:
            raise ValueError('empty or incomplete suite')
        for field in ('failures', 'errors', 'skips', 'unexpected_successes'):
            integer(record[field], 0)
        if record['successful'] is not True:
            raise ValueError('suite failed')
        if record['used_inputs'] != sorted(p for group in current.values() for p in group):
            raise ValueError('declared input was not used by qualification')
        modules = [Path(p).stem for p in current['tests']]
        if record['command'][1:] != ['-m', 'unittest', *modules]:
            raise ValueError('test command/input mismatch')
    else:
        raise ValueError('unsupported receipt contract')
    if current != dict(observers=hashes(observers), dependencies=hashes(dependencies), tests=hashes(tests)):
        raise ValueError('source drift during validation')
    return record


@contextlib.contextmanager
def source_imports(sources):
    """Bind declared imports to captured bytes, restoring module/package bindings."""
    original_modules = sys.modules.copy()
    saved = {}
    bindings = {}
    loaded = set()
    missing = object()

    def remember_binding(name):
        parent, _, child = name.rpartition('.')
        package = sys.modules.get(parent)
        if package is not None:
            key = (package, child)
            bindings.setdefault(key, getattr(package, child, missing))

    loader_type = importlib.machinery.SourceFileLoader
    original_get_code = loader_type.get_code

    def source_code(loader, fullname):
        source = sources.get(str(Path(loader.path).resolve()))
        if source is not None:
            remember_binding(fullname)
            loaded.add(fullname)
            return compile(source, loader.path, 'exec', dont_inherit=True)
        return original_get_code(loader, fullname)

    class SourceFinder(importlib.abc.MetaPathFinder):
        def find_spec(self, fullname, path=None, target=None):
            spec = importlib.machinery.PathFinder.find_spec(fullname, path)
            if spec is not None and spec.origin and str(Path(spec.origin).resolve()) in sources:
                remember_binding(fullname)
                loaded.add(fullname)
                return spec
            return None

    finder = SourceFinder()
    try:
        for name, module in list(sys.modules.items()):
            filename = getattr(module, '__file__', None)
            if filename and str(Path(filename).resolve()) in sources:
                saved[name] = module
                remember_binding(name)
        for name in saved:
            sys.modules.pop(name)
        # `from package import child` also consults the package attribute.
        for package, child in bindings:
            if hasattr(package, child):
                delattr(package, child)
        # Also cover spec_from_file_location(...).loader.exec_module(), used
        # by existing observer tests without going through a meta-path finder.
        loader_type.get_code = source_code
        sys.meta_path.insert(0, finder)
        yield
    finally:
        loader_type.get_code = original_get_code
        if finder in sys.meta_path:
            sys.meta_path.remove(finder)
        for name in loaded | saved.keys():
            if name in original_modules:
                sys.modules[name] = original_modules[name]
            else:
                sys.modules.pop(name, None)
        for (package, child), value in bindings.items():
            if value is missing:
                if hasattr(package, child):
                    delattr(package, child)
            else:
                setattr(package, child, value)


def qualify(receipt, observers, dependencies, tests):
    """Run explicit unittest files synchronously; publish only complete success.

    The audit records local inputs read/executed or passed to a subprocess while
    the tests run. Input hashing itself is outside that interval.
    """
    inputs = dict(observers=hashes(observers), dependencies=hashes(dependencies), tests=hashes(tests))
    declared = {p for group in inputs.values() for p in group}
    if not observers or not tests or len(declared) != sum(map(len, inputs.values())):
        raise ValueError('distinct observer, dependency and test inputs required')
    receipt = Path(receipt).resolve()
    if any(p.exists() for p in (receipt, receipt.with_suffix('.stdout'), receipt.with_suffix('.stderr'))):
        raise ValueError('qualification output already exists')
    sources = {p: Path(p).read_bytes() for p in declared if Path(p).suffix == '.py'}
    if any(hashlib.sha256(source).hexdigest() != inputs[group][p]
           for group in inputs for p, source in sources.items() if p in inputs[group]):
        raise ValueError('source drift before qualification')
    used = set()
    active = True

    def observe(event, args):
        if not active:
            return
        candidates = []
        if event == 'open' and isinstance(args[0], (str, bytes)):
            candidates = [args[0]]
        elif event == 'exec':
            candidates = [args[0].co_filename]
        elif event == 'subprocess.Popen':
            candidates = args[1] if isinstance(args[1], (list, tuple)) else []
        for candidate in candidates:
            if isinstance(candidate, str):
                path = str(Path(candidate).resolve())
                if path in declared:
                    used.add(path)

    sys.addaudithook(observe)
    started = time.time()
    stdout, stderr = io.StringIO(), io.StringIO()
    saved_path = sys.path[:]
    try:
        sys.path[:0] = list(dict.fromkeys(str(Path(p).parent) for p in declared))
        suite = unittest.TestSuite()
        with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr), source_imports(sources):
            for path in inputs['tests']:
                module = importlib.import_module(Path(path).stem)
                if Path(module.__file__).resolve() != Path(path):
                    raise ValueError('test module resolved to a different input')
                used.add(path)
                suite.addTests(unittest.defaultTestLoader.loadTestsFromModule(module))
            result = unittest.TextTestRunner(stream=stderr, verbosity=1).run(suite)
    finally:
        active = False
        sys.path[:] = saved_path
    finished = time.time()
    for name, value in (('stdout', stdout.getvalue()), ('stderr', stderr.getvalue())):
        with receipt.with_suffix('.' + name).open('x') as stream:
            stream.write(value)
    if (not result.wasSuccessful() or not result.testsRun or result.skipped or
            inputs != dict(observers=hashes(observers), dependencies=hashes(dependencies), tests=hashes(tests)) or
            used != declared):
        raise ValueError('qualification failed, skipped, changed sources or did not use every declared input')
    record = dict(contract='suite-v1', completed=True, successful=True, inputs=inputs,
                  used_inputs=sorted(used), tests_run=result.testsRun, failures=len(result.failures),
                  errors=len(result.errors), skips=len(result.skipped), unexpected_successes=len(result.unexpectedSuccesses),
                  command=[sys.executable, '-m', 'unittest', *[Path(p).stem for p in inputs['tests']]],
                  execution_mode='synchronous-unittest', exit_code=0, started_unix_time=started,
                  finished_unix_time=finished, elapsed_seconds=finished-started)
    for name in ('stdout', 'stderr'):
        record[name] = str(receipt.with_suffix('.' + name))
        record[name + '_sha256'] = digest(record[name])
    with receipt.open('x') as stream:
        json.dump(record, stream, indent=2)
        stream.write('\n')
    return record


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--contract', required=True, choices=('r41-v1', 'suite-v1'))
    parser.add_argument('--receipt', required=True)
    parser.add_argument('--completion')
    parser.add_argument('--observer', action='append', required=True)
    parser.add_argument('--dependency', action='append', default=[])
    parser.add_argument('--test', action='append', default=[])
    parser.add_argument('--qualify', action='store_true', help='emit a new suite-v1 receipt synchronously')
    parser.add_argument('controller', nargs=argparse.REMAINDER)
    args = parser.parse_args(argv)
    try:
        if args.qualify:
            if args.contract != 'suite-v1' or args.completion:
                raise ValueError('--qualify requires suite-v1')
            qualify(args.receipt, args.observer, args.dependency, args.test)
        validate(args.contract, args.receipt, args.observer, args.dependency, args.test, args.completion)
        if args.controller:
            if args.controller[0] != '--' or len(args.controller) < 2:
                raise ValueError('controller argv must follow --')
            return subprocess.run(args.controller[1:], check=False).returncode
        return 0
    except (ValueError, KeyError, TypeError, OSError, IndexError) as error:
        print('qualification refused: ' + str(error), file=sys.stderr)
        return 2


if __name__ == '__main__':
    sys.exit(main())
