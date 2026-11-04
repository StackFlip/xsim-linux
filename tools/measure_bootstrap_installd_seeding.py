"""Receive frozen v89 on cold R14, retaining original seeding and byte receipts."""
import json
import os
from pathlib import Path
import plistlib
import shutil
import struct
import sys
import threading
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tools import measure_bootstrap_applications_regular as previous
from tools.observe_native_getcwd import record
from tools.observe_bootstrap_installd_seeding import configuration as observer_configuration, render
from tools import bootstrap_store_receipt as store_receipt

c = previous.c
ROOT = c.LARGE / 'bootstrap-v89-receiving-20261104-r1'
PREPARED = ROOT / 'prepared'
PREFIX = c.LARGE / 'bvr89p'
OLD = c.LARGE / 'bootstrap-installd-seeding-20261103-r14/prepared'
OLD_PREFIX = c.LARGE / 'bis87p'
SENDER = c.LARGE / 'native-sandbox-posix-shm-v89/snapshot'
PIN = '2a5d782f1945fe80ef9e73539ce1a7bb97255cc77c981b5f314b8b5d2c6881e3'
SELF = '/workspace/tools/measure_bootstrap_installd_seeding.py'
BEFORE = '7f5ac12d437a060e928a548bd2a58617791d33412d0ecab07b1f35a2430c7e14'
CAPTURE_OUTPUT = None
ACCESS_AUTH_ROOT = c.LARGE / 'bootstrap-access-auth-followup-20261104-r1'


def relocate(value, reverse=False):
    old, new = (PREPARED, OLD) if reverse else (OLD, PREPARED)
    old_prefix, new_prefix = (PREFIX, OLD_PREFIX) if reverse else (OLD_PREFIX, PREFIX)
    if isinstance(value, str):
        return value.replace(str(old), str(new)).replace(str(old_prefix), str(new_prefix))
    if isinstance(value, list):
        return [relocate(x, reverse) for x in value]
    if isinstance(value, dict):
        return {key: relocate(item, reverse) for key, item in value.items()}
    return value


def relocate_configuration(source, target):
    """R14 already stages original installd. Relocate it without regeneration."""
    source, target = Path(source), Path(target)
    comparisons = {}
    for path in source.rglob('*'):
        if not path.is_file(): continue
        name = path.relative_to(source)
        destination = target/name
        destination.chmod(0o644)
        if path.suffix == '.plist':
            value = plistlib.loads(path.read_bytes())
            destination.write_bytes(plistlib.dumps(relocate(value), sort_keys=False))
            restored = relocate(plistlib.loads(destination.read_bytes()), reverse=True)
        elif path.suffix == '.json':
            value = json.loads(path.read_text())
            c.save(destination, relocate(value))
            restored = relocate(json.loads(destination.read_text()), reverse=True)
        else:
            value = path.read_text()
            destination.write_text(relocate(value))
            restored = relocate(destination.read_text(), reverse=True)
        if restored != value:
            raise ValueError('inverse relocation differs: '+str(name))
        comparisons[str(name)] = dict(inverse_equal=True, before=c.sha(path), after=c.sha(destination))
    manifest = json.loads((target/'manifest.json').read_text())
    manifest['generated_files'] = {name: c.sha(target/name) for name in manifest['generated_files']}
    c.save(target/'manifest.json', manifest)
    restored_manifest = relocate(manifest, reverse=True)
    restored_manifest['generated_files'] = json.loads((source/'manifest.json').read_text())['generated_files']
    if restored_manifest != json.loads((source/'manifest.json').read_text()):
        raise ValueError('final manifest differs beyond relocation and regenerated hashes')
    comparisons['manifest.json']['after'] = c.sha(target/'manifest.json')
    for path in target.rglob('*'):
        if path.is_file(): path.chmod(0o444)
    return dict(files=comparisons, inverse_equal=True, generated_hashes_verified=True,
                manifest_sha256=c.sha(target/'manifest.json'))


