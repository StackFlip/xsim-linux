"""Record paired home recognition, process/task CPU and initialization evidence."""
import json
from pathlib import Path
import sys
from tools.analyze_container_cpu import analyze
from tools.reduce_server_perf import task_cpu
from tools.run_server_thread_perf import ROOT, EVIDENCE


def initializers(root):
    result={}
    for name in ('runningboardd','backboardd','SpringBoard'):
        matches=[]
        for path in root.rglob('*'+name+'*'):
            if path.is_file() and path.suffix in ('.log','.txt','.stderr','.stdout',''):
                try:
                    matches.extend(line for line in path.read_text(errors='replace').splitlines() if 'ready_mask=7' in line)
                except OSError:
                    pass
        result[name]=matches
    return result


def main(name):
    root=ROOT/name
    samples=EVIDENCE/(name+'-cpu.jsonl')
    result,series=analyze(root,samples)
    bounds=result['phases']['home']
    tasks=task_cpu([json.loads(line) for line in samples.read_text().splitlines()], bounds['start_unix'],bounds['end_unix'])
    (EVIDENCE/(name+'-analysis.json')).write_text(json.dumps(result,indent=2))
    (EVIDENCE/(name+'-series.json')).write_text(json.dumps(series))
    (EVIDENCE/(name+'-threads.json')).write_text(json.dumps(tasks,indent=2))
    print(json.dumps(dict(home=bounds['wall_seconds'],settings=result['phases']['settings']['wall_seconds'],
        server=next(p['total'] for p in bounds['cpu_seconds'] if p['process']=='darlingserver'),
        threads=tasks['cpu_seconds'],busy=tasks['seconds_at_90_percent']),indent=2))


if __name__=='__main__':main(sys.argv[1])
