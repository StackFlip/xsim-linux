"""Mandatory offline qualification for corrected helper auth and launch reads."""
from pathlib import Path
import hashlib
import json
import os
import shutil
import signal
import subprocess
import tempfile
import time
import importlib.util
import unittest
import struct
from unittest.mock import patch
import sys

W = Path(os.environ.get('XSIM_R54_CORRECTION_SOURCE', str(Path(__file__).resolve().parents[1] / '.cache/evidence/bootstrap-lsd-post-getattrlist-20261026-r54/attempt-2-codex-correction'))).resolve()
sys.path.insert(0, str(W))
import helper_auth
import launch_observer
import controller
BASE = Path(os.environ.get('XSIM_CONTAINER_REPLY_FIXTURE_ROOT', '/mnt/DATA/xsim-linux-cache/r54-helper-auth-fixtures'))


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def start_ticks(pid):
    raw = Path('/proc', str(pid), 'stat').read_text()
    return raw[raw.rindex(')') + 2:].split()[19]


def nested_baseline_worker(build, qualified=False):
    """A real namespace prerequisite, executed only in our bootstrap container."""
    AuthenticationFixture.root = Path(build)
    for name, leaf in [('loader', 'loader'), ('helper', 'helper'), ('launch', 'liblaunch_sim.so'), ('copied', 'copied-helper')]:
        setattr(AuthenticationFixture, name, Path(build) / leaf)
    AuthenticationFixture.symbols = json.loads((Path(build) / 'symbols.json').read_text())
    fixture = AuthenticationFixture()
    directory = fixture.root / 'nested-owner'
    directory.mkdir()
    for name in ('lower', 'prefix', 'work', 'view', 'proc'):
        (directory / name).mkdir()
    for name in ('init-image', 'service-image', 'session-image'):
        shutil.copyfile(fixture.helper, directory / 'lower' / name)
    ready, go = directory / 'ready', directory / 'go'
    command = [str(fixture.loader), '--owner-tree', str(directory), str(ready),
               str(go), str(fixture.helper), str(fixture.launch), 'full', str(fixture.copied)]
    started = time.time()
    child = subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    before = None
    try:
        deadline = time.monotonic() + 5
        while not ready.exists() and child.poll() is None and time.monotonic() < deadline:
            time.sleep(.01)
        if not ready.exists():
            raise AssertionError('real nested fixture unavailable; no skip or same-namespace fallback')
        rows = {}
        for p in Path('/proc').iterdir():
            if not p.name.isdigit():
                continue
            try:
                args = [x.decode() for x in (p / 'cmdline').read_bytes().split(b'\0') if x]
                if len(args) > 1 and args[1] == str(ready):
                    rows[int(p.name)] = args
            except FileNotFoundError:
                pass
        fixture.assertEqual(len(rows), 1, rows)
        pid = next(iter(rows))
        def capture(pid):
            p = Path('/proc') / str(pid)
            raw = (p / 'stat').read_text()
            fields = raw[raw.rindex(')') + 2:].split()
            root = (p / 'root').stat()
            return dict(pid=pid, start=fields[19], ppid=int(fields[1]), raw_stat=raw,
                        status=(p / 'status').read_text(), argv=(p / 'cmdline').read_bytes().decode().split('\0'),
                        namespaces={n:os.readlink(p / 'ns' / n) for n in ('pid', 'mnt')},
                        namespace_inodes={n:(p / 'ns' / n).stat().st_ino for n in ('pid', 'mnt')},
                        root=dict(device=root.st_dev, inode=root.st_ino),
                        maps=(p / 'maps').read_text(), mountinfo=(p / 'mountinfo').read_text())
        chain = [capture(pid)]
        for _ in range(4):
            chain.append(capture(chain[-1]['ppid']))
        before = dict(observer=capture(os.getpid()), chain=chain)
        (directory / 'before.json').write_text(json.dumps(before, indent=2) + '\n')
        fixture.assertEqual(chain[-1]['pid'], child.pid)
        fixture.assertNotEqual(chain[0]['namespaces']['pid'], before['observer']['namespaces']['pid'])
        fixture.assertNotEqual(chain[0]['namespaces']['mnt'], before['observer']['namespaces']['mnt'])
        fixture.assertEqual(chain[-1]['namespaces']['pid'], before['observer']['namespaces']['pid'])
        # No namespace mock. This invokes the exact retained callable and must
        # fail at equality before any debugger subprocess can be selected.
        with fixture.assertRaisesRegex(ValueError, 'target and observer pid namespaces differ'):
            fixture.auth(type('Target', (), {'pid':pid})(), directory)
        (directory / 'baseline-refusal.json').write_text(json.dumps(dict(
            refusal='target and observer pid namespaces differ', debugger_launched=False,
            helper_auth_file=helper_auth.__file__, helper_auth_sha256=sha(helper_auth.__file__),
            controller_file=controller.__file__, controller_sha256=sha(controller.__file__)), indent=2) + '\n')
        (directory / 'after.json').write_text(json.dumps(dict(observer=capture(os.getpid()),
            chain=[capture(p['pid']) for p in chain]), indent=2) + '\n')
        if qualified:
            nested_contract_cases(fixture, directory, chain, capture)
    finally:
        if before is not None:
            (directory / 'final-process-context.json').write_text(json.dumps(dict(
                observer=capture(os.getpid()), chain=[capture(p['pid']) for p in before['chain']]), indent=2) + '\n')
        (directory / 'stop').touch()
        out, err = child.communicate(timeout=7)
        (directory / 'server.stdout').write_text(out)
        (directory / 'server.stderr').write_text(err)
        (directory / 'invocation.json').write_text(json.dumps(dict(command=command,
            exit_code=child.returncode, elapsed_seconds=time.time()-started,
            fixture_source_sha256=sha(Path(__file__).with_name('bootstrap_helper_authentication_fixture.c'))), indent=2) + '\n')
        print('NESTED_FIXTURE_EVIDENCE ' + str(directory), flush=True)


