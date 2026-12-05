"""Join original CA submission, display updates and SFB presentation on display.

The provider set and device data are reused from the completed migration run.
Only generated composition paths and output destinations change. Apple images
remain read-only inputs; the observer uses authenticated hardware sites.
"""
import hashlib
import json
import os
from pathlib import Path
import plistlib
import shutil
import signal
import struct
import sys
import threading
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tools.display_container import container_name
from tools import measure_display_mapdb as lifecycle
from tools import measure_bootstrap_springboard_mapdb as observer

render = observer.render

ROOT = Path(os.environ.get('XSIM_RENDER_OUTPUT', lifecycle.BASE / 'display-render-present-20261103-r7'))
PRIOR = lifecycle.BASE / 'display-migration-complete-20261103-r6'
PREFIX = Path(os.environ.get('XSIM_RENDER_PREFIX', lifecycle.BASE / 'display-datamigration-v87-prefix'))
CA = dict(image='/System/Library/Frameworks/QuartzCore.framework/QuartzCore',
    sha256='548b9d4ae89c727c43d76d24d3c902fa502545d449984ba66d6534f7eab9561b',
    text_vm=0, fat_offset=16384)
IOSURFACE = dict(image='/System/Library/Frameworks/IOSurface.framework/IOSurface',
    sha256='19228dac00eb4674bf34878a672c67c62fd1dd5f0e316df877ec3108b1db4127',
    text_vm=0, fat_offset=16384)


def digest(path):
    with Path(path).open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def save(path, value):
    Path(path).write_text(json.dumps(value, indent=2) + '\n')


def relocate_replay(value, replacements):
    """Move run outputs while retaining the reused overlay's LS store identity.

    SIMULATOR_ROOT is hashed by original CoreServices. Keep its spelling in
    both environment dictionaries and launch arguments, across every replay.
    The other runtime paths still relocate to the new run's overlay alias.
    """
    if isinstance(value, dict):
        return {key: item if key == 'SIMULATOR_ROOT' else
                relocate_replay(item, replacements) for key, item in value.items()}
    if isinstance(value, list):
        return [relocate_replay(item, replacements) for item in value]
    if isinstance(value, str) and value.startswith('SIMULATOR_ROOT='):
        return value
    return lifecycle.relocate(value, replacements)


def prepare(root=ROOT, prior=PRIOR):
    """Retain prior evidence and reuse the exact provider/device payloads."""
    root, prior = Path(root), Path(prior)
    for name in ('device', 'ui-device', 'overlay', 'installed-report.json',
                 'receiving.json', 'configuration', 'ui-configuration'):
        assert (prior / name).exists(), prior / name
    root.mkdir(parents=True, exist_ok=True)
    assert not (root / 'configuration').exists(), 'composition already prepared'
    pins = {}
    replacements = [(prior, root),
        (lifecycle.BASE / 'display-datamigration-v87-prefix', PREFIX)]
    for name in ('device', 'ui-device', 'overlay'):
        source = prior / name
        assert source.exists(), source
        # Preserve /Volumes/SystemRoot when Apple's pathname resolver follows
        # this host-side link through Darling's view of the shared cache.
        (root / name).symlink_to(os.path.relpath(source, root), target_is_directory=True)
    for name in ('installed-report.json', 'receiving.json'):
        shutil.copyfile(prior / name, root / name)
        pins[name] = digest(prior / name)
    for name in ('configuration', 'ui-configuration'):
        source, target = prior / name, root / name
        shutil.copytree(source, target, symlinks=True)
        for path in target.rglob('*'):
            if not path.is_file() or path.is_symlink():
                continue
            path.chmod(0o644)
            if path.suffix == '.plist':
                value = plistlib.loads(path.read_bytes())
                value = relocate_replay(value, replacements)
                path.write_bytes(plistlib.dumps(value, sort_keys=False))
            elif path.suffix == '.json':
                save(path, relocate_replay(json.loads(path.read_text()), replacements))
        manifest = json.loads((target / 'manifest.json').read_text())
        manifest['generated_files'] = {name: digest(target / name)
            for name in manifest['generated_files']}
        save(target / 'manifest.json', manifest)
        pins[name] = dict(source_manifest=digest(source / 'manifest.json'),
                          generated_manifest=digest(target / 'manifest.json'))
    for name in ('logs', 'ui-logs'):
        (root / name).mkdir()
    save(root / 'composition.json', dict(prior=str(prior), prefix=str(PREFIX),
        provider_set_changed=False, pins=pins, started_unix=time.time()))


