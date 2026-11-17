"""Phase and main-thread summaries of bounded timing records; no peer inference."""
import collections, heapq, json, math, struct
from pathlib import Path
from tools.reduce_call_timing import FIELDS, call_names
from tools.build_call_timing_server import BASE, BUILD, EVIDENCE

def events(path):
    return [json.loads(x) for x in path.read_text().splitlines()] if path.exists() else []

def boundaries(root):
    census=events(root/'process-census.jsonl')
    birth=min(r['start_unix'] for r in census if r.get('event')=='start-observed' and any('launchd_sim' in p for p in r.get('images',{})))
    home=next(r['frame']['saved_unix'] for r in events(root/'home-recognition.jsonl') if 'calendar' in r['stdout'].lower() and any(w in r['stdout'].lower() for w in ('search','settings')))
    tap=json.loads((root/'tap.json').read_text())['unix']
    settings=next(r['frame']['saved_unix'] for r in events(root/'settings-ocr.jsonl') if {'settings','general','accessibility'}<=set(r['text'].lower().split()))
    return dict(birth=birth,home=home,tap=tap,settings=settings,home_seconds=home-birth,tap_list_seconds=settings-tap)

def analyze(name):
    root=BASE/name; times=boundaries(root);census=events(root/'process-census.jsonl')
    identities={r['pid']:Path(next(iter(r['images']))).name for r in census if r.get('event') in ('start-observed','exec-observed') and r.get('images')}
    launch=json.loads((EVIDENCE/(name+'-launch.json')).read_text());offset=launch['unix']-launch['monotonic']
    ns=lambda t:round((t-offset)*1e9)
    phases={'home':(ns(times['birth']),ns(times['home'])),'settings':(ns(times['tap']),ns(times['settings']))}
    unconstructed=collections.Counter()
    summary={p:{} for p in phases};intervals={p:{} for p in phases};main_intervals={p:{} for p in phases};tops={p:[] for p in phases};long_worker=[]
    calls=call_names(BUILD/'src/external/darlingserver/include/darlingserver/rpc.h')
    def overlap(a,b,lo,hi):return max(0,min(b,hi)-max(a,lo)) if a and b else 0
    with (root/'call-timing.bin').open('rb') as f:
        h=struct.unpack('<9Q',f.read(72));_,_,_,start,pid,count,overflow,dropped,end=h
        size=max(0,(end-start)//10**9)+1
        dm=[0]*size;dw=[0]*size
        def delta(t,m,w):
            i=max(0,(t-start+10**9-1)//10**9)
            if i<size:dm[i]+=m;dw[i]+=w
        for idx in range(count):
            r=dict(zip(FIELDS,struct.unpack('<13Q',f.read(104))))
            if not r['constructed']:unconstructed[(r['pid'],r['number'])]+=1
            else:
                delta(r['admitted'],1,0);delta(r['constructed'],-1,1)
                if r['started']:delta(r['started'],0,-1)
            proc=identities.get(r['pid'],'unknown');call=calls.get(r['number'],str(r['number']))
            for phase,(lo,hi) in phases.items():
                finish=r['sent'] or end
                if r['admitted'] < hi and finish > lo:
                    g=intervals[phase].setdefault(str(r['pid']),dict(process=proc,queue_ns=0,service_lower_ns=0,service_upper_ns=0,suspended_lower_ns=0,suspended_upper_ns=0,delivery_ns=0,open_delivery_ns=0,spanning_calls=0,kind_bounds={}))
                    g['queue_ns']+=overlap(r['admitted'],r['started'] or end,lo,hi)
                    service_end=r['queued'] or end
                    duration=max(0,service_end-r['started']) if r['started'] else 0
                    inside=overlap(r['started'],service_end,lo,hi)
                    suspended=r['suspended_ns']+(max(0,end-r['parked_at']) if r['parked_at'] else 0)
                    low=max(0,suspended-(duration-inside));high=min(suspended,inside)
                    g['suspended_lower_ns']+=low;g['suspended_upper_ns']+=high
                    g['service_lower_ns']+=max(0,inside-high);g['service_upper_ns']+=max(0,inside-low)
                    g['delivery_ns']+=overlap(r['queued'],r['sent'],lo,hi)
                    if not r['sent']:g['open_delivery_ns']+=overlap(r['queued'],end,lo,hi)
                    g['spanning_calls']+=int(r['admitted']<lo or finish>hi)
                    k=g['kind_bounds'].setdefault(str(r['kind_mask']),[0,0]);k[0]+=low;k[1]+=high
                    if r['tid']==r['pid']:
                        m=main_intervals[phase].setdefault(str(r['pid']),dict(process=proc,queue_ns=0,service_lower_ns=0,service_upper_ns=0,suspended_lower_ns=0,suspended_upper_ns=0,delivery_ns=0,open_delivery_ns=0,kind_bounds={}))
                        m['queue_ns']+=overlap(r['admitted'],r['started'] or end,lo,hi)
                        m['service_lower_ns']+=max(0,inside-high);m['service_upper_ns']+=max(0,inside-low)
                        m['suspended_lower_ns']+=low;m['suspended_upper_ns']+=high
                        m['delivery_ns']+=overlap(r['queued'],r['sent'],lo,hi)
                        if not r['sent']:m['open_delivery_ns']+=overlap(r['queued'],end,lo,hi)
                        k=m['kind_bounds'].setdefault(str(r['kind_mask']),[0,0]);k[0]+=low;k[1]+=high
                if not lo<=r['admitted']<hi:continue
                q=(r['started']-r['admitted']) if r['started'] else None
                suspend=r['suspended_ns']+(max(0,end-r['parked_at']) if r['parked_at'] else 0)
                service=max(0,r['queued']-r['started']-r['suspended_ns']) if r['started'] and r['queued'] else None
                delivery=r['sent']-r['queued'] if r['sent'] and r['queued'] else None
                g=summary[phase].setdefault(str(r['pid']),dict(process=proc,count=0,queue_ns=0,service_ns=0,suspended_ns=0,delivery_ns=0,incomplete=0,kind_mask_ns={},calls={}))
                g['count']+=1;g['incomplete']+=not bool(r['sent'])
                for k,v in [('queue',q),('service',service),('suspended',suspend),('delivery',delivery)]:g[k+'_ns']+=v or 0
                key=str(r['kind_mask']);g['kind_mask_ns'][key]=g['kind_mask_ns'].get(key,0)+suspend
                c=g['calls'].setdefault(call,dict(count=0,queue_ns=0,service_ns=0,suspended_ns=0,delivery_ns=0))
                c['count']+=1
                for k,v in [('queue',q),('service',service),('suspended',suspend),('delivery',delivery)]:c[k+'_ns']+=v or 0
                targets=('SpringBoard','backboardd') if phase=='home' else ('Preferences','SpringBoard')
                if proc in targets and r['tid']==r['pid']:
                    row=dict(id=idx,process=proc,pid=r['pid'],tid=r['tid'],call=call,queue_ns=q,service_ns=service,suspended_ns=suspend,kind_mask=r['kind_mask'],delivery_ns=delivery,incomplete=not bool(r['sent']),admitted_second=(r['admitted']-lo)/1e9)
                    rank=(q or 0)+(service or 0)+suspend+(delivery or 0)
                    key=phase+':'+proc
                    top=tops.setdefault(key,[])
                    heapq.heappush(top,(rank,idx,row))
                    if len(top)>50:heapq.heappop(top)
            if r['started'] and r['queued'] and not r['suspended_ns'] and r['queued']-r['started']>100_000_000:
                long_worker.append(dict(call=call,pid=r['pid'],process=proc,start_ns=r['started'],duration_ns=r['queued']-r['started']))
    backlog=[];main=worker=0
    for second in range(size):
        main+=dm[second];worker+=dw[second]
        backlog.append(dict(second=second,main=main,worker=worker,total=main+worker))
    result=dict(constructed_call_backlog=backlog,times=times,phases_ns=phases,identities=identities,header=dict(start=start,end=end,count=count,overflow=overflow,dropped=dropped),unconstructed=[dict(pid=k[0],call=calls.get(k[1],str(k[1])),count=v) for k,v in unconstructed.most_common()],by_phase=summary,interval_bounds=intervals,main_interval_bounds=main_intervals,slowest_main={p:[v[2] for v in sorted(t,reverse=True)] for p,t in tops.items()},long_unsuspended_calls=sorted(long_worker,key=lambda r:r['duration_ns'],reverse=True)[:50],limits='Admission cohorts, full call durations (may cross phase boundary); concurrent thread sums are not wall time. Masks combine all suspension kinds per call; no per-suspension durations, peer names or wakers. PID census may miss short-lived processes. Unmanaged TID=0 unknown. Service includes runnable scheduler delay. Wait before server admission absent.')
    (EVIDENCE/(name+'-phases.json')).write_text(json.dumps(result,indent=2))
    return result
if __name__=='__main__':
    import sys
    print(json.dumps(analyze(sys.argv[1])['times'],indent=2))
