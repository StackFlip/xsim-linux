"""Read-only, prearmed main-image authentication; library presence is insufficient."""

from dataclasses import dataclass
import hashlib
import json
import os
from pathlib import Path
import struct
import threading
import time
from run_display_owned_server import identity


def digest_file(path):
    with Path(path).open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


@dataclass(frozen=True)
class MainSpec:
    path: str
    sha256: str
    uuid: str
    argv0: tuple[str, ...]
    loader_sha256: str
    file_offset: int = 16384
    require_readonly_mount: bool = True


def mapped_main_spec(pid, spec):
    """Allow rewritten argv only with the canonical executable slice mapping.

    authenticate still proves the mapped FD, image hash, live header and loader.
    """
    from dataclasses import replace
    root = Path('/proc')/str(pid)
    canonical = Path(spec.path).resolve()
    matches = []
    for line in (root/'maps').read_text().splitlines():
        fields = line.split(maxsplit=5)
        if len(fields) == 6 and 'x' in fields[1] and int(fields[2],16) == spec.file_offset:
            if Path(fields[5]).resolve() == canonical:
                matches.append(line)
    if len(matches) != 1:
        raise PendingMain('canonical main executable mapping absent or ambiguous')
    argv0 = os.fsdecode((root/'cmdline').read_bytes().split(b'\0')[0])
    return replace(spec, argv0=(argv0,))


class PendingMain(Exception):
    pass


def authenticate(pid, spec, expected_birth=None):
    before = identity(pid)
    if expected_birth is not None and before['birth'] != expected_birth:
        raise ValueError('birth mismatch')
    if before['state'] == 'Z':
        raise PendingMain('already dead')
    root = Path('/proc') / str(pid)
    argv = (root / 'cmdline').read_bytes().split(b'\0')
    if not argv or os.fsdecode(argv[0]) not in spec.argv0:
        raise ValueError('main argv is not authenticated; library-only matches are refused')
    maps = (root / 'maps').read_text()
    selected = []
    canonical = Path(spec.path).resolve()
    for line in maps.splitlines():
        row = line.split(maxsplit=5)
        if len(row) == 6 and 'x' in row[1] and int(row[2], 16) == spec.file_offset:
            try:
                if Path(row[5]).resolve() == canonical:
                    selected.append((line, row))
            except OSError:
                pass
    if len(selected) != 1:
        raise PendingMain('exact main text mapping not established')
    line, row = selected[0]
    address = int(row[0].split('-')[0], 16)
    with (root / 'map_files' / row[0]).open('rb') as mapped, canonical.open('rb') as original:
        ms, fs = os.fstat(mapped.fileno()), os.fstat(original.fileno())
        if (ms.st_dev, ms.st_ino, ms.st_size) != (fs.st_dev, fs.st_ino, fs.st_size):
            raise ValueError('mapped/canonical FD identity mismatch')
        image = mapped.read()
        if hashlib.sha256(image).hexdigest() != spec.sha256 or hashlib.file_digest(original, 'sha256').hexdigest() != spec.sha256:
            raise ValueError('main image hash mismatch')
        header = image[spec.file_offset:spec.file_offset + 32]
        if len(header) != 32 or struct.unpack_from('<I', header)[0] != 0xfeedfacf:
            raise ValueError('unexpected main Mach-O header')
        ncmds, sizeofcmds = struct.unpack_from('<II', header, 16)
        if ncmds > 4096 or sizeofcmds > 1024 * 1024:
            raise ValueError('unbounded main load commands')
        wanted = image[spec.file_offset:spec.file_offset + 32 + sizeofcmds]
        fd = os.open(root / 'mem', os.O_RDONLY)
        try:
            live = os.pread(fd, len(wanted), address)
        finally:
            os.close(fd)
        if live != wanted:
            raise ValueError('live main header/load commands differ')
        at, actual_uuid = 32, None
        for _ in range(ncmds):
            cmd, size = struct.unpack_from('<II', live, at)
            if size < 8 or at + size > len(live):
                raise ValueError('invalid live load command')
            if cmd == 0x1b:
                if size != 24:
                    raise ValueError('invalid UUID command')
                actual_uuid = live[at + 8:at + 24].hex()
            at += size
        if actual_uuid != spec.uuid:
            raise ValueError('main UUID mismatch')
    loader = digest_file(root / 'exe')
    if loader != spec.loader_sha256:
        raise ValueError('loader hash mismatch')
    tasks, tracers = {}, {}
    for task in (root / 'task').iterdir():
        try:
            tasks[task.name] = (task / 'stat').read_text().rsplit(')', 1)[1].split()[19]
            tracers[task.name] = int(next(x.split()[1] for x in (task / 'status').read_text().splitlines() if x.startswith('TracerPid:')))
        except (FileNotFoundError, ProcessLookupError):
            tasks.pop(task.name, None)
            tracers.pop(task.name, None)
    if str(pid) not in tasks or tasks[str(pid)] != before['birth'] or any(tracers.values()):
        raise ValueError('main task birth or tracer check failed')
    mountinfo = (root / 'mountinfo').read_text()
    if spec.require_readonly_mount:
        mounts = [x.split() for x in mountinfo.splitlines() if canonical.is_relative_to(Path(x.split()[4]))]
        mount = max(mounts, key=lambda x: len(x[4]))
        if 'ro' not in mount[5].split(','):
            raise ValueError('original main filesystem is not read-only')
    after = identity(pid)
    if (after['birth'], after['argv_hex']) != (before['birth'], before['argv_hex']):
        raise ValueError('process lifetime changed during authentication')
    return dict(pid=pid, birth=before['birth'], pid_namespace=os.readlink(root / 'ns/pid'),
                mount_namespace=os.readlink(root / 'ns/mnt'), argv_hex=before['argv_hex'],
                main_path=str(canonical), main_sha256=spec.sha256, main_uuid=actual_uuid,
                main_mapping=line, main_device=ms.st_dev, main_inode=ms.st_ino,
                main_file_size=ms.st_size, main_offset=spec.file_offset,
                main_mapping_size=int(row[0].split('-')[1], 16) - address,
                main_header=address, live_bytes_sha256=hashlib.sha256(live).hexdigest(),
                loader_sha256=loader, task_births=tasks, task_tracers=tracers,
                observed_unix=time.time(), observed_monotonic=time.monotonic(),
                opaque_darwin_task=None, epoch=None, audit_pid=None, audit_version=None)


class PassiveCapture:
    def __init__(self, spec, output, interval=.005):
        self.spec, self.output, self.interval = spec, Path(output), interval
        self.output.mkdir(parents=True, exist_ok=False)
        self.ready, self.stop = threading.Event(), threading.Event()
        self.records, self.errors, self.gone, self.events = {}, [], {}, []
        self.armed_unix = None
        self.thread = threading.Thread(target=self._run, name='passive-main-auth')

    def arm(self):
        self.thread.start()
        if not self.ready.wait(2):
            raise RuntimeError('passive capture did not arm before load')

    def _save(self):
        p = self.output / 'capture.json'
        temp = p.with_suffix('.tmp')
        temp.write_text(json.dumps(dict(armed_unix=self.armed_unix,
                                        records=list(self.records.values()),
                                        errors=self.errors, gone=list(self.gone.values()),
                                        events=self.events), indent=2) + '\n')
        temp.replace(p)

    def _run(self):
        self.armed_unix = time.time()
        self.events.append(dict(kind='armed-before-load', unix_time=self.armed_unix))
        self.ready.set()
        while not self.stop.is_set():
            live = set()
            for p in Path('/proc').iterdir():
                if not p.name.isdigit():
                    continue
                try:
                    row = identity(int(p.name))
                    key = (row['pid'], row['birth'])
                    live.add(key)
                    argv = bytes.fromhex(row['argv_hex']).split(b'\0')
                    if not argv or os.fsdecode(argv[0]) not in self.spec.argv0 or key in self.records:
                        continue
                    record = authenticate(row['pid'], self.spec, row['birth'])
                    self.records[key] = record
                except PendingMain:
                    pass
                except (FileNotFoundError, ProcessLookupError):
                    pass
                except Exception as error:
                    self.errors.append(dict(pid=int(p.name), error=repr(error), unix_time=time.time()))
            for key in set(self.records) - live - set(self.gone):
                self.gone[key] = dict(pid=key[0], birth=key[1], unix_time=time.time(),
                                     missing_evidence_is_not_reconstructed=True)
            self._save()
            self.stop.wait(self.interval)
        self._save()

    def revalidate(self, snapshot):
        # Cached or post-disappearance evidence cannot establish a completed call.
        return authenticate(snapshot['pid'], self.spec, snapshot['birth'])

    def finish(self):
        self.stop.set()
        self.thread.join(2)
        if self.thread.is_alive():
            raise RuntimeError('passive reader did not finish')
        self._save()

