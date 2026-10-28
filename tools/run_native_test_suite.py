#!/usr/bin/python3
"""Fresh synthetic aux discovery from an immutable committed source export."""
import argparse
import io
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tarfile
from tools import run_bootstrap_test_suite as suite

ROOT = Path(__file__).resolve().parents[1]
DATA = Path('/mnt/DATA/xsim-linux-cache')
PYTHON = str(DATA/'python/cpython-3.12.13-linux-x86_64-gnu/bin/python3')
OWN = ('tools/run_native_test_suite.py', 'tests/test_native_test_suite.py')



def resolve_base(base):
    """Require a full immutable commit object, never HEAD or an abbreviation."""
    if not re.fullmatch(r'[0-9a-f]{40}', base):
        raise ValueError('base must be a full committed object ID')
    actual = subprocess.check_output(['git', 'rev-parse', '--verify', base+'^{commit}'], cwd=ROOT).decode().strip()
    if actual != base:
        raise ValueError('base must name the commit itself')
    return actual


def committed_pins(base):
    """Hash Git objects, never the changing checkout."""
    import hashlib
    rows = subprocess.check_output(['git', 'ls-tree', '-rz', base], cwd=ROOT).split(b'\0')
    result = {}
    for row in rows:
        if row:
            metadata, name = row.split(b'\t', 1)
            if metadata.split()[1] == b'blob':
                data = subprocess.check_output(['git', 'cat-file', 'blob', metadata.split()[2]], cwd=ROOT)
                result[name.decode()] = hashlib.sha256(data).hexdigest()
    return result


def verify_committed(source, expected, base):
    import hashlib
    def digest(path):
        if path.is_symlink():
            return hashlib.sha256(os.readlink(path).encode()).hexdigest()
        return suite.sha(path)
    mismatches = [name for name, expected_digest in expected.items()
                  if name not in OWN and digest(source/name) != expected_digest]
    if mismatches:
        raise ValueError('committed export mismatch: ' + repr(mismatches))
    return dict(base=base, committed_files=len(expected), mismatches=mismatches,
                committed=expected, validation_overrides={name: suite.sha(source/name) for name in OWN})

def manifest(root):
    paths = list(root.rglob('*'))
    cache = root/'.cache/large'
    if cache.is_symlink():
        paths += list(cache.rglob('*'))
    return {str(p.relative_to(root)): suite.sha(p) for p in sorted(paths)
            if p.is_file() and not p.is_symlink()}


def route(requested, source):
    # Validate owner and command before changing the fixture label.
    translated = ['xsim-bootstrap' if x == 'xsim-native-aux' else x for x in requested]
    args = suite.docker_argv(translated)
    for value in args:
        if re.search(r'(?<![\w.-])(?:mount|umount|apfs-fuse|service|systemctl)(?![\w.-])', value):
            raise ValueError('mount or server action forbidden')
    if 'unshare' in args:
        index = args.index('unshare')
        if args[index+1:index+3] != ['--pid', '--fork'] or any(x in args for x in ('--mount', '-m')):
            raise ValueError('only synthetic PID namespace fixtures permitted')
    args = ['exec', '--workdir', str(source), '--env', 'XSIM_MATCHING_SOURCE_ROOT='+str(source),
            '--env', 'PYTHONPATH='+str(source)+':'+str(source/'tests'), *args[1:]]
    for value in args:
        if any(word in value for word in ('/usr/libexec/darling/', '/gc2p', '/ri1p', 'runtime26', 'runtime-mount')):
            raise ValueError('original or provider path forbidden')
    external = json.loads(os.environ.get('XSIM_SUITE_EXTERNAL_MAP', '{}'))
    for old, new in sorted(external.items(), key=lambda row: -len(row[0])):
        args = [value.replace(old, new) for value in args]
    return ['xsim-native-aux' if x == 'xsim-bootstrap' else PYTHON if x == '/usr/bin/python3'
            else x.replace('/workspace', str(source)).replace('/home/sal/dev/xsim-linux', str(source)) for x in args]