def select_lifecycle():
    """Select only the already received display v87 composition."""
    lifecycle.ROOT, lifecycle.PREFIX = ROOT, PREFIX
    lifecycle.V85_MODE = lifecycle.V86_MODE = True
    lifecycle.ENUMERATION_MODE = lifecycle.DATAMIGRATION_MODE = True
    lifecycle.MIGRATION_COMPLETE_MODE = True
    lifecycle.SERVICE_LABELS = ('com.apple.notifyd', 'com.apple.cfprefsd.xpc.daemon',
        'com.apple.cfprefsd.xpc.daemon.system', 'com.apple.containermanagerd.system',
        'com.apple.containermanagerd', 'com.apple.lsd', 'com.apple.diagnosticd',
        'com.apple.mobile.installd')
    lifecycle.ORIGINAL_SERVICE_LABELS = ()
    if os.environ.get('XSIM_DISPLAY_SYSTEMSTATUS') == '1':
        lifecycle.ORIGINAL_SERVICE_LABELS = ('com.apple.systemstatusd',)
        lifecycle.SERVICE_LABELS += lifecycle.ORIGINAL_SERVICE_LABELS
    lifecycle.D = ['docker', 'exec', '--user', 'root', container_name()]
    lifecycle.D += ['env', *(['XSIM_DISPLAY_KEEP_SERVING=1'] if os.environ.get('XSIM_DISPLAY_KEEP_SERVING') == '1' else []), 'XSIM_RENDER_OUTPUT=' + str(ROOT),
        'XSIM_RENDER_PREFIX=' + str(PREFIX)]


