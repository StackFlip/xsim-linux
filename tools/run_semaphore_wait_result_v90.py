"""Install the round's server into xsim-native-aux and run the semaphore wait-result controls.

The reproduction owns only xsim-native-aux, an explicit DPREFIX and a fresh
overlay copied from the v88 overlay the v89 prefix reused. Controls use our own
probe processes (semaphore_panic_probe timed-wait/destroy storm and
s2c_target_death_probe cross-task S2C death) with DSERVER_LOG_LEVEL=debug; the
v90 converter diagnostic names any out-of-range wait result before its panic.
Each control may run at most three attempts; every attempt is recorded.
"""
import argparse
import json
import shutil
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


def _server_lines(text):
    servers = []
    for line in text.splitlines():
        fields = line.split(None, 2)
        if len(fields) < 3 or fields[1].startswith('Z'):
            continue
        command = fields[2]
        executable = command.split(' ', 1)[0]
        if executable.endswith('darlingserver') and command.split(' ')[1:2] == [str(PREFIX)]:
            servers.append(line)
    return servers


def server_log_window(output, name, note):
    log = Path(str(PREFIX) + '/private/var/log/dserver.log')
    info = dict(path=str(log), exists=log.exists(),
                size=log.stat().st_size if log.exists() else None,
                offset_note=note, unix_time=time.time())
    if log.exists():
        tail = subprocess.run(['tail', '-c', '262144', str(log)], capture_output=True, text=True)
        (output / (name + '-dserver-tail.log')).write_text(tail.stdout)
        marker = [line for line in tail.stdout.splitlines()
                  if 'XSIM_SEMAPHORE_WAIT_RESULT_V90' in line or 'semaphore_block' in line
                  or 'duct-tape panic' in line or 'semaphore_timedwait failed' in line]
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


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=['install', 'control'])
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
    else:
        if not args.name or not args.probe:
            raise ValueError('control needs --name and --probe')
        print(json.dumps(control(args.name, args.server, args.probe, tuple(args.arg),
                                 tuple(args.expect), args.timeout)))


if __name__ == '__main__':
    main()