def copy_input(old, new):
    subprocess.run(['cp', '--reflink=auto', '--preserve=mode', str(old), str(new)], check=True)
    return str(new)


def export(source, base):
    archive = subprocess.check_output(['git', 'archive', base], cwd=ROOT)
    with tarfile.open(fileobj=io.BytesIO(archive)) as stream:
        stream.extractall(source, filter='data')
    for name in OWN:
        copy_input(ROOT/name, source/name)
    # Historical executable inputs used by discovery. Copy only retained inputs,
    # never old qualification output trees or a live child's source.
    evidence = source/'.cache/evidence'
    evidence.mkdir(parents=True)
    r54 = 'bootstrap-lsd-post-getattrlist-20261026-r54'
    leaves = ('attempt-2-codex-correction', 'attempt-2-baseline-correction',
              'owned-nested-prelookup-corrections-20261027-r1',
              'owned-prelookup-finalization-corrections-20261027-r2',
              'helper-namespace-preparation-20261027-r1', 'mount-resolver-correction-20261027-r1')
    mappings = {str((ROOT/'.cache/evidence'/r54).resolve()): str(evidence/r54)}
    (evidence/r54).mkdir(parents=True, exist_ok=True)
    for path in (ROOT/'.cache/evidence'/r54).iterdir():
        if path.is_file() and (path.suffix in ('.py', '.json', '.gdb', '.c', '.h', '.S') or path.name == 'restore-accepted-startup-r54.stdout'):
            copy_input(path, evidence/r54/path.name)
    for leaf in leaves:
        old = ROOT/'.cache/evidence'/r54/leaf
        dest = evidence/r54/leaf
        dest.mkdir(parents=True)
        mappings[str(old.resolve())] = str(dest)
        for p in old.iterdir():
            if p.is_file() and p.suffix not in ('.pyc',):
                copy_input(p, dest/p.name)
        for name in ('execution-capsule', 'source-snapshot', 'frozen-source-closure',
                     'frozen-diagnostic-sources', 'helper-frozen'):
            if (old/name).is_dir():
                shutil.copytree(old/name, dest/name, copy_function=copy_input, ignore=shutil.ignore_patterns('__pycache__'))
    old = ROOT/'.cache/evidence/bootstrap-lsd-live-start-20261027-r55/live/execution-capsule'
    shutil.copytree(old, evidence/'bootstrap-lsd-live-start-20261027-r55/live/execution-capsule', copy_function=copy_input,
                    ignore=shutil.ignore_patterns('__pycache__'))
    # Preserve evidence existence checks without importing live progress notes.
    from tools import status
    for _, block in status.notes(source/'docs'):
        if block is not None:
            relative = status.evidence_path(block)
            target = source/relative
            if not target.exists() and (ROOT/relative).is_file():
                target.parent.mkdir(parents=True, exist_ok=True)
                copy_input(ROOT/relative, target)
            elif not target.exists() and (ROOT/relative).is_dir():
                target.mkdir(parents=True)
    large = source/'.cache/large'
    large.mkdir(exist_ok=True)
    for relative in ('bootstrap-lsd-user-manager-20261026-r52/evidence/observer.py',
                     'bootstrap-lsd-user-manager-20261026-r52/evidence/mapped_image.py',
                     'bootstrap-lsd-user-manager-20261026-r52/evidence/strace-runtime',
                     'bootstrap-lsd-user-manager-20261026-r52/evidence/wait-bin/gdb',
                     'bootstrap-sqlite-delete-20261025-r40/replay-2/pragma.gdb',
                     'native-lsd-container-20261025-r1/records/lsd-codedirectory.json'):
        target = large/relative
        target.parent.mkdir(parents=True, exist_ok=True)
        copy_input(DATA/relative, target)
    # The committed platform trace test authenticates both frozen providers.
    for relative in ('native-lsd-resource-identifier-20261028-r1/frozen-receiving/provider',
                     'native-proc-platform-trace-20261028-r1/frozen-receiving/provider'):
        shutil.copytree(DATA/relative, large/relative, copy_function=copy_input)
    # Relocate retained bindings, keeping every program byte unchanged.
    derived = {}
    suite.save(source.parent/'fixture-inputs.json', manifest(source))
    for path in evidence.rglob('*.json'):
        original = path.read_text()
        relocated = original
        for old, new in mappings.items():
            relocated = relocated.replace(old, new)
        if relocated != original:
            derived[str(path.relative_to(source))] = dict(original_sha256=suite.sha(path))
            path.chmod(0o644)
            path.write_text(relocated)
            derived[str(path.relative_to(source))]['export_sha256'] = suite.sha(path)
    for path in large.rglob('*'):
        if path.is_file():
            path.chmod(0o555 if os.access(path, os.X_OK) else 0o444)
    (large/'display-child-selector-live-20261028-r1').mkdir(exist_ok=True)
    private_cache = source.parent/'cache-large'
    large.rename(private_cache)
    large.symlink_to(private_cache, target_is_directory=True)
    for leaf in leaves:
        (evidence/r54/leaf/'qualification-fixtures').mkdir()
    return derived



