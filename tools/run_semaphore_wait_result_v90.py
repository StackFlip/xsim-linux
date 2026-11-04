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
exit signal.
"""
import argparse
import json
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


def decode_wait_code(code):
    """Name a wait result without guessing its form.

    A directly waited host child reports signal deaths negative; docker exec
    reports them as 128+signal. Anything else is an ordinary exit code, and a
    live process has no wait result at all.
    """
    if code is None:
        return dict(raw=None, kind='alive', signal=None, exit_code=None)
    if code < 0:
        return dict(raw=code, kind='signal', signal=signal.Signals(-code).name, exit_code=None)
    if code > 128:
        try:
            return dict(raw=code, kind='signal', signal=signal.Signals(code - 128).name,
                        exit_code=None)
        except ValueError:
            pass
    return dict(raw=code, kind='exit', signal=None, exit_code=code)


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
                       expected_exe_sha256=None):
    """Own one diagnostic-server launch and run one control against it.

    Refuses a pre-existing live server and a launch whose /proc executable is
    not the pinned server binary. The launch's stdout and stderr are captured
    separately (the panic text and the XSIM marker use different sinks), its
    PID/start/exe identity is recorded, and its wait/exit status is joined with
    the probe's own exit into one verdict: a probe -111 stays distinct from the
    server's actual exit signal. Commands default to the owned container; the
    offline test substitutes host commands for a synthetic process.
    """
    binary, receipt = receipt_for(server)
    pinned = expected_exe_sha256 or SERVERS[server][1]
    ps_command = [str(x) for x in (ps_command if ps_command is not None
                                   else DOCKER + ['ps', '-eo', 'pid=,stat=,args='])]
    identity_command = [str(x) for x in (identity_command if identity_command is not None
                                         else DOCKER + ['python3', '-c', PROC_IDENTITY])]
    stop_command = [str(x) for x in (stop_command if stop_command is not None else DOCKER + ['kill'])]
    ready_marker = Path(ready_marker) if ready_marker is not None \
        else WORK / (name + '-supervised-ready.marker')
    launch_match = launch_match if launch_match is not None else 'darlingserver ' + str(PREFIX)
    if launch_command is None:
        if ' ' in str(ready_marker) or ' ' in str(PREFIX):
            raise ValueError('spaces in the marker/prefix would break the container launch')
        ready_marker.unlink(missing_ok=True)
        launch_command = ['docker', 'exec', '--user', 'root', '--env', 'DSERVER_LOG_LEVEL=debug',
                          'xsim-native-aux', 'sh', '-c',
                          'exec 4>>%s; exec darlingserver %s 0 0 4 1' % (ready_marker, PREFIX)]
    launch_command = [str(x) for x in launch_command]
    out = EVIDENCE / (server + '-supervised-' + name)
    if out.exists():
        raise ValueError('attempt already recorded: ' + str(out))
    out.mkdir(parents=True)
    save(out / 'intent.json', dict(control=name, server=server, server_sha256=SERVERS[server][1],
                                   supervised=True, probe=probe, args=list(args),
                                   launch_command=launch_command, launch_match=launch_match,
                                   ready_marker=str(ready_marker), expected_exe_sha256=pinned,
                                   controller_sha256=sha(Path(__file__))))
    record(out, 'disk-floor', ['python3', str(ROOT / 'tools/disk_floor.py')]).check_returncode()
    installed(out, 'installed-hashes', receipt)
    census = record(out, 'server-census-before', ps_command)
    census.check_returncode()
    refuse_existing_servers(census.stdout.decode())
    stdout_path, stderr_path = out / 'server-console.stdout', out / 'server-console.stderr'
    console = {'stdout': stdout_path.open('xb'), 'stderr': stderr_path.open('xb')}
    proc = subprocess.Popen(launch_command, stdout=console['stdout'], stderr=console['stderr'])
    pid = None
    identity = None
    stopped = False
    try:
        ready = _wait_ready(ready_marker, proc, ready_timeout)
        save(out / 'server-readiness.json', dict(marker=str(ready_marker), ready=ready,
                                                 marker_bytes_hex=(ready_marker.read_bytes().hex()
                                                                   if ready_marker.exists() else None),
                                                 launch_pid=proc.pid,
                                                 launch_early_exit=proc.poll()))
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
        log = server_log_window(out, 'control', 'after supervised control ' + name, dserver_log)
        ps_after = record(out, 'processes-after', ps_command)
        ps_after.check_returncode()
        alive_after = len(_find_launched_pid(ps_after.stdout.decode(), launch_match)) == 1
        try:
            code = proc.wait(timeout=exit_grace)
        except subprocess.TimeoutExpired:
            code = None
            stopped = True
        console_out = stdout_path.read_text(errors='replace')
        console_err = stderr_path.read_text(errors='replace')
        verdict = dict(probe_exit=r.returncode, probe_reported_negative_111='-111' in text,
                       probe_missing_markers=missing,
                       server=dict(pid=pid, identity=identity, wait=decode_wait_code(code),
                                   alive_after=alive_after, stopped_by_controller=stopped),
                       console_stdout_panic_lines=_stream_marker_lines(console_out),
                       console_stderr_panic_lines=_stream_marker_lines(console_err),
                       dserver=dict(exists=log.get('exists'),
                                    marker_lines=log.get('panic_or_marker_lines', [])))
        save(out / 'verdict.json', verdict)
        return verdict
    finally:
        console['stdout'].close()
        console['stderr'].close()
        if proc.poll() is None:
            stopped = True
            if pid is not None:
                record(out, 'server-stop', [*stop_command, str(pid)], 30)
            try:
                proc.wait(timeout=15)
            except subprocess.TimeoutExpired:
                proc.terminate()
                proc.wait(timeout=15)
        # The launch's wait status is the round's central fact: record it even
        # on the refusal paths, where no verdict is written.
        save(out / 'launch-wait.json', dict(wait=decode_wait_code(proc.poll()),
                                            stopped_by_controller=stopped))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=['install', 'control', 'supervised-control'])
    parser.add_argument('--server', choices=sorted(SERVERS), default='diagnostic')
    parser.add_argument('--name')
    parser.add_argument('--probe', choices=['probe-panic/semaphore_panic_probe_sim',
                                            'probe-s2c/s2c_target_death_probe_sim'])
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
