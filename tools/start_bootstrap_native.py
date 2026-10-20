#!/usr/bin/env python3
"""Start the owned bootstrap server with persistent stdout and stderr.

Requires a running xsim-bootstrap container with no live server. It reuses the
recorded prefix and provider bytes, waits for the read-only original runtime,
and verifies that the server inherited regular-file output sinks. It never
stops a container, installs providers or launches the Simulator.
"""
import argparse
import hashlib
import json
from pathlib import Path
import shlex
import subprocess
import time

from replay_ui_snapshot import expected_installed_hashes
from run_simulator_bootstrap import verify_snapshot

LARGE = Path('/mnt/DATA/xsim-linux-cache')
DOCKER = ['docker', 'exec', '--user', 'root', 'xsim-bootstrap']
ORIGINAL = '/ios-mount-root/root/Library/Developer/CoreSimulator/Profiles/Runtimes/iOS 26.5.simruntime/Contents/Resources/RuntimeRoot/sbin/launchd_sim'


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--state', type=Path, default=LARGE / 'bootstrap-ui-replay-owned-state.json')
    parser.add_argument('--evidence', type=Path, required=True)
    parser.add_argument('--log', type=Path, required=True)
    args = parser.parse_args()
    evidence, log = args.evidence.resolve(), args.log.resolve()
    for path in (evidence, log):
        if not path.is_relative_to(LARGE) or not path.relative_to(LARGE).parts[0].startswith(('bootstrap-', 'evidence-bootstrap-')):
            raise ValueError('Bootstrap startup output must remain in its owned large cache')
    evidence.mkdir(parents=True, exist_ok=False)
    log.parent.mkdir(parents=True, exist_ok=True)
    if log.exists() and not log.is_file():
        raise ValueError('Persistent bootstrap log must be a regular file')
    report = dict(container='xsim-bootstrap', passed=False, runtime_apple_files_modified=False,
                  providers_installed=False, new_prefix_created=False, records=[])
    started = time.monotonic()

    def run(phase, command, timeout=30):
        tick = time.monotonic()
        result = subprocess.run(command, capture_output=True, text=True, timeout=timeout)
        row = dict(phase=phase, command=command, exit_code=result.returncode,
                   elapsed_seconds=time.monotonic()-tick, stdout=result.stdout, stderr=result.stderr)
        report['records'].append(row)
        (evidence / (phase+'.json')).write_text(json.dumps(row, indent=2)+'\n')
        if result.returncode:
            raise RuntimeError(phase+' failed: '+result.stderr)
        return result.stdout

    try:
        state = json.loads(args.state.read_text())
        prefix, overlay = [Path(state['names'][name]) for name in ('prefix', 'overlay')]
        if any(p.parent != LARGE or not p.name.startswith('bootstrap-') for p in (prefix, overlay)):
            raise ValueError('Recorded prefix or overlay is outside bootstrap ownership')
        provider = Path(state['source_snapshot'])
        snapshot_sha = hashlib.sha256((provider / 'snapshot.json').read_bytes()).hexdigest()
        if snapshot_sha != state['source_snapshot_sha256']:
            raise ValueError('Recorded frozen provider identity changed')
        manifest = verify_snapshot(provider)
        expected = expected_installed_hashes(manifest, overlay, 'host-launchd' in manifest['files'])
        hashes = run('installed-hashes', DOCKER+['sha256sum', *expected])
        actual = {line.split(maxsplit=1)[1]: line.split(maxsplit=1)[0] for line in hashes.splitlines()}
        if actual != expected:
            raise ValueError('Installed providers differ from the frozen provider')
        ps = run('servers-before', DOCKER+['ps', '-eo', 'pid,stat,args'])
        if any(len(f := line.split(None, 2)) == 3 and not f[1].startswith('Z') and f[2].startswith('darlingserver ') for line in ps.splitlines()):
            raise ValueError('Preserve the already running bootstrap server')
        mountinfo = run('mountinfo-before', DOCKER+['cat', '/proc/self/mountinfo'])
        mounted = any(len(f := line.split()) > 6 and f[4] == '/ios-mount-root' and 'ro' in f[5].split(',') and ' - fuse ' in line for line in mountinfo.splitlines())
        if not mounted:
            run('mount-original-readonly', ['docker', 'exec', '--user', 'root', '-d', 'xsim-bootstrap', str(LARGE/'apfs-fuse/build/apfs-fuse'), '-o', 'ro,allow_other', '/runtime-image.dmg', '/ios-mount-root'])
        run('original-ready', DOCKER+['timeout', '30', 'sh', '-c', 'while ! test -r '+shlex.quote(ORIGINAL)+'; do sleep 0.1; done'], 35)
        mountinfo = run('mountinfo-ready', DOCKER+['cat', '/proc/self/mountinfo'])
        if not any(len(f := line.split()) > 6 and f[4] == '/ios-mount-root' and 'ro' in f[5].split(',') and ' - fuse ' in line for line in mountinfo.splitlines()):
            raise ValueError('Original runtime mount is not read-only')
        command = ['docker', 'exec', '--user', 'root', '--env', 'DPREFIX='+str(prefix), 'xsim-bootstrap', 'sh', '-c', 'exec timeout --kill-after=5 90 darling shell /usr/bin/id >> '+shlex.quote(str(log))+' 2>&1']
        run('start-with-persistent-sinks', command, 100)
        scan = "import json,pathlib,stat,sys;out=[];log=pathlib.Path(sys.argv[1]);expected=log.stat()\nfor p in pathlib.Path('/proc').iterdir():\n try:\n  a=(p/'cmdline').read_bytes().split(b'\\0');s=(p/'stat').read_text();f=s[s.rindex(')')+2:].split()\n  if a[0]!=b'darlingserver' or f[0]=='Z':continue\n  fds={}\n  for n in ('1','2'):\n   fd=p/'fd'/n;st=fd.stat();fds[n]=dict(path=str(fd.resolve()),regular_file=stat.S_ISREG(st.st_mode),same_log_inode=(st.st_dev,st.st_ino)==(expected.st_dev,expected.st_ino))\n  final=(p/'stat').read_text();assert final[final.rindex(')')+2:].split()[19]==f[19]\n  out.append(dict(pid=int(p.name),starttime=f[19],argv=[x.decode() for x in a if x],fds=fds))\n except (OSError,ValueError):pass\nprint(json.dumps(out))"
        servers = json.loads(run('server-identity-and-sinks', DOCKER+['python3', '-c', scan, str(log)]))
        if len(servers) != 1 or servers[0]['argv'][1] != str(prefix) or any(fd['path'] != str(log) or not fd['regular_file'] or not fd['same_log_inode'] for fd in servers[0]['fds'].values()):
            raise ValueError('Server identity or persistent output sink differs')
        report.update(passed=True, prefix=str(prefix), overlay=str(overlay), server=servers[0], log=str(log), provider_snapshot_sha256=snapshot_sha)
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as error:
        report['error'] = repr(error)
    report['elapsed_seconds'] = time.monotonic()-started
    (evidence/'verification.json').write_text(json.dumps(report, indent=2)+'\n')
    print(json.dumps({k:v for k,v in report.items() if k != 'records'}, indent=2))
    return 0 if report['passed'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