def discovery_match(text):
    # Failed fixture assertions can embed a child unittest summary first.
    matches = list(re.finditer(r'Ran (\d+) tests? in ([\d.]+)s', text))
    return matches[-1] if matches else None

def inside(work, receipt):
    source = ROOT
    subprocess.run(['/usr/bin/mount', '-t', 'tmpfs', '-o', 'size=64M,nosuid,nodev,mode=1777',
                    'xsim-authored-suite', '/tmp'], check=True)
    # Bind individual frozen historical inputs in this private namespace only.
    for old, new in json.loads((receipt/'external-map.json').read_text()).items():
        subprocess.run(['/usr/bin/mount', '--bind', new, old], check=True)
        subprocess.run(['/usr/bin/mount', '-o', 'remount,bind,ro', old], check=True)
    caps = suite.drop_caps()
    suite.save(receipt/'namespace.json', dict(capabilities=caps, mountinfo=Path('/proc/self/mountinfo').read_text()))
    env = json.loads((receipt/'configuration.json').read_text())
    numeric = suite.record(receipt, 'numeric-proof-preflight',
        ['python3', '-B', '-m', 'unittest',
         'test_bootstrap_helper_authentication.MatchingCallerAssemblyTests.test_real_numeric_helper_gate_ownership_and_controller_seams'], env)
    if numeric['exit_code']:
        return numeric['exit_code']
    preflight = suite.record(receipt, 'export-preflight',
        ['python3', '-B', '-m', 'unittest', 'test_bootstrap_baseline_census',
         'test_bootstrap_prelookup_production_finalization.CorrectionTests',
         'test_bootstrap_helper_authentication.NestedNamespacePrerequisiteTests',
         'test_bootstrap_pid_counter.BootstrapPidCounterTests.test_outer_churn_and_identity_guard',
         'test_progress_notes', 'test_native_test_suite',
         'test_bootstrap_lsd_receiving.BootstrapLsdExtendedTests.test_wait_wrapper_records_the_actual_fixture_terminal_wait'], env)
    if preflight['exit_code']:
        return preflight['exit_code']
    before = manifest(source)
    pinned = json.loads((receipt/'export-manifest.json').read_text())
    assert all(before.get(p) == h for p, h in pinned.items()), 'export changed before discovery'
    suite.save(receipt/'source-before.json', before)
    result = suite.record(receipt, 'full-suite', suite.COMMAND, env)
    after = manifest(source)
    suite.save(receipt/'source-after.json', after)
    text = Path(result['stderr']).read_text(errors='replace')
    match = discovery_match(text)
    skips = int(re.search(r'skipped=(\d+)', text)[1]) if 'skipped=' in text else 0
    # Temporary fixture artifacts are outside the exported byte manifest.
    pinned = json.loads((receipt/'export-manifest.json').read_text())
    stable = all(after.get(p) == h and before.get(p) == h for p, h in pinned.items())
    passed = result['exit_code'] == 0 and match is not None and skips == 0 and stable
    suite.save(receipt/'summary.json', dict(passed=passed, tests=int(match[1]) if match else None,
               unittest_seconds=float(match[2]) if match else None, skips=skips, source_stable=stable))
    return 0 if passed else 1



