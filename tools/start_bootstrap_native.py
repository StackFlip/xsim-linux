#!/usr/bin/env python3
"""Start the owned bootstrap server with persistent stdout and stderr.

Requires a running xsim-bootstrap container with no live server. It reuses the
recorded prefix and provider bytes, waits for the read-only original runtime,
and verifies that the server inherited regular-file output sinks. It never
stops a container, installs providers or launches the Simulator.
An existing .init.pid blocks startup, including a PID retained as a zombie.
The guard records its Linux start ticks and preserves the file for separately
authenticated owner recovery. It never clears a PID file or signals a process.

--iokit-power-bridge names the socket of an already running host power bridge
(kernel provider native-iokit-power-v68-provider-r1). The path must be a live
socket in a bootstrap-owned cache directory. It is passed as
XSIM_IOKIT_POWER_BRIDGE on the docker exec that starts the server and nowhere
else; darlingserver removes the variable before it starts launchd.
--server-log-level sets DSERVER_LOG_LEVEL the same way.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shlex
import stat
import subprocess
import time

from replay_ui_snapshot import expected_installed_hashes
from run_simulator_bootstrap import verify_snapshot

LARGE = Path('/mnt/DATA/xsim-linux-cache')
DOCKER = ['docker', 'exec', '--user', 'root', 'xsim-bootstrap']
ORIGINAL = '/ios-mount-root/root/Library/Developer/CoreSimulator/Profiles/Runtimes/iOS 26.5.simruntime/Contents/Resources/RuntimeRoot/sbin/launchd_sim'
LOG_LEVELS = ('error', 'warning', 'info', 'debug')

INIT_PID_PREFLIGHT = r'''
import json, os, stat, sys
from pathlib import Path

def fingerprint(st):
    return (st.st_dev, st.st_ino, st.st_mode, st.st_uid, st.st_gid,
            st.st_size, st.st_mtime_ns, st.st_ctime_ns)

def process(pid):
    text = Path('/proc/%d/stat' % pid).read_text()
    end = text.rindex(')')
    fields = text[end + 2:].split()
    return dict(pid=pid, comm=text[text.index('(') + 1:end], state=fields[0],
                ppid=int(fields[1]), start_ticks=fields[19])

def inspect(prefix):
    path = Path(prefix) / '.init.pid'
    result = dict(prefix=prefix, init_pid_file=str(path), startup_allowed=False,
                  classification='untrusted', identity_authenticated=False)
    try:
        try:
            fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        except FileNotFoundError:
            result.update(startup_allowed=True, classification='absent',
                          reason='No .init.pid exists; the separate live-server check still applies.')
            return result
        with os.fdopen(fd, 'rb') as stream:
            before = os.fstat(stream.fileno())
            if not stat.S_ISREG(before.st_mode):
                raise ValueError('.init.pid must be a regular file, without symlinks')
            raw = stream.read(65)
            value = raw.strip()
            if len(raw) > 64 or not value.isdigit() or not 0 < int(value) < 2**31:
                raise ValueError('.init.pid must contain one positive Linux PID')
            pid = int(value)
            result.update(pid=pid, file=dict(device=before.st_dev, inode=before.st_ino,
                          mode=oct(stat.S_IMODE(before.st_mode)), uid=before.st_uid,
                          gid=before.st_gid, mtime_ns=before.st_mtime_ns))
            try:
                first = process(pid)
            except FileNotFoundError:
                result.update(classification='stale_absent', reason=
                              '.init.pid names absent PID %d; preserve it pending owner-authenticated recovery.' % pid)
            else:
                second = process(pid)
                if any(first[k] != second[k] for k in ('pid', 'comm', 'start_ticks')):
                    raise ValueError('PID identity changed during .init.pid preflight')
                result['process'] = second
                if second['comm'] != 'darlingserver':
                    result.update(classification='untrusted_process', reason=
                                  '.init.pid names a process other than darlingserver; preserve both.')
                elif second['state'] == 'Z':
                    result.update(classification='stale_zombie', reason=
                                  'Stale .init.pid names zombie darlingserver PID %d, start ticks %s; '
                                  'preserve it pending owner-authenticated recovery.' % (pid, second['start_ticks']))
                else:
                    result.update(classification='live', reason=
                                  '.init.pid names a non-zombie darlingserver; preserve the existing owner.')
            if fingerprint(before) != fingerprint(os.fstat(stream.fileno())) or fingerprint(before) != fingerprint(path.lstat()):
                raise ValueError('.init.pid changed during preflight')
    except (OSError, ValueError, IndexError) as error:
        result.update(startup_allowed=False, classification='untrusted',
                      reason='Cannot authenticate .init.pid for startup; preserve it: ' + str(error))
    return result

print(json.dumps(inspect(sys.argv[1])))
'''


def init_pid_preflight_command(prefix):
    """Read the PID file in its own PID namespace, without invoking Darling."""
    return DOCKER + ['python3', '-I', '-S', '-B', '-c', INIT_PID_PREFLIGHT, str(prefix)]


def owned(path, large=LARGE):
    return path.is_relative_to(large) and path.relative_to(large).parts[0].startswith(('bootstrap-', 'evidence-bootstrap-'))


def power_bridge_socket(path, large=LARGE):
    """The bridge must already listen: a server that starts without it publishes no IOKit main port for its lifetime."""
    path = Path(path)
    if not path.is_absolute() or path.resolve() != path or not owned(path, large):
        raise ValueError('IOKit power bridge socket must be an absolute path in a bootstrap-owned cache directory')
    if len(os.fsencode(path)) >= 108:
        raise ValueError('IOKit power bridge socket path does not fit sockaddr_un')
    if not stat.S_ISSOCK(path.stat().st_mode):
        raise ValueError('IOKit power bridge socket is not a listening socket: ' + str(path))
    return path


def server_start_command(prefix, log, power_bridge=None, log_level=None):
    environment = ['--env', 'DPREFIX='+str(prefix)]
    if power_bridge is not None:
        environment += ['--env', 'XSIM_IOKIT_POWER_BRIDGE='+str(power_bridge)]
    if log_level is not None:
        if log_level not in LOG_LEVELS:
            raise ValueError('unknown darlingserver log level: ' + log_level)
        environment += ['--env', 'DSERVER_LOG_LEVEL='+log_level]
    return ['docker', 'exec', '--user', 'root', *environment, 'xsim-bootstrap', 'sh', '-c',
            'exec timeout --kill-after=5 90 darling shell /usr/bin/id >> '+shlex.quote(str(log))+' 2>&1']


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--state', type=Path, default=LARGE / 'bootstrap-ui-replay-owned-state.json')
    parser.add_argument('--evidence', type=Path, required=True)
    parser.add_argument('--log', type=Path, required=True)
    parser.add_argument('--iokit-power-bridge', type=Path)
    parser.add_argument('--server-log-level', choices=LOG_LEVELS)
    args = parser.parse_args()
    evidence, log = args.evidence.resolve(), args.log.resolve()
    for path in (evidence, log):
        if not owned(path):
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
        preflight = json.loads(run('init-pid-preflight', init_pid_preflight_command(prefix)))
        report['init_pid_preflight'] = preflight
        if not preflight['startup_allowed']:
            raise ValueError(preflight['reason'])
        mountinfo = run('mountinfo-before', DOCKER+['cat', '/proc/self/mountinfo'])
        mounted = any(len(f := line.split()) > 6 and f[4] == '/ios-mount-root' and 'ro' in f[5].split(',') and ' - fuse ' in line for line in mountinfo.splitlines())
        if not mounted:
            run('mount-original-readonly', ['docker', 'exec', '--user', 'root', '-d', 'xsim-bootstrap', str(LARGE/'apfs-fuse/build/apfs-fuse'), '-o', 'ro,allow_other', '/runtime-image.dmg', '/ios-mount-root'])
        run('original-ready', DOCKER+['timeout', '30', 'sh', '-c', 'while ! test -r '+shlex.quote(ORIGINAL)+'; do sleep 0.1; done'], 35)
        mountinfo = run('mountinfo-ready', DOCKER+['cat', '/proc/self/mountinfo'])
        if not any(len(f := line.split()) > 6 and f[4] == '/ios-mount-root' and 'ro' in f[5].split(',') and ' - fuse ' in line for line in mountinfo.splitlines()):
            raise ValueError('Original runtime mount is not read-only')
        bridge = power_bridge_socket(args.iokit_power_bridge) if args.iokit_power_bridge else None
        command = server_start_command(prefix, log, bridge, args.server_log_level)
        report.update(iokit_power_bridge=str(bridge) if bridge else None, server_log_level=args.server_log_level)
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
