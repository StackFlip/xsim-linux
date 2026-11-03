"""Receive v86 and measure original lsd through a read-only Applications bind."""
import json
import os
from pathlib import Path
import plistlib
import shutil
import sys
import threading
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tools import measure_bootstrap_applications_scan as previous
from tools.observe_native_getcwd import record
from tools.prepare_native_overlay import prepare_applications_bind
from tools.prepare_simulator_bootstrap import regenerate_applications_scan

c, prior = previous.c, previous.prior
ROOT = c.LARGE / 'bootstrap-applications-regular-files-20261103-r13'
PREPARED = ROOT / 'prepared'
PREFIX = c.LARGE / 'bar86p'
OLD = prior.PREPARED
OLD_PREFIX = prior.PREFIX
SENDER = c.LARGE / 'native-catalog-bulk-v86/snapshot'
PIN = 'bbbbf3c254f1434ad6d8a83c8820df76eb3e1c4139a7ae25304a61d6521c305c'
SELF = '/workspace/tools/measure_bootstrap_applications_regular.py'
render = previous.render
BASE_CONFIGURATION = previous.capture_configuration


def relocate(value):
    if isinstance(value, str):
        return value.replace(str(OLD), str(PREPARED)).replace(str(OLD_PREFIX), str(PREFIX))
    if isinstance(value, list):
        return [relocate(x) for x in value]
    if isinstance(value, dict):
        return {k: relocate(v) for k, v in value.items()}
    return value


def prepare():
    """Run inside bootstrap; clone only cold owned state and frozen providers."""
    receiving, receiver = prior.receiving, prior.r
    sender = receiving.verify(SENDER, PIN)
    baseline = json.loads((OLD / 'candidate-state.json').read_text())
    receiver.base.complete(Path(baseline['source_snapshot']), baseline['source_snapshot_sha256'])
    assert c.sha(OLD / 'configuration/manifest.json') == '8e1dc4a449e243f2191d33fd7d273dba06bbb449dd4045653d1b1b86b6a63b19'
    assert not PREPARED.exists() and not PREFIX.exists()
    assert not any(p['state'] != 'Z' and str(OLD_PREFIX) in p['argv'] for p in c.census())
    PREPARED.mkdir(); c.OUT = ROOT
    # Already inside the owned container; do not recurse through docker here.
    for src, dst in [(OLD_PREFIX, PREFIX), (Path(str(OLD_PREFIX)+'-bridge'), Path(str(PREFIX)+'-bridge'))]:
        command = receiver.cold_prefix_clone_command(src, dst)[len(c.DOCKER):]
        c.run('clone-' + dst.name, command)
    for name in ('.init.pid', '.darlingserver.sock'):
        (PREFIX / name).unlink(missing_ok=True)
    for name in ('overlay', 'configuration', 'device', 'dependencies', 'provider'):
        c.run('clone-' + name, ['cp', '-a', '--reflink=always', str(OLD/name), str(PREPARED/name)])
    for original in (OLD/'overlay').rglob('*'):
        if original.is_symlink():
            target = Path(os.path.normpath(str(original.parent / os.readlink(original))))
            link = PREPARED/'overlay'/original.relative_to(OLD/'overlay')
            link.unlink(); link.symlink_to(os.path.relpath(target, link.parent))
    provider = PREPARED/'provider'
    provider.chmod(0o755); (provider/'snapshot.json').unlink()
    installed = {}
    for name in baseline['providers']:
        if name not in sender['files']:
            raise ValueError('v86 is missing installed provider ' + name)
        path = provider/name
        path.unlink(); shutil.copyfile(SENDER/name, path); path.chmod(0o555)
        installed[name] = c.sha(path)
        assert installed[name] == sender['files'][name]
    for name in ('libxsim_kernel_base.dylib', 'libxsim_kernel_base_sim.dylib'):
        path = provider/name
        path.unlink(); shutil.copyfile(SENDER/name, path); path.chmod(0o555)
        assert c.sha(path) == sender['files'][name]
    receiver.base.freeze(provider, dict(kind='Bootstrap v86 received composition', sender_sha256=PIN))
    for directory in [provider, *(p for p in provider.rglob('*') if p.is_dir())]: directory.chmod(0o555)
    for name, target in [('libxsim_kernel_sim.dylib', 'libxsim_kernel.dylib'),
                         ('libxsim_kernel_base_sim.dylib', 'libxsim_kernel_base.dylib'),
                         ('libsystem_sim_kernel.dylib', 'libsystem_sim_kernel.dylib')]:
        path = PREPARED/'overlay/usr/lib/system'/target
        path.unlink(); shutil.copyfile(provider/name, path); path.chmod(0o555)
    config = PREPARED/'configuration'
    for path in config.rglob('*'):
        if not path.is_file(): continue
        path.chmod(0o644)
        if path.suffix == '.plist': path.write_bytes(plistlib.dumps(relocate(plistlib.loads(path.read_bytes())), sort_keys=False))
        elif path.suffix == '.json': c.save(path, relocate(json.loads(path.read_text())))
    manifest = json.loads((config/'manifest.json').read_text())
    manifest['generated_files'] = {n: c.sha(config/n) for n in manifest['generated_files']}
    c.save(config/'manifest.json', manifest)
    c.save(ROOT/'configuration-relocated.json', dict(sha256=c.sha(config/'manifest.json')))
    # The source lives on the read-only APFS mount, not the unreadable host alias.
    bind = prepare_applications_bind(Path(manifest['runtime_root']), PREPARED/'overlay', Path(manifest['runtime_root']))
    regenerate_applications_scan(config, ROOT/'regenerated', {}, directory_bind=bind)
    for source in (ROOT/'regenerated').rglob('*'):
        if source.is_file():
            target = config/source.relative_to(ROOT/'regenerated')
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
    c.save(ROOT/'composition.json', dict(before=c.sha(OLD/'configuration/manifest.json'),
        after=spec['manifest_sha256'], provider=state['source_snapshot_sha256'], prefix=str(PREFIX), directory_bind=bind))