def fresh_original_preflight(runtime, dmg, output):
    """Must run afresh in the owned container before a future original launch."""
    from tools.observe_bootstrap_installd_seeding import CSI, STORE, ICL, ui
    images = list((ui.CS, CSI, STORE, ICL))
    images += [dict(image='/RuntimeRoot/usr/libexec/lsd', sha256='c80519c237800dbb3e5c06a19f2c8dcd354cff96799ff1166ebf149d95eb66a1'),
               dict(image='/RuntimeRoot/usr/libexec/installd', sha256='44d3f25b6baef29a2de381a36d1dde6781c4d4752aa694e68b8d5736a369863c')]
    receipt = dict(verified=False, images=[], runtime=str(runtime), dmg=str(dmg))
    try:
        receipt['dmg_sha256'] = c.sha(Path(dmg))
        if receipt['dmg_sha256'] != 'e27aaecf549c957c7f58c0cdf9ed37b5596297ca5a6c1fd29dd8bf6eb5764a29':
            raise ValueError('fresh original DMG hash mismatch')
        thin = dict(CoreServices='95dad3e22f4496c4b95d95ad053be9713c1d9958035a90e47b83dd51bdcf45cc',
                    CoreServicesInternal='d093a6eb95d720bc8a3b4b06076fc424b1087de206f456285ee651889b4e1f4e',
                    CoreServicesStore='966e8e8fc4c8262dc8d1b6662f1299b315aa7f5b31b74d5709e61d69f0fed6c9')
        import hashlib
        for image in images:
            path = Path(runtime)/image['image'].removeprefix('/RuntimeRoot/').lstrip('/')
            data = path.read_bytes(); digest = hashlib.sha256(data).hexdigest()
            row = dict(path=str(path), sha256=digest); receipt['images'].append(row)
            if digest != image['sha256']: raise ValueError('fresh original image hash mismatch: '+str(path))
            if path.name in thin:
                if data[:4] != bytes.fromhex('cafebabe'): raise ValueError('original universal header absent')
                slices = [struct.unpack_from('>5I', data, 8+i*20) for i in range(struct.unpack_from('>I', data, 4)[0])]
                _, _, offset, size, _ = next(s for s in slices if s[0] == 0x1000007)
                row['thin_sha256'] = hashlib.sha256(data[offset:offset+size]).hexdigest()
                if row['thin_sha256'] != thin[path.name]: raise ValueError('retained thin slice identity mismatch')
        receipt['verified'] = True
    except (OSError, ValueError, StopIteration, struct.error) as error:
        receipt['error'] = repr(error)
        raise
    finally:
        c.save(Path(output)/'fresh-original-preflight-details.json', receipt)


def prepare_log_sink(manifest, prepared):
    """Materialize the relocated authored log directory before original startup."""
    root = Path(prepared).resolve()
    logs = Path(manifest['exception_logging']['log_directory'].removeprefix('/Volumes/SystemRoot'))
    if not logs.resolve().is_relative_to(root):
        raise ValueError('log sink escapes the owned composition')
    logs.mkdir(parents=True, exist_ok=True)
    return logs