def configuration(process, role):
    """Sites from retained REA/Ghidra bodies, with four hardware channels."""
    cfg = dict(CA, pid=process['pid'], start_ticks=process['start'],
        images=dict(iosurface=IOSURFACE), max_events=400000,
        profile_seconds=10800, sample_interval=10, stages={})
    stages = cfg['stages']

    def site(name, vm, capture, **options):
        stages[name] = dict(vm=vm, capture=capture, **options)

    if role == 'springboard':
        cfg['images']['bks'] = dict(image='/System/Library/PrivateFrameworks/BackBoardServices.framework/BackBoardServices',
            sha256='67ac23f65cb74effc6dc6f2caeca529fa9b8186060dbb89a54379236067ac453',
            text_vm=0, fat_offset=16384)
        cfg['initial'] = ['migration_reply', 'client_send', 'display_mask', 'display_id']
        site('migration_reply', 0x5163b, dict(error='rsi', shell='word(rdi+0x28)'),
            image='bks', remember=True, static_add=['shell_checked'])
        site('shell_checked', 0x51707,
            dict(status="word(saved['migration_reply']['shell']+0x30)"),
            image='bks', static_add=['ca_commit'])
        # This is a static context sweep. R6's rdi "context" label was wrong:
        # rdi is CA::Transaction*, and rsi is the double* result slot.
        site('ca_commit', 0x11adee, dict(transaction='rdi', output_time='rsi',
            chain='return_chain(rbp)'), once=False)
        site('client_send', 0x11ed88, dict(encoder='rdi', port='rsi & 0xffffffff',
            reply_port='rdx & 0xffffffff', context='word(rbp-0x500)',
            context_id='word(word(rbp-0x500)+4) & 0xffffffff',
            context_bytes='opaque(word(rbp-0x500),0x110)',
            debug_wire='word(slide+0x3d3a79) & 255'), remember=True,
            remove=['display_mask', 'display_id'], static_add=['client_sent'],
            next_stage="'client_wire_debug' if word(slide+0x3d3a79) & 255 else 'client_wire'")
        for name, address in (('client_wire', 0x22bbbe), ('client_wire_debug', 0x22bb9a)):
            site(name, address, dict(wire='mach_message(rdi)',
                submission="saved['client_send']"))
        site('client_sent', 0x11ed8d, dict(result='rax & 0xffffffff',
            submission="saved['client_send']"),
            remove=['client_wire', 'client_wire_debug'],
            static_add=['client_send', 'display_mask', 'display_id'])
        for name, address in (('display_mask', 0x3128cf), ('display_id', 0x312967)):
            site(name, address, dict(wire='mach_message(rdi)',
                requested='word(rdi+0x20) & 0xffffffff'), once=False)
    elif role == 'backboardd':
        cfg['initial'] = ['server_dispatch', 'update_tick', 'allocate_1', 'sfb_add']
        site('server_dispatch', 0x167bf2, dict(wire='mach_message(r12)'),
            accept="mach_message(r12).get('id') in (40002,40003,40004,40005,40202)",
            remember=True,
            next_stage="'register_begin' if mach_message(r12).get('id') == 40202 else 'commit_receive'")
        # RegisterClient carries its serialized options in the fifth OOL
        # descriptor (+0x4c, size +0x58). The constructor separately receives
        # the server's capability bits. Temporarily borrow the tick slot while
        # this one synchronous registration is inside its original handler.
        site('register_begin', 0x167d8b,
            dict(wire='mach_message(rbx)', options_address='word(rbx+0x4c)',
                options_length='word(rbx+0x58) & 0xffffffff',
                options='opaque(word(rbx+0x4c), (word(rbx+0x58) & 0xffffffff) if (word(rbx+0x58) & 0xffffffff) <= 65536 else 65536)'),
            remember=True, remove=['update_tick'],
            static_add=['register_constructor', 'register_end'])
        site('register_constructor', 0xc5082,
            dict(context='rdi', options='rsi', capabilities='rdx & 0xffffffff',
                flags='rcx & 0xffffffff', owner_pid='r8 & 0xffffffff',
                request="saved['register_begin']"),
            accept="thread_birth()['ptid'] == saved['register_begin']['thread']")
        site('register_end', 0x167e1b,
            dict(reply='mach_message(rbp-0x390)', request="saved['register_begin']"),
            accept="thread_birth()['ptid'] == saved['register_begin']['thread']",
            remove=['register_constructor'], static_add=['server_dispatch', 'update_tick'])
        site('commit_receive', 0x167c2a, dict(wire='mach_message(rbx)',
            render_context='rax', context_id='word(rax+0x10) & 0xffffffff if rax else None',
            owner_pid='word(rax+0xe4) & 0xffffffff if rax else None',
            display_mask='word(rax+0x278) & 0xffffffff if rax else None',
            display_id='word(rax+0x27c) & 0xffffffff if rax else None',
            context_flags='word(rax+0xc) & 0xffffffff if rax else None',
            hosting_parent='word(rax+0x1c0) if rax else None',
            context_bytes='opaque(rax,0x300)'), static_add=['server_dispatch'])
        site('update_tick', 0x2808fc, dict(server='rdi', display='word(rdi+0x60)',
            display_id='word(word(rdi+0x60)+0x18) & 0xffffffff',
            display_flags='word(word(rdi+0x60)+0x350) & 0xffffffff',
            server_70='word(rdi+0x70)', server_80='word(rdi+0x80)',
            display_contexts='opaque(word(rdi+0x70), (word(rdi+0x80) if word(rdi+0x80) <= 64 else 64)*16)',
            server_a0='word(rdi+0xa0)', dirty_shape='word(rdi+0xb0)',
            server_340='opaque(rdi+0x340,16)',
            surface_ring='opaque(word(rdi+0x60)+0x6488,80)',
            callbacks='word(slide+0x3cf028)', timer_port='word(slide+0x3cf03c) & 0xffffffff'),
            once=False)
        for index in range(1, 4):
            site('allocate_' + str(index), 0xd5a80,
                dict(display='rdi', width='rsi', height='rdx', pixel_format='rcx',
                     request='[rdi,rsi,rdx,rcx,r8,r9]', chain='return_chain(rbp)'),
                remember=True, next_address='word(rsp)', add=['allocated_' + str(index)])
            site('allocated_' + str(index), 0,
                dict(surface='rax', surface_bytes='opaque(rax,192)',
                     iosurface='word(rax+0x70) if rax else None',
                     stored_surface_id='word(rax+0x78) & 0xffffffff if rax else None',
                     surface_id='word(word(word(rax+0x70)+8)+0x34) & 0xffffffff if rax and word(rax+0x70) else None',
                     request="saved['allocate_%d']" % index),
                accept="thread_birth()['ptid'] == saved['allocate_%d']['thread']" % index,
                static_add=['allocate_' + str(index + 1) if index < 3 else 'renderer_entry'])
        site('renderer_entry', 0x3f120, dict(renderer='rdi', update='rsi',
            renderer_context='word(rdi)', renderer_vtable='word(word(rdi))',
            renderer_context_bytes='opaque(word(rdi),0xa20)', update_bytes='opaque(rsi,0x400)'),
            once=False)
        # IOSurfaceGetID -> object._impl (+8) -> IOSurfaceClient.id (+0x34).
        # Both getters are retained, and the ivar offset is 8 in this image.
        site('sfb_add', 0x2b2040, dict(display='rbx', swapchain='rdi',
            iosurface='rsi', surface_id='word(word(rsi+8)+0x34) & 0xffffffff',
            index='word(rbx+0x64d0) & 255', update='r14',
            update_seed='word(r14+0x108) & 0xffffffff',
            ring='opaque(rbx+0x6488,80)'), remember=True, static_add=['sfb_added'])
        site('sfb_added', 0x2b2045, dict(success='rax & 255', surface="saved['sfb_add']"),
            next_stage="'sfb_present' if rax & 255 else 'sfb_add'")
        site('sfb_present', 0x2b210d, dict(swapchain='rdi', transaction='rsi',
            surface="saved['sfb_add']"), static_add=['sfb_presented'])
        site('sfb_presented', 0x2b2112, dict(success='rax & 255', surface="saved['sfb_add']"),
            static_add=['sfb_add'])
    else:
        raise ValueError('unknown render-path role: ' + role)
    return cfg


