"""Reduce an incomplete lifetime without claiming missing phase endpoints."""
from collections import defaultdict
import json
from pathlib import Path
from tools.analyze_container_cpu import words


def reduce(root, source):
    root=Path(root);rows=[json.loads(l) for l in Path(source).read_text().splitlines()]
    census=[json.loads(l) for l in (root/'process-census.jsonl').read_text().splitlines()]
    start=next(r['start_unix'] for r in census if any(Path(p).name=='launchd_sim' for p in r.get('images',{})))
    home=next(json.loads(l) for l in (root/'home-recognition.jsonl').read_text().splitlines() if {'settings','calendar','photos'} <= words(json.loads(l)['stdout']))['frame']['saved_unix']
    labels={(r['pid'],int(r['start_ticks'])):Path(next(iter(r['images']))).name for r in census if r.get('images')}
    totals=defaultdict(lambda:[0.,0.]);series=[];tasks={};creation=defaultdict(int)
    for a,b in zip(rows,rows[1:]):
        if b['unix']<=start or a['unix']>=home:continue
        dt=b['unix']-a['unix'];weight=(min(home,b['unix'])-max(start,a['unix']))/dt
        hz=b['hz'];c1=list(map(int,a['proc_stat'].splitlines()[0].split()[1:9]));c2=list(map(int,b['proc_stat'].splitlines()[0].split()[1:9]));d=[y-x for x,y in zip(c1,c2)];cores=(sum(d)-d[3]-d[4])/hz/dt
        prior={(p['pid'],p['start_ticks']):p for p in a['processes']};cpu={}
        for p in b['processes']:
            name=labels.get((p['namespace_pid'],p['start_ticks']),Path(p['argv'].split(' ')[0]).name or p['comm']);old=prior.get((p['pid'],p['start_ticks']))
            if old is None:continue
            u=max(0,p['utime']-old['utime'])/hz*weight;s=max(0,p['stime']-old['stime'])/hz*weight
            totals[name][0]+=u;totals[name][1]+=s;cpu[name]=cpu.get(name,0)+(u+s)/dt
            if name=='SpringBoard':
                for t in p['tasks']:
                    key=(t['pid'],t['start_ticks'])
                    if key not in tasks:creation[int(b['unix'])]+=1;tasks[key]=[b['unix'],b['unix']]
                    tasks[key][1]=b['unix']
        series.append(dict(unix=b['unix'],machine_busy_cores=cores,machine_busy_fraction=cores/12,weight=dt*weight,process_cpu_cores=cpu))
    ranked=sorted([dict(process=k,user=v[0],system=v[1],total=sum(v)) for k,v in totals.items()],key=lambda x:-x['total']);top={p['process'] for p in ranked[:15]}
    for r in series:r['process_cpu_cores']={k:v for k,v in r['process_cpu_cores'].items() if k in top}
    return dict(start=start,home=home,wall_seconds=home-start,busy_average=sum(r['machine_busy_cores']*r['weight'] for r in series)/sum(r['weight'] for r in series),busy_peak=max(r['machine_busy_cores'] for r in series),processes=ranked,unique_threads=len(tasks),thread_observed_spans=[v[1]-v[0] for v in tasks.values()],creations_per_second=dict(creation),max_sample_gap=max(b['unix']-a['unix'] for a,b in zip(rows,rows[1:])),max_scan_seconds=max(r['scan_end_unix']-r['unix'] for r in rows)),series