def prepare():
    """Receive only verified immutable payloads, into a new cold owned prefix."""
    receiver = previous.prior.r
    sender = previous.prior.receiving.verify(SENDER, PIN)
    baseline = json.loads((OLD / 'candidate-state.json').read_text())
    receiver.base.complete(Path(baseline['source_snapshot']), baseline['source_snapshot_sha256'])
    assert c.sha(OLD / 'configuration/manifest.json') == BEFORE
    assert not PREPARED.exists() and not PREFIX.exists()
    assert not any(p['state'] != 'Z' and str(OLD_PREFIX) in p['argv'] for p in c.census())
    PREPARED.mkdir(); c.OUT = ROOT
    for src, dst in [(OLD_PREFIX, PREFIX), (Path(str(OLD_PREFIX)+'-bridge'), Path(str(PREFIX)+'-bridge'))]:
        c.run('clone-'+dst.name, receiver.cold_prefix_clone_command(src, dst)[len(c.DOCKER):])
    for name in ('.init.pid', '.darlingserver.sock'):
        (PREFIX/name).unlink(missing_ok=True)
    for name in ('overlay', 'configuration', 'device', 'dependencies', 'provider'):
        c.run('clone-'+name, ['cp', '-a', '--reflink=always', str(OLD/name), str(PREPARED/name)])
    for original in (OLD/'overlay').rglob('*'):
        if original.is_symlink():
            target = Path(relocate(os.path.normpath(str(original.parent/os.readlink(original)))))
            link = PREPARED/'overlay'/original.relative_to(OLD/'overlay')
            link.unlink(); link.symlink_to(os.path.relpath(target, link.parent))
    provider = PREPARED/'provider'
    provider.chmod(0o755); (provider/'snapshot.json').unlink()
    installed = {}
    deltas = {}
    for name in dict.fromkeys([*baseline['providers'], 'libxsim_kernel_base.dylib', 'libxsim_kernel_base_sim.dylib']):
        if name not in sender['files']:
            raise ValueError('sender missing installed provider '+name)
        target = provider/name
        before = c.sha(target)
        target.unlink(); shutil.copyfile(SENDER/name, target); target.chmod(0o555)
        assert c.sha(target) == sender['files'][name]
        deltas[name] = dict(before=before, after=sender['files'][name], changed=before != sender['files'][name])
        if name in baseline['providers']: installed[name] = sender['files'][name]
    receiver.base.freeze(provider, dict(kind='Bootstrap v89 received composition', sender_sha256=PIN))
    for directory in [provider, *(p for p in provider.rglob('*') if p.is_dir())]:
        directory.chmod(0o555)
    for source, name in [('libxsim_kernel_sim.dylib', 'libxsim_kernel.dylib'),
                         ('libxsim_kernel_base_sim.dylib', 'libxsim_kernel_base.dylib'),
                         ('libsystem_sim_kernel.dylib', 'libsystem_sim_kernel.dylib')]:
        target = PREPARED/'overlay/usr/lib/system'/name
        target.unlink(); shutil.copyfile(provider/source, target); target.chmod(0o555)
    config = PREPARED/'configuration'
    relocation = relocate_configuration(OLD/'configuration', config)
    manifest = json.loads((config/'manifest.json').read_text())
    c.save(ROOT/'configuration-relocated.json', relocation)
    from tools.prepare_simulator_bootstrap import prepare_installd_directories
    prepare_installd_directories(Path(manifest['data_root']))
    prepare_log_sink(manifest, PREPARED)
    spec = relocate(json.loads((OLD/'run-spec.json').read_text()))
    spec.update(manifest_sha256=c.sha(config/'manifest.json'), job_sha256=c.sha(config/'jobs/com.apple.lsd.plist'))
    c.save(PREPARED/'run-spec.json', spec)
    state = relocate(baseline)
    state.update(source_snapshot=str(provider), source_snapshot_sha256=c.sha(provider/'snapshot.json'), providers=installed)
    c.save(PREPARED/'candidate-state.json', state)
    c.save(PREPARED/'receiving.json', dict(verdict='ACCEPT: exact membership, every SHA-256 and immutable modes',
        handoff=PIN, sender_payloads=len(sender['files']), provider=state['source_snapshot_sha256'],
        prefix=str(PREFIX), providers=installed, provider_deltas=deltas))
    c.save(ROOT/'composition.json', dict(before=BEFORE, after=spec['manifest_sha256'],
        provider=state['source_snapshot_sha256'], prefix=str(PREFIX),
        directory_bind=manifest['runtime_applications'], provider_deltas=deltas))
    c.save(ROOT/'cold-data-inventory.json', data_inventory(manifest['data_root']))


