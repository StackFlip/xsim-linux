#!/usr/bin/env python3
"""Run native/fileport_probe in a live Darling prefix and observe the server.

At every probe checkpoint this reads, from outside the Darling processes,
darlingserver's own descriptor table and every probe process's table
(readlink plus device:inode of /proc/<pid>/fd/<n>) and the server's
/proc/net/unix. It neither attaches to nor signals any process; the probe
waits on stdin until the snapshot is taken. Nothing here is an Apple file.
"""
import argparse
import json
from pathlib import Path
import re
import subprocess
import time

SNAPSHOT_SCRIPT = r'''
server=$1; shift
for p in $server $(for d in /proc/[0-9]*; do grep -qa fileport_probe $d/cmdline 2>/dev/null && echo ${d#/proc/}; done); do
  ns=$(awk '/^NSpid:/{print $NF}' /proc/$p/status 2>/dev/null)
  for f in /proc/$p/fd/*; do
    t=$(readlink $f 2>/dev/null) || continue
    echo "FD $p $ns ${f##*/} $(stat -L -c %d:%i $f 2>/dev/null) $t"
  done
done
awk 'NR>1 && NF>=8 {print "UNIX", $7, $8}' /proc/$server/net/unix
'''

RESOURCE = re.compile(r'/(regular|emfile|xpc|sender|abandoned)-(\d+)( \(deleted\))?$')


def snapshot(container, server):
    result = subprocess.run(['docker', 'exec', '--user', 'root', container, 'sh', '-c',
                             SNAPSHOT_SCRIPT, 'snapshot', str(server)],
                            capture_output=True, text=True, timeout=60)
    fds, unix = [], {}
    for line in result.stdout.splitlines():
        parts = line.split(' ', 5)
        if parts[0] == 'FD' and len(parts) == 6:
            fds.append({'pid': int(parts[1]), 'nspid': parts[2], 'fd': int(parts[3]),
                        'identity': parts[4], 'target': parts[5]})
        elif parts[0] == 'UNIX' and len(parts) >= 3:
            unix[parts[1]] = parts[2]
    return {'fds': fds, 'unix': unix, 'exit_code': result.returncode, 'stderr': result.stderr}


def classify(state, server, logger_suffix, probe_pid=None):
    """This run's objects (files by name, logger socket by bound path) per process.

    Files carry the main probe's guest pid in their name; abandoned-<pid>
    files belong to its children. Objects from other runs are reported
    separately instead of being attributed to this one."""
    logger_inodes = {inode for inode, path in state['unix'].items() if path.endswith(logger_suffix)}
    held = {}
    for entry in state['fds']:
        target = entry['target']
        socket = re.fullmatch(r'socket:\[(\d+)\]', target)
        match = RESOURCE.search(target)
        if match and match.group(1) != 'abandoned' and probe_pid and match.group(2) != probe_pid:
            kind = 'other-run'
        elif match:
            kind = match.group(1)
        elif socket and socket.group(1) in logger_inodes:
            kind = 'logger'
        else:
            continue
        owner = 'server' if entry['pid'] == server else 'probe:' + entry['nspid']
        held.setdefault(owner, []).append({'kind': kind, 'fd': entry['fd'],
                                           'identity': entry['identity'], 'target': target})
    return {'logger_inodes': sorted(logger_inodes), 'held': held,
            'server_fd_count': sum(1 for entry in state['fds'] if entry['pid'] == server)}


