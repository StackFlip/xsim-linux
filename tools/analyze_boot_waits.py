"""Offline join of scheduler waits to captured process identities and home bounds."""
from collections import Counter
from bisect import bisect_left
from datetime import datetime
import json
from pathlib import Path
import re
from tools.reduce_boot_waits import reduce


def stacks(text):
    result = {}
    current = None
    block = []
    for line in text.splitlines():
        if re.match(r'^[OIWLFEC] \d+', line):
            if current is not None:
                result[current]['stack'] = '\n'.join(block)
            current = None
            block = []
            if line.startswith('L '):
                row = line.split()
                current = (int(row[2]), int(row[1]))
                result[current] = dict(syscall=int(row[6]))
        elif current is not None:
            block.append(line)
    if current is not None:
        result[current]['stack'] = '\n'.join(block)
    return result


def analyze(root, evidence, trace):
    root, evidence, trace = map(Path, (root, evidence, trace))
    cpu = [json.loads(l) for l in (evidence/'r1-cpu.jsonl').read_text().splitlines()]
    census = [json.loads(l) for l in (root/'process-census.jsonl').read_text().splitlines()]
    names = {}
    images = {}
    for c in census:
        if c.get('images'):
            names[(c['pid'], int(c['start_ticks']))] = Path(next(iter(c['images']))).name
            images.update(c['images'])
    identities = {}
    for sample in cpu:
        for p in sample['processes']:
            name = names.get((p['namespace_pid'], p['start_ticks']), Path(p['argv'].split(' ')[0]).name or p['comm'])
            for t in p['tasks']:
                identities[t['pid']] = dict(process=name, pid=p['pid'], namespace_pid=p['namespace_pid'], main=t['pid']==p['pid'], comm=t['comm'])
    launch = next(c for c in census if any(Path(p).name=='launchd_sim' for p in c.get('images',{})))
    home = next(json.loads(l) for l in (root/'home-recognition.jsonl').read_text().splitlines() if {'settings','calendar','photos'} <= set(json.loads(l)['stdout'].lower().split()))
    clock = json.loads(Path(str(trace)+'.clock.json').read_text())
    offset = clock['unix'] - clock['monotonic_ns']/1e9
    start, end = launch['start_unix']-offset, home['frame']['saved_unix']-offset
    targets = {tid for tid, info in identities.items() if info['main'] and info['process'] in ('SpringBoard','backboardd','launchd_sim')}
    selected = []
    include_stack = False
    with trace.open() as stream:
        for line in stream:
            row = line.split()
            if row and row[0] in ('O','I','W','L','F','E','C') and len(row)>2:
                try:
                    include = int(row[2]) in targets
                except ValueError:
                    include = False
                include_stack = include and row[0]=='L'
                if include:
                    selected.append(line)
            elif include_stack:
                selected.append(line)
    text = ''.join(selected)
    data = reduce(text, start, end)
    stackmap = stacks(text)
    stacktimes = {}
    for tid, ns in stackmap:
        stacktimes.setdefault(tid, []).append(ns)
    for times in stacktimes.values():
        times.sort()
    for w in data['waits']:
        times = stacktimes.get(w['tid'], [])
        at = bisect_left(times, int(w['end']*1e9))
        nearby = times[max(0,at-1):at+2]
        key = min(nearby, key=lambda n: abs(n-w['end']*1e9), default=0)
        if key and abs(key-w['end']*1e9)<1000000:
            w.update(stackmap[(w['tid'], key)])
        w['thread'] = identities.get(w['tid'], {})
        w['waker'] = identities.get(w['waker_tid'], {})
        w['start_seconds'] = w['start']-start
        w['end_seconds'] = w['end']-start
        if w['waker'].get('process')=='darlingserver':
            w['cause'] = 'ended by the server; Mach call unknown'
        elif w['waker_tid']==0:
            w['cause'] = 'kernel/timer wake; correlate syscall return before calling timeout'
        else:
            w['cause'] = 'wake initiated by '+w['waker'].get('process', w['waker_comm'])
    data['identities']=identities
    data['unix_offset']=offset
    data['home_seconds']=end-start
    data['top_main_waits']=[w for w in data['waits'] if w['thread'].get('main') and w['thread'].get('process') in ('SpringBoard','backboardd','launchd_sim')][:10]
    data['timeout_groups']=dict(Counter((identities.get(c['tid'],{}).get('process','unknown')+' syscall='+str(c['syscall'])+' duration='+str(round(c['seconds'],2))) for c in data['syscall_returns'] if c['result']==-110 or (c['syscall'] in (7,23,230,232,270,271,281) and c['result']==0)))
    (evidence/'r1-images.json').write_text(json.dumps(images,indent=2))
    (evidence/'waits-timeline.json').write_text(json.dumps(data))
    return data


if __name__=='__main__':
    import sys
    data=analyze(*sys.argv[1:])
    for tid, info in data['identities'].items():
        if info['main'] and info['process'] in ('SpringBoard','backboardd','launchd_sim'):
            print(tid, info, data['threads'].get(tid,{}))
    print('home_seconds', data['home_seconds'])
    for w in data['top_main_waits']:
        print(w)
