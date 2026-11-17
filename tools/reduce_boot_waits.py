"""Reduce scoped scheduler events without treating wakeup as an RPC reply."""
import argparse
from collections import defaultdict
import json
from pathlib import Path


def reduce(text, start, end):
    events = []
    for line in text.splitlines():
        row = line.split()
        if row and row[0] in ('O','I','W','L','F','E','C'):
            try:
                events.append((int(row[1])/1e9, row))
            except (ValueError, IndexError):
                continue
    events.sort(key=lambda x:x[0])
    exited=set(); states = {}; totals = defaultdict(lambda:defaultdict(float)); waits=[]; pending={}
    def advance(tid, time, state):
        if tid in states:
            since, old = states[tid]
            totals[tid][old] += max(0, min(time,end)-max(since,start))
        states[tid]=(time,state)
    calls=[]
    for time,row in events:
        if time>end:break
        tid=int(row[2]);kind=row[0]
        if tid in exited:
            continue
        if kind=='O':
            state=int(row[3]);advance(tid,time,'runnable' if state in (0,256) else 'asleep')
            if state not in (0,256):pending[tid]=(time,state)
        elif kind=='I':advance(tid,time,'running')
        elif kind=='W':
            advance(tid,time,'runnable')
            if tid in pending:
                since,state=pending.pop(tid)
                if time>start:
                    waits.append(dict(tid=tid,start=max(since,start),end=time,seconds=time-max(since,start),state=state,waker_tid=int(row[3]),waker_comm=row[4]))
        elif kind=='E':
            advance(tid,time,'exited'); exited.add(tid)
        elif kind=='C' and time>=start:
            calls.append(dict(tid=tid,end=time,syscall=int(row[3]),result=int(row[4]),seconds=int(row[5])/1e9))
    for tid in states:advance(tid,end,states[tid][1])
    waits.sort(key=lambda r:r['seconds'],reverse=True)
    return dict(start=start,end=end,threads=dict(totals),waits=waits,syscall_returns=calls)


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('trace');p.add_argument('start',type=float);p.add_argument('end',type=float);p.add_argument('output')
    a=p.parse_args();Path(a.output).write_text(json.dumps(reduce(Path(a.trace).read_text(),a.start,a.end),indent=2))
