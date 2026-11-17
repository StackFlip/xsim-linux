"""Rank main-thread calls by overlap with each requested recognition phase."""
import heapq,json,struct
from tools.analyze_call_timing_lifetime import BASE,BUILD,EVIDENCE
from tools.reduce_call_timing import call_names

def overlap(a,b,lo,hi):return max(0,min(b,hi)-max(a,lo)) if a and b else 0

def bounds(start,end,suspended,lo,hi):
    inside=overlap(start,end,lo,hi)
    low=max(0,suspended-(max(0,end-start)-inside));high=min(suspended,inside)
    return (max(0,inside-high),max(0,inside-low)),(low,high)

def refine(name):
    p=EVIDENCE/(name+'-phases.json');d=json.loads(p.read_text());ids={int(k):v for k,v in d['identities'].items()};tops={};calls=call_names(BUILD/'src/external/darlingserver/include/darlingserver/rpc.h')
    with (BASE/name/'call-timing.bin').open('rb') as f:
        h=struct.unpack('<9Q',f.read(72));end=h[-1]
        for i in range(h[5]):
            pid,tid,num,admit,construct,start,queued,sent,suspend,count,mask,parked,dropped=struct.unpack('<13Q',f.read(104))
            if pid!=tid or ids.get(pid) not in ('SpringBoard','backboardd','Preferences'):continue
            for phase,(lo,hi) in d['phases_ns'].items():
                if phase=='home' and ids[pid]=='Preferences' or phase=='settings' and ids[pid]=='backboardd':continue
                span=overlap(admit,sent or end,lo,hi)
                if not span:continue
                sb,wb=bounds(start,queued or end,suspend+(max(0,end-parked) if parked else 0),lo,hi) if start else ((0,0),(0,0))
                row=dict(id=i,process=ids[pid],pid=pid,tid=tid,call=calls.get(num,str(num)),queue_ns=overlap(admit,start or end,lo,hi),service_ns=sb[0] if sb[0]==sb[1] else None,service_bounds_ns=sb,suspended_ns=wb[1],suspended_bounds_ns=wb,kind_mask=mask,delivery_ns=overlap(queued,sent,lo,hi),open_delivery_ns=overlap(queued,end,lo,hi) if not sent else 0,incomplete=not bool(sent),phase_overlap_ns=span,crosses_phase=admit<lo or (sent or end)>hi)
                key=phase+':'+ids[pid];q=tops.setdefault(key,[]);heapq.heappush(q,(span,-i,row))
                if len(q)>50:heapq.heappop(q)
    d['slowest_main']={k:[r[2] for r in sorted(v,reverse=True)] for k,v in tops.items()}
    d['slowest_main_semantics']='Ranked by call span overlapping phase, including boundary-crossing calls. Queue and delivery clipped exactly; service/suspension bounds retain unknown ordering at boundaries. End cause is absent.'
    p.write_text(json.dumps(d,indent=2))
if __name__=='__main__':
    import sys
    refine(sys.argv[1])