"""Reusable finite-controller preparation. No runtime entry point or release is supplied."""
from dataclasses import dataclass
import json
from pathlib import Path
import time
from run_display_owned_server import OwnedTree, Command, enable_subreaper

REQUIRED_OPS = frozenset((0, 11, 5))
JOBS = ('com.apple.notifyd', 'com.apple.cfprefsd.xpc.daemon',
        'com.apple.cfprefsd.xpc.daemon.system', 'com.apple.containermanagerd.system',
        'com.apple.containermanagerd', 'com.apple.lsd')


def no_rendezvous_plan(prefix, parent_job):
    """Frozen r53's finite load/unload route; no UI endpoint lookup or credentials rewrite."""
    if not prefix.startswith('/mnt/DATA/xsim-linux-cache/display-'):
        raise ValueError('display-owned prefix required')
    if not parent_job.startswith('/Volumes/SystemRoot/mnt/DATA/xsim-linux-cache/'):
        raise ValueError('explicit staged parent job required')
    base = ('env', 'DPREFIX=' + prefix, 'darling', 'shell', '/bin/launchctl')
    return dict(strategy='r53-finite-no-rendezvous', jobs=list(JOBS),
                load=list(base + ('load', parent_job)),
                unload=list(base + ('unload', parent_job)), register=None, unregister=None,
                numeric_parent_wrapper_unchanged=True, original_job_semantics_required=True,
                original_load_authorized=False, preparation_only=True)


class WitnessLedger:
    """Require exact, completed, authenticated original requests before cleanup.

    Backend adapters must supply actual task/epoch/audit/FD witnesses. A missing
    opaque task, request, byte result, or same-lifetime association remains missing.
    This layer compares observations; it never supplies kernel answers.
    """
    def __init__(self, expected_status, expected_identity, expected_cdhash):
        self.expected = {0: expected_status, 11: expected_identity, 5: expected_cdhash}
        self.observation_unix = None
        self.binding = None
        self.requests = {}
        self.results = {}
        self.rejections = []
        self.cleanup_unix = None
        self.last_completion = None

    def begin_observation(self, when=None):
        if self.observation_unix is not None:
            raise ValueError('observation window already armed')
        self.observation_unix = time.time() if when is None else when

    def bind(self, main, backend):
        if (self.observation_unix is None
                or not self.observation_unix <= main.get('observed_unix', 0) <= time.time()
                or not self.observation_unix <= backend.get('observed_unix', 0) <= time.time()):
            self.rejections.append('main/backend binding outside fresh observation window')
            return False
        required = ('pid', 'birth', 'pid_namespace', 'process', 'task', 'epoch',
                    'audit_pid', 'audit_version', 'fd_device', 'fd_inode', 'file_size',
                    'offset', 'header', 'task_evidence', 'observed_unix')
        if any(backend.get(k) is None for k in required) or not backend.get('task_evidence'):
            self.rejections.append('missing explicit backend identity/task evidence')
            return False
        pairs = (('pid', 'pid'), ('birth', 'birth'), ('pid_namespace', 'pid_namespace'),
                 ('fd_device', 'main_device'), ('fd_inode', 'main_inode'),
                 ('file_size', 'main_file_size'), ('offset', 'main_offset'),
                 ('header', 'main_header'))
        if any(backend[a] != main[b] for a, b in pairs):
            self.rejections.append('backend/main lifetime or FD mismatch')
            return False
        if backend.get('binding_error') != 0 or backend.get('caller_current_error') != 0 or backend.get('loader_error') != 0:
            self.rejections.append('backend binding/current-loader guards not proven')
            return False
        if not backend.get('proof') or not main.get('live_bytes_sha256') or not main.get('main_uuid'):
            self.rejections.append('raw main/backend proof missing')
            return False
        self.binding = dict(main=main, backend=backend)
        return True

    def request(self, row):
        if self.binding is None:
            self.rejections.append('request without complete main/task binding')
            return False
        b = self.binding['backend']
        keys = ('pid', 'birth', 'pid_namespace', 'process', 'task', 'epoch', 'audit_pid', 'audit_version')
        if any(row.get(k) != b[k] for k in keys) or row.get('op') not in REQUIRED_OPS or not row.get('proof'):
            self.rejections.append('request identity/operation/proof mismatch')
            return False
        identifier = row.get('request_id')
        if not identifier or identifier in self.requests or row.get('thread_birth') is None:
            self.rejections.append('request correlation or thread birth missing/duplicate')
            return False
        if (row.get('observed_unix', 0) < b['observed_unix'] or row.get('observed_unix', 0) > time.time()
                or self.cleanup_unix is not None
                or self.binding['main'].get('task_births', {}).get(str(row.get('thread'))) != row['thread_birth']):
            self.rejections.append('request outside bound observation')
            return False
        self.requests[identifier] = dict(row)
        return True

    def result(self, row, live_revalidate):
        req = self.requests.get(row.get('request_id'))
        if req is None:
            self.rejections.append('result has no matching original request')
            return False
        keys = ('pid', 'birth', 'pid_namespace', 'process', 'task', 'epoch', 'audit_pid', 'audit_version', 'op')
        if (any(row.get(k) != req.get(k) for k in keys)
                or row.get('thread_birth') != req['thread_birth'] or row.get('thread') != req.get('thread')):
            self.rejections.append('result thread lifetime mismatch')
            return False
        end = row.get('observed_unix', 0)
        if end > time.time() or end < req['observed_unix'] or self.cleanup_unix is not None and end >= self.cleanup_unix:
            self.rejections.append('result after cleanup or before request')
            return False
        if not row.get('proof') or row.get('return_code') != 0 or row.get('value') != self.expected[req['op']]:
            self.rejections.append('completed result bytes/status missing or unexpected')
            return False
        try:
            current = live_revalidate(self.binding['main'])
        except (OSError, ValueError) as error:
            self.rejections.append('main disappeared or authentication failed at result: ' + repr(error))
            return False
        keys = ('pid', 'birth', 'pid_namespace', 'main_device', 'main_inode',
                'main_sha256', 'main_uuid', 'live_bytes_sha256', 'loader_sha256')
        if (any(current.get(k) != self.binding['main'].get(k) for k in keys)
                or current.get('task_births', {}).get(str(req['thread'])) != req['thread_birth']):
            self.rejections.append('same-lifetime live main join failed')
            return False
        if req['op'] in self.results:
            self.rejections.append('duplicate completed operation')
            return False
        self.results[req['op']] = dict(request=req, result=row, live_main=current)
        self.last_completion = max(end, self.last_completion or end)
        return True

    def following(self, row, live_revalidate):
        if not self.complete or self.cleanup_unix is not None or not row or not row.get('proof'):
            return False
        b = self.binding['backend']
        keys = ('pid', 'birth', 'pid_namespace', 'process', 'task', 'epoch', 'audit_pid', 'audit_version')
        if any(row.get(k) != b[k] for k in keys):
            return False
        if not self.last_completion <= row.get('observed_unix', 0) <= time.time():
            return False
        try:
            current = live_revalidate(self.binding['main'])
        except (OSError, ValueError):
            return False
        return all(current.get(k) == self.binding['main'].get(k) for k in
                   ('pid', 'birth', 'pid_namespace', 'main_device', 'main_inode',
                    'main_sha256', 'main_uuid', 'live_bytes_sha256', 'loader_sha256'))

    @property
    def complete(self):
        return self.binding is not None and set(self.results) == REQUIRED_OPS

    def begin_cleanup(self, when=None):
        if self.cleanup_unix is None:
            self.cleanup_unix = time.time() if when is None else when

    def report(self):
        return dict(complete=self.complete, observation_unix=self.observation_unix, missing_ops=sorted(REQUIRED_OPS - set(self.results)),
                    binding=self.binding, requests=self.requests, results=self.results,
                    rejections=self.rejections, cleanup_unix=self.cleanup_unix)


