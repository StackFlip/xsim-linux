"""Install the round's server into xsim-native-aux and run the semaphore wait-result controls.

The reproduction owns only xsim-native-aux, an explicit DPREFIX and a fresh
overlay copied from the v88 overlay the v89 prefix reused. Controls use our own
probe processes (semaphore_panic_probe timed-wait/destroy storm and
s2c_target_death_probe cross-task S2C death) with DSERVER_LOG_LEVEL=debug; the
v90 converter diagnostic names any out-of-range wait result before its panic.
Each control may run at most three attempts; every attempt is recorded.

`supervised-control` additionally owns the diagnostic server launch itself:
it refuses a pre-existing live server (launch circumstances unknowable) and a
launch whose /proc executable is not the pinned binary, captures the server's
stdout and stderr separately (duct-tape panic text goes to stdout, the XSIM
marker to dserver.log) plus the launch's wait/exit status, and only then runs
the control once, so a probe-side -111 stays distinct from the server's real
exit signal. The historical s2c death-race probe (rounds/step_us/alloc_mb)
is a selectable probe, and the measured dserver.log interval — the file
identity and offset recorded before the launch through one explicit final
snapshot — is streamed byte-for-byte into the attempt evidence with its
byte count, SHA-256 and boundary metadata. The bytes come from a descriptor
whose device/inode is validated against that snapshot and the path identity
is rechecked after the copy. Marker reporting derives only from that
interval through a bounded scanner, so pre-run log content cannot masquerade
as this run's markers and a newline-free log cannot grow the scan state;
rotation, replacement, truncation, disappearance or an unreadable log keep
every available byte but mark the coverage explicitly incomplete, and
absence never infers converter non-reach. Complete means the recorded byte
range of the opened identity was fully copied; matching size and inode
cannot exclude a truncate-and-regrow between observations, so an
append-only history is never claimed from the snapshot alone. The familiar
256 KiB tail artifact is retained beside the interval for readers. The launch goes
through one container-side parent whose waitpid
receipt is the only authoritative server ending (a signal death is negative,
an ordinary exit(134) stays 134); the controller-side client's code — docker
exec's ambiguous 128+n form — is recorded as transport and never names a
signal. The parent publishes its owned child's PID/birth before it waits, so
a child that stays alive without readiness is stopped through the verified
pidfd helper and reaped by its parent. A launch that never reports readiness
is refused before the probe; without the parent's waitpid receipt the
server's ending stays unknown — never kind=alive, never a signal inferred
from the transport — and an occupied attempt is refused before any marker,
status or launch-config byte changes. Teardown opens the pidfd first,
rechecks the recorded /proc birth inside that pinned window and signals only
that descriptor, so an unsupported pidfd API or a reused PID refuses the stop
instead of signaling a number.
"""
import argparse
import collections
import hashlib
import json
import os
import shutil
import signal
import subprocess
import time
from pathlib import Path

from tools.build_filesystem_identity import sha, verify_snapshot
from tools.observe_native_getcwd import record, DMG_SHA
from tools import build_semaphore_wait_result_v90_server as builder

ROOT = Path(__file__).resolve().parents[1]
CACHE = Path('/mnt/DATA/xsim-linux-cache')
WORK = CACHE / 'native-semaphore-wait-result-v90'
BASE = builder.BASE
BASE_PIN = builder.BASE_PIN
PREFIX = CACHE / 'nswr90p'
OVERLAY = CACHE / 'ios26-semaphore-wait-result-v90-overlay'
SOURCE_OVERLAY = CACHE / 'ios26-access-extended-v88-overlay'
EVIDENCE = ROOT / '.cache/evidence/native-semaphore-wait-result-20261103-r9'
DOCKER = ['docker', 'exec', '--user', 'root', 'xsim-native-aux']

SERVERS = {
    'diagnostic': (WORK / 'server-diagnostic/build/server/darlingserver',
                   '0585cf9fea7ba2fd33c0632392356c8d9ce6cc891d4b6beed8f4c3dd17dfe0fc'),
    'final': (WORK / 'server-build/build/server/darlingserver',
              'a8720e89fc499cfd41a084c18e10daa4060974c6a7ae7f350fb08f40f6ae1d38'),
}
GUEST_ROOT = '/Volumes/SystemRoot'


def save(path, value):
    path.write_text(json.dumps(value, indent=2) + '\n')


def receipt_for(server):
    binary, binary_sha = SERVERS[server]
    if sha(binary) != binary_sha:
        raise ValueError('server binary changed: ' + server)
    receipt = json.loads((BASE / 'installation-receipt.json').read_text())
    receipt['provider_sha256'] = dict(receipt['provider_sha256'])
    receipt['provider_sha256']['darlingserver'] = binary_sha
    receipt['changed_roles'] = ['darlingserver']
    return binary, receipt


def installed(output, label, receipt):
    paths = {**receipt['host_install_mapping'],
             **{n: str(OVERLAY / p) for n, p in receipt['overlay_install_mapping'].items()}}
    r = record(output, label, DOCKER + ['sha256sum', *paths.values()])
    r.check_returncode()
    lines = r.stdout.decode().splitlines()
    if len(lines) != len(paths):
        raise ValueError('missing provider hashes')
    for role, line in zip(paths, lines):
        if line.split()[0] != receipt['provider_sha256'][role]:
            raise ValueError('installed role differs: ' + role)


def _live_server_lines(text, prefix=None):
    """Live (non-zombie) darlingserver lines; optionally only one prefix."""
    servers = []
    for line in text.splitlines():
        fields = line.split(None, 2)
        if len(fields) < 3 or fields[1].startswith('Z'):
            continue
        command = fields[2]
        executable = command.split(' ', 1)[0]
        if not executable.endswith('darlingserver'):
            continue
        if prefix is None or command.split(' ')[1:2] == [str(prefix)]:
            servers.append(line)
    return servers


