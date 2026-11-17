"""Summarize measured recognition boundaries and exact timing records."""
import json
import re
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from tools import workloop_wait_round as r
from tools.analyze_call_timing_lifetime import boundaries
from tools.reduce_call_timing_stream import reduce
from tools.build_xsim import sha

def summarize(name):
    root=r.OUT/name
    result=json.loads((root/'fixedroot-result.json').read_text())
    summary=dict(name=name,result=result)
    try:summary['times']=boundaries(root)
    except (StopIteration,FileNotFoundError,ValueError) as e:summary['times_error']=repr(e)
    images={}
    for line in (root/'process-census.jsonl').read_text().splitlines():
        images.update(json.loads(line).get('images',{}))
    (r.EVIDENCE/(name+'-original-images.json')).write_text(json.dumps(images,indent=2))
    logs=[root/'launchd-live.log',*root.glob('logs/*.log'),*root.glob('ui-logs/*.log')]
    summary['unannounced']=[];summary['counter_initializations']=0;summary['fatal_lines']=[]
    for path in logs:
        if not path.exists():continue
        for line in path.read_text(errors='replace').splitlines():
            if 'xsim_workloop_unannounced_work' in line:
                match=re.search(r'count=(\d+)',line)
                if match and int(match[1]):summary['unannounced'].append(dict(path=str(path),line=line))
                elif match:summary['counter_initializations']+=1
            if 'exited due to' in line or 'SIGSEGV' in line or 'SIGILL' in line or 'SIGABRT' in line:
                summary['fatal_lines'].append(dict(path=str(path),line=line))
    timing=root/'call-timing.bin'
    if timing.exists():
        raw=reduce(timing,r.OLD/'darling/build/src/external/darlingserver/include/darlingserver/rpc.h')
        (r.EVIDENCE/('call-timing-'+name+'.json')).write_text(json.dumps(raw,indent=2))
        seconds=(raw['end_ns']-raw['start_ns'])/1e9
        summary['server']=dict(count=raw['count'],seconds=seconds,calls_per_second=raw['count']/seconds,overflow=raw['overflow'],dropped=raw['dropped'],sha256=sha(timing),calls={x['name']:dict(count=x['count'],queue=x['queue']) for x in raw['by_call'].values()})
    summary['initializers']=json.loads((r.EVIDENCE/(name+'-result.json')).read_text())['initializers']
    (r.EVIDENCE/(name+'-summary.json')).write_text(json.dumps(summary,indent=2))
    return summary
if __name__=='__main__':
    s=summarize(sys.argv[1]);print(json.dumps({k:v for k,v in s.items() if k not in ('fatal_lines','initializers','server')},indent=2))