@dataclass
class Plan:
    setup: tuple[Command, ...]
    load: Command
    unload: Command
    bound_seconds: float = 600
    register: Command | None = None
    unregister: Command | None = None
    synthetic: bool = False
    # The actual finite no-rendezvous plan cannot gain a host-registration stage.
    def __post_init__(self):
        if self.bound_seconds <= 0 or self.bound_seconds > 1800:
            raise ValueError('finite observation must be <=1800 seconds')
        if not self.synthetic and (self.register or self.unregister):
            raise ValueError('finite runtime plan uses the frozen no-rendezvous route')


class FiniteController:
    def __init__(self, plan, capture, ledger, collector, output,
                 server_alive=lambda: True, following_operation=lambda: None,
                 original_cleanup=lambda: None):
        self.plan, self.capture, self.ledger, self.collector = plan, capture, ledger, collector
        self.output = Path(output)
        self.output.mkdir(parents=True, exist_ok=False)
        self.tree = OwnedTree(self.output / 'helper-ownership', parent_guard=True)
        self.server_alive, self.following_operation = server_alive, following_operation
        self.original_cleanup = original_cleanup
        self.state = dict(phase='created', load_attempted=False, load_completed=False,
                          registration_attempted=False, registration_completed=False,
                          failure=None, helpers=[], cleanup_helpers=[], events=[])
        self.deadline = None
        self.stop_reason = None

    def event(self, kind, **data):
        self.state['events'].append(dict(kind=kind, unix_time=time.time(), **data))
        (self.output / 'controller.json').write_text(json.dumps(self.state, indent=2) + '\n')

    def should_stop(self):
        if self.capture.errors:
            self.stop_reason = 'authentication-failure'
        elif self.capture.gone:
            self.stop_reason = 'original-disappearance'
        elif not self.server_alive():
            self.stop_reason = 'server-failure'
        elif self.deadline is not None and time.monotonic() >= self.deadline:
            self.stop_reason = 'finite-deadline'
        return self.stop_reason is not None

    def helper(self, command, cleanup=False):
        if not cleanup and self.deadline is not None:
            remaining = self.deadline - time.monotonic()
            if remaining <= 0:
                raise RuntimeError('finite deadline before helper spawn')
            command = Command(command.name, command.argv, min(command.timeout, remaining), command.executable)
        result = self.tree.run(command, abort=None if cleanup else self.should_stop,
                               cleanup_phase=cleanup)
        self.state['cleanup_helpers' if cleanup else 'helpers'].append(result)
        self.event('cleanup-helper' if cleanup else 'helper', name=command.name,
                   primary_exit=result['primary_exit'], reason=result['reason'])
        return result

    def run(self):
        try:
            enable_subreaper()
            self.capture.arm()
            self.event('passive-armed', captured_unix=self.capture.armed_unix)
            for cmd in self.plan.setup:
                if not self.helper(cmd)['successful']:
                    raise RuntimeError('setup helper failure')
            if self.should_stop() or self.tree.stop_signal is not None:
                raise RuntimeError('pre-load authentication/server/parent guard failed')
            self.state['phase'] = 'load-attempted'
            self.state['load_attempted'] = True
            self.deadline = time.monotonic() + self.plan.bound_seconds
            self.ledger.begin_observation()
            self.event('before-load-spawn', observation_unix=self.ledger.observation_unix)
            if not self.helper(self.plan.load)['successful']:
                raise RuntimeError('load helper failure')
            self.state['load_completed'] = True
            self.state['phase'] = 'loaded'
            if self.plan.register is not None:
                self.state['registration_attempted'] = True
                if not self.helper(self.plan.register)['successful']:
                    raise RuntimeError('synthetic registration rollback')
                self.state['registration_completed'] = True
            while not self.should_stop() and self.tree.stop_signal is None:
                self.collector(self.capture, self.ledger)
                if self.should_stop():
                    break
                following = self.following_operation()
                if self.ledger.following(following, self.capture.revalidate):
                    self.state['following_operation'] = following
                    self.stop_reason = 'completed-authenticated-original-requests-and-following-operation'
                    break
                time.sleep(.005)
            self.state['stop_reason'] = self.stop_reason or 'owner-parent-death-or-signal'
        except BaseException as error:
            self.state['failure'] = repr(error)
            self.state['stop_reason'] = self.stop_reason or 'helper-or-setup-failure'
        finally:
            self.ledger.begin_cleanup()
            self.state['observation_qualified'] = self.ledger.complete and self.state.get('following_operation') is not None
            self.state['phase'] = 'cleanup'
            self.event('cleanup-start')
            try:
                cleanup_commands = []
                if self.state['registration_attempted'] and self.plan.unregister is not None:
                    cleanup_commands.append(self.plan.unregister)
                if self.state['load_attempted']:
                    cleanup_commands.append(self.plan.unload)
                for command in cleanup_commands:
                    try:
                        if not self.helper(command, cleanup=True)['successful']:
                            self.state['failure'] = self.state['failure'] or command.name + ' failure'
                    except BaseException as error:
                        self.state['failure'] = self.state['failure'] or repr(error)
                        self.event('cleanup-helper-exception', name=command.name, error=repr(error))
                try:
                    self.original_cleanup()
                except BaseException as error:
                    self.state['failure'] = self.state['failure'] or repr(error)
                    self.event('original-cleanup-exception', error=repr(error))
            finally:
                self.tree.finish()
                self.capture.finish()
                self.state.update(phase='finished', ownership_echild=self.tree.echild,
                                  witnesses=self.ledger.report(), original_load_authorized=False,
                                  preparation_only=True)
                self.event('finished')
        return self.state



def executed_environment(pid):
    raw = (Path('/proc')/str(pid)/'environ').read_bytes()
    return dict(environment_hex=raw.hex(),
                environment=[entry.decode(errors='replace') for entry in raw.split(b'\0')])


def compare_executed_environment(request, process):
    """A serialized request is not evidence of the environment selected at exec."""
    args = request['command']
    requested = dict(entry.split('=', 1) for entry in args[args.index('--')+1:])
    actual = {}
    for entry in process['environment']:
        if '=' in entry:
            key, value = entry.split('=', 1)
            actual.setdefault(key, []).append(value)
    differences = {key: dict(requested=value, executed=actual.get(key, []))
                   for key, value in requested.items() if actual.get(key) != [value]}
    return dict(pid=process['pid'], birth=process['birth'], observed_unix=process['unix'],
                requested=requested, executed=actual, differences=differences,
                requested_environment_reached_exec=not differences,
                environment_hex=process['environment_hex'])