def _server_lines(text):
    return _live_server_lines(text, PREFIX)


def refuse_existing_servers(ps_text):
    """A supervised launch may never measure a server it did not start."""
    live = _live_server_lines(ps_text)
    if live:
        raise ValueError('refusing supervised launch: ambiguous pre-existing darlingserver '
                         + repr(live))


SERVER_MARKERS = ('XSIM_SEMAPHORE_WAIT_RESULT_V90', 'semaphore_block',
                  'duct-tape panic', 'semaphore_timedwait failed')

# Reads /proc identity (start time, argv, executable hash) with plain python3,
# so the same code runs in the container for the server and on the host in the
# offline test.
PROC_IDENTITY = (
    "import hashlib, json, pathlib, sys\n"
    "p = pathlib.Path('/proc') / sys.argv[1]\n"
    "fields = (p / 'stat').read_text().rsplit(')', 1)[1].split()\n"
    "print(json.dumps(dict(pid=int(sys.argv[1]), starttime=int(fields[19]), state=fields[0],\n"
    "    argv=(p / 'cmdline').read_bytes().decode(errors='replace').split('\\0'),\n"
    "    exe_sha256=hashlib.sha256((p / 'exe').read_bytes()).hexdigest())))\n"
)

# The container-side launch parent: the only authoritative server-wait owner.
# It spawns the pinned server argv with the fd-4 readiness byte in the polled
# marker file, publishes the owned child's PID/birth BEFORE it waits (so a
# child that stays alive without readiness can still be verified and stopped
# through the pidfd helper while the parent remains its reaper), keeps the
# launch's inherited stdout/stderr (the two console sinks) flowing to the
# controller-side client, and reports one waitpid receipt: a signal death
# decoded negative (WIFSIGNALED), an ordinary exit kept as its own code. Kept
# as one plain `python3 -c` script so the offline test runs the identical
# parent on the host against authored processes.
SERVER_PARENT = (
    "import json, os, subprocess, sys, time\n"
    "cfg = json.loads(open(sys.argv[1]).read())\n"
    "fd = os.open(cfg['marker'], os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o644)\n"
    "if fd != 4:\n"
    "    os.dup2(fd, 4)\n"
    "    os.close(fd)\n"
    "child = subprocess.Popen(cfg['argv'], pass_fds=(4,))\n"
    "fields = open('/proc/%d/stat' % child.pid).read().rsplit(')', 1)[1].split()\n"
    "birth = int(fields[19])\n"
    "if cfg.get('publish'):\n"
    "    open(cfg['publish'], 'w').write(json.dumps(dict(pid=child.pid, birth=birth,\n"
    "        unix_time=time.time())))\n"
    "while True:\n"
    "    try:\n"
    "        pid, status = os.waitpid(child.pid, 0)\n"
    "        break\n"
    "    except InterruptedError:\n"
    "        continue\n"
    "decoded = -os.WTERMSIG(status) if os.WIFSIGNALED(status) else os.WEXITSTATUS(status)\n"
    "open(cfg['status'], 'w').write(json.dumps(dict(pid=child.pid, birth=birth,\n"
    "    raw_wait_status=status, decoded_exit=decoded, unix_time=time.time())))\n"
)

# The container-side stop helper: cleanup targets one verified process
# instance, never a number after a racy check. It opens the pidfd first
# (os.pidfd_open pins the instance), rechecks the recorded /proc birth only
# inside that pinned window, then signals only that descriptor
# (signal.pidfd_send_signal, the API tools/run_display_owned_server.py uses;
# there is no os.pidfd_send_signal). Every refusal — unsupported pidfd,
# unreadable identity, reused PID, already-exited instance — prints its
# reason and exits nonzero instead of signaling.
# Delivery is not termination: wait for pidfd exit readiness, escalate through
# that same descriptor if SIGTERM is ignored, and leave reaping to the parent.
SERVER_STOP = (
    "import json, os, pathlib, select, signal, sys\n"
    "pid, birth = int(sys.argv[1]), int(sys.argv[2])\n"
    "try:\n"
    "    fd = os.pidfd_open(pid)\n"
    "except (AttributeError, OSError) as error:\n"
    "    print(json.dumps(dict(refused='pidfd_open failed', pid=pid, error=repr(error))))\n"
    "    raise SystemExit(3)\n"
    "try:\n"
    "    try:\n"
    "        fields = (pathlib.Path('/proc') / str(pid) / 'stat').read_text().rsplit(')', 1)[1].split()\n"
    "    except FileNotFoundError:\n"
    "        print(json.dumps(dict(refused='identity unreadable; process likely already gone',\n"
    "                              pid=pid, recorded_birth=birth)))\n"
    "        raise SystemExit(6)\n"
    "    if int(fields[19]) != birth:\n"
    "        print(json.dumps(dict(refused='PID reused before signal: birth differs', pid=pid,\n"
    "                              recorded_birth=birth, current_birth=int(fields[19]))))\n"
    "        raise SystemExit(4)\n"
    "    waiter = select.poll()\n"
    "    waiter.register(fd, select.POLLIN)\n"
    "    sent = []\n"
    "    for signo, grace_ms in ((signal.SIGTERM, 15000), (signal.SIGKILL, 10000)):\n"
    "        try:\n"
    "            signal.pidfd_send_signal(fd, signo)\n"
    "        except ProcessLookupError:\n"
    "            print(json.dumps(dict(refused='pinned instance already exited; descriptor not reused',\n"
    "                                  pid=pid, recorded_birth=birth, signals=sent)))\n"
    "            raise SystemExit(5)\n"
    "        sent.append(signal.Signals(signo).name)\n"
    "        events = waiter.poll(grace_ms)\n"
    "        if any(mask & (select.POLLIN | select.POLLHUP) for _, mask in events):\n"
    "            print(json.dumps(dict(sent=sent[-1], signals=sent, pid=pid, birth=birth,\n"
    "                                  via='pidfd', exit_observed=True)))\n"
    "            raise SystemExit(0)\n"
    "        if events:\n"
    "            print(json.dumps(dict(refused='unexpected pidfd poll event', events=events,\n"
    "                                  pid=pid, recorded_birth=birth, signals=sent)))\n"
    "            raise SystemExit(8)\n"
    "    print(json.dumps(dict(refused='pinned instance did not exit after escalation',\n"
    "                          pid=pid, recorded_birth=birth, signals=sent)))\n"
    "    raise SystemExit(7)\n"
    "finally:\n"
    "    os.close(fd)\n"
)