def surface_metadata(raw):
    """Decode our version-1 allocator header, retaining padding in its hash."""
    if len(raw) < 4096:
        raise ValueError('short allocator surface')
    magic, version, width, height, stride, pixel_format, size, surface_id, seed, locked, allocation = struct.unpack_from('<6IQ4I', raw)
    if magic != 0x53535358 or version != 1 or size != len(raw):
        raise ValueError('allocator header or extent mismatch')
    if not width or not height or width > 16384 or height > 16384 or stride < width * 4:
        raise ValueError('invalid surface geometry')
    if 4096 + stride * height > size or (allocation and allocation < stride * height):
        raise ValueError('surface payload exceeds allocation')
    return dict(width=width, height=height, stride=stride, format=hex(pixel_format),
        mapping_bytes=size, surface_id=surface_id, seed=seed, locked=locked,
        allocation_bytes=allocation, raw_sha256=hashlib.sha256(raw).hexdigest(),
        payload_sha256=hashlib.sha256(raw[4096:4096 + stride * height]).hexdigest())


def capture_surfaces(phase, root=ROOT):
    """Read only files actually mapped by the authenticated owned allocator."""
    from tools.run_display_host_services import receiver_inventory
    from tools.run_display_owned_server import identity
    matches = [row for row in receiver_inventory()
               if row['image'].endswith('/iosurface-remote-server')]
    if len(matches) != 1:
        raise ValueError('allocator identity is not unique')
    row = matches[0]
    before = identity(row['identity']['pid'])
    mapped = {line.split(maxsplit=5)[5] for line in row['maps'].splitlines()
              if len(line.split(maxsplit=5)) == 6 and '/dev/shm/xsim-iosurface-' in line}
    output = Path(root) / ('surfaces-' + phase)
    output.mkdir()
    surfaces = []
    for name in sorted(mapped):
        source = Path('/proc', str(before['pid']), 'root', name.lstrip('/'))
        with source.open('rb') as stream:
            header_before = stream.read(48)
            stream.seek(0)
            raw = stream.read()
            stream.seek(0)
            header_after = stream.read(48)
        metadata = surface_metadata(raw)
        target = output / (str(metadata['surface_id']) + '.bin')
        target.write_bytes(raw)
        target.chmod(0o644)
        surfaces.append(dict(source=str(source), path=str(target),
            captured_unix=time.time(), header_before=header_before.hex(),
            header_after=header_after.hex(),
            stable_header=header_before == raw[:48] == header_after and metadata['locked'] == 0,
            **metadata))
    assert identity(before['pid'])['birth'] == before['birth']
    result = dict(phase=phase, allocator=row, before=before,
                  finished_unix=time.time(), surfaces=surfaces)
    save(output / 'capture.json', result)
    print(json.dumps(result, indent=2), flush=True)
    return result


