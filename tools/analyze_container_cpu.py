"""Reduce one-second CPU samples against retained recognition timestamps."""
from collections import Counter, defaultdict
import json
from pathlib import Path
import sys


def words(text):return set(text.lower().split())


def analyze(root, samples):
    root=Path(root)
    census=[json.loads(l) for l in (root/'process-census.jsonl').read_text().splitlines()]
    launch=next(r for r in census if any(Path(p).name=='launchd_sim' for p in r.get('images',{})))
    home=next(json.loads(l) for l in (root/'home-recognition.jsonl').read_text().splitlines() if {'settings','calendar','photos'} <= words(json.loads(l)['stdout']))
    settings=next(json.loads(l) for l in (root/'settings-ocr.jsonl').read_text().splitlines() if {'settings','general','accessibility'} <= words(json.loads(l)['text']))
    tap=json.loads((root/'tap.json').read_text())['unix']
    bounds={'home':(launch['start_unix'],home['frame']['saved_unix']), 'settings':(tap,settings['frame']['saved_unix'])}
    identities={}
    images={}
    for row in census:
        if row.get('images'):
            identities[(row['pid'],int(row['start_ticks']))]=Path(next(iter(row['images']))).name
            images.update(row['images'])
    rows=[json.loads(l) for l in Path(samples).read_text().splitlines()]
    summaries={}
    series=[]
    for phase,(start,end) in bounds.items():
        totals=defaultdict(lambda:[0.,0.]); busy=[]; observed_tasks={}; births=Counter(); lifetimes=[]
        for before,after in zip(rows,rows[1:]):
            if after['unix']<=start or before['unix']>=end:continue
            dt=after['unix']-before['unix']; overlap=max(0,min(end,after['unix'])-max(start,before['unix'])); weight=overlap/dt
            cpu1=list(map(int,before['proc_stat'].splitlines()[0].split()[1:9]));cpu2=list(map(int,after['proc_stat'].splitlines()[0].split()[1:9])); delta=[b-a for a,b in zip(cpu1,cpu2)]
            # iowait is idle; guest time already counted in user/nice. 8 fields avoid double counting.
            cores=(sum(delta)-delta[3]-delta[4])/after['hz']/dt
            busy.append((cores,overlap))
            prior={(p['pid'],p['start_ticks']):p for p in before['processes']}
            cpus={}
            for proc in after['processes']:
                key=(proc['pid'],proc['start_ticks']); old=prior.get(key)
                name=identities.get((proc['namespace_pid'],proc['start_ticks']),proc['argv'].split(' ')[0] or proc['comm'])
                name=Path(name).name
                # New process: count from zero only if born within this sample interval.
                boot=float(next(l.split()[1] for l in after['proc_stat'].splitlines() if l.startswith('btime ')))
                if old is None and boot+proc['start_ticks']/after['hz']<before['unix']:continue
                u=(proc['utime']-(old['utime'] if old else 0))/after['hz']*weight
                s=(proc['stime']-(old['stime'] if old else 0))/after['hz']*weight
                totals[name][0]+=max(0,u);totals[name][1]+=max(0,s)
                cpus[name]=cpus.get(name,0)+(max(0,u)+max(0,s))/overlap if overlap else 0
                if name=='SpringBoard':
                    current={(t['pid'],t['start_ticks']) for t in proc['tasks']}
                    for task in current:
                        if task not in observed_tasks:births[int(after['unix'])]+=1;observed_tasks[task]=[after['unix'],after['unix']]
                        observed_tasks[task][1]=after['unix']
            series.append(dict(phase=phase,unix=after['unix'],machine_busy_cores=cores,machine_busy_fraction=cores/len([l for l in after['proc_stat'].splitlines() if l.startswith('cpu') and l[3:4].isdigit()]),process_cpu_cores=cpus))
        summaries[phase]=dict(wall_seconds=end-start,start_unix=start,end_unix=end,machine_busy_cores_average=sum(c*w for c,w in busy)/sum(w for _,w in busy),machine_busy_cores_peak=max(c for c,_ in busy),cpu_seconds=sorted([dict(process=k,user=v[0],system=v[1],total=sum(v)) for k,v in totals.items()],key=lambda p:-p['total']),springboard_threads=dict(observed_unique=len(observed_tasks),births_per_second=dict(births),observed_spans_seconds=[b-a for a,b in observed_tasks.values()]))
    top={r['process'] for s in summaries.values() for r in s['cpu_seconds'][:15]}
    for row in series:row['process_cpu_cores']={k:v for k,v in row['process_cpu_cores'].items() if k in top}
    return dict(phases=summaries,images=images,sample_count=len(rows),max_sample_gap=max(b['unix']-a['unix'] for a,b in zip(rows,rows[1:])),max_scan_seconds=max(r['scan_end_unix']-r['unix'] for r in rows)),series


if __name__=='__main__':
    result,series=analyze(sys.argv[1],sys.argv[2]);Path(sys.argv[3]).write_text(json.dumps(result,indent=2));Path(sys.argv[4]).write_text(json.dumps(series))
