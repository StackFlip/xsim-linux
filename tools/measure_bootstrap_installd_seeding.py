"""Own the v87 bootstrap composition and original installd seeding capture."""
import json
import os
from pathlib import Path
import plistlib
import shutil
import sys
import threading
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tools import measure_bootstrap_applications_regular as previous
from tools.observe_native_getcwd import record
from tools.observe_bootstrap_installd_seeding import configuration, render

c = previous.c
ROOT = c.LARGE / 'bootstrap-installd-seeding-20261103-r14'
PREPARED = ROOT / 'prepared'
PREFIX = c.LARGE / 'bis87p'
OLD = previous.PREPARED
OLD_PREFIX = previous.PREFIX
SENDER = c.LARGE / 'native-store-replace-v87/snapshot-r2'
PIN = 'd4d19675f25b19f20a05c45e7ecd652ccac557cbd3de6a19c3a169c499658366'
SELF = '/workspace/tools/measure_bootstrap_installd_seeding.py'
BEFORE = '0abc70f9819456d28b107ea815a3e23e4d71f6ced8521aa34ed86024e49a4d2f'


def relocate(value):
    if isinstance(value, str):
        return value.replace(str(OLD), str(PREPARED)).replace(str(OLD_PREFIX), str(PREFIX))
    if isinstance(value, list):
        return [relocate(x) for x in value]
    if isinstance(value, dict):
        return {key: relocate(item) for key, item in value.items()}
    return value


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
            target = Path(os.path.normpath(str(original.parent/os.readlink(original))))
            link = PREPARED/'overlay'/original.relative_to(OLD/'overlay')
            link.unlink(); link.symlink_to(os.path.relpath(target, link.parent))
    provider = PREPARED/'provider'
    provider.chmod(0o755); (provider/'snapshot.json').unlink()
    installed = {}
    for name in dict.fromkeys([*baseline['providers'], 'libxsim_kernel_base.dylib', 'libxsim_kernel_base_sim.dylib']):
        if name not in sender['files']:
            raise ValueError('sender missing installed provider '+name)
        target = provider/name
        target.unlink(); shutil.copyfile(SENDER/name, target); target.chmod(0o555)
        assert c.sha(target) == sender['files'][name]
        if name in baseline['providers']:
            installed[name] = sender['files'][name]
    receiver.base.freeze(provider, dict(kind='Bootstrap v87 received composition', sender_sha256=PIN))
    for directory in [provider, *(p for p in provider.rglob('*') if p.is_dir())]:
        directory.chmod(0o555)
    for source, name in [('libxsim_kernel_sim.dylib', 'libxsim_kernel.dylib'),
                         ('libxsim_kernel_base_sim.dylib', 'libxsim_kernel_base.dylib'),
                         ('libsystem_sim_kernel.dylib', 'libsystem_sim_kernel.dylib')]:
        target = PREPARED/'overlay/usr/lib/system'/name
        target.unlink(); shutil.copyfile(provider/source, target); target.chmod(0o555)
    config = PREPARED/'configuration'
    for path in config.rglob('*'):
        if not path.is_file(): continue
        path.chmod(0o644)
        if path.suffix == '.plist':
            path.write_bytes(plistlib.dumps(relocate(plistlib.loads(path.read_bytes())), sort_keys=False))
        elif path.suffix == '.json': c.save(path, relocate(json.loads(path.read_text())))
        else: path.write_text(relocate(path.read_text()))
    manifest = json.loads((config/'manifest.json').read_text())
    manifest['generated_files'] = {name: c.sha(config/name) for name in manifest['generated_files']}
    c.save(config/'manifest.json', manifest)
    c.save(ROOT/'configuration-relocated.json', dict(sha256=c.sha(config/'manifest.json')))
    from tools.prepare_simulator_bootstrap import regenerate_installd_service, prepare_installd_directories
    manifest = regenerate_installd_service(config, ROOT/'regenerated')
    prepare_installd_directories(Path(manifest['data_root']))
    prepare_log_sink(manifest, PREPARED)
    for source in (ROOT/'regenerated').rglob('*'):
        if not source.is_file(): continue
        target = config/source.relative_to(ROOT/'regenerated')
        target.parent.mkdir(exist_ok=True, parents=True)
        if target.exists(): target.chmod(0o644)
        shutil.copyfile(source, target); target.chmod(0o444)
    spec = relocate(json.loads((OLD/'run-spec.json').read_text()))
    spec.update(manifest_sha256=c.sha(config/'manifest.json'), job_sha256=c.sha(config/'jobs/com.apple.lsd.plist'))
    c.save(PREPARED/'run-spec.json', spec)
    state = relocate(baseline)
    state.update(source_snapshot=str(provider), source_snapshot_sha256=c.sha(provider/'snapshot.json'), providers=installed)
    c.save(PREPARED/'candidate-state.json', state)
    c.save(PREPARED/'receiving.json', dict(verdict='ACCEPT: exact membership, every SHA-256 and immutable modes',
        handoff=PIN, sender_payloads=len(sender['files']), provider=state['source_snapshot_sha256'],
        prefix=str(PREFIX), providers=installed))
    c.save(ROOT/'composition.json', dict(before=BEFORE, after=spec['manifest_sha256'],
        provider=state['source_snapshot_sha256'], prefix=str(PREFIX),
        directory_bind=manifest['runtime_applications']))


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
    output = Path(output)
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


def main():
    ROOT.mkdir(exist_ok=True)
    if '--record' in sys.argv:
        i = sys.argv.index('--record')
        return record(ROOT, sys.argv[i+1], sys.argv[i+2:], 14400).returncode
    if '--prepare' in sys.argv:
        return prepare()
    if '--freeze' in sys.argv:
        return freeze()
    previous.ROOT, previous.PREPARED, previous.PREFIX = ROOT, PREPARED, PREFIX
    previous.SENDER, previous.PIN, previous.SELF = SENDER, PIN, SELF
    previous.configuration, previous.capture = configuration, capture
    previous.render = render
    from tools import observe_bootstrap_container_result as debugger
    original_debugger = debugger.controlled_debugger
    def bounded_debugger(command, stop, seconds, stdout, stderr):
        return original_debugger(command, stop, 6300, stdout, stderr)
    debugger.controlled_debugger = bounded_debugger
    old_run = c.run
    def routed(label, command, *args, **kwargs):
        if label in ('original-run', 'volume-observation') and args:
            args = (6500, *args[1:])
        if label == 'original-run':
            command = list(command)
            command[command.index('--post-helper-seconds')+1] = '6000'
        return old_run(label, command, *args, **kwargs)
    c.run = routed
    return previous.main()


if __name__ == '__main__':
    sys.exit(main())