def caller_environment(source):
    result = dict(source)
    result['XSIM_RUNTIME_HOST_INIT'] = '0'
    return result

def finite_child_candidate(configuration, output, restore=False):
    """Reversible two-file delta in the display owner's live generated staging."""
    import base64, plistlib, stat
    configuration, output = Path(configuration), Path(output)
    receipt = output / 'staging-baseline.json'
    names = ('launchd_bootstrap.plist', 'manifest.json')
    if restore:
        saved = json.loads(receipt.read_text())
        for name, row in saved['files'].items():
            p = configuration / name
            p.write_bytes(base64.b64decode(row['bytes']))
            os.chown(p, row['uid'], row['gid']); os.chmod(p, row['mode'])
            assert digest_file(p) == row['sha256']
            os.utime(p, ns=(row['atime_ns'], row['mtime_ns']))
            st = p.stat()
            assert (stat.S_IMODE(st.st_mode), st.st_uid, st.st_gid) == (row['mode'], row['uid'], row['gid'])
        (output / 'staging-restored.json').write_text(json.dumps(saved, indent=2))
        return
    assert not receipt.exists()
    files = {}
    for name in names:
        p = configuration / name
        assert p.is_file() and not p.is_symlink() and p.stat().st_nlink == 1
        st = p.stat(); data = p.read_bytes()
        files[name] = dict(bytes=base64.b64encode(data).decode(), sha256=hashlib.sha256(data).hexdigest(),
                           uid=st.st_uid, gid=st.st_gid, mode=stat.S_IMODE(st.st_mode),
                           atime_ns=st.st_atime_ns, mtime_ns=st.st_mtime_ns)
    manifest = json.loads((configuration / 'manifest.json').read_text())
    hashes = {n:digest_file(configuration/n) for n in manifest['generated_files']}
    assert json.loads((configuration/'environment.json').read_text())['XSIM_RUNTIME_HOST_INIT'] == '1'
    for name in JOBS:
        assert plistlib.loads((configuration/'jobs'/(name+'.plist')).read_bytes())['EnvironmentVariables']['XSIM_RUNTIME_HOST_INIT'] == '1'
    raw = (configuration/names[0]).read_bytes(); parsed = plistlib.loads(raw)
    assert parsed['Bootstrap']['Child'].pop('XSIM_RUNTIME_HOST_INIT') == '1'
    candidate = plistlib.dumps(parsed, sort_keys=False)
    # Refuse serialization changes beyond the demonstrated two XML lines.
    marker = b'\t\t\t<key>XSIM_RUNTIME_HOST_INIT</key>\n\t\t\t<string>1</string>\n'
    assert candidate == raw.replace(marker, b'', 1)
    receipt.write_text(json.dumps(dict(files=files, generated_hashes=hashes), indent=2))
    old = manifest['generated_files'][names[0]]
    new = hashlib.sha256(candidate).hexdigest()
    manifest_raw = (configuration/names[1]).read_bytes()
    assert manifest_raw.count(old.encode()) == 1
    try:
        (configuration/names[0]).write_bytes(candidate)
        (configuration/names[1]).write_bytes(manifest_raw.replace(old.encode(), new.encode()))
        after = {n:digest_file(configuration/n) for n in hashes}
        assert [n for n in hashes if hashes[n] != after[n]] == [names[0]]
        (output/'staging-candidate.json').write_text(json.dumps(dict(
            generated_hashes=after, files={n:dict(sha256=digest_file(configuration/n),
            bytes=base64.b64encode((configuration/n).read_bytes()).decode(),
            mode=stat.S_IMODE((configuration/n).stat().st_mode),uid=(configuration/n).stat().st_uid,
            gid=(configuration/n).stat().st_gid) for n in names}), indent=2))
    except BaseException:
        finite_child_candidate(configuration, output, restore=True)
        raise


def installation_job_transaction(configuration, output, runtime, restore=False):
    """Add only an authored installd launch adapter; restore exact config bytes."""
    import base64, plistlib, stat
    configuration, output, runtime = map(Path, (configuration, output, runtime))
    receipt=output/'installation-staging-baseline.json'
    jobpath=configuration/'jobs/com.apple.mobile.installd.plist'
    manifestpath=configuration/'manifest.json'
    if restore:
        saved=json.loads(receipt.read_text())
        manifestpath.write_bytes(base64.b64decode(saved['manifest']))
        os.chmod(manifestpath,saved['mode'])
        os.utime(manifestpath,ns=(saved['atime_ns'],saved['mtime_ns']))
        jobpath.unlink(missing_ok=True)
        assert digest_file(manifestpath)==saved['sha256']
        (output/'installation-staging-restored.json').write_text(json.dumps(dict(passed=True,sha256=saved['sha256'])))
        return
    assert not receipt.exists() and not jobpath.exists()
    manifest=json.loads(manifestpath.read_text())
    actual_hashes={name:digest_file(configuration/name) for name in manifest['generated_files']}
    relative='System/Library/LaunchDaemons/com.apple.mobile.installd.plist'
    original=runtime/relative; executable=runtime/'usr/libexec/installd'
    assert digest_file(original)=='6374160cb044d37dea7d2f2b1bdba740a9f1ae0bd8b497d92cb0a1fc70ce24ab'
    assert digest_file(executable)=='44d3f25b6baef29a2de381a36d1dde6781c4d4752aa694e68b8d5736a369863c'
    source=plistlib.loads(original.read_bytes())
    # Reconstruct the launch adapter from unchanged semantic fields and the
    # already owned environment. This file is never an Apple runtime input.
    job=dict(source)
    template=plistlib.loads((configuration/'jobs/com.apple.lsd.plist').read_bytes())
    job['ProgramArguments']=[manifest['darwin_runtime_root']+'/usr/libexec/installd']
    job['RootedSimulatorPath']=True
    job['EnvironmentVariables']=dict(template['EnvironmentVariables'],XSIM_RUNTIME_HOST_INIT='0')
    st=manifestpath.stat();raw=manifestpath.read_bytes()
    saved=dict(manifest=base64.b64encode(raw).decode(),sha256=digest_file(manifestpath),
        mode=stat.S_IMODE(st.st_mode),atime_ns=st.st_atime_ns,mtime_ns=st.st_mtime_ns,
        originals={str(p):dict(sha256=digest_file(p),mode=stat.S_IMODE(p.stat().st_mode)) for p in (original,executable)},
        generated_files=actual_hashes,declared_generated_files=dict(manifest['generated_files']))
    receipt.write_text(json.dumps(saved,indent=2))
    try:
        jobpath.write_bytes(plistlib.dumps(job,sort_keys=False))
        manifest['generated_files']['jobs/'+jobpath.name]=digest_file(jobpath)
        manifest['source_files'].append(dict(runtime_path=relative,sha256=digest_file(original),label=source['Label']))
        manifestpath.write_text(json.dumps(manifest,indent=2)+'\n')
        (output/'installation-staging-candidate.json').write_text(json.dumps(dict(job=job,originals=saved['originals'],generated_files=manifest['generated_files']),indent=2))
    except BaseException:
        installation_job_transaction(configuration,output,runtime,restore=True)
        raise