def bind_commands(pid, descriptor, reverse=False):
    namespace = ['nsenter', '--target', str(pid), '--mount', '--']
    if reverse: return [namespace + ['umount', descriptor['target']]]
    return [namespace + ['mount', '--no-canonicalize', '--bind', descriptor['source'], descriptor['target']],
            namespace + ['mount', '--no-canonicalize', '-o', 'remount,bind,ro', descriptor['target']]]


def applications_view(reverse=False):
    expected = json.loads((c.OUT/'candidate-owner.stdout').read_text())['server'][0]
    current = next(p for p in c.census() if p['pid'] == expected['pid'])
    assert current['start'] == expected['start'] and current['argv'][1] == str(PREFIX) and current['state'] != 'Z'
    proc = Path('/proc', str(current['pid']))
    assert c.sha(proc/'exe') == c.owned_state('candidate')['providers']['darlingserver']
    assert os.readlink(proc/'ns/mnt') != os.readlink('/proc/self/ns/mnt')
    descriptor = json.loads((PREPARED/'configuration/manifest.json').read_text())['runtime_applications']
    assert descriptor['kind'] == 'read-only-directory-bind' and descriptor['options'] == ['bind', 'ro']
    src = proc/'root'/descriptor['source'].lstrip('/')
    dst = proc/'root'/descriptor['target'].lstrip('/')
    source_stat = src.stat()
    if reverse:
        saved = json.loads((c.OUT/'applications-view.json').read_text())
        assert saved['server']['pid'] == current['pid'] and saved['server']['start'] == current['start']
        assert (dst.stat().st_dev, dst.stat().st_ino) == (source_stat.st_dev, source_stat.st_ino)
    else:
        assert dst.is_dir() and not dst.is_symlink() and not any(dst.iterdir())
    for i, command in enumerate(bind_commands(current['pid'], descriptor, reverse)):
        c.run(('applications-reverse-' if reverse else 'applications-bind-')+str(i), command, 60)
    if reverse:
        c.save(c.OUT/'applications-view-reversed.json', dict(server=current, mountinfo=(proc/'mountinfo').read_text()))
    else:
        assert (dst.stat().st_dev, dst.stat().st_ino) == (source_stat.st_dev, source_stat.st_ino)
        rows = [l for l in (proc/'mountinfo').read_text().splitlines() if l.split()[4] == descriptor['target']]
        assert rows and 'ro' in rows[-1].split()[5].split(',')
        plist = dst/'BarcodeScanner.app/Info.plist'; st = plist.lstat()
        import stat
        assert stat.S_ISREG(st.st_mode)
        c.save(c.OUT/'applications-view.json', dict(server=current, descriptor=descriptor,
            mountinfo=(proc/'mountinfo').read_text(), plist=str(plist), mode=oct(st.st_mode),
            size=st.st_size, inode=st.st_ino, sha256=c.sha(plist)))


def original():
    owner = prior.stage.prior
    owner.analysis_view()
    installed = False
    try:
        applications_view(); installed = True
        c.run('disk-floor-original', ['python3', '/workspace/tools/disk_floor.py'])
        prior.prior.m.original_run()
    finally:
        if installed: applications_view(reverse=True)
        owner.analysis_view(reverse=True)