class NestedNamespacePrerequisiteTests(unittest.TestCase):
    def run_nested(self, qualified=False):
        AuthenticationFixture.setUpClass()
        directory = Path(tempfile.mkdtemp(dir=BASE, prefix='nested-command-'))
        command = ['docker', 'exec', '--user', 'root', '--workdir', '/workspace',
                   'xsim-bootstrap', 'env', 'PYTHONDONTWRITEBYTECODE=1',
                   'PYTHONPATH=/workspace:/workspace/tests',
                   'XSIM_CONTAINER_REPLY_FIXTURE_ROOT=' + str(directory),
                   '/usr/bin/python3', '-B', '-c',
                   'from test_bootstrap_helper_authentication import nested_baseline_worker; import sys; nested_baseline_worker(sys.argv[1],sys.argv[2]=="1")',
                   str(AuthenticationFixture.root), '1' if qualified else '0']
        started = time.time()
        result = subprocess.run(command, capture_output=True, text=True, timeout=25)
        (directory / 'command.stdout').write_text(result.stdout)
        (directory / 'command.stderr').write_text(result.stderr)
        (directory / 'command.json').write_text(json.dumps(dict(command=command,
            exit_code=result.returncode, elapsed_seconds=time.time()-started), indent=2) + '\n')
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_real_nested_owner_reproduces_baseline_equality_refusal(self):
        self.run_nested()

    def test_nested_contract_requires_ambiguous_mount_refusal(self):
        self.run_nested(qualified=True)