def decode_wait_code(code):
    """Decode an authoritative waited exit code; signal deaths are negative.

    This is the waited-parent form (WIFSIGNALED decoded to -signal): a
    negative code is a signal death, anything else is an ordinary exit, and
    None — no receipt at all — is an unknown ending: the server's actual
    lifetime is unavailable, so it is never reported as alive and no signal
    is inferred from the transport code. docker exec's 128+n transport code
    never reaches here: a transport 134 is ambiguous between SIGABRT and
    exit(134), so it goes to decode_transport_code, which never names a
    signal.
    """
    if code is None:
        return dict(raw=None, kind='unknown', signal=None, exit_code=None)
    if code < 0:
        return dict(raw=code, kind='signal', signal=signal.Signals(-code).name, exit_code=None)
    return dict(raw=code, kind='exit', signal=None, exit_code=code)


def decode_transport_code(code):
    """docker exec's client-side transport status, distinct from the wait.

    The transport code cannot prove a server signal: 128+n may be a signal
    death or an ordinary exit(128+n), so the candidate is reported unnamed;
    only a waited parent's negative code (decode_wait_code) names a signal.
    A negative code here means the transport client itself died by signal.
    """
    if code is None:
        return dict(raw=None, kind='transport', signal=None, exit_code=None, alive=True)
    if code < 0:
        return dict(raw=code, kind='transport', signal=None, exit_code=None,
                    client_signal=signal.Signals(-code).name)
    if code > 128:
        try:
            candidate = signal.Signals(code - 128).name
        except ValueError:
            candidate = None
        return dict(raw=code, kind='transport', signal=None, exit_code=None,
                    candidate_signal=dict(number=code - 128, name=candidate),
                    ambiguous='docker 128+n: signal death or ordinary exit')
    return dict(raw=code, kind='transport', signal=None, exit_code=code)


def _stream_marker_lines(text):
    return [line for line in text.splitlines() if any(m in line for m in SERVER_MARKERS)]


def _find_launched_pid(ps_text, needle):
    """Live PIDs whose arguments contain needle; the caller demands exactly one."""
    found = []
    for line in ps_text.splitlines():
        fields = line.split(None, 2)
        if len(fields) >= 3 and needle in fields[2] and not fields[1].startswith('Z'):
            found.append(int(fields[0]))
    return found


def _wait_ready(marker, proc, timeout):
    """The wrapper's fd-4 readiness byte, kept in a file the host can poll."""
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            if marker.stat().st_size > 0:
                return True
        except FileNotFoundError:
            pass
        if proc.poll() is not None:
            return False
        time.sleep(0.05)
    return False


def _read_status_file(path):
    """One best-effort read of the parent's waitpid receipt, if it exists."""
    try:
        return json.loads(Path(path).read_text())
    except (FileNotFoundError, ValueError):
        return None


def _wait_authoritative_wait(status, proc, timeout):
    """The container-side parent's waitpid receipt, polled like readiness."""
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        found = _read_status_file(status)
        if found is not None:
            return found
        if proc.poll() is not None:
            # The client is gone; allow a short grace for the parent's final write.
            grace = time.monotonic() + 5.
            while time.monotonic() < grace:
                found = _read_status_file(status)
                if found is not None:
                    return found
                time.sleep(0.05)
            return None
        time.sleep(0.05)
    return None


def stop_launch(out, stop_command, pid, birth):
    """One recorded stop attempt through the verified-pidfd helper.

    The helper pins the instance with os.pidfd_open, rechecks the recorded
    /proc birth inside that pinned window, and signals only the descriptor.
    It observes exit through that descriptor, escalating to SIGKILL if needed;
    the launching parent remains responsible for reaping the child.
    A nonzero exit is a refusal: the reason is in the recorded stdout JSON.
    """
    return record(out, 'server-stop',
                  [str(x) for x in (*stop_command, str(pid), str(birth))], 30)


def server_log_window(output, name, note, log=None):
    log = Path(log) if log is not None else Path(str(PREFIX) + '/private/var/log/dserver.log')
    info = dict(path=str(log), exists=log.exists(),
                size=log.stat().st_size if log.exists() else None,
                offset_note=note, unix_time=time.time())
    if log.exists():
        tail = subprocess.run(['tail', '-c', '262144', str(log)], capture_output=True, text=True)
        (output / (name + '-dserver-tail.log')).write_text(tail.stdout)
        marker = _stream_marker_lines(tail.stdout)
        info['panic_or_marker_lines'] = marker[-40:]
    save(output / (name + '-dserver-log.json'), info)
    return info


