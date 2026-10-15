#!/usr/bin/env python3
"""Future owner-only metadata/recovery guard. No action without --execute.

Run only inside xsim-native-aux after a separately approved provider install.
This is Linux-side supervision, not Darwin signal API evidence.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import signal
import time

LARGE = Path('/mnt/DATA/xsim-linux-cache')
BUNDLE = LARGE / 'native-signal-controls-v4'
OUTPUT = LARGE / 'native-signal-controls-v4-runtime'


def identity(pid):
    text = Path(f'/proc/{pid}/stat').read_text()
    tail = text[text.rfind(')') + 2:].split()
    return dict(pid=pid, state=tail[0], parent=int(tail[1]), group=int(tail[2]),
                starttime=int(tail[19]), linux_proc_exit_code=int(tail[49]))


def mapped(pid, program):
    return any(line.split(maxsplit=5)[-1].strip() == str(program)
               for line in Path(f'/proc/{pid}/maps').read_text().splitlines())


def sample(program):
    matches = []
    all_processes = []
    for path in Path('/proc').iterdir():
        if not path.name.isdigit():
            continue
        try:
            item = identity(int(path.name))
            all_processes.append(item)
            if item['state'] != 'Z' and mapped(item['pid'], program):
                matches.append(item)
        except (FileNotFoundError, ProcessLookupError):
            continue
    return matches, all_processes


def signal_state(pid):
    rows = dict(line.split(':', 1) for line in Path(f'/proc/{pid}/status').read_text().splitlines() if ':' in line)
    return dict(linux_sigcgt=int(rows['SigCgt'].strip(),16), linux_sigblk=int(rows['SigBlk'].strip(),16))


def owner_inventory():
    # Whole-container comparison also catches pre-main wrappers and zombies
    # without a probe mapping. Only this metadata reader is excluded.
    rows = []
    for path in Path('/proc').iterdir():
        if not path.name.isdigit() or int(path.name)==os.getpid():
            continue
        try:
            row=identity(int(path.name))
            row['cmdline']=(path/'cmdline').read_bytes().decode(errors='replace').split('\0')
            row['dprefix']=[x.decode(errors='replace') for x in (path/'environ').read_bytes().split(b'\0') if x.startswith(b'DPREFIX=')]
            row['exe']=os.readlink(path/'exe') if row['state']!='Z' else None
            after=identity(row['pid'])
            if after['starttime']!=row['starttime']:
                raise RuntimeError('inventory identity changed')
            rows.append(row)
        except (FileNotFoundError,ProcessLookupError):
            continue
    return rows


def compare_inventory(before, after):
    key=lambda x:(x['pid'],x['starttime'])
    old={key(x):x for x in before};new={key(x):x for x in after}
    extra=[x for k,x in new.items() if k not in old]
    missing=[x for k,x in old.items() if k not in new]
    changed=[x for k,x in new.items() if k in old and
             (x.get('exe')!=old[k].get('exe') or x.get('cmdline')!=old[k].get('cmdline') or
              x.get('dprefix')!=old[k].get('dprefix') or (x['state']=='Z')!=(old[k]['state']=='Z'))]
    return dict(processes=after,unexpected=extra,missing=missing,changed=changed,
                cleanup_verified=not(extra or missing or changed),public_wait_status_claimed=False)


def post_shutdown_check(saved, rows):
    """Post-shutdown completion predicate over the full container inventory.

    The expected inventory is the complete pre-transition baseline minus the
    exact retained old server/descendant identities. Any retained old
    identity, old-prefix user, new identity (live helper, orphaned zombie or
    reused numeric PID with a new starttime), missing survivor or changed
    survivor refuses the transition. Historical zombies in the baseline are
    named expected identities, not reaping evidence. A refusal grants no
    recovery authority and claims no wait status.
    """
    key=lambda x:(x['pid'],x['starttime'])
    old={key(x) for x in saved['processes']}
    expected=[x for x in saved['baseline'] if key(x) not in old]
    delta=compare_inventory(expected,rows)
    remaining=[x for x in rows if key(x) in old]
    prefix=saved['prefix']
    prefix_users=[x for x in rows if prefix in x['cmdline'] or 'DPREFIX='+prefix in x['dprefix']]
    verified=not(remaining or prefix_users or delta['unexpected'] or delta['missing'] or delta['changed'])
    return dict(remaining=remaining,prefix_users=prefix_users,unexpected=delta['unexpected'],
                missing=delta['missing'],changed=delta['changed'],expected_count=len(expected),
                observed_count=len(rows),shutdown_verified=verified,
                recovery_authorized=False,public_wait_status_claimed=False)


def require_caught(pid, signum):
    state=signal_state(pid)
    bits=state['linux_sigcgt']
    if state['linux_sigblk'] & sum(1<<(sig-1) for sig in (15,18,20)):
        raise RuntimeError('sentinel Linux signals remain blocked')
    if not bits & (1 << (signum-1)):
        raise RuntimeError('Linux signal is not caught before stimulus')
    return bits


def mapped_images(pid, expected):
    found={}
    for row in Path(f'/proc/{pid}/maps').read_text().splitlines():
        parts=row.split(maxsplit=5)
        if len(parts)!=6:continue
        path=Path(parts[5])
        if path.name not in expected or path.name in found:continue
        digest=hashlib.sha256(path.read_bytes()).hexdigest()
        if digest!=expected[path.name]:raise RuntimeError('mapped image differs from frozen identity')
        found[path.name]=dict(path=str(path),resolved=str(path.resolve()),sha256=digest)
    if set(found)!=set(expected):raise RuntimeError('required mapped provider/public image absent')
    return found


def inspect_group(program, saved=None, linux_signal=None, expected_images=None):
    matches, processes = sample(program)
    if saved is None:
        if len(matches) != 1:
            raise RuntimeError('initial source-owned parent is not unique')
        parent = matches[0]
        if parent['group'] != parent['pid']:
            raise RuntimeError('source-owned parent did not create its own Linux group')
    else:
        parent = identity(saved['parent']['pid'])
        if any(parent[key] != saved['parent'][key] for key in ('pid', 'starttime', 'group')):
            raise RuntimeError('parent identity changed')
        if len(matches) != 3 or any(item['group'] != parent['group'] for item in matches):
            raise RuntimeError('expected exactly parent and two source-owned children')
        if any(item['pid'] != parent['pid'] and item['parent'] != parent['pid'] for item in matches):
            raise RuntimeError('source-owned child has different Linux parent')
    members = [item for item in processes if item['group'] == parent['group']]
    if {item['pid'] for item in members} != {item['pid'] for item in matches}:
        raise RuntimeError('another process shares the proposed recovery group')
    for item in matches:
        fd = os.pidfd_open(item['pid'])
        try:
            after = identity(item['pid'])
            if after != item:
                # State can change merely through scheduling; compare identity only.
                if any(after[key] != item[key] for key in ('pid', 'starttime', 'group', 'parent')):
                    raise RuntimeError('identity changed during pidfd acquisition')
            state=signal_state(item['pid'])
            if state['linux_sigblk'] & sum(1<<(sig-1) for sig in (15,18,20)):
                raise RuntimeError('sentinel Linux signals remain blocked before gate')
            item.update(state)
            if expected_images is not None:item['mapped_images']=mapped_images(item['pid'],expected_images)
            if linux_signal is not None:
                item['linux_sigcgt'] = require_caught(item['pid'], linux_signal)
                item['required_linux_signal'] = linux_signal
                item['linux_sigblk'] = signal_state(item['pid'])['linux_sigblk']
        finally:
            os.close(fd)
    return dict(parent=parent, processes=matches, program=str(program),
                program_sha256=hashlib.sha256(program.read_bytes()).hexdigest())


def retained_pidfd(item, program):
    try:
        fd = os.pidfd_open(item['pid'])
    except ProcessLookupError:
        return None
    try:
        now = identity(item['pid'])
        if any(now[key] != item[key] for key in ('pid', 'starttime', 'group')):
            raise RuntimeError('recorded identity no longer matches; no signal sent')
        if now['state'] != 'Z' and not mapped(item['pid'], program):
            raise RuntimeError('recorded process no longer maps the source-owned probe')
        return fd
    except FileNotFoundError:
        os.close(fd)
        return None
    except BaseException:
        os.close(fd)
        raise


def recover(saved, persist=lambda result: None):
    program = Path(saved['program'])
    if program.parent != BUNDLE or hashlib.sha256(program.read_bytes()).hexdigest() != saved['program_sha256']:
        raise RuntimeError('frozen source-owned executable changed')
    handles = []
    events = []
    deadline=time.monotonic()+6
    def checkpoint():
        persist(dict(events=list(events), completed=False, cleanup_verified=False,
                     public_wait_status_claimed=False))
        if time.monotonic()>=deadline:
            raise TimeoutError('internal recovery deadline; no further effects')
    def send(item, fd, sig):
        checkpoint()
        # Persist intent first. If the interpreter dies, effect remains unknown.
        event=dict(pid=item['pid'],signal=sig.name,result='pending')
        events.append(event);checkpoint()
        try:
            signal.pidfd_send_signal(fd,sig)
            event['result']=0
        except ProcessLookupError:
            event['result']='exited'
        checkpoint()
    try:
        # Validate/open every target before any signal. Never signal a PID/group
        # based only on a name, stale numeric ID or Darwin logical identifier.
        for item in saved['processes']:
            fd = retained_pidfd(item, program)
            if fd is not None:
                handles.append((item, fd))
        for item,fd in handles:
            send(item,fd,signal.SIGCONT)
        for item,fd in handles:
            if item['pid']!=saved['parent']['pid']:
                send(item,fd,signal.SIGKILL)
        reap_deadline=min(deadline-.5,time.monotonic()+4)
        while time.monotonic()<reap_deadline:
            checkpoint()
            try:
                if identity(saved['parent']['pid'])['state']=='Z':break
            except FileNotFoundError:break
            time.sleep(.05)
        for item,fd in handles:
            if item['pid']==saved['parent']['pid']:
                send(item,fd,signal.SIGKILL)
    finally:
        for _, fd in handles:
            os.close(fd)
    remaining = []
    for item in saved['processes']:
        try:
            now = identity(item['pid'])
            if now['starttime'] == item['starttime']:
                remaining.append(now)
        except FileNotFoundError:
            pass
    # Being outside the family cannot manufacture wait/reaping evidence.
    return dict(events=events, remaining=remaining, completed=True, cleanup_verified=not remaining,
                public_wait_status_claimed=False)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--case', required=True, choices=[p+'-'+m for p in ('host','sim') for m in ('caught','exec','policy','term','stop')])
    parser.add_argument('--phase', required=True, choices=['baseline', 'group', 'children', 'recover', 'inventory'])
    parser.add_argument('--execute', action='store_true')
    args = parser.parse_args()
    if not args.execute:
        print(json.dumps(dict(executed=False, case=args.case, phase=args.phase)))
        return 0
    if os.environ.get('XSIM_OWNER_CONTAINER') != 'xsim-native-aux':
        raise RuntimeError('explicit owner-container marker missing')
    OUTPUT.mkdir(exist_ok=True)
    path = OUTPUT / (args.case + '.json')
    program = BUNDLE / ('signal_lifecycle_probe_sim' if args.case.startswith('sim-') else 'signal_lifecycle_probe')
    baseline=OUTPUT/(args.case+'-baseline.json')
    plan=json.loads((BUNDLE/'commands-plan.json').read_text())
    expected_images=plan['mapped_images']['sim' if args.case.startswith('sim-') else 'host']
    if args.phase in ('baseline','inventory'):
        session=json.loads((OUTPUT/'session.json').read_text())
        before=session['process_baseline'] if args.phase=='baseline' else json.loads(baseline.read_text())['processes']
        result=compare_inventory(before,owner_inventory())
        if args.phase=='baseline':
            with baseline.open('x') as stream:json.dump(result,stream,indent=2)
            if not result['cleanup_verified']:raise RuntimeError('session baseline changed before launch')
    elif args.phase == 'group':
        # Each planned case is one-shot. Preserve prior evidence instead of reuse.
        result = inspect_group(program,expected_images=expected_images)
        with path.open('x') as stream:
            json.dump(result, stream, indent=2)
    else:
        if args.phase == 'recover':
            children = OUTPUT / (args.case + '-children.json')
            if children.exists():
                path = children
        saved = json.loads(path.read_text())
        target=OUTPUT/(args.case+'-'+args.phase+'.json')
        with target.open('x') as stream:json.dump(dict(completed=False,events=[]),stream)
        def persist(result):
            target.write_text(json.dumps(result,indent=2)+'\n')
        if args.phase=='children':
            result=inspect_group(program,saved,20 if args.case.endswith('-stop') else 15,expected_images)
        else:
            try:result=recover(saved,persist)
            except BaseException as error:
                partial=json.loads(target.read_text());partial['error']=str(error);persist(partial)
                raise
        persist(result)
    print(json.dumps(result, indent=2))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