def data_inventory(root):
    """Distinguish preexisting generated data from later saves; never delete it."""
    root = Path(root)
    return [store_receipt.file_receipt(path, [root]) for path in sorted(root.rglob('*'))
            if path.is_file() and not path.is_symlink()]


def store_settings(output):
    manifest = json.loads((PREPARED/'configuration/manifest.json').read_text())
    root = Path(manifest['data_root'])
    # Manifest roots are authored, not proof of a Darling alias. The observer
    # joins the actual adapter expansion before passing a canonical data path.
    if not root.is_absolute() or not root.resolve().is_relative_to(PREPARED.resolve()):
        raise ValueError('received data root escapes composition')
    server = json.loads((Path(output)/'candidate-owner.stdout').read_text())['server'][0]
    if server['argv'][1] != str(PREFIX): raise ValueError('wrong receiving server prefix')
    identity = dict(pid=server['pid'], start=server['start'],
                    sha256=json.loads((PREPARED/'candidate-state.json').read_text())['providers']['darlingserver'])
    store_receipt.process_identity(identity)
    retained = Path(output)/'store-data'; retained.mkdir(exist_ok=True)
    return dict(server=identity, roots=[str(root)], aliases=[], retained_directory=str(retained))


def configuration(process, role='lsd'):
    cfg = observer_configuration(process, role)
    if CAPTURE_OUTPUT is not None: cfg['store_files'] = store_settings(CAPTURE_OUTPUT)
    return cfg


def persistence_after_unload(output, settings):
    """Run before namespace reversal/server stop, using its surviving lifetime."""
    output = Path(output)
    rows = [json.loads(line.split(' ', 1)[1]) for line in (output/'lsd.stdout').read_text().splitlines()
            if line.startswith('XSIM_REGISTRATION_EVENT ')]
    # Absence or failure is retained independently of matching bytes.
    unload_path = output/'unload-original.json'
    unload = json.loads(unload_path.read_text()) if unload_path.exists() else {}
    # This hook executes immediately after unload, before original_run writes
    # original-complete.json or reverses any namespace. The command receipt and
    # the original PID/start's actual exit establish this boundary.
    clean = unload.get('exit_code') == 0
    identity = json.loads((output/'lsd-identity.json').read_text())['process']
    proc = Path('/proc')/str(identity['pid'])
    if proc.exists():
        raw = (proc/'stat').read_text(); fields = raw[raw.rindex(')')+2:].split()
        if fields[19] == str(identity['start']) and fields[0] != 'Z': clean = False
    receipts = []
    for prefix in ('', 'seed_'):
        def event(name): return next((e for e in rows if e['kind'] == prefix+name), {})
        swap, returned, replacement, written = (event(n) for n in ('atomic_swap','swap_return','store_return','write_return'))
        destination = dict(available=False, error='swap pathname unobserved')
        expanded = swap.get('files', {}).get('destination_path')
        if expanded:
            destination = store_receipt.server_file_receipt(expanded, settings)
        verdict = store_receipt.persistence(swap.get('files', {}).get('temporary', {}),
            returned.get('destination', {}), written.get('destination', {}), destination,
            flags=swap.get('flags'), rename=returned.get('result'), replacement=replacement.get('success'),
            write=written.get('success'), seeded=bool(prefix), clean_unload=clean)
        receipts.append(dict(phase=prefix or 'initial', after_unload=destination, verdict=verdict,
                             events=dict(swap=swap, returned=returned, replacement=replacement, written=written)))
    getters = [e for e in rows if e['kind'] == 'seed_check_return']
    getter_state = 'observed' if getters else 'incomplete' if any(e['kind'] == 'seed_check' for e in rows) else 'unobserved'
    c.save(output/'store-persistence.json', dict(clean_unload=clean, unload=unload, receipts=receipts,
        original_complete_seen_at_read=(output/'original-complete.json').exists(),
        header_observation=dict(state=getter_state, returns=getters),
        seeding_observations=[e for e in rows if e['kind'] in (
            'installd_lookup_return','request_send','container_reply','seeding_complete','database_setter','outside_seeded_store')],
        scope='component persistence only; header getter remains independently measured or unobserved'))