LOG_INTERVAL_CHUNK = 1 << 20  # streaming chunk for the measured log interval
INTERVAL_MARKER_LIMIT = 400   # bounded memory: keep the last N interval markers


def server_log_start(log=None):
    """Identity and offset of the owner's dserver.log before the launch.

    The measured interval is [start_size, snapshot_end) of this exact file
    identity; anything already in the log is pre-run history and must never
    be reported as this run's markers. start_absent is true only when the
    path was genuinely missing (FileNotFoundError); any other stat failure —
    an unreadable directory, a symlink loop — leaves start_exists false with
    start_absent false, so an unreadable preexisting log can never be
    labeled created during the window later. Read-only: nothing is written
    to the owner's log.
    """
    log = Path(log) if log is not None else Path(str(PREFIX) + '/private/var/log/dserver.log')
    info = dict(path=str(log), unix_time=time.time())
    try:
        st = log.stat()
        info.update(start_exists=True, start_size=st.st_size, start_inode=st.st_ino,
                    start_dev=st.st_dev, start_mtime_ns=st.st_mtime_ns)
    except FileNotFoundError as error:
        info.update(start_exists=False, start_size=None, start_absent=True,
                    start_error=repr(error))
    except OSError as error:
        info.update(start_exists=False, start_size=None, start_absent=False,
                    start_error=repr(error))
    return info


# Scan-state bounds for the measured interval: the copy itself is always
# byte-exact and unbounded; only the marker bookkeeping is capped.
LINE_SCAN_CAP = 1 << 20      # unmatched-line scan buffer is never larger
MARKER_PREVIEW_LIMIT = 256   # stored characters per marker line/preview
# Retained across scan windows of one oversized line: a marker ending just
# past a window cut starts within these bytes, so it is found in the next
# window and never missed by the cut.
SCAN_OVERLAP = max(len(marker.encode()) for marker in SERVER_MARKERS) - 1


class _IntervalMarkerScan:
    """Bounded marker scan over the interval's copied bytes.

    Complete lines are matched exactly as before. An unmatched line longer
    than LINE_SCAN_CAP — a newline-free log — is scanned in windows joined
    by SCAN_OVERLAP carry, so scan state stays bounded whatever the file
    contains; such a line is counted at most once and stored as a truncated
    preview flagged in the interval metadata. Every artifact byte is
    preserved by the copy, which this scanner never touches.
    """

    def __init__(self, found):
        self.found = found          # bounded deque of marker lines/previews
        self.pending = b''          # unfinished line, capped via windowing
        self.scanned = 0            # bytes of the current line already windowed
        self.counted = False        # current oversized line already counted
        self.count = 0
        self.truncated = False      # a stored preview was cut

    def feed(self, chunk):
        buf = self.pending + chunk if self.pending else chunk
        parts = buf.split(b'\n')
        self.pending = parts.pop()
        continuation = self.scanned > 0
        for part in parts:
            if continuation:
                self._oversized_piece(part)
                continuation = False
                self.scanned = 0
                self.counted = False
            else:
                self._complete_line(part)
        while len(self.pending) > LINE_SCAN_CAP:
            self._oversized_piece(self.pending[:LINE_SCAN_CAP])
            self.pending = self.pending[LINE_SCAN_CAP - SCAN_OVERLAP:]
            self.scanned += LINE_SCAN_CAP - SCAN_OVERLAP

    def close(self):
        """The final unfinished line: a plain tail or an oversized tail."""
        if not self.pending:
            return
        if self.scanned:
            self._oversized_piece(self.pending)
        else:
            self._complete_line(self.pending)
        self.pending = b''
        self.scanned = 0
        self.counted = False

    def _complete_line(self, part):
        line = part.decode(errors='replace')
        if any(marker.encode() in part for marker in SERVER_MARKERS):
            self.count += 1
            self._store(line)

    def _oversized_piece(self, window):
        """One bounded piece of an oversized unfinished line.

        The counted flag keeps such a line at one count however many
        windows it spans; SCAN_OVERLAP keeps a marker cut by a window
        boundary visible in the next window.
        """
        if self.counted:
            return
        if not any(marker.encode() in window for marker in SERVER_MARKERS):
            return
        self.counted = True
        self.count += 1
        self.truncated = True  # the line spans more state than one preview
        self._store(window.decode(errors='replace'))

    def _store(self, text):
        if len(text) > MARKER_PREVIEW_LIMIT:
            text = text[:MARKER_PREVIEW_LIMIT]
            self.truncated = True
        self.found.append(text)