class EventReader:
    """Read only complete new observer records, including split writes."""
    def __init__(self, path):
        self.path, self.position, self.pending = Path(path), 0, b''

    def read(self):
        if not self.path.exists():
            return []
        with self.path.open('rb') as stream:
            stream.seek(self.position)
            raw = stream.read()
            self.position = stream.tell()
        lines = (self.pending + raw).split(b'\n')
        self.pending = lines.pop()
        prefix = b'XSIM_REGISTRATION_EVENT '
        return [json.loads(line[len(prefix):]) for line in lines if line.startswith(prefix)]


class PassiveLines:
    """Scan bounded chunks without losing split lines or rereading old bytes."""
    def __init__(self, path):
        self.path, self.position, self.pending = Path(path), 0, b''

    def read(self):
        if not self.path.exists():
            return []
        with self.path.open('rb') as stream:
            stream.seek(self.position)
            raw = stream.read(8 * 1024 * 1024)
            self.position = stream.tell()
        lines = (self.pending + raw).split(b'\n')
        self.pending = lines.pop()
        return lines


def passive_reason(source, line):
    if source == 'server' and any(token in line for token in (
            b'XSIM_SEMAPHORE_WAIT_RESULT_V90', b'duct-tape panic', b'semaphore_block')):
        return 'server-semaphore-diagnostic'
    if source == 'springboard' and b'[SystemShell] checkIn(first): complete' in line:
        return 'springboard-checkin-complete'
    if source == 'springboard' and b'Milestone reached: FBSServiceMilestoneDataMigrationCompleted' in line:
        return 'springboard-migration-complete'
    return None


