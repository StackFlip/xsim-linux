"""Export timing tables with explicit missing-record and wait-kind limits."""
import csv, json
from pathlib import Path
from tools.analyze_call_timing_lifetime import BASE,EVIDENCE
from tools.build_xsim import sha

def kind(mask):
    bits=mask & ~((1<<32)|1)
    names=[]
    if bits & ((1<<2)|(1<<3)):names.append('message receive')
    if bits & (1<<6):names.append('semaphore')
    if bits & ((1<<4)|(1<<5)):names.append('message send')
    if bits & sum(1<<i for i in (1,7,8,9,10,11,12,13,14,16)):names.append('lock/condition')
    if bits & ~sum(1<<i for i in (1,2,3,4,5,6,7,8,9,10,11,12,13,14,16)):names.append('other')
    if not names:names=['unknown']
    if mask & (1<<32):names.append('finite timer')
    return '+'.join(names)

def grouped_kinds(values):
    result={}
    for mask,bounds in values.items():
        target=result.setdefault(kind(int(mask)),[0.0,0.0])
        for i,v in enumerate(bounds):target[i]+=v/1e9
    return result

def export(name):
    d=json.loads((EVIDENCE/(name+'-phases.json')).read_text())
    raw=json.loads((EVIDENCE/('call-timing-'+name+'.json')).read_text())
    with (EVIDENCE/(name+'-slowest-main.csv')).open('w') as f:
        w=csv.writer(f);w.writerow(['phase_process','rank','call','queue_s','service_s','suspended_s','kinds','delivery_s','incomplete','ended_by','service_lower_s','service_upper_s','suspended_lower_s','suspended_upper_s','crosses_phase'])
        for k,rows in d['slowest_main'].items():
            for i,r in enumerate(rows):w.writerow([k,i+1,r['call'],*[None if r[n] is None else r[n]/1e9 for n in ('queue_ns','service_ns','suspended_ns')],kind(r['kind_mask']),None if r['delivery_ns'] is None else r['delivery_ns']/1e9,r['incomplete'],'not recorded',*[v/1e9 for v in r.get('service_bounds_ns',[r['service_ns'] or 0]*2)],*[v/1e9 for v in r.get('suspended_bounds_ns',[r['suspended_ns']]*2)],r.get('crosses_phase',False)])
    summary={}
    for phase,procs in d['interval_bounds'].items():
        summary[phase]=[]
        for pid,r in procs.items():
            if r['process']=='unknown':continue
            summary[phase].append(dict(pid=pid,process=r['process'],queue_s=r['queue_ns']/1e9,service_s=[r['service_lower_ns']/1e9,r['service_upper_ns']/1e9],suspended_s=[r['suspended_lower_ns']/1e9,r['suspended_upper_ns']/1e9],delivery_s=r['delivery_ns']/1e9,open_delivery_s=r.get('open_delivery_ns',0)/1e9,kinds=grouped_kinds(r['kind_bounds'])))
        summary[phase].sort(key=lambda r:r['queue_s']+r['service_s'][1]+r['delivery_s'],reverse=True)
    known=[r for r in raw['backlog']]
    (EVIDENCE/(name+'-backlog.json')).write_text(json.dumps(dict(series=known,constructed_call_series=d.get('constructed_call_backlog'),warning='Raw admissions-not-started includes never-constructed vchroot_path records with no PID; these cannot be called a live queue. B later admissions absent after arena cutoff.'),indent=2))
    images={}
    for line in (BASE/name/'process-census.jsonl').read_text().splitlines():
        r=json.loads(line)
        for p,h in r.get('images',{}).items():images[p]=h
    (EVIDENCE/(name+'-original-images.json')).write_text(json.dumps(images,indent=2))
    result=dict(times=d['times'],phases=summary,unconstructed=d['unconstructed'],count=raw['count'],overflow=raw['overflow'],dropped=raw['dropped'],raw_file=str(BASE/name/'call-timing.bin'),raw_sha256=sha(BASE/name/'call-timing.bin'),max_raw_backlog=max(raw['backlog'],key=lambda r:r['admitted_not_started']),long_unsuspended_calls=d['long_unsuspended_calls'])
    (EVIDENCE/(name+'-summary.json')).write_text(json.dumps(result,indent=2))
    return result
if __name__=='__main__':
    import sys
    print(json.dumps(export(sys.argv[1])['times'],indent=2))