def installd_rows(processes, read_maps):
    rows = []
    for process in processes:
        if process['comm'] != 'mldr' or process['state'] == 'Z': continue
        try: maps = read_maps(process['pid'])
        except OSError: continue
        if previous.previous.previous.target_mapped(maps, '/RuntimeRoot/usr/libexec/installd', 'installd'):
            rows.append(dict(process=process, maps=maps))
    return rows


def capture(output):
    """Reuse the qualified debugger and retain installd's original lifecycle census."""
    global CAPTURE_OUTPUT
    output = Path(output)
    CAPTURE_OUTPUT = output
    stop = threading.Event()
    def monitor():
        known = set()
        seeded_at = None
        with (output/'installd-census.jsonl').open('x') as stream:
            while not stop.is_set():
                rows = installd_rows(c.census(), lambda pid: Path('/proc', str(pid), 'maps').read_text())
                for row in rows:
                    p = row['process']; key = p['pid'], p['start']
                    if key not in known:
                        row['proof'] = c.authenticate_original(p, row['maps'], '/RuntimeRoot/usr/libexec/installd',
                            '44d3f25b6baef29a2de381a36d1dde6781c4d4752aa694e68b8d5736a369863c')
                        row['environment'] = Path('/proc', str(p['pid']), 'environ').read_bytes().decode(errors='replace').split('\0')
                        known.add(key)
                    else: del row['maps']
                stream.write(json.dumps(dict(unix_time=time.time(), processes=rows))+'\n'); stream.flush()
                events = output/'lsd.stdout'
                text = events.read_text(errors='replace') if events.exists() else ''
                if '"kind": "seeding_complete"' in text and seeded_at is None:
                    seeded_at = time.monotonic()
                if seeded_at is not None and time.monotonic()-seeded_at >= 180:
                    c.save(output/'observer-stop-request.json', dict(reason='three minutes after original seeding decision',
                        seed_check_observed='"kind": "seed_check_return"' in text))
                    return
                stop.wait(.5)
    worker = threading.Thread(target=monitor)
    worker.start()
    try:
        return previous.previous.ORIGINAL_CAPTURE(output)
    finally:
        stop.set(); worker.join()
        CAPTURE_OUTPUT = None


