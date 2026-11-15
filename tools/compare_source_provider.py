#!/usr/bin/env python3
"""Compare per-process RPC order and semantic diagnostics without global scheduling order."""
import argparse
import json
from collections import Counter
import re
from pathlib import Path

CALL = re.compile(r'Received call #\d+ \(dserver_callnum_(\w+)\) from PID (\d+) \((\d+)\), TID (\d+) \((\d+)\)')
CONTEXT = re.compile(r'\[P:\d+\((\d+)\)\]')

def normalize(line, output=''):
    if output:
        line = line.replace(output, '<OUTPUT>')
    line = re.sub(r'^\[\d+\.\d+\]', '', line)
    line = re.sub(r'\[P:\d+\((\d+)\)\]\[T:\d+\(\d+\)\]', r'[P:\1]', line)
    line = re.sub(r'0x[0-9a-fA-F]+', '<ADDR>', line)
    line = re.sub(r'\b(pid|host_pid|tid|inode|ino|fd_inode|fd_device|device|socket|pipe|fd|caller|output|header)=\d+', r'\1=<ID>', line)
    return line.strip()

def extract(folder, threads=False):
    folder = Path(folder)
    output = ''
    records = folder / 'commands.json'
    if records.exists():
        for record in json.loads(records.read_text()):
            for item in record['command']:
                if item.startswith('DPREFIX='):
                    output = str(Path(item[8:]).parent)
    result = {}
    for path in sorted(folder.glob('*.stderr')):
        if not (path.name == 'slice-a.stderr' or path.name.startswith('direct-')):
            continue
        for line in path.read_text(errors='replace').splitlines():
            call = CALL.search(line)
            if call:
                key=call[3]+(':'+call[5] if threads else '')
                result.setdefault(key, []).append('call '+call[1])
            elif 'XSIM_' in line or 'execve expand' in line or '(proc-lifecycle,' in line:
                ctx = CONTEXT.search(line)
                tid=re.search(r'\[T:\d+\((\d+)\)\]',line)
                key=(ctx[1]+(':'+tid[1] if threads and tid else '')) if ctx else 'global'
                result.setdefault(key, []).append(normalize(line, output))
    return result

def compare(left, right):
    diffs = {}
    for pid in sorted(left.keys() | right.keys()):
        a, b = left.get(pid, []), right.get(pid, [])
        i = next((i for i in range(min(len(a), len(b))) if a[i] != b[i]), min(len(a), len(b)))
        if i < max(len(a), len(b)):
            diffs[pid] = dict(index=i, left_count=len(a), right_count=len(b), left=a[i:i+8], right=b[i:i+8])
    return diffs

def measured_noise(left, right):
    """Only the observed optional sandbox query adjacent to fork wait is noise."""
    def clean(data):
        result={}
        for key, rows in data.items():
            rows=list(rows)
            for i in range(len(rows)-3):
                if rows[i:i+4]==['call sandbox']*3+['call fork_wait_for_child']:
                    del rows[i]
                    break
            result[key]=rows
        return result
    return compare(clean(left), clean(right))

def extract_log(path, output='', threads=True):
    result={}
    for line in Path(path).read_text(errors='replace').splitlines():
        call=CALL.search(line)
        if call:
            key=call[3]+(':'+call[5] if threads else '')
            result.setdefault(key,[]).append('call '+call[1])
        elif 'XSIM_' in line or 'execve expand' in line or '(proc-lifecycle,' in line:
            ctx=CONTEXT.search(line); tid=re.search(r'\[T:\d+\((\d+)\)\]',line)
            key=(ctx[1]+(':'+tid[1] if threads and tid else '')) if ctx else 'global'
            result.setdefault(key,[]).append(normalize(line,output))
    return result

def canonical_processes(data):
    """Align isolated probe processes by first appearance, not Linux-assigned nsid."""
    processes={};threads={};result={}
    for key,rows in data.items():
        if key=='global':result[key]=rows;continue
        pid,*tid=key.split(':')
        processes.setdefault(pid,str(len(processes)+1))
        if tid:threads.setdefault(key,str(sum(k.startswith(pid+':') for k in threads)+1))
        target=processes[pid]+(':'+threads[key] if tid else '')
        cleaned=[]
        for row in rows:
            row=re.sub(r'\[P:'+re.escape(pid)+r'\]', '[P:'+processes[pid]+']',row)
            row=re.sub(r'\b(nspid|audit_pid|target)='+re.escape(pid)+r'\b',lambda m:m[1]+'='+processes[pid],row)
            cleaned.append(row)
        result[target]=cleaned
    return result