def server_log_interval(output, name, start, note, log=None):
    """Streaming preservation of the complete measured dserver.log interval.

    Copies every byte appended after the recorded start identity — offset
    start_size in the file identified before the launch — through one
    explicit final snapshot into `<name>-dserver-interval.log`, one bounded
    chunk at a time, with the byte count, SHA-256 and boundary metadata in
    `<name>-dserver-interval.json`. The bytes come from a descriptor opened
    after the snapshot: its device/inode must match the snapshot identity
    (a replacement between the snapshot and the open is caught, not
    reported complete), and the path identity is rechecked after the copy,
    so a replacement during the copy keeps every available byte but cannot
    claim completeness. Marker reporting derives from exactly that interval
    through the bounded scanner, so old pre-run markers cannot masquerade
    as this run's and a newline-free log cannot grow the scan state; any
    marker line longer than MARKER_PREVIEW_LIMIT is stored truncated and
    flagged. created_during_window is set only when the path was genuinely
    absent at launch (FileNotFoundError); any other launch-time stat
    failure keeps every byte but is recorded incomplete. A rotation,
    replacement, truncation, disappearance or read failure keeps every
    available byte but marks coverage explicitly incomplete; an empty or
    absent interval is reported as observed and never infers converter
    non-reach from absence. Complete means only that the recorded byte
    range of the opened identity was fully copied: agreeing size and inode
    cannot exclude a truncate-and-regrow between observations, so an
    append-only history is never claimed from the snapshots alone
    (completeness_note records this limit). The owner's log is only ever
    read.
    """
    log = Path(log) if log is not None else Path(str(PREFIX) + '/private/var/log/dserver.log')
    info = dict(path=str(log), start=start, offset_note=note, unix_time=time.time(),
                exists=log.exists(), complete=True, incomplete_reasons=[],
                interval_bytes=0, marker_line_count=0, interval_file=None,
                completeness_note='complete means the recorded byte range of the opened '
                                  'file identity was fully copied; agreeing size and inode '
                                  'cannot exclude a truncate-and-regrow between '
                                  'observations, so an append-only history is not proven')
    found = collections.deque(maxlen=INTERVAL_MARKER_LIMIT)
    scan = _IntervalMarkerScan(found)

    def incomplete(reason):
        info['complete'] = False
        info['incomplete_reasons'].append(reason)

    try:
        end = log.stat()
    except FileNotFoundError:
        incomplete('log absent at snapshot; no interval bytes observable')
        end = None
    except OSError as error:
        incomplete('log identity unreadable at snapshot: ' + repr(error))
        end = None
    if end is not None:
        info.update(end_size=end.st_size, end_inode=end.st_ino, end_dev=end.st_dev,
                    end_mtime_ns=end.st_mtime_ns)
        if start.get('start_exists') and (end.st_dev, end.st_ino) \
                != (start.get('start_dev'), start.get('start_inode')):
            incomplete('log rotated or replaced: device/inode differs from the '
                       'launch-time identity')
            read_from = 0
        elif not start.get('start_exists'):
            if start.get('start_absent'):
                info['created_during_window'] = True
            else:
                incomplete('launch-time identity unknown: the initial stat failed '
                           '(' + repr(start.get('start_error')) + '), so preexisting '
                           'bytes cannot be attributed to this window')
            read_from = 0
        elif end.st_size < start['start_size']:
            incomplete('log truncated below the recorded start offset')
            read_from = 0
        else:
            read_from = start['start_size']
        info['interval_start_offset'] = read_from
        info['interval_end_offset'] = end.st_size
        interval_path = output / (name + '-dserver-interval.log')
        digest = hashlib.sha256()
        fd = None
        try:
            fd = os.open(log, os.O_RDONLY)
            opened = os.fstat(fd)
            info.update(opened_dev=opened.st_dev, opened_inode=opened.st_ino,
                        opened_size=opened.st_size)
            if (opened.st_dev, opened.st_ino) == (end.st_dev, end.st_ino):
                read_bound = end.st_size
            else:
                incomplete('opened descriptor identity differs from the snapshot '
                           'identity: the path was replaced between the snapshot and '
                           'the open')
                read_bound = opened.st_size
                read_from = 0
                info['interval_start_offset'] = 0
                info['interval_end_offset'] = read_bound
            source = os.fdopen(fd, 'rb')
            fd = None
            with source, interval_path.open('wb') as sink:
                info['interval_file'] = interval_path.name
                remaining = max(0, read_bound - read_from)
                source.seek(min(read_from, read_bound))
                while remaining > 0:
                    chunk = source.read(min(LOG_INTERVAL_CHUNK, remaining))
                    if not chunk:
                        incomplete('log ended before the recorded snapshot boundary')
                        break
                    remaining -= len(chunk)
                    info['interval_bytes'] += len(chunk)
                    digest.update(chunk)
                    sink.write(chunk)
                    scan.feed(chunk)
                scan.close()
        except OSError as error:
            incomplete('interval read or write failed: ' + repr(error))
            if fd is not None:
                try:
                    os.close(fd)
                except OSError:
                    pass
        info['interval_sha256'] = digest.hexdigest()
        if info['interval_file'] is not None:
            info['marker_line_count'] = scan.count
            info['marker_preview_truncated'] = scan.truncated
            try:
                post = log.stat()
            except OSError as error:
                info['post_stat_error'] = repr(error)
                incomplete('log path unavailable after the interval copy: ' + repr(error))
            else:
                info.update(post_dev=post.st_dev, post_inode=post.st_ino,
                            post_size=post.st_size)
                if (post.st_dev, post.st_ino) != (opened.st_dev, opened.st_ino):
                    incomplete('path replaced during the interval copy: the current '
                               'path identity differs from the copied descriptor')
    info['marker_lines'] = list(found)
    save(output / (name + '-dserver-interval.json'), info)
    return info