def freeze():
    """Seal providers, authored layout/configuration and exact capture sources."""
    from tools.receive_bootstrap_stat_family import verify
    from tools.receive_bootstrap_resource_identifier import freeze as seal
    target = ROOT/'composition-snapshot'
    provider_pin = c.sha(PREPARED/'provider/snapshot.json')
    verify(PREPARED/'provider', provider_pin)
    assert not target.exists()
    target.mkdir()
    for name in ('provider', 'configuration'):
        shutil.copytree(PREPARED/name, target/name)
    for name in ('composition.json', 'configuration-relocated.json'):
        shutil.copyfile(ROOT/name, target/name)
    shutil.copyfile(PREPARED/'run-spec.json', target/'run-spec.json')
    layout = {}
    for path in (PREPARED/'overlay').rglob('*'):
        name = str(path.relative_to(PREPARED/'overlay'))
        if path.is_symlink(): layout[name] = dict(kind='symlink', target=os.readlink(path))
        elif path.is_dir(): layout[name] = dict(kind='directory')
        elif path.is_file():
            destination = target/'overlay-files'/name
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(path, destination)
            layout[name] = dict(kind='authored-file', sha256=c.sha(path))
        else: raise ValueError('unexpected overlay node '+str(path))
    c.save(target/'overlay-layout.json', layout)
    c.save(target/'receiving-use.json', dict(owner='bootstrap', provider_sha256=provider_pin,
        sender_sha256=PIN, apple_files_copied=False,
        recipient='Display must independently verify and relocate authored paths, create device_installd_directories, and apply the read-only Applications bind in its authenticated private server namespace.',
        runtime_dmg_sha256='e27aaecf549c957c7f58c0cdf9ed37b5596297ca5a6c1fd29dd8bf6eb5764a29'))
    sources = ['tools/prepare_native_overlay.py', 'tools/prepare_simulator_bootstrap.py',
        'tools/measure_bootstrap_installd_seeding.py', 'tools/observe_bootstrap_installd_seeding.py',
        'tools/bootstrap_store_receipt.py', 'tests/test_bootstrap_store_receipt.py',
        'tools/measure_bootstrap_applications_regular.py', 'tools/measure_bootstrap_applications_scan.py',
        'tools/measure_bootstrap_log_stream.py', 'tools/profile_bootstrap_registration.py',
        'tools/measure_bootstrap_springboard_mapdb.py', 'tools/observe_lsd_registration.py',
        'tools/query_bootstrap_seeding_status.py', 'tools/bootstrap_seeding_status.c',
        'tests/test_bootstrap_seeding_status.py', 'tests/test_bootstrap_installd_seeding.py',
        'tests/test_bootstrap_applications_regular.py']
    for name in sources:
        destination = target/'sources'/name
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(c.ROOT/name, destination)
    seal(target, dict(kind='Original installd seeding composition for independent display receiving', provider_sha256=provider_pin))
    for directory in [target, *(p for p in target.rglob('*') if p.is_dir())]: directory.chmod(0o555)
    pin = c.sha(target/'snapshot.json')
    manifest = verify(target, pin)
    print(json.dumps(dict(path=str(target), sha256=pin, payloads=len(manifest['files']), verdict='ACCEPT'), indent=2))


def qualified_lifecycle(receipt, access_auth=False):
    """Authorize only the changed lifecycle source against completed qualification."""
    from tools.launch_qualified_observer import completed
    record = json.loads(Path(receipt).read_text())
    completed(record)
    inputs = record['inputs']
    required = ('tools/run_bootstrap_lsd_user_container.py',
                'tools/measure_bootstrap_installd_seeding.py',
                'tests/test_bootstrap_lsd_user_container.py',
                'tests/test_bootstrap_installd_seeding.py')
    if access_auth:
        required += ('tools/observe_bootstrap_installd_seeding.py', 'tools/bootstrap_store_receipt.py',
                     'tests/test_bootstrap_store_receipt.py')
    pins = {name: digest for group in inputs.values() for name, digest in group.items()}
    for name in required:
        matches = [digest for path, digest in pins.items() if path.endswith('/'+name)]
        if matches != [c.sha(c.ROOT/name)]:
            raise ValueError('unqualified lifecycle source: '+name)
    receiver = previous.prior.r
    receiver.DEPENDENCIES = [name for name in receiver.DEPENDENCIES
                            if name != 'tools/run_bootstrap_lsd_user_container.py']


def execute_continuation(execute):
    """Keep the inherited attempt labels beneath a fresh invocation directory."""
    receiver = previous.prior.r
    receiver.OUT = ROOT/'artifacts'/'invocation6'
    receiver.OUT.mkdir(exist_ok=any(flag in sys.argv for flag in ('--attempt2', '--attempt3')))
    return execute()


def access_auth_mode(argv):
    """Refuse mixed selectors before qualification, mkdir or owner operations."""
    if '--access-auth-followup' not in argv: return False
    forbidden = ('--invocation6', '--prepare', '--freeze', '--stage', '--regenerate', '--trace-store-preflight')
    if argv.count('--access-auth-followup') != 1 or any(
            v in forbidden or v.startswith('--attempt') for v in argv):
        raise ValueError('access-auth-followup requires an exclusive output selector')
    return True