def nested_contract_cases(fixture, directory, chain, capture):
    import plistlib
    n = Path(__file__).resolve().parents[1] / '.cache/evidence/bootstrap-lsd-post-getattrlist-20261026-r54/helper-namespace-preparation-20261027-r1'
    n = n.resolve()
    correction = n.parent / 'mount-resolver-correction-20261027-r1'
    modules = {}
    for name in ('helper_auth', 'launch_observer', 'controller'):
        path = (correction if name == 'controller' else n) / (name + '.py')
        sys.modules.pop(name, None)
        spec = importlib.util.spec_from_file_location(name, path)
        module = importlib.util.module_from_spec(spec)
        sys.modules[name] = module
        spec.loader.exec_module(module)
        modules[name] = dict(path=str(path), sha256=sha(path))
    auth = sys.modules['helper_auth']
    caller = sys.modules['controller']
    renderer = sys.modules['launch_observer']
    fixture.assertIs(caller.authenticate_helper, auth.authenticate_helper)
    (directory / 'modules.json').write_text(json.dumps(modules, indent=2) + '\n')
    observer = capture(os.getpid())
    roles = {}
    for name, row in zip(('target', 'session', 'service', 'init', 'server'), chain):
        roles[name] = dict(pid=row['pid'], start=row['start'], ppid=row['ppid'],
            argv=[a for a in row['argv'] if a], exe_sha256=sha('/proc/%d/exe' % row['pid']))
        if name in ('init', 'service', 'session'):
            roles[name]['image'] = str(directory / 'view' / (name + '-image'))
            roles[name]['image_sha256'] = sha(fixture.helper)
    # The XML belongs to the actual target prefix, not an observer path alias.
    definition = directory / 'lower/service.plist'
    definition.write_bytes(plistlib.dumps(dict(Label='synthetic.shellspawn',
        ProgramArguments=roles['service']['argv'])))
    debugger = Path('/mnt/DATA/xsim-linux-cache/bootstrap-sqlite-lock-20261024-r36/observer-development/host-gdb/gdb')
    startup = directory / 'startup.json'
    startup.write_text(json.dumps(dict(owner='xsim-bootstrap', provider_snapshot_sha256='synthetic-only',
        prefix=str(directory / 'prefix'), server=roles['server'], root=chain[-1]['root'],
        namespaces=chain[-1]['namespaces']), indent=2) + '\n')
    marker = directory / 'prefix/.init.pid'
    marker.write_text(str(roles['server']['pid']) + '\n')
    context = dict(schema='nested-helper-owner-v1', owner='xsim-bootstrap',
        startup=str(startup), startup_sha256=sha(startup), provider_snapshot_sha256='synthetic-only',
        observer=dict(pid=observer['pid'], start=observer['start'], namespaces=observer['namespaces']),
        roles=roles, root=chain[-1]['root'], prefix=str(directory / 'prefix'),
        overlay=dict(mountpoint=str(directory / 'view'), lowerdir=str(directory / 'lower'),
                     upperdir=str(directory / 'prefix'), workdir=str(directory / 'work')),
        service=dict(path=str(directory / 'view/service.plist'), sha256=sha(definition), label='synthetic.shellspawn'),
        debugger=dict(path=str(debugger), sha256=sha(debugger)), modules=modules)
    context_path = directory / 'owner-context.json'
    context_path.write_text(json.dumps(context, indent=2) + '\n')
    owner = dict(path=str(context_path), sha256=sha(context_path))
    options = dict(return_vms=tuple(fixture.symbols[name] for name in
        ('fixture_lookup','fixture_stdout','fixture_stderr','fixture_bridge','fixture_mmap','fixture_mmap_error')),
        owner_context=owner)
    args = (dict(pid=chain[0]['pid'], start=chain[0]['start']), fixture.helper,
            fixture.loader, sha(fixture.loader), fixture.launch, sha(fixture.launch),
            str(fixture.loader), str(directory / 'ready'))
    proof = caller.authenticate_trigger(*args, **options)
    fixture.assertNotEqual(proof['liblaunch_sim']['slide'], 0)
    fixture.assertEqual(len(proof['liblaunch_sim']['return_sites']), 6)
    (directory / 'corrected-proof.json').write_text(json.dumps(proof, indent=2) + '\n')
    refusals = []
    def refuse(label, message, replacement=None, changes=None):
        import copy
        bad = copy.deepcopy(context)
        if changes:
            changes(bad)
        path = directory / (label + '-context.json')
        path.write_text(json.dumps(bad, indent=2) + '\n')
        selected = replacement if replacement is not None else dict(path=str(path), sha256=sha(path))
        with patch.object(subprocess, 'run', side_effect=AssertionError('debugger launched before refusal')):
            with fixture.assertRaisesRegex((ValueError, FileNotFoundError), message) as failure:
                caller.authenticate_trigger(*args, **dict(options, owner_context=selected))
        refusals.append(dict(label=label, reason=str(failure.exception), debugger_launched=False))
        (directory / 'refusals.json').write_text(json.dumps(refusals, indent=2) + '\n')
    refuse('missing-context', 'missing owner context', replacement={})
    refuse('wrong-startup', 'stale server startup receipt', changes=lambda c:c.update(startup_sha256='0'*64))
    refuse('wrong-server', 'wrong server/startup', changes=lambda c:c['roles']['server'].update(pid=os.getpid()))
    refuse('missing-parent', 'missing or ambiguous owner parent', changes=lambda c:c['roles'].pop('session'))
    refuse('stale-target', 'target lifetime differs', changes=lambda c:c['roles']['target'].update(start='1'))
    refuse('wrong-root', 'foreign target root', changes=lambda c:c['root'].update(inode=0))
    refuse('wrong-mount', 'missing or ambiguous prefix overlay', changes=lambda c:c['overlay'].update(mountpoint='/missing'))
    refuse('wrong-prefix', 'foreign prefix overlay backing', changes=lambda c:c['overlay'].update(workdir='/missing'))
    refuse('wrong-definition', 'service definition hash changed', changes=lambda c:c['service'].update(sha256='0'*64))
    refuse('request-identity', 'exact request/member argv changed', changes=lambda c:c['roles']['target']['argv'].append('foreign-request'))
    # Exercise the real downstream generic adapter against this nested target.
    adapter = caller.mapped_image
    fixture.assertIs(caller.checked_image_site, adapter.checked_image_site)
    fixture.assertEqual(Path(adapter.__file__), correction / 'mapped_image.py')
    fixture.assertEqual(sha(adapter.__file__), sha(Path(__file__).resolve().parents[1] / 'tools/observer_mapped_image.py'))
    fixture.assertEqual(adapter.checked_image_site.__code__.co_filename, str(correction / 'mapped_image.py'))
    (directory / 'adapter-binding.json').write_text(json.dumps(dict(
        controller_path=caller.__file__, controller_sha256=sha(caller.__file__),
        adapter_path=adapter.__file__, adapter_sha256=sha(adapter.__file__),
        callable_file=adapter.checked_image_site.__code__.co_filename,
        controller_callable_is_adapter=True), indent=2) + '\n')
    site = next(iter(proof['liblaunch_sim']['return_sites'].values()))
    fd = os.open('/proc/%d/mem' % chain[0]['pid'], os.O_RDONLY)
    try:
        original_open = Path.open
        positives = []
        for blocked, expected_path in [
                ((), '/proc/%d/map_files/' % chain[0]['pid']),
                (('map_files',), '/proc/%d/root/' % chain[0]['pid']),
                (('map_files', 'root'), str(fixture.launch))]:
            def open_backing(path, *a, **kw):
                if any(part in path.parts for part in blocked):
                    raise PermissionError('synthetic fallback test')
                return original_open(path, *a, **kw)
            with patch.object(Path, 'open', open_backing):
                live = caller.checked_image_site(chain[0]['pid'], chain[0]['maps'], str(fixture.launch),
                    site['address'], sha(fixture.launch), lambda a,n:os.pread(fd,n,a), [fixture.launch])
            fixture.assertTrue(live['path'].startswith(expected_path), live)
            positives.append(live)
        live = positives[0]
        fixture.assertNotEqual(live['stat_device'], live['device'])
        (directory / 'nested-fallback-proofs.json').write_text(json.dumps(positives, indent=2) + '\n')
    finally:
        os.close(fd)
    (directory / 'generic-nested-live-proof.json').write_text(json.dumps(live, indent=2) + '\n')
    # Mount IDs have namespace scope. An injected collision must not select the
    # observer's first row while discarding a contradictory target row.
    with open('/proc/%d/map_files/%s' % (chain[0]['pid'], site['mapping'].split()[0]), 'rb') as backing:
        info = Path('/proc/self/fdinfo/%d' % backing.fileno()).read_text()
    mount_id = next(l.split()[1] for l in info.splitlines() if l.startswith('mnt_id:'))
    mount_ids = {}
    for positive in positives:
        with open(positive['path'], 'rb') as backing:
            info = Path('/proc/self/fdinfo/%d' % backing.fileno()).read_text()
        mount_ids[positive['path']] = next(l.split()[1] for l in info.splitlines() if l.startswith('mnt_id:'))
    real_read = Path.read_text
    def collision(path, *a, ids=(mount_id,), **kw):
        value = real_read(path, *a, **kw)
        if str(path) == '/proc/self/mountinfo':
            rows = [l for l in value.splitlines() if l.split()[0] not in ids]
            device = ':'.join(str(int(p,16)) for p in live['device'].split(':'))
            rows.extend(mid + ' 1 ' + device + ' / /synthetic-observer-collision rw - btrfs synthetic rw' for mid in ids)
            return '\n'.join(rows) + '\n'
        if str(path) == '/proc/%d/mountinfo' % chain[0]['pid']:
            rows = value.splitlines()
            rows = [l for l in rows if l.split()[0] not in ids]
            rows.extend(mid + ' 1 0:987 / /synthetic-collision rw - tmpfs tmpfs rw' for mid in ids)
            return '\n'.join(rows) + '\n'
        return value
    historical_spec = importlib.util.spec_from_file_location('historical_first_match', W.parent / 'mapped_image.py')
    historical = importlib.util.module_from_spec(historical_spec)
    historical_spec.loader.exec_module(historical)
    with patch.object(Path, 'read_text', collision):
        selected_device = historical.descriptor_mount_device(mount_id, chain[0]['pid'])
        fd = os.open('/proc/%d/mem' % chain[0]['pid'], os.O_RDONLY)
        try:
            accepted = historical.checked_image_site(chain[0]['pid'], chain[0]['maps'], str(fixture.launch),
                site['address'], sha(fixture.launch), lambda a,n:os.pread(fd,n,a))
            with fixture.assertRaisesRegex(ValueError, 'inconsistent across namespaces') as corrected_failure:
                caller.checked_image_site(chain[0]['pid'], chain[0]['maps'], str(fixture.launch),
                    site['address'], sha(fixture.launch), lambda a,n:os.pread(fd,n,a))
            for path in ('map_files', 'root'):
                fixture.assertIn(path, str(corrected_failure.exception))
            alias_fallback = caller.checked_image_site(chain[0]['pid'], chain[0]['maps'], str(fixture.launch),
                site['address'], sha(fixture.launch), lambda a,n:os.pread(fd,n,a), [fixture.launch])
            fixture.assertEqual(alias_fallback['path'], str(fixture.launch))
            fixture.assertNotEqual(mount_ids[str(fixture.launch)], mount_id)
            with patch.object(Path, 'read_text', lambda path, *a, **kw: collision(path, *a, ids=set(mount_ids.values()), **kw)):
                with fixture.assertRaisesRegex(ValueError, 'inconsistent across namespaces') as all_failure:
                    caller.checked_image_site(chain[0]['pid'], chain[0]['maps'], str(fixture.launch),
                        site['address'], sha(fixture.launch), lambda a,n:os.pread(fd,n,a), [fixture.launch])
                for path in ('map_files', 'root', str(fixture.launch)):
                    fixture.assertIn(path, str(all_failure.exception))
            from tools.observe_parent_unload import authenticate
            with fixture.assertRaisesRegex(ValueError, 'inconsistent across namespaces') as parent_failure:
                authenticate(chain[0]['pid'], chain[0]['start'],
                    dict(image='launch', address=site['address'], vm_address=site['vm_address']),
                    dict(launch=dict(suffix=str(fixture.launch), sha256=sha(fixture.launch))),
                    lambda a,n:os.pread(fd,n,a))
        finally:
            os.close(fd)
        (directory / 'mount-collision-counterexample.json').write_text(json.dumps(dict(
            synthetic_only=True, deterministic_injection='observer/target conflicting rows for real open descriptor mount ID; no naturally occurring collision claimed',
            observer_mountinfo=real_read(Path('/proc/self/mountinfo')),
            observer_mountinfo_injected=collision(Path('/proc/self/mountinfo')),
            target_mountinfo_before=real_read(Path('/proc/%d/mountinfo' % chain[0]['pid'])),
            target_mountinfo_injected=collision(Path('/proc/%d/mountinfo' % chain[0]['pid'])),
            mount_id=mount_id, selected_device=selected_device, target_device=[0,987],
            actual_stat_device=live['stat_device'], actual_maps_device=live['device'],
            generic_accepted=accepted, parent_refused=str(parent_failure.exception),
            adapter_path=str(Path(historical.__file__).resolve()), adapter_sha256=sha(historical.__file__),
            corrected_adapter_path=adapter.__file__, corrected_adapter_sha256=sha(adapter.__file__),
            corrected_refused=str(corrected_failure.exception),
            candidate_descriptor_mount_ids=mount_ids, valid_distinct_alias_fallback=alias_fallback,
            all_candidates_conflicting_refused=str(all_failure.exception),
            parent_path=authenticate.__code__.co_filename, parent_sha256=sha(authenticate.__code__.co_filename),
            debugger_launched=False), indent=2) + '\n')


