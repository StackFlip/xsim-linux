"""Memory-bounded equivalent of the v1 timing reducer for full lifetimes."""
from array import array
import heapq, json, struct
from pathlib import Path
from tools.reduce_call_timing import MAGIC,FIELDS,MEASURES,call_names,distribution

def reduce(path,header):
    names=call_names(header);groups={'number':{},'pid':{}};tops={m:[] for m in MEASURES}
    with Path(path).open('rb') as f:
        raw=f.read(72)
        if len(raw)!=72:raise ValueError('truncated header')
        magic,version,width,start,pid,count,overflow,dropped,end=struct.unpack('<9Q',raw)
        if (magic,version,width)!=(MAGIC,1,13):raise ValueError('unsupported timing format')
        seconds=max(0,(end-start)//10**9)+1;dm=[0]*seconds;dw=[0]*seconds;incomplete=0
        def delta(t,m,w):
            i=max(0,(t-start+10**9-1)//10**9)
            if i<seconds:dm[i]+=m;dw[i]+=w
        for i in range(count):
            raw=f.read(104)
            if len(raw)!=104:raise ValueError('truncated record')
            r=dict(zip(FIELDS,struct.unpack('<13Q',raw)));r.update(id=i,name=names.get(r['number'],'unknown'))
            r['queue']=r['started']-r['admitted'] if r['started'] else None
            r['service']=max(0,r['queued']-r['started']-r['suspended_ns']) if r['queued'] and r['started'] else None
            r['suspended']=r['suspended_ns']+(max(0,end-r['parked_at']) if r['parked_at'] else 0)
            r['delivery']=r['sent']-r['queued'] if r['sent'] and r['queued'] else None
            incomplete+=not bool(r['sent']);delta(r['admitted'],1,0)
            if r['constructed']:delta(r['constructed'],-1,1)
            if r['started']:delta(r['started'],0,-1)
            for key,table in groups.items():
                g=table.setdefault(str(r[key]),dict(count=0,name=r['name'] if key=='number' else None,**{m:array('Q') for m in MEASURES}))
                g['count']+=1
                for m in MEASURES:
                    if r[m] is not None:g[m].append(r[m])
            for m in MEASURES:
                if r[m] is not None:
                    heapq.heappush(tops[m],(r[m],-i,r))
                    if len(tops[m])>50:heapq.heappop(tops[m])
        if f.read(1):raise ValueError('trailing bytes')
    for table in groups.values():
        for g in table.values():
            for m in MEASURES:g[m]=distribution(g[m])
    main=worker=0;backlog=[]
    for i in range(seconds):
        main+=dm[i];worker+=dw[i];backlog.append(dict(second=i,main_backlog=main,worker_backlog=worker,admitted_not_started=main+worker))
    return dict(version=version,clock='CLOCK_MONOTONIC',start_ns=start,end_ns=end,server_pid=pid,count=count,overflow=overflow,dropped=dropped,incomplete=incomplete,by_call=groups['number'],by_process=groups['pid'],backlog=backlog,slowest={m:[x[2] for x in sorted(tops[m],key=lambda x:(-x[0],-x[1]))] for m in MEASURES})
if __name__=='__main__':
    import argparse
    p=argparse.ArgumentParser();p.add_argument('capture');p.add_argument('--rpc-header',required=True);p.add_argument('--output',required=True);a=p.parse_args()
    Path(a.output).write_text(json.dumps(reduce(a.capture,a.rpc_header),indent=2)+'\n')