def normalize_output(line):
    line=re.sub(r'(?<=pid=)\d+|(?<=logger-)\d+', '<PID>',line)
    line=re.sub(r'(?<=target=)(?!2147483647\b)[1-9]\d*', '<PID>',line)
    if line.startswith('ofd_setlkwtimeout_300ms_b '):
        line=re.sub(r'elapsed_ms=30[01]\b','elapsed_ms=<300..301>',line)
    return line

def compare_outputs(left, right):
    results={}
    names={p.name for folder in (left,right) for p in Path(folder).glob('direct-*.stdout')}
    for name in sorted(names):
        path=Path(left)/name;other=Path(right)/name
        a=[normalize_output(line) for line in path.read_text(errors='replace').splitlines()] if path.exists() else []
        b=[normalize_output(line) for line in other.read_text(errors='replace').splitlines()] if other.exists() else []
        if a!=b:results[path.name]=dict(left=a,right=b)
    return results

def compare_suites(left, right, left_output, right_output):
    result={}
    names={p.name for folder in (left,right) for p in Path(folder).glob('server-*.log')}
    for name in sorted(names):
        path=Path(left)/name;other=Path(right)/name
        if not path.exists() or not other.exists():
            result[name]={'missing_left':not path.exists(),'missing_right':not other.exists()};continue
        a=canonical_processes(extract_log(path,left_output))
        b=canonical_processes(extract_log(other,right_output))
        differences=compare(a,b)
        if path.name=='server-workloop.log':
            # Two controls measured worker assignment permutations and 28..32
            # timed waits. Preserve every other call count and diagnostic.
            def signature(data):
                calls=Counter(row for rows in data.values() for row in rows if row.startswith('call '))
                timed=calls.pop('call semaphore_timedwait',0)
                diagnostics=Counter(re.sub(r'\bprocess=\d+', 'process=<ID>',re.sub(r'\[P:\d+\]', '[P]',row)) for rows in data.values() for row in rows if not row.startswith('call '))
                return calls, timed, diagnostics
            ac,at,ad=signature(a);bc,bt,bd=signature(b)
            main_order=all([row for row in rows if row.startswith('call ')] == [row for row in b.get(key,[]) if row.startswith('call ')] for key,rows in a.items() if key.endswith(':1'))
            def worker_sequences(data):
                return Counter(tuple(row for row in rows if row.startswith('call ') and row!='call semaphore_timedwait') for key,rows in data.items() if key!='global' and not key.endswith(':1'))
            if main_order and worker_sequences(a)==worker_sequences(b) and ac==bc and ad==bd and 28<=at<=32 and 28<=bt<=32:
                differences={}
        if path.name=='server-fileport.log' and differences:
            # A delayed launchd callback may interleave with the new child.
            # Keep every complete process/thread sequence, matching processes
            # as a multiset rather than by first arrival in this log slice.
            def groups(data):
                bypid={}
                for key,rows in data.items():
                    pid=key.split(':')[0]
                    cleaned=tuple(re.sub(r'\[P:\d+\]', '[P]',re.sub(r'\b(nspid|audit_pid|target)=\d+',r'\1=<ID>',row)) for row in rows)
                    bypid.setdefault(pid,[]).append(cleaned)
                return Counter(tuple(sorted(rows)) for rows in bypid.values())
            if groups(a)==groups(b):differences={}
        result[path.name]=differences
    return result

def probe_exits(folder):
    result={}
    for record in json.loads((Path(folder)/'commands.json').read_text()):
        command=record['command']
        if '/usr/bin/env' in command:
            executable=command[command.index('/usr/bin/env')+1]
            result[Path(executable).name]=record['exit_code']
    return result

def host_worker_signature(rows):
    """Validate measured launchd worker loops; never ignore arbitrary calls."""
    prefix = ['call checkin', 'call thread_self_trap', 'call set_thread_handles']
    if rows[:3] != prefix:
        raise ValueError('host worker prefix changed')
    tail = rows[3:]
    if tail[:1] == ['call pthread_canceled']:
        expected = ['call mach_reply_port', 'call mach_msg_overwrite', 'call pthread_canceled']
        if tail[1:4] != expected or tail[4:] != ['call mach_msg_overwrite', 'call pthread_canceled']:
            raise ValueError('host receive worker changed')
        return 'receive'
    if tail[:1] != ['call mach_reply_port']:
        raise ValueError('host timer reply port missing')
    cycle = ['call mach_msg_overwrite', 'call pthread_canceled', 'call semaphore_timedwait']
    if tail[1:] not in [cycle*n for n in (1, 2, 3, 4)]:
        raise ValueError('host timer outside measured one-to-four cycles')
    return 'timer'