def passive_identities(root, seen, proc=Path('/proc')):
    """Authenticate new original image mappings without stopping their threads."""
    suffixes = ('/System/Library/CoreServices/SpringBoard.app/SpringBoard',
                '/usr/libexec/backboardd', '/usr/libexec/lsd',
                '/usr/libexec/runningboardd', '/usr/libexec/xpcproxy_sim',
                '/Applications/Preferences.app/Preferences',
                '/Applications/Spotlight.app/Spotlight')
    for process in proc.iterdir():
        if not process.name.isdigit():
            continue
        try:
            stat = (process / 'stat').read_text().rsplit(')', 1)[1].split()
            key = (process.name, stat[19])
            maps = (process / 'maps').read_text()
            paths = {line.split(maxsplit=5)[5] for line in maps.splitlines()
                     if len(line.split(maxsplit=5)) == 6 and
                     'x' in line.split()[1] and
                     line.split(maxsplit=5)[5].endswith(suffixes)}
            if not paths:
                continue
            receipt = Path(root) / ('original-' + '-'.join(key) + '.json')
            if key in seen and receipt.exists():
                previous = json.loads(receipt.read_text())
                if set(previous['images']) == paths:
                    continue
                # exec preserves PID and birth time while replacing its image.
                history = Path(root) / 'identity-history'
                history.mkdir(exist_ok=True)
                (history / (receipt.stem + '-' + str(previous['unix_time']) + '.json')).write_bytes(receipt.read_bytes())
            images = {path: digest(process / 'root' / path.lstrip('/')) for path in paths}
            # Retain the exact lifetime and mapping before accepting the hashes.
            assert (process / 'stat').read_text().rsplit(')', 1)[1].split()[19] == key[1]
            save(receipt,
                 dict(pid=int(key[0]), start_ticks=key[1], maps=maps,
                      argv_hex=(process / 'cmdline').read_bytes().hex(),
                      images=images, unix_time=time.time()))
            seen.add(key)
        except (FileNotFoundError, ProcessLookupError):
            continue


def passive_observe(root=ROOT, prefix=PREFIX, seconds=10800):
    """Read existing logs only; never attach, signal, or inject into originals."""
    if os.environ.get('XSIM_DISPLAY_KEEP_SERVING') == '1':
        from tools.run_display_keepserving import observe
        return observe(root, prefix)
    root, prefix = Path(root), Path(prefix)
    readers = dict(server=PassiveLines(prefix / 'private/var/log/dserver.log'),
        springboard=PassiveLines(root / 'ui-logs/com.apple.SpringBoard.stderr.log'))
    start = time.monotonic()
    seen, last_census = set(), -10
    (root / 'observer-ready').touch()
    reason = None
    migration_at = None
    while not (root / 'observer-stop').exists():
        free = shutil.disk_usage(root).free
        for source, reader in readers.items():
            for line in reader.read():
                found = passive_reason(source, line)
                if found:
                    with (root / 'passive-matches.jsonl').open('a') as stream:
                        stream.write(json.dumps(dict(source=source, reason=found,
                            line=line.decode(errors='replace'), unix_time=time.time())) + '\n')
                    if found == 'springboard-migration-complete':
                        if migration_at is None:
                            migration_at = time.monotonic()
                    elif found != 'springboard-checkin-complete':
                        reason = found
        elapsed = time.monotonic() - start
        if elapsed - last_census >= 10:
            passive_identities(root, seen)
            last_census = elapsed
            reason = reason or passive_exit_reason(root)
        if migration_at is not None and time.monotonic() - migration_at >= 3600:
            reason = reason or 'migration-followup-complete'
        if free < 60 * 1024 ** 3:
            reason = reason or 'disk-floor-reserve'
        if elapsed >= seconds:
            reason = reason or 'observation-deadline'
        # The qualified lifecycle owns shutdown, including all host services.
        save(root / 'passive-progress.json', dict(elapsed_seconds=elapsed,
            unix_time=time.time(), free_bytes=free, reason=reason,
            migration_seen=migration_at is not None,
            positions={key: r.position for key, r in readers.items()}))
        if reason:
            (root / 'finish').touch()
            break
        time.sleep(1)


def passive_exit_reason(root, proc=Path('/proc')):
    """Detect an authenticated server or SpringBoard lifetime ending."""
    root = Path(root)
    audit = root / 'candidate-installed.stdout'
    if audit.exists():
        for row in json.loads(audit.read_text()).get('server', []):
            try:
                stat = (proc / str(row['pid']) / 'stat').read_text().rsplit(')', 1)[1].split()
                if stat[0] == 'Z' or stat[19] != str(row['starttime']):
                    return 'server-exited'
            except FileNotFoundError:
                return 'server-exited'
    for receipt in root.glob('original-*.json'):
        row = json.loads(receipt.read_text())
        if not any(p.endswith('/SpringBoard.app/SpringBoard') for p in row['images']):
            continue
        try:
            stat = (proc / str(row['pid']) / 'stat').read_text().rsplit(')', 1)[1].split()
            if stat[0] == 'Z' or stat[19] != str(row['start_ticks']):
                return 'springboard-exited'
        except FileNotFoundError:
            return 'springboard-exited'
    return None