def access_auth_output():
    output = ACCESS_AUTH_ROOT/'artifacts/access-auth-followup-r1/run1'
    if any(p.is_symlink() for p in (output, *output.parents)):
        raise ValueError('access-auth-followup output has a symlink ancestor')
    return output


def execute_access_auth(execute):
    """The inherited executor creates run1 exclusively; no receiving replay."""
    access_auth_mode(sys.argv)
    if any(v.startswith('--attempt') or v == '--invocation6' for v in sys.argv):
        raise ValueError('access-auth-followup cannot reuse an attempt')
    receiver = previous.prior.r
    receiver.OUT = access_auth_output().parent
    receiver.OUT.mkdir(parents=True, exist_ok=False)
    return execute()


def access_auth_child(command, qualification):
    """Route each self-invocation, including preflight and log/observe helpers."""
    if not any(str(v) in (SELF, str(c.ROOT/'tools/measure_bootstrap_installd_seeding.py')) for v in command):
        return command
    if not qualification: raise ValueError('access-auth-followup needs fresh lifecycle qualification')
    command = list(command)
    if '--access-auth-followup' not in command: command.append('--access-auth-followup')
    access_auth_mode(command)
    if '--lifecycle-qualification' not in command: command += ['--lifecycle-qualification', qualification]
    i = command.index('--lifecycle-qualification')
    if command.count('--lifecycle-qualification') != 1 or command[i+1] != qualification:
        raise ValueError('access-auth-followup child qualification mismatch')
    return command


def access_auth_marker_lifetime(output, prepared, prefix, fallback):
    """Authenticate the retained v89 marker across the exclusive output move."""
    marker = Path(prefix)/'.init.pid'
    receipts = [(ROOT/'artifacts/invocation6/run2/candidate-owner.stdout',
                 '160c5f7f50921c1ef60f5a145de4547222f454c3897caa0ebfdfde5097dacb65'),
                (ACCESS_AUTH_ROOT/'artifacts/prelaunch-original-selector-refusal-r3/run1/candidate-owner.stdout',
                 'b4e5e5bef4b2a0bd1ae101eb649e35cf61c9ef9ba837a1cf3dd0678c650e37d8')]
    if marker.exists():
        for receipt, pin in receipts:
            if not receipt.exists(): continue
            if c.sha(receipt) != pin:
                raise ValueError('retained v89 candidate receipt changed')
            record = json.loads(receipt.read_text())
            rows = [row for row in record['server'] if row['pid'] == int(marker.read_text())
                    and row['argv'][1] == str(prefix)]
            if record['passed'] is True and record['role'] == 'candidate' and len(rows) == 1:
                return rows[0]
    return fallback(output, prepared, prefix)