def notifyd_selector_transaction(configuration, output, restore=False, service="notifyd"):
    if service not in ("notifyd", "lsd", "containermanagerd.system"): raise ValueError("unsupported selector comparison")
    """Compare only one generated service initializer selector, preserving other jobs."""
    import base64
    configuration, output = Path(configuration), Path(output)
    receipt = output/(service+'-staging-baseline.json')
    names = ('jobs/com.apple.'+service+'.plist', 'manifest.json')
    if restore:
        saved=json.loads(receipt.read_text())
        for name,row in saved['files'].items():
            p=configuration/name
            p.write_bytes(base64.b64decode(row['bytes']))
            os.chown(p,row['uid'],row['gid']);os.chmod(p,row['mode'])
            assert digest_file(p)==row['sha256']
            os.utime(p,ns=(row['atime_ns'],row['mtime_ns']))
        (output/(service+'-staging-restored.json')).write_text(json.dumps(saved,indent=2))
        return
    assert not receipt.exists()
    manifest=json.loads((configuration/'manifest.json').read_text())
    hashes={n:digest_file(configuration/n) for n in manifest['generated_files']}
    files={}
    for name in names:
        p=configuration/name
        assert p.is_file() and not p.is_symlink() and p.stat().st_nlink==1
        st=p.stat();raw=p.read_bytes()
        files[name]=dict(bytes=base64.b64encode(raw).decode(),sha256=hashlib.sha256(raw).hexdigest(),
            uid=st.st_uid,gid=st.st_gid,mode=st.st_mode&0o7777,atime_ns=st.st_atime_ns,mtime_ns=st.st_mtime_ns)
    raw=base64.b64decode(files[names[0]]['bytes'])
    if service == 'containermanagerd.system':
        import plistlib
        job=plistlib.loads(raw)
        assert job['Label']=='com.apple.containermanagerd.system'
        assert Path(job['ProgramArguments'][0]).name=='containermanagerd_system'
        assert job['MachServices']['com.apple.containermanagerd.system'] is True
    marker=b'\t\t<key>XSIM_RUNTIME_HOST_INIT</key>\n\t\t<string>1</string>'
    assert raw.count(marker)==1
    new=raw.replace(marker,marker.replace(b'<string>1',b'<string>0'))
    old_hash=files[names[0]]['sha256'];new_hash=hashlib.sha256(new).hexdigest()
    assert hashes[names[0]]==old_hash
    manifest_old=manifest['generated_files'][names[0]]
    manifest_raw=base64.b64decode(files[names[1]]['bytes']);assert manifest_raw.count(manifest_old.encode())==1
    receipt.write_text(json.dumps(dict(files=files,generated_hashes=hashes),indent=2))
    try:
        (configuration/names[0]).write_bytes(new)
        (configuration/names[1]).write_bytes(manifest_raw.replace(manifest_old.encode(),new_hash.encode()))
        after={n:digest_file(configuration/n) for n in hashes}
        assert [n for n in hashes if hashes[n]!=after[n]]==[names[0]]
        (output/(service+'-staging-candidate.json')).write_text(json.dumps(dict(generated_hashes=after,old_sha256=old_hash,new_sha256=new_hash,prior_manifest_sha256=manifest_old),indent=2))
    except BaseException:
        notifyd_selector_transaction(configuration,output,restore=True,service=service)
        raise


def memory_warning_transaction(data, output, restore=False):
    """Create only CoreSimulator's warning producer; retain existing entries exactly."""
    import stat
    data, output = Path(data), Path(output)
    receipt = output/'memory-staging.json'
    paths = [data, data/'var', data/'var/run', data/'var/run/memory_warning_simulation']
    if restore:
        state = json.loads(receipt.read_text())
        assert state['data'] == str(data)
        preserved={}; already_absent=[]
        for name in reversed(state['created']):
            path = Path(name)
            if not path.exists() and not path.is_symlink():
                already_absent.append(name)
                continue
            row = state['created'][name]
            st = path.lstat()
            assert (st.st_dev, st.st_ino) == (row['dev'], row['ino'])
            if stat.S_ISDIR(st.st_mode):
                if any(path.iterdir()):
                    destination=output/('memory-generated-'+path.name)
                    assert not destination.exists()
                    path.rename(destination)
                    preserved[name]=str(destination)
                else: path.rmdir()
            else:
                assert st.st_size == 0 and path.read_bytes() == b''
                path.unlink()
        for name, row in state['baseline'].items():
            path = Path(name); st = path.lstat()
            assert (st.st_dev, st.st_ino, st.st_mode, st.st_uid, st.st_gid) == tuple(row[k] for k in ('dev','ino','mode','uid','gid'))
            os.utime(path, ns=(row['atime_ns'],row['mtime_ns']), follow_symlinks=False)
        (output/'memory-restored.json').write_text(json.dumps(dict(restored=True, baseline=state['baseline'],preserved=preserved,already_absent=already_absent),indent=2))
        return
    assert not receipt.exists()
    state = dict(data=str(data),baseline={},created={})
    for path in paths:
        if path.is_symlink(): raise ValueError('symlink in producer path')
        try: st = path.lstat()
        except FileNotFoundError: continue
        assert stat.S_ISREG(st.st_mode) if path == paths[-1] else stat.S_ISDIR(st.st_mode)
        state['baseline'][str(path)] = dict(dev=st.st_dev,ino=st.st_ino,mode=st.st_mode,uid=st.st_uid,gid=st.st_gid,atime_ns=st.st_atime_ns,mtime_ns=st.st_mtime_ns)
    assert str(data) in state['baseline']
    receipt.write_text(json.dumps(state,indent=2))
    try:
        for path in paths[1:]:
            if str(path) in state['baseline']: continue
            if path == paths[-1]:
                fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o644)
                os.fchmod(fd,0o644);os.close(fd)
            else: path.mkdir()
            st=path.lstat();state['created'][str(path)]=dict(dev=st.st_dev,ino=st.st_ino,mode=st.st_mode,uid=st.st_uid,gid=st.st_gid,size=st.st_size)
            receipt.write_text(json.dumps(state,indent=2))
    except BaseException:
        memory_warning_transaction(data,output,restore=True)
        raise


class StartupFollowup:
    """Controller observation only; original operation deadlines are unchanged."""
    def __init__(self, seconds):
        self.seconds = seconds
        self.boundary = None

    def expired(self, records, now):
        if self.boundary is None and records:
            first = min(records, key=lambda row: row['observed_monotonic'])
            self.boundary = dict(pid=first['pid'], birth=first['birth'],
                                 observed_monotonic=first['observed_monotonic'],
                                 observed_unix=first['observed_unix'],
                                 kind='authenticated-executed-image',
                                 result_measured=False)
        return self.boundary is not None and now >= self.boundary['observed_monotonic'] + self.seconds


def prepare_ui_after_seeding(configuration, output, runtime):
    """Reuse original UI staging with the same seeded data through a local symlink."""
    from tools.prepare_simulator_bootstrap import prepare, regenerate_exception_logging
    configuration, output, runtime = map(Path, (configuration, output, runtime))
    manifest=json.loads((configuration/'manifest.json').read_text())
    env=json.loads((configuration/'environment.json').read_text())
    device=output/'ui-device';device.mkdir()
    (device/'data').symlink_to(Path(manifest['data_root']),target_is_directory=True)
    profile=Path(env['SIMULATOR_CAPABILITIES'].removeprefix('/Volumes/SystemRoot')).with_name('profile.plist')
    result=prepare(runtime,device,manifest['darwin_runtime_root'],manifest['prefix'],
        'xsim-display',manifest['device_udid'],'ui',env['SIMULATOR_HOST_HOME'],
        framebuffer_framework=env['SIMULATOR_FRAMEBUFFER_FRAMEWORK'],
        hid_system_manager=env['SIMULATOR_HID_SYSTEM_MANAGER'],device_type_profile=profile,
        device_name=env.get('SIMULATOR_DEVICE_NAME'),container_user='root',
        child_environment={k:env[k] for k in ('XSIM_RUNTIME_HOST_INIT','XSIM_IOSURFACE_HOST_BRIDGE','XSIM_CA_SOFTWARE_RENDERER') if k in env})
    logs=output/'ui-logs';logs.mkdir()
    result=regenerate_exception_logging(Path(result['configuration']),output/'ui-configuration',
        manifest['prefix'],'/Volumes/SystemRoot'+str(logs),log_all_jobs=True,mirror_os_log=True)
    (output/'ui-staging.json').write_text(json.dumps(dict(configuration=result,
        seeded_data=manifest['data_root'],resolved_data=str((device/'data').resolve())),indent=2))
    return output/'ui-configuration'


