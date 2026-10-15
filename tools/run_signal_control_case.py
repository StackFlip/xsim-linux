#!/usr/bin/env python3
"""Proposed one-case supervisor; does nothing to a container without --execute."""
import argparse
import hashlib
import fcntl
import json
import os
from pathlib import Path
import selectors
import stat
import subprocess
import time

LARGE = Path('/mnt/DATA/xsim-linux-cache')
BUNDLE = LARGE / 'native-signal-controls-v3'
OUTPUT = LARGE / 'native-signal-controls-v3-runtime'
PROVIDER_SHA = 'a90bb42c5d43780f40f93409370a1412f818bba53d50055f136000405cc237b9'


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def verify_snapshot(root):
    manifest_path = root / 'snapshot.json'
    if stat.S_IMODE(manifest_path.stat().st_mode) & 0o222:
        raise RuntimeError('snapshot manifest is writable')
    manifest = json.loads(manifest_path.read_text())
    if not manifest.get('files'):
        raise RuntimeError('empty snapshot')
    if manifest.get('runtime_apple_files_modified') is not False:
        raise RuntimeError('Apple immutability marker missing')
    for name, expected in manifest['files'].items():
        path = (root / name).resolve()
        if not path.is_relative_to(root.resolve()) or stat.S_IMODE(path.stat().st_mode) & 0o222 or digest(path) != expected:
            raise RuntimeError('frozen payload identity/permissions mismatch: ' + name)
    return digest(root / 'snapshot.json')