class AuthenticationFixture(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        BASE.mkdir(parents=True, exist_ok=True)
        cls.root = Path(tempfile.mkdtemp(dir=BASE, prefix='build-'))
        cls.loader = cls.root / 'loader'
        cls.helper = cls.root / 'helper'
        cls.copied = cls.root / 'copied-helper'
        cls.launch = cls.root / 'liblaunch_sim.so'
        commands = [
            ['cc', '-fPIE', '-pie', '-g', '-O0', '-o', str(cls.loader), str(Path(__file__).with_name('bootstrap_helper_authentication_fixture.c')), '-ldl'],
            ['cc', '-fPIE', '-pie', '-g', '-O0', '-o', str(cls.helper), str(W / 'helper_fixture.c')],
            ['cc', '-shared', '-fPIC', '-g', '-O0', '-o', str(cls.launch), str(W / 'launch_fixture.S')],
        ]
        builds = []
        for command in commands:
            started = time.time()
            result = subprocess.run(command, capture_output=True, text=True)
            builds.append(dict(command=command, exit_code=result.returncode, stdout=result.stdout, stderr=result.stderr, elapsed_seconds=time.time()-started))
            (cls.root / 'builds.json').write_text(json.dumps(builds, indent=2))
            if result.returncode:
                raise RuntimeError(result.stderr)
        os.link(cls.helper, cls.copied)
        symbols = {}
        for line in subprocess.check_output(['nm', str(cls.launch)], text=True).splitlines():
            fields = line.split()
            if len(fields) == 3:
                symbols[fields[2]] = int(fields[0], 16)
        cls.symbols = symbols
        (cls.root / 'symbols.json').write_text(json.dumps(symbols, indent=2) + '\n')

    def start(self, mode, library=None, helper=None):
        directory = Path(tempfile.mkdtemp(dir=self.root, prefix=mode + '-'))
        ready, go = directory / 'ready', directory / 'go'
        child = subprocess.Popen([str(self.loader), str(ready), str(go), str(helper or self.helper),
                                  str(library or self.launch), mode, str(self.copied)],
                                 stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        deadline = time.monotonic() + 5
        while not ready.exists() and child.poll() is None and time.monotonic() < deadline:
            time.sleep(.01)
        self.assertTrue(ready.exists(), child.stderr.read() if child.poll() is not None else 'loader not ready')
        return child, directory

    def auth(self, child, directory, **changes):
        values = dict(
            helper_path=self.helper, helper_sha256=sha(self.helper),
            mldr_path=self.loader, mldr_sha256=sha(self.loader),
            liblaunch_suffix='/liblaunch_sim.so', liblaunch_sha256=sha(self.launch),
            liblaunch_canonical=self.launch,
            expected_argv0=str(self.loader), expected_argv1=str(directory / 'ready'),
            return_vms=tuple(self.symbols[name] for name in
                             ('fixture_lookup', 'fixture_stdout', 'fixture_stderr', 'fixture_bridge')))
        values.update(changes)
        return helper_auth.authenticate_helper(child.pid, values.pop('expected_start', start_ticks(child.pid)), **values)

    def stop(self, child, directory):
        if child.poll() is None:
            child.kill()
        out, err = child.communicate()
        (directory / 'loader.stdout').write_text(out)
        (directory / 'loader.stderr').write_text(err)
        (directory / 'terminal.json').write_text(json.dumps(dict(returncode=child.returncode)) + '\n')

class HelperAuthenticationTests(AuthenticationFixture):
    def test_wrong_hashes_and_stale_lifetime_refuse(self):
        cases = [
            ('helper-hash', {}, dict(helper_sha256='0' * 64)),
            ('loader-hash', {}, dict(mldr_sha256='0' * 64)),
            ('launch-hash', {}, dict(liblaunch_sha256='0' * 64)),
            ('wrong-helper', {}, dict(helper_path=self.copied)),
            ('stale', {}, dict(expected_start='1')),
        ]
        for name, start_changes, auth_changes in cases:
            with self.subTest(case=name):
                child, directory = self.start('default')
                try:
                    with self.assertRaises(ValueError):
                        self.auth(child, directory, **auth_changes)
                finally:
                    self.stop(child, directory)

    def test_ambiguous_and_copied_inode_images_refuse(self):
        for mode in ('ambiguous', 'copied'):
            with self.subTest(mode=mode):
                child, directory = self.start(mode)
                try:
                    with self.assertRaisesRegex(ValueError, 'helper executable mapping is missing or ambiguous: 2' if mode == 'ambiguous' else 'helper backing device/inode has copied-inode'):
                        self.auth(child, directory)
                finally:
                    self.stop(child, directory)

    def test_controller_authentication_uses_default_metadata_with_nonzero_slides(self):
        child, directory = self.start('default')
        try:
            proof = controller.authenticate_trigger(
                dict(pid=child.pid, start=start_ticks(child.pid)), self.helper, self.loader,
                sha(self.loader), self.launch, sha(self.launch), str(self.loader),
                str(directory / 'ready'), return_vms=tuple(self.symbols[name] for name in
                ('fixture_lookup', 'fixture_stdout', 'fixture_stderr', 'fixture_bridge')))
            self.assertNotEqual(proof['loader_layout']['slide'], 0)
            self.assertNotEqual(proof['helper_layout']['slide'], 0)
            self.assertNotEqual(proof['liblaunch_sim']['slide'], 0)
            self.assertEqual(proof['helper_mapping']['vm_address'], 0)
        finally:
            self.stop(child, directory)

    def test_default_original_return_vms_use_metadata_universal_slice(self):
        # Entirely synthetic Mach-O header, with a nonstandard slice offset.
        image = bytearray(0xa000)
        struct.pack_into('>II', image, 0, 0xcafebabe, 1)
        struct.pack_into('>IIIII', image, 8, 0x01000007, 3, 0x8000, 0x2000, 12)
        struct.pack_into('<8I', image, 0x8000, 0xfeedfacf, 0x01000007, 3, 6, 1, 72, 0, 0)
        struct.pack_into('<II16sQQQQIIII', image, 0x8020, 0x19, 72, b'__TEXT', 0, 0x2000, 0, 0x2000, 5, 5, 0, 0)
        library = self.root / 'liblaunch_sim.macho'
        library.write_bytes(image)
        helper = self.root / 'thin-helper.macho'
        thin = bytearray(4096)
        struct.pack_into('<8I', thin, 0, 0xfeedfacf, 0x01000007, 3, 2, 1, 72, 0, 0)
        struct.pack_into('<II16sQQQQIIII', thin, 32, 0x19, 72, b'__TEXT', 0x100000000, 4096, 0, 4096, 5, 5, 0, 0)
        helper.write_bytes(thin)
        child, directory = self.start('macho', library, helper)
        try:
            proof = controller.authenticate_trigger(
                dict(pid=child.pid, start=start_ticks(child.pid)), helper, self.loader,
                sha(self.loader), library, sha(library), str(self.loader), str(directory / 'ready'))
            self.assertEqual(proof['helper_mapping']['vm_address'], 0x100000000)
            self.assertNotEqual(proof['helper_layout']['slide'], 0)
            launch = proof['liblaunch_sim']
            self.assertEqual(launch['layout']['slice_offset'], 0x8000)
            self.assertNotEqual(launch['slide'], 0)
            self.assertEqual(set(launch['return_sites']), {'0xe0b', '0xf16', '0xf2b', '0xfbe', '0x108b', '0x110c'})
            for vm, site in launch['return_sites'].items():
                self.assertEqual(site['address'], launch['slide'] + int(vm, 16))
                self.assertEqual(site['file_offset'], 0x8000 + int(vm, 16))
        finally:
            self.stop(child, directory)

    def test_mid_authentication_identity_lifetime_and_namespace_changes_refuse(self):
        for change in ('identity', 'lifetime', 'pid', 'mnt'):
            with self.subTest(change=change):
                child, directory = self.start('default')
                original = helper_auth.process_identity
                namespaces = helper_auth._namespace_links
                identities = 0
                namespace_calls = 0
                def identity(pid, ticks):
                    nonlocal identities
                    identities += 1
                    value = original(pid, ticks)
                    if identities == 2:
                        if change == 'lifetime':
                            raise ValueError('PID/start ticks mismatch')
                        if change == 'identity':
                            value['ppid'] += 1
                    return value
                def namespace(pid, proc_root):
                    nonlocal namespace_calls
                    namespace_calls += 1
                    value = namespaces(pid, proc_root)
                    if namespace_calls == 2 and change in ('pid', 'mnt'):
                        value[change] = 'changed-during-authentication'
                    return value
                try:
                    with patch.object(helper_auth, 'process_identity', identity), patch.object(helper_auth, '_namespace_links', namespace):
                        with self.assertRaisesRegex(ValueError, 'changed during authentication|PID/start ticks mismatch'):
                            self.auth(child, directory)
                    self.assertEqual(identities, 2)
                finally:
                    self.stop(child, directory)

    def test_controller_command_recorder_executes_only_synthetic_command(self):
        spec = importlib.util.spec_from_file_location('r54_recorder', W.parent / 'rec.py')
        recorder = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(recorder)
        directory = Path(tempfile.mkdtemp(dir=self.root, prefix='recorder-'))
        recorder.E = directory
        result = recorder.run('synthetic-only', [sys.executable, '-c', "print('synthetic recorder qualification')"])
        self.assertEqual(result['exit_code'], 0)
        self.assertEqual(Path(result['stdout']).read_text(), 'synthetic recorder qualification\n')
        self.assertGreater(result['elapsed_seconds'], 0)

    def test_controller_mapped_image_dependency_executes_live_byte_proof(self):
        correction = W.parent / 'mount-resolver-correction-20261027-r1'
        spec = importlib.util.spec_from_file_location('r54_corrected_controller', correction / 'controller.py')
        bound = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(bound)
        module = bound.mapped_image
        self.assertIs(bound.checked_image_site, module.checked_image_site)
        self.assertEqual(Path(module.__file__), correction / 'mapped_image.py')
        self.assertEqual(sha(module.__file__), sha(Path(__file__).resolve().parents[1] / 'tools/observer_mapped_image.py'))
        child, directory = self.start('default')
        try:
            proof = self.auth(child, directory)
            site = next(iter(proof['liblaunch_sim']['return_sites'].values()))
            fd = os.open('/proc/%d/mem' % child.pid, os.O_RDONLY)
            try:
                result = module.checked_image_site(child.pid, Path('/proc/%d/maps' % child.pid).read_text(),
                    str(self.launch), site['address'], sha(self.launch), lambda a,n: os.pread(fd,n,a))
            finally:
                os.close(fd)
            self.assertEqual(result['file_offset'], site['file_offset'])
            (directory / 'adapter-binding.json').write_text(json.dumps(dict(
                controller_path=bound.__file__, controller_sha256=sha(bound.__file__),
                adapter_path=module.__file__, adapter_sha256=sha(module.__file__),
                callable_file=module.checked_image_site.__code__.co_filename,
                controller_callable_is_adapter=True), indent=2) + '\n')
        finally:
            self.stop(child, directory)