def completed_seeding(output):
    """Require the original selector, successful consumer and live authenticated lsd."""
    for path in (Path(output)/'lsd-observer').glob('*/gdb.stdout'):
        events=[json.loads(l.split(' ',1)[1]) for l in path.read_text().splitlines()
                if l.startswith('XSIM_REGISTRATION_EVENT ')]
        rows={r['kind']:r for r in events}
        if not {'seeding_write_selector','seeding_worker_return','enumerate_consumer'} <= rows.keys():continue
        write=rows['seeding_write_selector'];consumer=rows['enumerate_consumer']
        if not (write['selector']=='setSeedingComplete:' and write['complete']==1
                and consumer['boolean']==1 and write['receiver']==consumer['builder']):
            raise ValueError('original seeding completion refused')
        auth=json.loads((path.parent/'authentication.json').read_text())
        live=identity(auth['pid'])
        if auth['main_sha256']!='c80519c237800dbb3e5c06a19f2c8dcd354cff96799ff1166ebf149d95eb66a1' or live['birth']!=auth['birth']:
            raise ValueError('seeding lsd identity refused')
        return dict(authentication=auth,live=live,consumer=consumer,write=write,
                    worker_return=rows['seeding_worker_return'],original_directory=str(path.parent))
    return None


def persisted_seeding_prerequisite(output, prior):
    """Retain prior completed seeding and a current positive original store load.

    This route does not manufacture a fresh seeding event or a persisted flag.
    """
    output,prior=map(Path,(output,prior))
    if (output/'ui-import-request.json').exists():raise ValueError('UI import already requested')
    before=json.loads((prior/'ui-seeding-prerequisite.json').read_text())
    if not (before['consumer']['boolean']==1 and before['write']['complete']==1
            and before['write']['selector']=='setSeedingComplete:'
            and before['consumer']['builder']==before['write']['receiver']):
        raise ValueError('prior original seeding did not complete')
    old=json.loads((prior/'ui-staging.json').read_text());new=json.loads((output/'ui-staging.json').read_text())
    if Path(old['seeded_data']).resolve()!=Path(new['seeded_data']).resolve():raise ValueError('seeded data differs')
    for name in (prior,output):
        if json.loads((name/'candidate-live.stdout').read_text())['report_sha256']!='202ba9754324eb33ec12ad76b59a994734e4a03e500c5e856c48ff92f5cd9806':
            raise ValueError('candidate provider composition differs')
    for path in (output/'lsd-observer').glob('*/gdb.stdout'):
        events=[json.loads(l.split(' ',1)[1]) for l in path.read_text().splitlines() if l.startswith('XSIM_REGISTRATION_EVENT ')]
        row=next((e for e in events if e['kind']=='persistent_result'),None)
        if row is None:continue
        if not row['value'] or row['error']:raise ValueError('current original persistent load unsuccessful')
        auth=json.loads((path.parent/'authentication.json').read_text());live=identity(auth['pid'])
        if auth['main_sha256']!='c80519c237800dbb3e5c06a19f2c8dcd354cff96799ff1166ebf149d95eb66a1' or live['birth']!=auth['birth']:
            raise ValueError('current original lsd identity differs')
        return dict(kind='prior-completed-seeding-and-current-successful-persistent-load',
            prior_directory=str(prior),prior_receipt_sha256=digest_file(prior/'ui-seeding-prerequisite.json'),
            prior=before,current_load=row,current_authentication=auth,live=live,
            seeded_data=new['seeded_data'],fresh_seeding_event=False,persisted_flag_measured=False)
    raise ValueError('current original persistent load not observed')


def import_persisted_ui(output):
    output=Path(output)
    prior=Path('/mnt/DATA/xsim-linux-cache/display-springboard-after-seeding-20261030-r25/run2')
    receipt=persisted_seeding_prerequisite(output,prior)
    (output/'ui-persisted-prerequisite.json').write_text(json.dumps(receipt,indent=2))
    request=tuple(json.loads((output/'mainlog-request.json').read_text())['command'])
    client='/Volumes/SystemRoot'+str(output/'ls-client-logged-sim')
    ui=ui_import_request(request,client,output/'ui-configuration')
    (output/'ui-import-request.json').write_text(json.dumps(dict(command=ui),indent=2))
    enable_subreaper();tree=OwnedTree(output/'ui-persisted-helper-ownership',parent_guard=True)
    try:
        result=tree.run(Command('original-ui-persisted-import',ui,140))
        (output/'ui-import-result.json').write_text(json.dumps(result,indent=2))
    finally:tree.finish()
    return result


def startup_ui_prerequisite(output):
    """Choose an observed fresh completion or the already qualified persisted route."""
    fresh=completed_seeding(output)
    if fresh:return 'ui-seeding-prerequisite.json',fresh
    for path in (Path(output)/'lsd-observer').glob('*/gdb.stdout'):
        events=[json.loads(line.split(' ',1)[1]) for line in path.read_text().splitlines()
                if line.startswith('XSIM_REGISTRATION_EVENT ')]
        if any(row['kind']=='persistent_result' and row['value'] and not row['error'] for row in events):
            prior=Path('/mnt/DATA/xsim-linux-cache/display-springboard-after-seeding-20261030-r25/run2')
            return 'ui-persisted-prerequisite.json',persisted_seeding_prerequisite(output,prior)
    return None


def ui_import_request(request, client, configuration):
    env=json.loads((Path(configuration)/'environment.json').read_text())
    return request[:request.index(client)]+(env['SIMULATOR_ROOT']+'/bin/launchctl',
        'bootstrap','system','/Volumes/SystemRoot'+str(configuration)+'/jobs','--')+tuple(k+'='+v for k,v in sorted(env.items()))