def main():
    access_auth = access_auth_mode(sys.argv)
    root = ACCESS_AUTH_ROOT if access_auth else ROOT
    if '--record' in sys.argv:
        i = sys.argv.index('--record')
        label = sys.argv[i+1]
        if access_auth and (Path(label).name != label or any((root/(label+s)).exists() for s in ('.json', '.stdout', '.stderr'))):
            raise ValueError('access-auth-followup command label is occupied or invalid')
        root.mkdir(exist_ok=True)
        return record(root, label, sys.argv[i+2:], 14400).returncode
    qualification = None
    if '--lifecycle-qualification' in sys.argv:
        index = sys.argv.index('--lifecycle-qualification')
        qualification = sys.argv[index+1]
        del sys.argv[index:index+2]
        qualified_lifecycle(qualification, access_auth=access_auth)
    if access_auth:
        if not qualification: raise ValueError('access-auth-followup needs fresh lifecycle qualification')
        output = access_auth_output()
        helpers = ('--observe', '--fresh-original-preflight', '--logs-before', '--logs-after', '--container-action', '--original')
        selected = [flag for flag in helpers if flag in sys.argv]
        if len(selected) > 1 or (selected and '--execute' in sys.argv):
            raise ValueError('ambiguous access-auth-followup action')
        if selected:
            flag = selected[0]
            path_flag = '--output' if flag in ('--container-action', '--original') else flag
            if (sys.argv.count(flag) != 1 or sys.argv.count(path_flag) != 1 or
                    Path(sys.argv[sys.argv.index(path_flag)+1]) != output):
                raise ValueError('access-auth-followup child output mismatch')
        elif '--execute' not in sys.argv:
            raise ValueError('access-auth-followup requires execute or a scoped child')
        sys.argv.remove('--access-auth-followup')
    root.mkdir(exist_ok=True)
    if '--prepare' in sys.argv:
        return prepare()
    if '--fresh-original-preflight' in sys.argv:
        output = Path(sys.argv[sys.argv.index('--fresh-original-preflight')+1])
        fresh_original_preflight(c.RT, '/runtime-image.dmg', output)
        from tools.receive_bootstrap_stat_family import verify
        pin = c.sha(PREPARED/'provider/snapshot.json')
        received = verify(PREPARED/'provider', pin)
        c.save(output/'received-installed-subset.json', dict(sha256=pin, files=received['files']))
        manifest = json.loads((PREPARED/'configuration/manifest.json').read_text())
        c.save(output/'data-before-launch.json', data_inventory(manifest['data_root']))
        return
    if '--freeze' in sys.argv:
        return freeze()
    if access_auth and '--execute' in sys.argv:
        receiver = previous.prior.r
        execute = receiver.execute
        receiver.execute = lambda: execute_access_auth(execute)
    elif '--invocation6' in sys.argv:
        receiver = previous.prior.r
        execute = receiver.execute
        receiver.execute = lambda: execute_continuation(execute)
    previous.ROOT, previous.PREPARED, previous.PREFIX = root, PREPARED, PREFIX
    previous.SENDER, previous.PIN, previous.SELF = SENDER, PIN, SELF
    previous.configuration, previous.capture = configuration, capture
    previous.render = render
    # The regular-applications controller does not forward its render binding.
    previous.previous.render = render
    if access_auth:
        fallback = previous.previous.marker_lifetime
        previous.previous.marker_lifetime = lambda output, prepared, prefix: access_auth_marker_lifetime(
            output, prepared, prefix, fallback)
    from tools import observe_bootstrap_container_result as debugger
    original_debugger = debugger.controlled_debugger
    def bounded_debugger(command, stop, seconds, stdout, stderr):
        return original_debugger(command, stop, 6300, stdout, stderr)
    debugger.controlled_debugger = bounded_debugger
    old_run = c.run
    def routed(label, command, *args, **kwargs):
        if label == 'final-settled':
            command = ['python3', '-B', str(c.ROOT/'tools/run_bootstrap_lsd_user_container.py'),
                       '--verify-restored', *c.control_options()]
        if qualification and any(str(v) in (SELF, str(c.ROOT/'tools/measure_bootstrap_installd_seeding.py')) for v in command):
            command = [*command, '--lifecycle-qualification', qualification]
        if access_auth: command = access_auth_child(command, qualification)
        if label in ('original-run', 'volume-observation') and args:
            args = (6500, *args[1:])
        if label == 'original-run':
            command = list(command)
            command[command.index('--post-helper-seconds')+1] = '6000'
            preflight = c.DOCKER+['python3','-B',SELF,'--fresh-original-preflight',str(c.OUT)]
            old_run('fresh-original-preflight', access_auth_child(preflight, qualification) if access_auth else preflight, 14400)
        result = old_run(label, command, *args, **kwargs)
        if label == 'unload-original':
            try:
                persistence_after_unload(c.OUT, store_settings(c.OUT))
            except (OSError, ValueError, KeyError) as error:
                c.save(c.OUT/'store-persistence-refusal.json', dict(error=repr(error), passes=False))
        return result
    c.run = routed
    return previous.main()


if __name__ == '__main__':
    sys.exit(main())