def install(server):
    out = EVIDENCE / ('install-' + server)
    out.mkdir(parents=True, exist_ok=False)
    if sha(BASE / 'snapshot.json') != BASE_PIN:
        raise ValueError('base snapshot changed')
    verify_snapshot(BASE)
    binary, receipt = receipt_for(server)
    if PREFIX.exists():
        raise ValueError('prefix exists; investigate before reuse')

    def run(name, cmd, timeout=300):
        r = record(out, name, cmd, timeout)
        r.check_returncode()
        return r

    run('disk-floor', ['python3', str(ROOT / 'tools/disk_floor.py')])
    ps = run('prior-processes', DOCKER + ['ps', '-eo', 'pid=,stat=,args='])
    live = [line for line in ps.stdout.decode().splitlines()
            if 'darlingserver' in line and not line.split()[1].startswith('Z')]
    if live:
        raise ValueError('live darlingserver already running: ' + repr(live))
    if not OVERLAY.exists():
        shutil.copytree(SOURCE_OVERLAY, OVERLAY, symlinks=True)
        (out / 'overlay-created.txt').write_text('copied from ' + str(SOURCE_OVERLAY) + '\n')
    for role, path in receipt['host_install_mapping'].items():
        source = binary if role == 'darlingserver' else BASE / role
        run('install-' + role, DOCKER + ['install', '-m', '755', str(source), path])
    for role, rel in receipt['overlay_install_mapping'].items():
        run('install-' + role, DOCKER + ['install', '-m', '755', str(BASE / role), str(OVERLAY / rel)])
    installed(out, 'installed-hashes', receipt)
    run('disk-floor-start', ['python3', str(ROOT / 'tools/disk_floor.py')])
    run('start', DOCKER + ['env', 'DSERVER_LOG_LEVEL=debug', 'DPREFIX=' + str(PREFIX),
                           'timeout', '--kill-after=5', '150', 'darling', 'shell', '/usr/bin/true'], 160)
    save(out / 'intent.json', dict(container='xsim-native-aux', prefix=str(PREFIX), overlay=str(OVERLAY),
                                   server=server, server_sha256=SERVERS[server][1],
                                   base_snapshot=str(BASE), base_snapshot_sha256=BASE_PIN,
                                   dmg_sha256=DMG_SHA, component_only=True,
                                   controller_sha256=sha(Path(__file__))))


def _probe_env():
    guest = GUEST_ROOT + str(OVERLAY)
    return [n + '=' + guest for n in ('DYLD_ROOT_PATH', 'IPHONE_SIMULATOR_ROOT', 'SIMULATOR_ROOT')]


def control(name, server, probe, args=(), expect=(), timeout=240):
    out = EVIDENCE / (server + '-' + name)
    if out.exists():
        raise ValueError('attempt already recorded: ' + str(out))
    out.mkdir(parents=True)
    binary, receipt = receipt_for(server)
    save(out / 'intent.json', dict(control=name, server=server, server_sha256=SERVERS[server][1],
                                   probe=probe, args=list(args),
                                   controller_sha256=sha(Path(__file__))))
    record(out, 'disk-floor', ['python3', str(ROOT / 'tools/disk_floor.py')]).check_returncode()
    installed(out, 'installed-hashes', receipt)
    ps = record(out, 'server-processes', DOCKER + ['ps', '-eo', 'pid=,stat=,args='])
    ps.check_returncode()
    servers = _server_lines(ps.stdout.decode())
    if len(servers) != 1:
        raise ValueError('expected exactly one live server, saw ' + repr(servers))
    program = WORK / probe
    r = record(out, 'control', DOCKER + ['env', 'DSERVER_LOG_LEVEL=debug', 'DPREFIX=' + str(PREFIX),
                                         'timeout', '--kill-after=5', str(timeout), 'darling', 'shell', 'env',
                                         *_probe_env(), GUEST_ROOT + str(program), *args], timeout + 30)
    text = r.stdout.decode()
    save(out / 'result.json', dict(returncode=r.returncode, stdout=text,
                                   stderr=r.stderr.decode(errors='replace')))
    missing = [m for m in expect if m not in text]
    log = server_log_window(out, 'control', 'after control ' + name)
    ps_after = record(out, 'processes-after', DOCKER + ['ps', '-eo', 'pid=,stat=,args='])
    ps_after.check_returncode()
    still_live = _server_lines(ps_after.stdout.decode())
    save(out / 'verdict.json', dict(probe_exit=r.returncode, missing_markers=missing,
                                    server_alive_after=len(still_live) == 1,
                                    panic_marker_lines=log.get('panic_or_marker_lines', [])))
    return dict(exit=r.returncode, missing=missing,
                server_alive=len(still_live) == 1,
                panic_lines=log.get('panic_or_marker_lines', []))