def qualify_host_lifecycle(result, left, right, left_output, right_output):
    """Rejoin full host logs before judging calls split across probe captures."""
    for folder in (left_output, right_output):
        full = extract_log(Path(folder)/'prefix/private/var/log/dserver.log')
        for key in ('1:2', '1:3'):
            host_worker_signature(full[key])
    # Exact non-host per-probe traces must still match. Main host thread remains
    # checked by the normal startup comparator. Only qualified workers are omitted.
    a, b = extract(left, True), extract(right, True)
    for data in (a, b):
        data.pop('1:2', None); data.pop('1:3', None)
    result['differences'] = measured_noise(a, b)
    for name in result['probe_server_differences']:
        if not (Path(left)/name).exists() or not (Path(right)/name).exists():
            continue
        x = extract_log(Path(left)/name, left_output)
        y = extract_log(Path(right)/name, right_output)
        for data in (x, y):
            for key in list(data):
                if key.startswith('1:'): del data[key]
        if name == 'server-workloop.log':
            continue  # Retain existing measured worker-sequence comparison.
        result['probe_server_differences'][name] = compare(canonical_processes(x), canonical_processes(y))
    result['host_lifecycle_qualification'] = 'Full raw logs: receive sequence exact; timer one-to-four identical cycles measured in two controls.'


def main():
    p = argparse.ArgumentParser(); p.add_argument('left'); p.add_argument('right'); p.add_argument('--output', type=Path); p.add_argument('--threads',action='store_true');p.add_argument('--host-lifecycle',action='store_true'); p.add_argument('--measured-noise',action='store_true');p.add_argument('--suite',nargs=2,metavar=('LEFT_OUTPUT','RIGHT_OUTPUT'))
    a = p.parse_args(); left, right = extract(a.left,a.threads), extract(a.right,a.threads)
    result = dict(left=left, right=right, differences=(measured_noise(left,right) if a.measured_noise else compare(left, right)))
    if a.suite:
        result['probe_server_differences']=compare_suites(a.left,a.right,*a.suite)
        result['probe_output_differences']=compare_outputs(a.left,a.right)
        result['probe_exit_differences']=compare({k:[v] for k,v in probe_exits(a.left).items()},{k:[v] for k,v in probe_exits(a.right).items()})
    if a.host_lifecycle:
        if not a.suite: p.error('--host-lifecycle requires --suite')
        qualify_host_lifecycle(result,a.left,a.right,*a.suite)
    text = json.dumps(result, indent=2)+'\n'
    if a.output: a.output.write_text(text)
    print(json.dumps({k:v for k,v in result.items() if k not in ('left','right')}, indent=2))
    return bool(result['differences'] or any(result.get('probe_server_differences',{}).values()) or result.get('probe_output_differences') or result.get('probe_exit_differences'))
if __name__ == '__main__': raise SystemExit(main())


def compare_registration(left, right):
    """Compare calls after each named executable transition, preserving raw lines."""
    def read(root):
        text=(Path(root)/'server-registration.log').read_text()
        roles={};threads={};result={}
        for number,line in enumerate(text.splitlines(),1):
            if 'execve expand' in line:
                match=re.search(r'\[P:(\d+)\(',line)
                if match:
                    pid=match[1]
                    if 'launchd_sim_trampoline' in line:roles[pid]='trampoline'
                    elif '/launchd_sim ' in line:roles[pid]='launchd_sim'
                    elif '/bootstrap-host-rendezvous ' in line:roles[pid]='registrar'
                    else:roles.pop(pid,None)
            match=CALL.search(line)
            if not match or match[2] not in roles:continue
            pid,tid=match[2],match[4];role=roles[pid]
            # The parent trampoline execs launchd; the tank remains a separate instance.
            instance=role+':'+pid
            tmap=threads.setdefault(instance,{})
            tmap.setdefault(tid,len(tmap))
            key=instance+':'+str(tmap[tid])
            result.setdefault(key,[]).append(dict(call=match[1],line=number,text=line))
        canonical={};counts={};instances={}
        for key,rows in result.items():
            role,pid,thread=key.split(':');instance=role+':'+pid
            if instance not in instances:
                instances[instance]=counts.get(role,0);counts[role]=instances[instance]+1
            canonical[role+':'+str(instances[instance])+':'+thread]=rows
        return canonical
    a,b=read(left),read(right);diff={}
    for key in a.keys()|b.keys():
        x,y=a.get(key,[]),b.get(key,[])
        i=next((i for i in range(min(len(x),len(y))) if x[i]['call']!=y[i]['call']),min(len(x),len(y)))
        if i<max(len(x),len(y)):diff[key]=dict(index=i,left=x[i:i+5],right=y[i:i+5],left_count=len(x),right_count=len(y))
    return dict(left=a,right=b,differences=diff)
