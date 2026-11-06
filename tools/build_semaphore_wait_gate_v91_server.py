#!/usr/bin/env python3
"""Build the v91 wait gate over the sealed v89 lineage, retaining v90 fixes."""
import argparse
from pathlib import Path
from tools.build_semaphore_wait_result_v90_server import build


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    build(args.output.resolve(), 'darlingserver-semaphore-wait-gate-v91.patch',
          'semaphore_wait_gate_v91')


if __name__ == '__main__':
    main()


def smoke(snapshot, prefix, output, container='xsim-native'):
    """Start/stop only the frozen server through the qualified v90 supervisor."""
    import json
    import subprocess
    import time
    from tools.build_filesystem_identity import sha, verify_snapshot
    from tools.observe_native_getcwd import record
    from tools.run_semaphore_wait_result_v90 import SERVER_PARENT, SERVER_STOP, PROC_IDENTITY, _wait_ready

    if container != 'xsim-native':
        raise ValueError('This smoke belongs only to xsim-native')
    verify_snapshot(snapshot)
    binary = snapshot / 'darlingserver'
    output.mkdir(parents=True, exist_ok=False)
    docker = ['docker', 'exec', '--user', 'root', container]
    record(output, 'disk-floor', ['python3', str(Path(__file__).with_name('disk_floor.py'))]).check_returncode()
    census = record(output, 'census-before', docker + ['ps', '-eo', 'pid=,stat=,args='])
    census.check_returncode()
    if any('darlingserver ' in row and not row.split()[1].startswith('Z') for row in census.stdout.decode().splitlines()):
        raise ValueError('Owner already has a live server')
    marker, status, publish = [output / name for name in ('ready', 'wait.json', 'publish.json')]
    config = output / 'config.json'
    config.write_text(json.dumps(dict(marker=str(marker), status=str(status), publish=str(publish),
                                      argv=[str(binary), str(prefix), '0', '0', '4', '1'])))
    command = docker + ['env', 'DSERVER_LOG_LEVEL=debug', 'DPREFIX=' + str(prefix),
                        'python3', '-c', SERVER_PARENT, str(config)]
    started = time.time()
    with (output / 'stdout').open('wb') as stdout, (output / 'stderr').open('wb') as stderr:
        process = subprocess.Popen(command, stdout=stdout, stderr=stderr)
        try:
            ready = _wait_ready(marker, process, 30.)
            if not ready:
                raise RuntimeError('server readiness absent')
            identity = json.loads(publish.read_text())
            info = record(output, 'identity', docker + ['python3', '-c', PROC_IDENTITY, str(identity['pid'])])
            info.check_returncode()
            if json.loads(info.stdout)['exe_sha256'] != sha(binary):
                raise RuntimeError('wrong server executable')
        finally:
            if publish.exists() and not status.exists():
                identity = json.loads(publish.read_text())
                record(output, 'stop', docker + ['python3', '-c', SERVER_STOP,
                                                 str(identity['pid']), str(identity['birth'])]).check_returncode()
            code = process.wait(timeout=20)
            (output / 'command.json').write_text(json.dumps(dict(command=command, exit_code=code,
                elapsed_seconds=time.time()-started, provider_snapshot_sha256=sha(snapshot/'snapshot.json'),
                original_apple_image=None, scope='server startup/shutdown only'), indent=2)+'\n')
    cleanup_smoke_launchd(prefix, output, docker, census.stdout.decode())
    record(output, 'census-after', docker + ['ps', '-eo', 'pid=,stat=,args=']).check_returncode()
    if not status.exists():
        raise RuntimeError('missing authoritative server wait receipt')


def launchd_candidates(census, prefix, baseline):
    before = {row.split()[0] for row in baseline.splitlines() if row.split()}
    return [int(parts[0]) for row in census.splitlines()
            if len(parts := row.split(None, 2)) == 3 and parts[0] not in before
            and parts[2] == 'vchroot ' + str(prefix) + ' /sbin/launchd']


def cleanup_smoke_launchd(prefix, output, docker, baseline):
    import json
    from tools.observe_native_getcwd import record
    from tools.run_semaphore_wait_result_v90 import SERVER_STOP, PROC_IDENTITY
    census = record(output, 'cleanup-census', docker + ['ps', '-eo', 'pid=,stat=,args='])
    census.check_returncode()
    for pid in launchd_candidates(census.stdout.decode(), prefix, baseline):
        result = record(output, 'launchd-identity-' + str(pid),
                        docker + ['python3', '-c', PROC_IDENTITY, str(pid)])
        result.check_returncode()
        identity = json.loads(result.stdout)
        if identity['argv'][:3] != ['vchroot', str(prefix), '/sbin/launchd']:
            raise ValueError('Smoke child identity changed')
        record(output, 'launchd-stop-' + str(pid), docker + ['python3', '-c', SERVER_STOP,
               str(pid), str(identity['starttime'])]).check_returncode()