def validate_work_path(work):
    # Real D-Bus/bridge fixtures append two random leaves and a socket name.
    if len(os.fsencode(work/'source/.cache/large')) > 60:
        raise ValueError('use a short private DATA work path for Unix fixture sockets')

def main():
    name = Path(sys.argv[0]).name
    if name == 'docker':
        requested = sys.argv[1:]
        entry = dict(requested=requested)
        try:
            entry['executed'] = route(requested, ROOT)
        except ValueError as error:
            entry.update(executed=None, refusal=str(error))
            raise
        finally:
            with (Path(os.environ['XSIM_SUITE_WORK'])/'docker-argv.jsonl').open('a') as stream:
                stream.write(json.dumps(entry)+'\n')
        os.execv('/usr/bin/docker', ['/usr/bin/docker', *entry['executed']])
    if name == 'gdb':
        os.execv(os.environ['XSIM_SUITE_GDB'], [os.environ['XSIM_SUITE_GDB'], *sys.argv[1:]])
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--work', type=Path, required=True)
    parser.add_argument('--receipt', type=Path, required=True)
    parser.add_argument('--inside', action='store_true')
    parser.add_argument('--base', required=True)
    args = parser.parse_args()
    work, receipt = args.work.resolve(), args.receipt.resolve()
    assert work.is_relative_to(DATA)
    if args.inside:
        return inside(work, receipt)
    base = resolve_base(args.base)
    validate_work_path(work)
    work.mkdir(); receipt.mkdir(parents=True)
    source = work/'source'
    source.mkdir()
    import time, traceback
    started_export = time.monotonic()
    try:
        derived = export(source, base)
    except Exception:
        suite.save(receipt/'preparation-error.json', dict(exit_code=1, command=sys.argv,
                   elapsed_seconds=time.monotonic()-started_export, stderr=traceback.format_exc()))
        raise
    proof = verify_committed(source, committed_pins(base), base)
    proof['tree'] = subprocess.check_output(['git', 'rev-parse', base+'^{tree}'], cwd=ROOT).decode().strip()
    suite.save(receipt/'committed-export-proof.json', proof)
    suite.save(receipt/'derived-bindings.json', derived)
    suite.save(receipt/'export-manifest.json', manifest(source))
    for path in source.rglob('*'):
        if path.is_file():
            path.chmod(0o555 if os.access(path, os.X_OK) else 0o444)
    for path in sorted(source.rglob('*'), reverse=True):
        if path.is_dir() and not path.is_symlink() and path.name != 'qualification-fixtures':
            path.chmod(0o555)
    source.chmod(0o555)
    (work/'bin').mkdir()
    for command in ('docker', 'gdb'):
        (work/'bin'/command).symlink_to(source/OWN[0])
    suite.ROOT = source
    env = suite.fixture_environment(work)
    env['XSIM_DISPLAY_CA_TEST_CONTAINER'] = 'xsim-native-aux'
    external = {}
    historical = ROOT/'.cache/evidence/native-stable-full-suite-20261028-r3/artifacts/external-inputs-before.json'
    inputs = json.loads(historical.read_text())
    for name in inputs:
        old = Path(name)
        if old.is_relative_to(DATA):
            target = work/'external'/old.relative_to(DATA)
            target.parent.mkdir(parents=True, exist_ok=True)
            copy_input(old, target)
            target.chmod(0o555 if os.access(old, os.X_OK) else 0o444)
            external[name] = str(target)
    suite.save(receipt/'external-map.json', external)
    suite.save(receipt/'external-before.json', {name: suite.sha(name) for name in inputs})
    suite.save(receipt/'external-frozen.json', {name: suite.sha(target) for name, target in external.items()})
    env['XSIM_SUITE_EXTERNAL_MAP'] = json.dumps(external)
    suite.save(receipt/'configuration.json', env)
    identity = dict(kernel=os.uname()._asdict() if hasattr(os.uname(), '_asdict') else list(os.uname()),
                    interpreter=sys.executable, interpreter_sha256=suite.sha(Path(sys.executable).resolve()),
                    version=sys.version, tools={})
    for tool in ('python3', 'gdb', 'strace', 'cc', 'docker', 'unshare'):
        path = shutil.which(tool)
        identity['tools'][tool] = dict(path=path, sha256=suite.sha(Path(path).resolve()) if path else None)
    suite.save(receipt/'identity.json', identity)
    command = ['/usr/bin/unshare', '--user', '--map-current-user', '--keep-caps', '--mount',
               '--propagation', 'private', sys.executable, '-B', str(source/OWN[0]), '--inside',
               '--work', str(work), '--receipt', str(receipt), '--base', base]
    # Synthetic-only lifecycle. Owner authentication imports retained() without
    # calling the original-run controller or writing its historical receipts.
    owner_command = ['/usr/bin/docker', 'exec', '--user', 'root', 'xsim-native-aux',
                     PYTHON, '-B', '-c',
                     'import sys,json; sys.path.insert(0,'+repr(str(source))+'); '
                     'from tools.run_native_lsd_resource_identifier import retained; '
                     'print(json.dumps(retained(),sort_keys=True))']
    state_command = ['/usr/bin/docker', 'inspect', '-f', '{{.State.Status}}', 'xsim-native-aux']
    state = suite.record(receipt, 'initial-state', state_command)
    assert state['exit_code'] == 0 and Path(state['stdout']).read_text().strip() == 'exited'
    protected = ROOT/'native'
    candidate = DATA/'native-lsd-resource-identifier-20261028-r1/frozen-receiving'
    before = dict(native=manifest(protected), candidate=manifest(candidate))
    suite.save(receipt/'protected-before.json', before)
    started = suite.record(receipt, 'aux-start', ['/usr/bin/docker', 'start', 'xsim-native-aux'])
    assert started['exit_code'] == 0
    try:
        owner = suite.record(receipt, 'owner-before', owner_command)
        assert owner['exit_code'] == 0
        return suite.record(receipt, 'launcher', command, env)['exit_code']
    finally:
        owner = suite.record(receipt, 'owner-after', owner_command)
        stopped = suite.record(receipt, 'aux-stop', ['/usr/bin/docker', 'stop', 'xsim-native-aux'])
        final = suite.record(receipt, 'final-state', state_command)
        external_after = {name: suite.sha(name) for name in inputs}
        suite.save(receipt/'external-after.json', external_after)
        assert external_after == json.loads((receipt/'external-before.json').read_text()), 'external inputs changed'
        assert {name: suite.sha(target) for name, target in external.items()} == json.loads((receipt/'external-frozen.json').read_text()), 'frozen external inputs changed'
        after = dict(native=manifest(protected), candidate=manifest(candidate))
        suite.save(receipt/'protected-after.json', after)
        assert json.loads((receipt/'owner-before.stdout').read_text())['providers'] == json.loads((receipt/'owner-after.stdout').read_text())['providers']
        assert json.loads((receipt/'owner-before.stdout').read_text())['retained_state'] == json.loads((receipt/'owner-after.stdout').read_text())['retained_state']
        assert before == after, 'production or frozen candidate bytes changed'
        assert owner['exit_code'] == stopped['exit_code'] == final['exit_code'] == 0
        assert Path(final['stdout']).read_text().strip() == 'exited'



if __name__ == '__main__':
    sys.exit(main())