def run(args):
    command = ['docker', 'exec', '-i', '--user', 'root', '--env', 'DPREFIX=' + args.prefix, args.container,
               'timeout', '--kill-after=5', str(args.timeout), 'darling', 'shell']
    if args.overlay:
        overlay = '/Volumes/SystemRoot' + args.overlay
        data = '/Volumes/SystemRoot' + args.data
        command += ['env', *[f'{key}={overlay}' for key in ('DYLD_ROOT_PATH', 'IPHONE_SIMULATOR_ROOT', 'SIMULATOR_ROOT')],
                    *[f'{key}={data}' for key in ('HOME', 'CFFIXED_USER_HOME', 'SIMULATOR_SHARED_RESOURCES_DIRECTORY',
                                                   'IPHONE_SHARED_RESOURCES_DIRECTORY')], f'TMPDIR={data}/tmp/']
    command += [args.probe, args.work, 'checkpoints', *(['xpc'] if args.xpc else [])]
    started = time.time()
    clock = time.monotonic()
    process = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                               stderr=subprocess.PIPE, text=True, bufsize=1)
    lines, checkpoints, logger_suffix, probe_pid = [], [], None, None
    for line in process.stdout:
        lines.append(line.rstrip('\n'))
        if line.startswith('fileport_probe_begin pid='):
            probe_pid = line.strip().split('=', 1)[1]
        if line.startswith('logger_path='):
            logger_suffix = line.strip().split('=', 1)[1].rsplit('/', 1)[1]
        if line.startswith('CHECKPOINT '):
            name = line.split()[1]
            state = snapshot(args.container, args.server)
            checkpoints.append({'name': name, 'line': line.strip(), 'monotonic': time.monotonic() - clock,
                                'state': state, 'objects': classify(state, args.server, logger_suffix or '\0', probe_pid)})
            process.stdin.write('\n')
            process.stdin.flush()
    stderr = process.stderr.read()
    exit_code = process.wait()
    return {'command': command, 'exit_code': exit_code, 'stdout': '\n'.join(lines), 'stderr': stderr,
            'elapsed_seconds': round(time.monotonic() - clock, 3), 'started_unix': started,
            'server_pid': args.server, 'checkpoints': checkpoints, 'verdict': verdict(checkpoints, exit_code, lines)}


def verdict(checkpoints, exit_code, lines):
    by = {c['name']: c['objects'] for c in checkpoints}
    def kinds(name, owner):
        return sorted(o['kind'] for o in by.get(name, {}).get('held', {}).get(owner, []) if o['kind'] != 'other-run')
    def ids(name, owner, kind):
        return {o['identity'] for o in by.get(name, {}).get('held', {}).get(owner, []) if o['kind'] == kind}
    probes = lambda name: [k for k, held in by.get(name, {}).get('held', {}).items()
                           if k.startswith('probe:') and any(o['kind'] != 'other-run' for o in held)]
    checks = {
        'probe_passed': exit_code == 0 and 'fileport_probe_passed=1' in lines,
        'baseline_server_holds_no_probe_object': kinds('baseline', 'server') == [],
        'after_sender_exit_server_holds_logger_and_file': kinds('after-sender-exit', 'server') == ['logger', 'sender'],
        'after_sender_exit_no_process_holds_them': probes('after-sender-exit') == [],
        'receiver_descriptor_is_the_server_held_socket': bool(ids('receiver-holds-logger', 'server', 'logger')) and
            any(ids('receiver-holds-logger', owner, 'logger') == ids('receiver-holds-logger', 'server', 'logger')
                for owner in probes('receiver-holds-logger')),
        'recipient_holds_same_socket': len([owner for owner in probes('recipient-holds-copy')
            if ids('recipient-holds-copy', owner, 'logger') == ids('recipient-holds-copy', 'server', 'logger')]) == 2,
        'after_recipient_death_server_still_holds': kinds('after-recipient-death', 'server') == ['logger', 'sender'] and
            len(probes('after-recipient-death')) == 1,
        'abandoned_and_inflight_released': kinds('after-abandoned-and-inflight', 'server') == ['logger', 'sender'],
        'last_right_released_descriptor_kept': kinds('after-last-right-descriptor-open', 'server') == [] and
            [o['kind'] for p in probes('after-last-right-descriptor-open')
             for o in by['after-last-right-descriptor-open']['held'][p]] == ['logger'],
        'final_no_object_and_socket_gone': kinds('final', 'server') == [] and probes('final') == [] and
            by.get('final', {}).get('logger_inodes') == [],
    }
    checks['passed'] = all(checks.values())
    return checks


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--container', default='xsim-native')
    parser.add_argument('--prefix', required=True)
    parser.add_argument('--server', type=int, required=True)
    parser.add_argument('--probe', required=True, help='Darling path of fileport_probe or fileport_probe_sim')
    parser.add_argument('--work', default='/private/tmp')
    parser.add_argument('--overlay', help='simulator overlay; selects the platform-7 environment')
    parser.add_argument('--data', default='/mnt/DATA/xsim-linux-cache/native-aux-data')
    parser.add_argument('--xpc', action='store_true')
    parser.add_argument('--timeout', type=int, default=240)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    record = run(args)
    args.output.write_text(json.dumps(record, indent=1) + '\n')
    print(json.dumps({'exit_code': record['exit_code'], 'elapsed_seconds': record['elapsed_seconds'],
                      'verdict': record['verdict']}, indent=1))
    return 0 if record['verdict']['passed'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