class Campaign:
    """One frozen ordered campaign. A crash leaves an active refusal latch."""
    def __init__(self, output, session, order, case):
        self.output=output
        self.lock=(output/'campaign.lock').open('a+')
        try:
            fcntl.flock(self.lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
            self.path=output/'campaign.json'
            binding=hashlib.sha256(json.dumps(session,sort_keys=True).encode()).hexdigest()
            state=json.loads(self.path.read_text()) if self.path.exists() else dict(binding=binding,completed=[],active=None,failed=False)
            if state['binding']!=binding or state['active'] or state['failed']:
                raise RuntimeError('campaign changed, incomplete or failed; no new case')
            if len(state['completed'])>=len(order) or order[len(state['completed'])]!=case:
                raise RuntimeError('case skipped, repeated or out of order')
            for old in state['completed']:
                path=output/(old['case']+'-supervisor.json')
                record=json.loads(path.read_text())
                if digest(path)!=old['sha256'] or record.get('passed') is not True or not record['inventory']['cleanup_verified']:
                    raise RuntimeError('prior case completion evidence changed')
            self.state=state
            self.state['active']=case
            self.save()
        except BaseException:
            self.lock.close()
            raise
    def save(self):
        temporary=self.path.with_suffix('.tmp')
        with temporary.open('w') as stream:
            json.dump(self.state,stream,indent=2);stream.flush();os.fsync(stream.fileno())
        temporary.replace(self.path)
    def finish(self, passed, record):
        if passed:self.state['completed'].append(dict(case=self.state['active'],sha256=digest(record)))
        self.state['failed']=not passed
        self.state['active']=None
        self.save()
    def close(self):self.lock.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--case', required=True, choices=[p+'-'+m for p in ('host','sim') for m in ('caught','exec','policy','term','stop')])
    parser.add_argument('--execute', action='store_true')
    args = parser.parse_args()
    plan = json.loads((BUNDLE / 'commands-plan.json').read_text())
    case = next(item for item in plan['cases'] if item['case'] == args.case)
    if not args.execute:
        print(json.dumps(dict(executed=False, case=case), indent=2))
        return 0
    # session.json must come from separately reviewed/authorized owner preflight
    # and installation. This supervisor neither installs nor discovers authority.
    session = json.loads((OUTPUT / 'session.json').read_text())
    if any(session.get(key) != value for key, value in {
            'container':'xsim-native-aux', 'prefix':plan['new_prefix'],
            'provider_snapshot_sha256':PROVIDER_SHA}.items()):
        raise RuntimeError('approved owner session does not match this plan')
    if not isinstance(session.get('server_pid'), int) or session['server_pid'] <= 1 or not isinstance(session.get('server_starttime'), int):
        raise RuntimeError('invalid actual server identity')
    campaign=Campaign(OUTPUT,session,[item['case'] for item in plan['cases']],args.case)
    record = dict(case=args.case, executed=True, commands=[], stdout='', stderr='',
                  provider_snapshot_sha256=PROVIDER_SHA, public_wait_status_claimed=False)
    path = OUTPUT / (args.case + '-supervisor.json')
    with path.open('x') as stream:
        json.dump(record, stream)
    started = time.monotonic()
    def save():
        record['elapsed_seconds'] = time.monotonic()-started
        path.write_text(json.dumps(record, indent=2)+'\n')
    def command(argv, limit=5):
        then = time.monotonic()
        try:
            result = subprocess.run(argv, capture_output=True, text=True, timeout=limit)
        except subprocess.TimeoutExpired as error:
            text = lambda value: value.decode(errors='replace') if isinstance(value, bytes) else value or ''
            record['commands'].append(dict(command=argv, exit_code=None, timed_out=True,
                stdout=text(error.stdout), stderr=text(error.stderr), elapsed_seconds=time.monotonic()-then))
            save()
            record['unresolved_container_command']=True
            raise
        record['commands'].append(dict(command=argv, exit_code=result.returncode,
            stdout=result.stdout, stderr=result.stderr, elapsed_seconds=time.monotonic()-then))
        save()
        if result.returncode:
            raise RuntimeError('bounded command failed: ' + argv[-1])
        return result.stdout
    def server_identity():
        code = """import pathlib,json,hashlib
p=pathlib.Path('/proc/'+str(%d)); s=(p/'stat').read_text(); a=s[s.rfind(')')+2:].split()
print(json.dumps(dict(starttime=int(a[19]),state=a[0],argv=(p/'cmdline').read_bytes().decode().split('\\0'),sha256=hashlib.sha256((p/'exe').read_bytes()).hexdigest())))
""" % session['server_pid']
        found = json.loads(command(['docker','exec','--user','root','xsim-native-aux',*plan['container_python'],'-c',code]))
        if found['starttime'] != session['server_starttime'] or found['state'] == 'Z' or found['sha256'] != plan['provider_hashes']['darlingserver'] or len(found['argv'])<2 or found['argv'][1]!=session['prefix']:
            raise RuntimeError('actual server identity/liveness changed')
        return found
    proc = None
    children_recorded = False
    group_recorded = False
    recovery_attempted = False
    try:
        record['control_snapshot_sha256'] = verify_snapshot(BUNDLE)
        if record['control_snapshot_sha256']!=session['control_snapshot_sha256']:
            raise RuntimeError('session control snapshot changed')
        if verify_snapshot(Path(plan['interpreter_snapshot']))!=plan['interpreter_snapshot_sha256']:
            raise RuntimeError('interpreter snapshot changed')
        if session['interpreter_snapshot_sha256']!=plan['interpreter_snapshot_sha256']:
            raise RuntimeError('session interpreter changed')
        dependencies=command(plan['interpreter_dependency_hash_command']).splitlines()
        if dependencies!=plan['interpreter_dependency_hash_lines']:
            raise RuntimeError('existing interpreter module/library identity changed')
        if command(plan['interpreter_cache_check_command']).splitlines()!=plan['interpreter_cache_check_lines']:
            raise RuntimeError('interpreter bytecode cache presence/identity changed')
        if verify_snapshot(Path(plan['provider_snapshot'])) != PROVIDER_SHA:
            raise RuntimeError('production snapshot changed')
        image = BUNDLE / ('signal_lifecycle_probe_sim' if args.case.startswith('sim-') else 'signal_lifecycle_probe')
        if digest(image) != case['program_sha256']:
            raise RuntimeError('probe identity changed')
        record['program_sha256'] = digest(image)
        if args.case.startswith('sim-'):
            actual_libc=command(plan['original_libc_hash_command']).split()
            if not actual_libc or actual_libc[0]!=plan['original_apple_libc_sha256']:
                raise RuntimeError('actual original libc file changed')
            record['original_apple_libc_sha256']=actual_libc[0]
            record['original_apple_libc_file']=plan['original_apple_libc_file']
        actual = command(plan['installed_hash_command']).splitlines()
        if len(actual) != 10 or any(line.split()[0] != plan['provider_hashes'][name] for line,name in zip(actual,plan['installed_hash_order'])):
            raise RuntimeError('installed provider identity mismatch')
        record['server_before'] = server_identity()
        record['baseline']=json.loads(command(case['guards']['baseline']))
        if not record['baseline']['cleanup_verified']:raise RuntimeError('owner baseline changed')
        proc = subprocess.Popen(case['command'], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        record['launch_command'] = case['command']
        selector = selectors.DefaultSelector()
        selector.register(proc.stdout, selectors.EVENT_READ, 'stdout')
        selector.register(proc.stderr, selectors.EVENT_READ, 'stderr')
        pending = ''
        deadline = time.monotonic() + case['wall_deadline_seconds']
        while selector.get_map():
            if time.monotonic() >= deadline:
                raise TimeoutError('single-case deadline expired')
            for key, _ in selector.select(.1):
                data = os.read(key.fileobj.fileno(), 8192)
                if not data:
                    selector.unregister(key.fileobj)
                    continue
                text = data.decode(errors='replace')
                record[key.data] += text
                if key.data != 'stdout':
                    continue
                pending += text
                while '\n' in pending:
                    line, pending = pending.split('\n', 1)
                    if line.startswith('group_ready '):
                        if group_recorded or 'group' not in case['guards']:
                            raise RuntimeError('unexpected/duplicate first gate')
                        record['group'] = json.loads(command(case['guards']['group'], 4))
                        group_recorded = True
                        proc.stdin.write(b'G');proc.stdin.flush()
                    elif line.startswith('isolation_ready '):
                        if not group_recorded or children_recorded:
                            raise RuntimeError('unexpected/duplicate child gate')
                        record['children'] = json.loads(command(case['guards']['children'], 4))
                        children_recorded = True
                        proc.stdin.write(b'H');proc.stdin.flush()
            save()
        proc.stdin.close()
        proc.stdin = None
        record['outer_exit_code'] = proc.wait(timeout=max(.1, deadline-time.monotonic()))
        mode = args.case.split('-',1)[1]
        if record['outer_exit_code'] or f'signal_case mode={mode} result=0 cleanup=0 ' not in record['stdout']:
            raise RuntimeError('case did not report complete public success')
        if mode in ('term','stop') and not (group_recorded and children_recorded):
            raise RuntimeError('missing required isolation readiness gates')
        if args.case.startswith('sim-') and not any(('public_sigaction image='+name+' ') in record['stdout'] for name in plan['public_libc_paths']):
            raise RuntimeError('public libc resolution report missing')
        record['inventory'] = json.loads(command(case['guards']['inventory']))
        if not record['inventory']['cleanup_verified']:
            raise RuntimeError('source-owned survivors or zombies remain')
        record['server_after'] = server_identity()
        record['passed'] = True
    except BaseException as error:
        record['passed'] = False
        record['error'] = str(error)
        if children_recorded and not record.get('unresolved_container_command'):
            recovery_attempted = True
            try:
                record['recovery'] = json.loads(command(case['guards']['recover'], 8))
            except BaseException as recovery_error:
                record['recovery_error'] = str(recovery_error)
        # Never widen recovery from incomplete child identity evidence. The
        # source case still has bounded public cleanup; a stuck case is a stop.
        record['recovery_attempted'] = recovery_attempted
        if proc is not None:
            try:
                out, err = proc.communicate(timeout=12)
                record['stdout'] += out.decode(errors='replace')
                record['stderr'] += err.decode(errors='replace')
                record['outer_exit_code'] = proc.returncode
            except (subprocess.TimeoutExpired, ValueError) as wait_error:
                record['wrapper_wait_error'] = str(wait_error)
                # Only our directly created Linux CLI wrapper is terminated.
                # This supplies no claim about Darling children or server cleanup.
                if proc.poll() is None:
                    proc.kill();proc.wait(timeout=5)
                record['outer_exit_code'] = proc.returncode
        try:
            if 'inventory' not in record:
                record['inventory'] = json.loads(command(case['guards']['inventory']))
            record['server_after'] = server_identity()
        except BaseException as check_error:
            record['final_check_error'] = str(check_error)
    finally:
        save()
        campaign.finish(record.get('passed',False),path)
        campaign.close()
    print(json.dumps(record, indent=2))
    return 0 if record.get('passed') else 1


if __name__ == '__main__':
    raise SystemExit(main())
