"""Detached, kernel-owned host component replay; always restore installed providers."""
import json
import os
from pathlib import Path
import subprocess
import time
from tools.observe_native_getcwd import record
from tools.build_filesystem_identity import sha, verify_snapshot

DATA = Path('/mnt/DATA/xsim-linux-cache')
WORK = DATA / 'kernel-systemstatusd-spawn45-20261108-r3'
PROVIDER = WORK / 'provider'
PREFIX = WORK / 'prefix'
EVIDENCE = Path(__file__).resolve().parents[1] / '.cache/evidence/kernel-systemstatusd-spawn45-20261108-r3'
DOCKER = ['docker', 'exec', '--user', 'root', 'xsim-native']


def gate(load, processes):
    if load >= 6:
        raise RuntimeError('load must be below 6')
    for line in processes.splitlines():
        fields = line.split(None, 2)
        if len(fields) == 3 and not fields[1].startswith('Z') and any(
                token in fields[2] for token in ('unittest', 'measure_', 'observe_')):
            raise RuntimeError('measurement/test process active: ' + line)


def command(program, *args):
    return DOCKER + ['env', 'DPREFIX=' + str(PREFIX), 'timeout', '--kill-after=5',
                     '90', 'darling', 'shell', '/Volumes/SystemRoot' + str(program), *args]


def verify_restored(output, mapping, backup):
    actual = {row.split(None, 1)[1].strip(): row.split()[0]
              for row in output.decode().splitlines()}
    if any(actual[target] != sha(backup / name) for name, target in mapping.items()):
        raise RuntimeError('restored provider hash mismatch')


def main():
    global WORK, PROVIDER, PREFIX, EVIDENCE
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--role2', action='store_true')
    parser.add_argument('--display', action='store_true', help='Use the pinned display role-2 composition')
    args = parser.parse_args()
    if args.display and not args.role2:
        parser.error('--display requires --role2')
    if args.role2:
        WORK = DATA / 'kernel-systemstatusd-role2-20261108-r1'
        PROVIDER = WORK / 'provider'
        PREFIX = WORK / 'prefix'
        EVIDENCE = Path(__file__).resolve().parents[1] / '.cache/evidence/kernel-systemstatusd-role2-20261108-r1'
    if args.display:
        WORK = DATA / 'kernel-display-role2-provider-20261108-r1'
        PROVIDER = WORK / 'provider'
        PREFIX = WORK / 'prefix'
        EVIDENCE = Path(__file__).resolve().parents[1] / '.cache/evidence/kernel-display-role2-provider-20261108-r1'
        if sha(PROVIDER / 'snapshot.json') != json.loads((WORK / 'qualified-build.json').read_text())['snapshot_sha256']:
            raise RuntimeError('display snapshot differs from qualified build')

    EVIDENCE.mkdir(exist_ok=True)
    verify_snapshot(PROVIDER)
    census = subprocess.check_output(DOCKER + ['ps', '-eo', 'stat,comm'], text=True)
    if any('darlingserver' in row and not row.split()[0].startswith('Z') for row in census.splitlines()):
        raise RuntimeError('kernel owner is live')
    def run(name, args, timeout=120):
        return record(EVIDENCE, name, args, timeout)
    run('disk-floor', ['python3', 'tools/disk_floor.py']).check_returncode()
    processes = subprocess.check_output(['ps', '-eo', 'pid,stat,args'], text=True)
    load = os.getloadavg()[0]
    gate(load, processes)
    (EVIDENCE / 'gate.json').write_text(json.dumps(dict(load=load, processes=processes)))
    mapping = json.loads((PROVIDER / 'handoff.json').read_text())['host_install_mapping']
    backup = WORK / 'host-backup'
    backup.mkdir(exist_ok=False)
    restored = []
    try:
        for name, target in mapping.items():
            run('backup-' + name, ['docker', 'cp', 'xsim-native:' + target, str(backup / name)]).check_returncode()
            restored.append((name, target))
            run('install-' + name, ['docker', 'cp', str(PROVIDER / name), 'xsim-native:' + target]).check_returncode()
            run('mode-' + name, DOCKER + ['chmod', '755', target]).check_returncode()
        (EVIDENCE / 'run-pins.json').write_text(json.dumps(dict(provider=sha(PROVIDER/'snapshot.json'),
            images={n:sha(PROVIDER/n) for n in mapping},
            probes={str(p):sha(p) for p in ([WORK/'probe/app_watch'] if args.role2 else [WORK/'probe/app_watch',WORK/'missing-probe/systemstatus_spawn_probe'])}),indent=2))
        if not args.role2:
            run('disk-floor-missing', ['python3', 'tools/disk_floor.py']).check_returncode()
            gate(os.getloadavg()[0], subprocess.check_output(['ps','-eo','pid,stat,args'],text=True))
            run('missing', command(WORK/'missing-probe/systemstatus_spawn_probe')).check_returncode()
        for mode in ('five', 'exec', 'replacement'):
            run('disk-floor-' + mode, ['python3', 'tools/disk_floor.py']).check_returncode()
            gate(os.getloadavg()[0], subprocess.check_output(['ps','-eo','pid,stat,args'],text=True))
            run(mode, command(WORK/'probe/app_watch', mode)).check_returncode()
    finally:
        run('shutdown', DOCKER + ['env', 'DPREFIX='+str(PREFIX), 'timeout', '--kill-after=5', '40', 'darling', 'shutdown'], 50)
        for name,target in restored:
            run('restore-' + name, ['docker','cp',str(backup/name),'xsim-native:'+target]).check_returncode()
        hashes = run('restored-hashes', DOCKER + ['sha256sum', *mapping.values()])
        hashes.check_returncode()
        verify_restored(hashes.stdout, dict(restored), backup)
        run('final-census', DOCKER + ['ps','-eo','pid,stat,comm,args'])


if __name__ == '__main__':
    main()