def configuration(process, role='lsd'):
    cfg = BASE_CONFIGURATION(process, role)
    cfg.update(profile_seconds=2700, observer_seconds=2700, max_events=128, sample_interval=10)
    cfg['images']['store'] = dict(image='/System/Library/PrivateFrameworks/CoreServicesStore.framework/CoreServicesStore',
        sha256='688fb8d8cbb2fe6cf49d233294d3cfba6dbf238cc345a5a2161298704e9cf400', text_vm=0, fat_offset=16384)
    csi = next(k for k in cfg['images'] if 'CoreServicesInternal.framework' in k)
    signed = previous.SIGNED
    cfg['initial'] = ['mi_lstat', 'store_replace']
    cfg['stages'] = dict(
        mi_lstat=dict(vm=0x2483, capture=dict(path='string(rdi)', stat='rsi'), remember=True,
            accept="'/Applications/' in string(rdi)", static_add=['mi_lstat_return']),
        mi_lstat_return=dict(vm=0x2488, capture=dict(result=signed, request="saved['mi_lstat']",
            mode="word(saved['mi_lstat']['stat']+4) & 0xffff",
            size="word(saved['mi_lstat']['stat']+96)")),
        store_replace=dict(image='store', vm=0x18b8c, select_thread=True,
            capture=dict(selector='string(rsi)', original_url='rdx', temporary_url='rcx',
                backup='r8', options='r9', chain='return_chain(rbp)'), remember=True,
            static_add=['atomic_swap', 'store_replace_return']),
        store_replace_return=dict(image='store', vm=0x18b92, selected_only=True,
            capture=dict(success='rax & 255', error='opaque(word(rbp-0xa8),128)')),
        atomic_swap=dict(image=csi, vm=0x2449b, selected_only=True,
            capture=dict(from_path='string(rdi)', to_path='string(rsi)', flags='rdx',
                         chain='return_chain(rbp)'), remember=True,
            static_add=['rename_raw', 'atomic_swap_return']),
        rename_raw=dict(image='kernel', vm=0x447a5, selected_only=True,
            capture=dict(syscall='rax', fromfd='rdi & 0xffffffff', from_path='string(rsi)',
                         tofd='rdx & 0xffffffff', to_path='string(rcx)', flags='r8'),
            remember=True, static_add=['rename_raw_return']),
        rename_raw_return=dict(image='kernel', vm=0x447aa, selected_only=True,
            capture=dict(raw_result='(rax & 0xffffffffffffffff)-0x10000000000000000 if rax & 0x8000000000000000 else rax & 0xffffffffffffffff',
                         request="saved['rename_raw']")),
        atomic_swap_return=dict(image=csi, vm=0x244a0, selected_only=True,
            capture=dict(result=signed, errno='tsd_errno()', request="saved['atomic_swap']")))
    return cfg


def capture(output):
    output = Path(output)
    stop = threading.Event()
    def watch():
        while not stop.wait(.5):
            cursor = output/'original-log-cursors.json'
            if not cursor.exists(): continue
            for name, offset in json.loads(cursor.read_text()).items():
                if not name.endswith('com.apple.lsd.stderr.log'): continue
                with Path(name).open('rb') as stream:
                    stream.seek(offset); text = stream.read().decode(errors='replace')
                if 'numApplications =' in text and ('Failed atomic move of temporary CSStore' in text or 'Moved temporary CSStore' in text):
                    c.save(output/'scanner-summary-seen.json', dict(unix_time=time.time(), path=name))
                    c.save(output/'observer-stop-request.json', dict(reason='scanner analytics and atomic replacement diagnostic complete'))
                    return
    worker = threading.Thread(target=watch); worker.start()
    try: return previous.ORIGINAL_CAPTURE(output)
    finally: stop.set(); worker.join()


def main():
    ROOT.mkdir(exist_ok=True)
    if '--record' in sys.argv:
        i = sys.argv.index('--record')
        return record(ROOT, sys.argv[i+1], sys.argv[i+2:], 10800).returncode
    if '--prepare' in sys.argv: return prepare()
    prior.PREPARED, prior.PREFIX, prior.SENDER, prior.PIN = PREPARED, PREFIX, SENDER, PIN
    previous.ROOT, previous.SELF = ROOT, SELF
    previous.capture_configuration = configuration
    preflight = '--trace-store-preflight' in sys.argv
    if preflight:
        from tools.observe_bootstrap_store_replace import configuration as preflight_configuration
        previous.capture_configuration = preflight_configuration
        sys.argv.remove('--trace-store-preflight')
    previous.capture = capture
    previous.PROVIDER = c.sha(PREPARED/'provider/snapshot.json')
    prior.stage.original = original
    from tools import observe_bootstrap_container_result as debugger
    original_debugger = debugger.controlled_debugger
    def bounded_debugger(command, stop, seconds, stdout, stderr):
        return original_debugger(command, stop, 2800, stdout, stderr)
    debugger.controlled_debugger = bounded_debugger
    old_run = c.run
    def routed(label, command, *args, **kwargs):
        if preflight and any(str(v) in (SELF, str(c.ROOT/'tools/measure_bootstrap_applications_regular.py')) for v in command):
            command = [*command, '--trace-store-preflight']
        if 'darling' in command or any(str(v).endswith('/start_bootstrap_native.py') for v in command):
            floor = c.DOCKER + ['python3', '/workspace/tools/disk_floor.py'] if command[0] == 'docker' else ['python3', str(c.ROOT/'tools/disk_floor.py')]
            old_run('disk-floor-' + label, floor, 60)
        if label in ('original-run', 'volume-observation') and args: args = (3100, *args[1:])
        if label == 'original-run':
            command = list(command); command[command.index('--post-helper-seconds')+1] = '2900'
        return old_run(label, command, *args, **kwargs)
    c.run = routed
    return previous.main()


if __name__ == '__main__': sys.exit(main())