def execute_passive():
    select_lifecycle()
    recorded = lifecycle.command
    fast_shutdown = os.environ.get('XSIM_FAST_SHUTDOWN') == '1'

    def command(label, argv, timeout=120, check=True):
        if 'darling' in argv and not fast_shutdown:
            recorded(label + '-disk-floor', ['python3', lifecycle.REPO / 'tools/disk_floor.py'])
        return recorded(label, argv, timeout, check)

    lifecycle.command = command
    started, failure = time.time(), None
    def interrupted(signum, frame):
        raise SystemExit(128 + signum)
    for signum in (signal.SIGTERM, signal.SIGINT, signal.SIGHUP):
        signal.signal(signum, interrupted)
    try:
        lifecycle.execute(observer_command=['python3', '-B', str(Path(__file__).resolve()), 'passive-observe'])
    except BaseException as error:
        failure = repr(error)
        raise
    finally:
        save(ROOT / 'passive-lifecycle.json', dict(command=[sys.executable, *sys.argv],
            environment=dict(XSIM_RENDER_OUTPUT=str(ROOT), XSIM_RENDER_PREFIX=str(PREFIX)),
            exit_code=0 if failure is None else 1, error=failure,
            started_unix=started, finished_unix=time.time(),
            elapsed_seconds=time.time() - started))


def monitor(stop, root=ROOT, seconds=310):
    """Retain the actual commit window without treating a quiet stream as success."""
    root = Path(root)
    readers = {role: EventReader(root / ('observe-' + role) / 'stdout')
               for role in ('springboard', 'backboardd')}
    first_commit = first_sweep = checkin = None
    baseline = False
    counts, after_counts, tick_seconds = {}, {}, {}
    errors = []
    while not stop.wait(.5):
        if not baseline:
            # Capture while SpringBoard still awaits its original migration
            # check-in; names must come from the allocator's actual mappings.
            try:
                from tools.run_display_host_services import receiver_inventory
                allocators = [r for r in receiver_inventory() if r['image'].endswith('/iosurface-remote-server')]
                if len(allocators) == 1 and allocators[0]['maps'].count('/dev/shm/xsim-iosurface-') >= 3:
                    baseline = True
                    capture_surfaces('baseline', root)
            except (OSError, ValueError, AssertionError) as error:
                errors.append(dict(phase='baseline', unix_time=time.time(), error=repr(error)))
        for role, reader in readers.items():
            for event in reader.read():
                name = role + ':' + event['kind']
                counts[name] = counts.get(name, 0) + 1
                if role == 'springboard' and event['kind'] == 'shell_checked':
                    checkin = event
                    save(root / 'shell-checkin.json', event)
                if role == 'springboard' and event['kind'] == 'ca_commit' and first_sweep is None:
                    first_sweep = event
                    save(root / 'first-context-sweep.json', event)
                    try:
                        capture_surfaces('context-sweep-entry', root)
                    except (OSError, ValueError, AssertionError) as error:
                        errors.append(dict(phase='context-sweep-entry', error=repr(error)))
                if (role == 'springboard' and event['kind'] == 'client_sent' and
                        event.get('result') == 0 and first_commit is None and
                        checkin is not None and checkin.get('status') == 2):
                    first_commit = event
                    save(root / 'first-commit.json', event)
                if first_commit is not None and event['unix_time'] >= first_commit['unix_time']:
                    after_counts[name] = after_counts.get(name, 0) + 1
                    if role == 'backboardd' and event['kind'] == 'update_tick':
                        second = int(event['unix_time'] - first_commit['unix_time'])
                        tick_seconds[second] = tick_seconds.get(second, 0) + 1
        elapsed = time.time() - first_commit['unix_time'] if first_commit else None
        summary = dict(status='observing', first_commit=first_commit, first_context_sweep=first_sweep,
            shell_checkin=checkin, elapsed_after_commit=elapsed,
            minimum_seconds=seconds, total_counts=counts, after_commit_counts=after_counts,
            update_ticks_by_second=tick_seconds, errors=errors, unix_time=time.time())
        save(root / 'observation-progress.json', summary)
        if elapsed is not None and elapsed >= seconds:
            try:
                capture_surfaces('after-window', root)
            except (OSError, ValueError, AssertionError) as error:
                errors.append(dict(phase='after-window', error=repr(error)))
            summary.update(finished_unix=time.time(), errors=errors,
                measured_ticks_per_second=after_counts.get('backboardd:update_tick', 0) / elapsed)
            save(root / 'post-commit-window.json', summary)
            (root / 'window-complete').touch()
            return