def run(output, control=False, sequential=False, post_helper_seconds=180, startup=False, manager=False):
    from pathlib import Path
    import json,os,hashlib,struct,time,sys
    E=Path(output);C=Path('/mnt/DATA/xsim-linux-cache/display-liblaunch-spawn-contract-20261027-r1');B=Path('/mnt/DATA/xsim-linux-cache');P=str(B/'display-l10-prefix');O=str(B/'display-lsd-r10-overlay');d='/Volumes/SystemRoot';rt=Path('/ios-mount-root/root/Library/Developer/CoreSimulator/Profiles/Runtimes/iOS 26.5.simruntime/Contents/Resources/RuntimeRoot');main=rt/'usr/libexec/lsd'
    # Read exact original Mach-O UUID without modifying or thinning the file.
    a=main.read_bytes();off=16384;ncmd=struct.unpack_from('<I',a,off+16)[0];at=off+32;uuid=None
    for _ in range(ncmd):
     cmd,size=struct.unpack_from('<II',a,at)
     if cmd==0x1b:uuid=a[at+8:at+24].hex()
     at+=size
    loader=hashlib.sha256(Path('/usr/libexec/darling/usr/libexec/darling/mldr').read_bytes()).hexdigest()
    spec=MainSpec(str(main),hashlib.sha256(a).hexdigest(),uuid,(d+O+'/usr/libexec/lsd','/usr/libexec/lsd',str(main)),loader)
    cap=PassiveCapture(spec,E/'mainlog-live-auth',interval=.01)
    base=('env','DPREFIX='+P,'darling','shell')
    parent=d+str(C/'configuration/parent-job.plist');p=no_rendezvous_plan(P,parent)
    plan=Plan(setup=(),load=Command('load',tuple(p['load']),20),unload=Command('unload',tuple(p['unload']),25),bound_seconds=1800 if manager else 600 if startup else max(360,post_helper_seconds+180))
    server=json.loads((E/'candidate-identity.json').read_text());server_pid=server['pid'];birth=server['starttime']
    def alive():
     try:return Path('/proc',str(server_pid),'stat').read_text().rsplit(')',1)[1].split()[19]==birth
     except FileNotFoundError:return False
    env=json.loads((C/'configuration/environment.json').read_text());env.update(OS_ACTIVITY_DT_MODE='YES',OBJC_PRINT_EXCEPTIONS='YES');env=caller_environment(env)
    # Unchanged frozen authored numeric wrapper and liblaunch_sim helper.
    helper=B/'bootstrap-gate-publication-owner-20261027-r1/helper-frozen/bootstrap-runtime-launch';hm=json.loads((helper.parent/'snapshot.json').read_text());expected=hm['files']['bootstrap-runtime-launch'];expected=expected.get('sha256')if isinstance(expected,dict)else expected
    assert hashlib.sha256(helper.read_bytes()).hexdigest()==expected
    client=d+str((E.parent/'witness-control') if control else (E/'ls-client-logged-sim'));request=base+('env','-i','XSIM_BOOTSTRAP_SPAWN_DEFAULT_STDIO=1',d+str(B/'bootstrap-host-rendezvous-numeric-v53-v2/bootstrap-numeric-exec'),d+str(helper),d+O+'/usr/lib/system/host/liblaunch_sim.dylib',env['XPC_SIMULATOR_LAUNCHD_NAME'],env['HOME'],d+str(E/'client.stdout'),d+str(E/'client.stderr'),client,d+str(C/'device/data/Applications/Preferences.app'),'com.apple.Preferences','--')+tuple(k+'='+v for k,v in sorted(env.items()))
    (E/'mainlog-request.json').write_text(json.dumps(dict(command=request,original_liblaunch_sha256=hashlib.sha256((Path(O)/'usr/lib/system/host/liblaunch_sim.dylib').read_bytes()).hexdigest(),helper_sha256=expected,client_sha256=hashlib.sha256(Path(client[len(d):]).read_bytes()).hexdigest(),original_lsd_spec=spec.__dict__),indent=2)+'\n')
    requests=[('original-api-client',request)]
    if sequential:
     witness=list(request);witness[witness.index(client)]=d+str(E/'witness-control')
     requests.insert(0,('simulator-witness',tuple(witness)))
    (E/'sequential-requests.json').write_text(json.dumps(requests,indent=2))
    started=False;client_end=None;ui_started=False
    followup=StartupFollowup(900 if manager else 300) if startup else None
    ledger=WitnessLedger(None,None,None)
    def collect(capture,ledger):
     nonlocal started,client_end,ui_started
     if not started:
      if (E/'environment-capture-enabled').exists():
       deadline=time.monotonic()+30
       while time.monotonic()<deadline:
        ready=E/'exit-observer/stdout'
        if ready.exists() and 'XSIM_ATTACHED' in ready.read_text():break
        time.sleep(.02)
       else:raise RuntimeError('environment observer did not attach before client request')
      started=True
      for name,argv in requests:
       if ctl.should_stop():break
       result=ctl.helper(Command(name,argv,140));(E/(name+'-result.json')).write_text(json.dumps(result,indent=2)+'\n')
       log=E/'client-main.log'
       if log.exists():log.rename(E/(name+'-main.log'))
       if name=='original-api-client':(E/'mainlog-command-result.json').write_text(json.dumps(result,indent=2)+'\n')
       if result['reason'] is not None:break
      client_end=time.time()
     if os.environ.get('XSIM_DISPLAY_SPRINGBOARD')=='1' and not ui_started:
      seeding=startup_ui_prerequisite(E)
      if seeding:
       ui_started=True
       prerequisite_name,prerequisite=seeding
       (E/prerequisite_name).write_text(json.dumps(prerequisite,indent=2))
       ui=ui_import_request(request,client,E/'ui-configuration')
       (E/'ui-import-request.json').write_text(json.dumps(dict(command=ui),indent=2))
       result=ctl.helper(Command('original-ui-import',ui,140))
       (E/'ui-import-result.json').write_text(json.dumps(result,indent=2))
     if followup is not None:
      records=list(capture.records.values())
      if manager:
       try:
        records=[json.loads(p.read_text()) for p in (E/'container-observer').glob('*/authentication.json')]
       except (OSError,ValueError):records=[]
      expired=followup.expired(records,time.monotonic())
      (E/'startup-followup.json').write_text(json.dumps(dict(boundary=followup.boundary,seconds=followup.seconds,unix=time.time(),expired=expired),indent=2))
      if expired and os.environ.get('XSIM_DISPLAY_SPRINGBOARD')!='1':ctl.stop_reason='authenticated-manager-observation-interval-complete' if manager else 'authenticated-lsd-observation-interval-complete'
      elif not manager and followup.boundary is None and client_end is not None and time.time()-client_end>post_helper_seconds:ctl.stop_reason='lsd-exec-not-authenticated-before-observation-deadline'
     elif client_end is not None and time.time()-client_end>(15 if control else post_helper_seconds):ctl.stop_reason='post-helper-child-lifetime-observation-complete'
     # Passive witnesses are captured regardless of whether backend correlation exists.
     for row in capture.records.values():
      q=Path('/proc',str(row['pid']))
      try:(E/'mainlog-lsd-status.txt').write_text((q/'status').read_text());(E/'mainlog-lsd-revalidation.json').write_text(json.dumps(capture.revalidate(row),indent=2)+'\n')
      except (FileNotFoundError,ProcessLookupError,PendingMain,ValueError) as error:
       (E/'mainlog-lsd-revalidation-refusal.json').write_text(json.dumps(dict(unix=time.time(),error=repr(error))))
    ctl=FiniteController(plan,cap,ledger,collect,E/'mainlog-controller',server_alive=alive)
    start=time.time();result=ctl.run();result.update(started_unix=start,finished_unix=time.time(),original_load_authorized_by_current_user=True,preparation_only=False,register=None,unregister=None,missing_witnesses_are_not_readiness_gates=True)
    (E/'mainlog-result.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps({k:result.get(k)for k in ['failure','stop_reason','load_completed','ownership_echild','started_unix','finished_unix']},indent=2))

def authentication_needed(auth, key, argv_hex):
    return key not in auth or auth[key]['argv_hex'] != argv_hex


def watch(output):
    from pathlib import Path
    import json,os,time,sys,struct,hashlib
    E=Path(output);B=Path('/mnt/DATA/xsim-linux-cache');rt=Path('/ios-mount-root/root/Library/Developer/CoreSimulator/Profiles/Runtimes/iOS 26.5.simruntime/Contents/Resources/RuntimeRoot');old=B/'display-finite-lsd-rendezvous-20261027-r1';images=json.loads((E/'original-images.json').read_text());loader=hashlib.sha256(Path('/usr/libexec/darling/usr/libexec/darling/mldr').read_bytes()).hexdigest();specs={}
    images['usr/libexec/xpcproxy_sim']=digest_file(rt/'usr/libexec/xpcproxy_sim')
    images['usr/libexec/installd']=digest_file(rt/'usr/libexec/installd')
    images['usr/libexec/runningboardd']=digest_file(rt/'usr/libexec/runningboardd')
    for rel,h in images.items():
     if rel not in ['usr/libexec/installd','usr/libexec/xpcproxy_sim','sbin/launchd_sim','usr/libexec/lsd','usr/libexec/containermanagerd','usr/libexec/containermanagerd_system','usr/sbin/cfprefsd','usr/sbin/notifyd','System/Library/CoreServices/SpringBoard.app/SpringBoard','usr/libexec/backboardd','usr/libexec/runningboardd']:continue
     p=rt/rel;a=p.read_bytes();at=16384+32;uuid=None
     for _ in range(struct.unpack_from('<I',a,16384+16)[0]):
      cmd,size=struct.unpack_from('<II',a,at)
      if cmd==27:uuid=a[at+8:at+24].hex()
      at+=size
     specs[rel]=MainSpec(str(p),h,uuid,('/Volumes/SystemRoot'+str(B/'display-lsd-r10-overlay'/rel),'/'+rel,str(p),Path(rel).name),loader)
    out=E/'passive-mainlog';out.mkdir();known={};auth={};versions={};map_versions={};domain=set();start=time.time();(E/'watch-ready.json').write_text(json.dumps(dict(unix=start,pid=os.getpid(),images={k:v.sha256 for k,v in specs.items()})))
    while not(E/'watch-mainlog-stop').exists() and time.time()-start<2100:
     rows=[]
     for p in Path('/proc').iterdir():
      if not p.name.isdigit():continue
      try:
       s=(p/'stat').read_text().rsplit(')',1)[1].split();argv=(p/'cmdline').read_bytes();maps=(p/'maps').read_text();pid=int(p.name);birth=s[19];row=dict(pid=pid,birth=birth,ppid=int(s[1]),state=s[0],exit_code=int(s[49]),argv_hex=argv.hex(),argv=argv.replace(b'\0',b' ').decode(errors='replace'),wchan=(p/'wchan').read_text(),unix=time.time())
       if '/RuntimeRoot/' in maps or int(s[1]) in domain or b'host-lookup' in argv or b'host-pwlookup' in argv or b'/sbin/launchd' in argv or b'bootstrap-runtime-launch' in argv or b'ls-client-sim' in argv:
        rows.append(row);key=f'{pid}-{birth}';domain.add(pid)
        maps_sha=hashlib.sha256(maps.encode()).hexdigest()
        if map_versions.get(key)!=maps_sha:
         (out/(key+'-'+str(time.time_ns())+'-maps.json')).write_text(json.dumps(dict(unix=time.time(),identity=row,maps=maps,status=(p/'status').read_text()),indent=2));map_versions[key]=maps_sha
        if key not in known or known[key]['argv_hex']!=argv.hex():
         row.update(executed_environment(pid));(out/(key+'-'+str(time.time_ns())+'-environ.raw')).write_bytes(bytes.fromhex(row['environment_hex']));known[key]=row;versions[key+'-'+hashlib.sha256(argv).hexdigest()]=row;(out/(key+'-'+str(time.time_ns())+'-proc.json')).write_text(json.dumps(dict(**row,status=(p/'status').read_text(),maps=maps,fds={q.name:os.readlink(q)for q in(p/'fd').iterdir()},syscall=(p/'syscall').read_text(),mountinfo=(p/'mountinfo').read_text()),indent=2))
        target=Path(os.fsdecode(argv.split(b'\0')[0])).resolve()
        if target.is_relative_to(rt) and target.is_file():
         rel=str(target.relative_to(rt))
         if rel not in specs:
          image=target.read_bytes();at=16384+32;uuid=None
          if image[16384:16388]==b'\xcf\xfa\xed\xfe':
           for _ in range(struct.unpack_from('<I',image,16384+16)[0]):
            cmd,size=struct.unpack_from('<II',image,at)
            if cmd==27:uuid=image[at+8:at+24].hex()
            at+=size
           specs[rel]=MainSpec(str(target),hashlib.sha256(image).hexdigest(),uuid,(os.fsdecode(argv.split(b'\0')[0]),),loader)
        for rel,spec in specs.items():
         if rel == 'usr/sbin/notifyd':
          try: selected=mapped_main_spec(pid,spec)
          except PendingMain: continue
         else:
          if argv.split(b'\0')[0].decode(errors='replace') not in spec.argv0:continue
          selected=spec
         if not authentication_needed(auth,key,argv.hex()) and auth[key]['relative_image']==rel:continue
         try:auth[key]=dict(relative_image=rel,**authenticate(pid,selected,birth));(out/(key+'-'+hashlib.sha256(argv).hexdigest()+'-auth.json')).write_text(json.dumps(auth[key],indent=2))
         except Exception as ex:(out/(key+'-auth-errors.log')).open('a').write(repr(ex)+'\n')
      except (OSError,ValueError):continue
     with (out/'samples.jsonl').open('a')as f:f.write(json.dumps(dict(unix=time.time(),processes=rows))+'\n')
     (out/'summary.tmp').write_text(json.dumps(dict(known=known,exec_versions=versions,authenticated=auth,unix=time.time()),indent=2));(out/'summary.tmp').replace(out/'summary.json');time.sleep(.5)

def power_connection_events(rows, started):
    """Require this candidate's fresh hello and the bridge's own delay inhibitor."""
    fresh=[r for r in rows if r.get('time',0)>=started]
    connected=[r for r in fresh if r.get('event')=='server-connected']
    if not connected or connected[-1].get('hello_status')!=0:
        raise RuntimeError('candidate power bridge has no fresh successful hello')
    if any(r.get('event')=='server-disconnected' and r['time']>=connected[-1]['time'] for r in fresh):
        raise RuntimeError('candidate power bridge disconnected')
    inhibitors=[r for r in fresh if r.get('event')=='inhibitor-take' and r.get('result')==0]
    if not inhibitors: raise RuntimeError('candidate bridge has no fresh delay inhibitor')
    return dict(connected=connected[-1],inhibitor=inhibitors[-1])


def earlier_publication(output, previous):
    from tools import stage_display_host_endpoint as stage
    from tools import run_display_owned_server as owner
    out=Path(output)
    if len(os.fsencode(out/'power.sock'))>=108:
        raise ValueError('candidate power socket exceeds UNIX path bound')
    prepare=owner.environment_prepare
    def qualified_prepare(old):
        started=time.time()
        prepare(old)
        argv=bytes.fromhex(json.loads((out/'bridge-identity.json').read_text())['argv_hex']).split(b'\0')
        log=Path(os.fsdecode(argv[argv.index(b'--log')+1]))
        deadline=time.monotonic()+15
        while True:
            rows=[json.loads(line) for line in log.read_text().splitlines()]
            try: result=power_connection_events(rows,started);break
            except RuntimeError:
                if time.monotonic()>=deadline:raise
                time.sleep(.05)
        owner.record('candidate-bridge-auth',['python3','-B',str(owner.SOURCE_ROOT/'tools/run_display_owned_server.py'),'--output',out,'bridge-auth'])
        result.update(started_unix=started,verified_unix=time.time(),socket=str(out/'power.sock'),bridge_log=str(log),candidate=json.loads((out/'candidate-identity.json').read_text()))
        (out/'candidate-power-qualified.json').write_text(json.dumps(result,indent=2))
    owner.environment_prepare=qualified_prepare
    try:stage.run(output,previous,register_original=True)
    finally:owner.environment_prepare=prepare


if __name__ == '__main__':
    import sys
    if sys.argv[1]=='earlier-publication':
        earlier_publication(sys.argv[2],sys.argv[3]);raise SystemExit(0)
    {'import-persisted-ui': import_persisted_ui, 'container-startup': lambda output: run(output,post_helper_seconds=300,startup=True,manager=True), 'startup': lambda output: run(output,post_helper_seconds=300,startup=True), 'copyout': lambda output: run(output,post_helper_seconds=300), 'run': run, 'control': lambda output: run(output, True), 'watch': watch, 'sequential': lambda output: run(output, sequential=True), 'stage': lambda output: finite_child_candidate('/mnt/DATA/xsim-linux-cache/display-liblaunch-spawn-contract-20261027-r1/configuration', output), 'unstage': lambda output: finite_child_candidate('/mnt/DATA/xsim-linux-cache/display-liblaunch-spawn-contract-20261027-r1/configuration', output, restore=True)}[sys.argv[1]](sys.argv[2])