def supervised_control(name, server='diagnostic', probe=None, args=(), expect=(), timeout=240,
                       ps_command=None, launch_command=None, launch_match=None,
                       identity_command=None, stop_command=None, probe_command=None,
                       dserver_log=None, ready_marker=None, ready_timeout=90., exit_grace=20.,
                       status_file=None, expected_exe_sha256=None,
                       publish_file=None, launch_config=None):
    """Own one diagnostic-server launch and run one control against it.

    An occupied attempt is refused before anything is touched: no marker or
    status unlink, no launch-config rewrite — the recorded attempt and its
    startup/status bytes stay exactly as they were. A pre-existing live
    server and a launch whose /proc executable is not the pinned server
    binary are refused as well. The launch goes through one container-side
    parent (SERVER_PARENT): the parent spawns the pinned argv with the fd-4
    readiness byte in a polled marker file, publishes the owned child's
    PID/birth BEFORE it waits, keeps stdout and stderr flowing to the two
    separately captured console sinks, and reports the only authoritative
    server ending — its own waitpid receipt, where a signal death is negative
    and an ordinary exit(134) stays 134. The controller-side client's code
    (docker exec's 128+n form in the container) is recorded as transport and
    never names a signal. A launch that never reports readiness is refused
    before the probe runs; the published identity still allows the hanging
    child to be stopped through the verified pidfd helper (SERVER_STOP) and
    reaped by its parent — killing only the launch client never establishes
    cleanup. Without the parent's receipt the server ending stays unknown:
    never kind=alive and never a signal inferred from the transport. The
    stop helper opens the descriptor first, rechecks the recorded /proc birth
    inside that pinned window, and signals only the descriptor, so a reused
    PID or an unsupported pidfd API refuses the stop instead of signaling a
    number. Commands default to the owned container; the offline test
    substitutes host commands and the identical parent/helper scripts for
    synthetic processes.
    """
    out = EVIDENCE / (server + '-supervised-' + name)
    if out.exists():
        raise ValueError('attempt already recorded: ' + str(out))
    binary, receipt = receipt_for(server)
    pinned = expected_exe_sha256 or SERVERS[server][1]
    ps_command = [str(x) for x in (ps_command if ps_command is not None
                                   else DOCKER + ['ps', '-eo', 'pid=,stat=,args='])]
    identity_command = [str(x) for x in (identity_command if identity_command is not None
                                         else DOCKER + ['python3', '-c', PROC_IDENTITY])]
    stop_command = [str(x) for x in (stop_command if stop_command is not None
                                     else DOCKER + ['python3', '-c', SERVER_STOP])]
    ready_marker = Path(ready_marker) if ready_marker is not None \
        else WORK / (name + '-supervised-ready.marker')
    status_file = Path(status_file) if status_file is not None \
        else WORK / (name + '-server-wait.json')
    publish_file = Path(publish_file) if publish_file is not None \
        else WORK / (name + '-server-publish.json')
    launch_match = launch_match if launch_match is not None else 'darlingserver ' + str(PREFIX)
    if launch_command is None:
        config = Path(launch_config) if launch_config is not None \
            else WORK / (name + '-parent-config.json')
        if ' ' in str(ready_marker) or ' ' in str(status_file) or ' ' in str(PREFIX):
            raise ValueError('spaces in the marker/status/prefix would break the container launch')
        ready_marker.unlink(missing_ok=True)
        status_file.unlink(missing_ok=True)
        publish_file.unlink(missing_ok=True)
        config.write_text(json.dumps(dict(marker=str(ready_marker), status=str(status_file),
                                          publish=str(publish_file),
                                          argv=['darlingserver', str(PREFIX), '0', '0', '4', '1'])))
        launch_command = ['docker', 'exec', '--user', 'root', '--env', 'DSERVER_LOG_LEVEL=debug',
                          'xsim-native-aux', 'python3', '-c', SERVER_PARENT, str(config)]
    launch_command = [str(x) for x in launch_command]
    out.mkdir(parents=True)
    save(out / 'intent.json', dict(control=name, server=server, server_sha256=SERVERS[server][1],
                                   supervised=True, probe=probe, args=list(args),
                                   launch_command=launch_command, launch_match=launch_match,
                                   ready_marker=str(ready_marker), status_file=str(status_file),
                                   publish_file=str(publish_file),
                                   expected_exe_sha256=pinned,
                                   controller_sha256=sha(Path(__file__))))
    record(out, 'disk-floor', ['python3', str(ROOT / 'tools/disk_floor.py')]).check_returncode()
    installed(out, 'installed-hashes', receipt)
    census = record(out, 'server-census-before', ps_command)
    census.check_returncode()
    refuse_existing_servers(census.stdout.decode())
    # The measured log interval starts here: identity and offset of the
    # owner's dserver.log before the launch, so pre-run bytes are excluded.
    log_start = server_log_start(dserver_log)
    save(out / 'control-dserver-log-start.json', log_start)
    stdout_path, stderr_path = out / 'server-console.stdout', out / 'server-console.stderr'
    console = {'stdout': stdout_path.open('xb'), 'stderr': stderr_path.open('xb')}
    proc = subprocess.Popen(launch_command, stdout=console['stdout'], stderr=console['stderr'])
    pid = None
    identity = None
    published = None
    stopped = False
    try:
        ready = _wait_ready(ready_marker, proc, ready_timeout)
        # The parent publishes the owned child's PID/birth before it waits,
        # so the instance is verifiable even when readiness never came.
        published = _read_status_file(publish_file)
        save(out / 'server-readiness.json', dict(marker=str(ready_marker), ready=ready,
                                                 marker_bytes_hex=(ready_marker.read_bytes().hex()
                                                                   if ready_marker.exists() else None),
                                                 launch_pid=proc.pid,
                                                 launch_early_exit=proc.poll(),
                                                 published_identity=published))
        if not ready:
            raise ValueError('launch never reported readiness; refusing the probe')
        after = record(out, 'server-processes-launched', ps_command)
        after.check_returncode()
        found = _find_launched_pid(after.stdout.decode(), launch_match)
        if len(found) != 1:
            raise ValueError('expected exactly the launched server, saw ' + repr(found))
        pid = found[0]
        ident = record(out, 'server-identity', [*identity_command, str(pid)])
        ident.check_returncode()
        identity = json.loads(ident.stdout.decode())
        if identity.get('exe_sha256') != pinned:
            raise ValueError('launched server executable differs from the pinned server '
                             + pinned + ': ' + repr(identity))
        if probe_command is None:
            if not probe:
                raise ValueError('supervised control needs a probe or a probe command')
            program = WORK / probe
            probe_command = DOCKER + ['env', 'DSERVER_LOG_LEVEL=debug', 'DPREFIX=' + str(PREFIX),
                                      'timeout', '--kill-after=5', str(timeout), 'darling', 'shell',
                                      'env', *_probe_env(), GUEST_ROOT + str(program), *args]
        r = record(out, 'control', [str(x) for x in probe_command], timeout + 30)
        text = r.stdout.decode(errors='replace')
        save(out / 'result.json', dict(returncode=r.returncode, stdout=text,
                                       stderr=r.stderr.decode(errors='replace')))
        missing = [m for m in expect if m not in text]
        # One explicit final snapshot of the complete measured interval, then
        # the familiar tail artifact kept beside it for readers.
        log = server_log_interval(out, 'control', log_start,
                                  'after supervised control ' + name, dserver_log)
        server_log_window(out, 'control', 'after supervised control ' + name, dserver_log)
        ps_after = record(out, 'processes-after', ps_command)
        ps_after.check_returncode()
        alive_after = len(_find_launched_pid(ps_after.stdout.decode(), launch_match)) == 1
        authoritative = _wait_authoritative_wait(status_file, proc, exit_grace)
        try:
            transport_code = proc.wait(timeout=5.)
        except subprocess.TimeoutExpired:
            transport_code = None
            stopped = True
        console_out = stdout_path.read_text(errors='replace')
        console_err = stderr_path.read_text(errors='replace')
        verdict = dict(probe_exit=r.returncode, probe_reported_negative_111='-111' in text,
                       probe_missing_markers=missing,
                       server=dict(pid=pid, identity=identity,
                                   # The parent's receipt only: without it the
                                   # ending stays unknown, never alive and never
                                   # a transport-inferred signal.
                                   wait=decode_wait_code(authoritative['decoded_exit']
                                                         if authoritative else None),
                                   transport=decode_transport_code(transport_code),
                                   receipt=authoritative,
                                   alive_after=alive_after, stopped_by_controller=stopped),
                       console_stdout_panic_lines=_stream_marker_lines(console_out),
                       console_stderr_panic_lines=_stream_marker_lines(console_err),
                       dserver=dict(exists=log.get('exists'),
                                    # Scoped to the measured interval: an
                                    # empty or incomplete list never infers
                                    # converter non-reach from absence.
                                    complete=log.get('complete'),
                                    incomplete_reasons=log.get('incomplete_reasons', []),
                                    interval_bytes=log.get('interval_bytes'),
                                    interval_sha256=log.get('interval_sha256'),
                                    marker_lines=log.get('marker_lines', []),
                                    marker_line_count=log.get('marker_line_count')))
        save(out / 'verdict.json', verdict)
        return verdict
    finally:
        console['stdout'].close()
        console['stderr'].close()
        receipt = _read_status_file(status_file)
        if receipt is not None and pid is None:
            # The parent's receipt is authoritative about which instance ended.
            pid = receipt.get('pid')
        birth = (identity or {}).get('starttime')
        if birth is None and receipt is not None:
            birth = receipt.get('birth')
        # Re-read the launch publication late: the parent wrote the owned
        # child's PID/birth before it waited, so the instance stays
        # verifiable even when readiness never came and even when the launch
        # client itself died.
        published = _read_status_file(publish_file) or published
        if pid is None and published:
            pid = published.get('pid')
        if birth is None and published:
            birth = published.get('birth')
        if receipt is None:
            if pid is not None and birth is not None:
                # No receipt: the owned child may still be alive whether the
                # launch client is alive or already gone. The verified pidfd
                # helper stops the child itself; the parent's waitpid then
                # reaps it and completes the authoritative receipt.
                stopped = True
                stop_launch(out, stop_command, pid, birth)
            else:
                save(out / 'server-stop-refused.json',
                     dict(pid=pid, reason='no recorded birth to recheck; refusing the stop',
                          recorded_identity=identity, receipt=receipt, published=published))
        parent_wait_incomplete = False
        if proc.poll() is None:
            stopped = True
            try:
                proc.wait(timeout=15)
            except subprocess.TimeoutExpired:
                parent_wait_incomplete = True
                save(out / 'server-parent-wait-incomplete.json',
                     dict(parent_client_pid=proc.pid, server_pid=pid, birth=birth,
                          reason='wait owner retained; child reaping is incomplete'))
        # Re-read after the wait: a stop or natural ending completes the
        # parent's receipt after the first read above.
        receipt = _read_status_file(status_file) or receipt
        # The launch's ending is the round's central fact: the parent's
        # waitpid receipt when it exists — otherwise an unknown ending,
        # never kind=alive and never a signal inferred from the transport —
        # with the client's transport code recorded separately, on every
        # path including the refusals where no verdict is written.
        save(out / 'launch-wait.json',
             dict(wait=decode_wait_code(receipt['decoded_exit'] if receipt else None),
                  receipt=receipt, published_identity=published,
                  transport=decode_transport_code(proc.poll()),
                  stopped_by_controller=stopped,
                  parent_wait_incomplete=parent_wait_incomplete))
        if parent_wait_incomplete:
            raise RuntimeError('owned server parent is still waiting; ownership retained')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=['install', 'control', 'supervised-control'])
    parser.add_argument('--server', choices=sorted(SERVERS), default='diagnostic')
    parser.add_argument('--name')
    parser.add_argument('--probe', choices=['probe-panic/semaphore_panic_probe_sim',
                                            'probe-s2c/s2c_target_death_probe_sim',
                                            'probe-s2c-race/semaphore_s2c_death_race_probe_sim'])
    parser.add_argument('--arg', action='append', default=[])
    parser.add_argument('--expect', action='append', default=[])
    parser.add_argument('--timeout', type=int, default=240)
    args = parser.parse_args()
    EVIDENCE.mkdir(parents=True, exist_ok=True)
    if args.action == 'install':
        install(args.server)
    elif args.action == 'supervised-control':
        if not args.name or not args.probe:
            raise ValueError('supervised-control needs --name and --probe')
        print(json.dumps(supervised_control(args.name, args.server, args.probe, tuple(args.arg),
                                            tuple(args.expect), args.timeout)))
    else:
        if not args.name or not args.probe:
            raise ValueError('control needs --name and --probe')
        print(json.dumps(control(args.name, args.server, args.probe, tuple(args.arg),
                                 tuple(args.expect), args.timeout)))


if __name__ == '__main__':
    main()