def finish_observation(root=ROOT):
    """Make an exited observer explicit, including inferior/cleanup failures."""
    root = Path(root)
    roles = {}
    for role in ('springboard', 'backboardd'):
        output = root / ('observe-' + role)
        result = None
        if (output / 'stdout').exists():
            with (output / 'stdout').open() as stream:
                for line in stream:
                    if line.startswith('XSIM_REGISTRATION_RESULT '):
                        result = json.loads(line.split(' ', 1)[1])
        control = json.loads((output / 'result.json').read_text()) if (output / 'result.json').exists() else {}
        roles[role] = dict(control=control, result=None if result is None else {
            key: result[key] for key in ('pid', 'start_ticks', 'outcome', 'error',
                'cleanup_error', 'process_exit', 'detach', 'elapsed_seconds') if key in result})
    progress = json.loads((root / 'observation-progress.json').read_text()) if (root / 'observation-progress.json').exists() else {}
    ended = dict(status='ended', recorded_unix=time.time(), roles=roles,
        window_complete=(root / 'window-complete').exists(),
        first_commit=progress.get('first_commit'), last_progress=progress)
    save(root / 'observation-ended.json', ended)
    return ended


def observe(backboard_only=False):
    select_lifecycle()
    stopped = threading.Event()
    watcher = threading.Thread(target=monitor, args=(stopped,), daemon=True)
    watcher.start()
    try:
        roles = [
            ('springboard', 'System/Library/CoreServices/SpringBoard.app/SpringBoard'),
            ('backboardd', 'usr/libexec/backboardd')]
        lifecycle.observe(configuration_factory=configuration,
            role_pairs=roles[1:] if backboard_only else roles, add_mapped_images=False)
    finally:
        stopped.set()
        watcher.join(timeout=30)
        if watcher.is_alive():
            raise RuntimeError('surface-window monitor did not finish')
        finish_observation()


def execute():
    select_lifecycle()
    recorded = lifecycle.command

    def command(label, argv, timeout=120, check=True):
        if 'darling' in argv:
            recorded(label + '-disk-floor', ['python3', lifecycle.REPO / 'tools/disk_floor.py'])
        return recorded(label, argv, timeout, check)

    lifecycle.command = command
    lifecycle.execute(observer_command=['python3', '-B', str(Path(__file__).resolve()), 'observe'])


if __name__ == '__main__':
    if len(sys.argv) > 1 and sys.argv[1] == 'observe-backboardd':
        observe(backboard_only=True)
        sys.exit(0)
    if sys.argv[1] == 'prepare':
        prepare()
    elif sys.argv[1] == 'surfaces':
        capture_surfaces(sys.argv[2])
    elif sys.argv[1] == 'observe':
        observe()
    elif sys.argv[1] == 'execute':
        execute()
    elif sys.argv[1] == 'execute-passive':
        execute_passive()
    elif sys.argv[1] == 'passive-observe':
        passive_observe()
    else:
        raise SystemExit('capture configuration is not yet qualified')
