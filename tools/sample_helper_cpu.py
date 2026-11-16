"""Sample one Linux process outside its container without attaching a debugger."""
import hashlib
import json
import os
from pathlib import Path
import time


def sample(pid, proc=Path('/proc'), hz=None):
    fields=(proc/str(pid)/'stat').read_text().rsplit(')',1)[1].split()
    return dict(unix=time.time(),monotonic=time.monotonic(),pid=int(pid),
                start_ticks=int(fields[19]),
                cpu_seconds=(int(fields[11])+int(fields[12]))/(hz or os.sysconf('SC_CLK_TCK')))


def monitor(pid, output, stop, expected_sha256):
    output,stop=Path(output),Path(stop)
    exe=Path('/proc')/str(pid)/'exe'
    digest=hashlib.sha256(exe.read_bytes()).hexdigest()
    if digest != expected_sha256:
        raise ValueError('running helper hash differs')
    first=sample(pid)
    Path(str(output)+'.identity.json').write_text(json.dumps(dict(
        pid=pid,exe=str(exe.resolve()),sha256=digest,first=first),indent=2))
    deadline=time.monotonic()
    with output.open('w') as stream:
        while True:
            row=sample(pid)
            if row['start_ticks'] != first['start_ticks']:
                raise RuntimeError('helper PID reused')
            stream.write(json.dumps(row)+'\n');stream.flush()
            if stop.exists():break
            deadline+=1
            time.sleep(max(0,deadline-time.monotonic()))
    Path(str(output)+'.summary.json').write_text(json.dumps(dict(
        first=first,last=row,cpu_seconds=row['cpu_seconds']-first['cpu_seconds']),indent=2))


if __name__=='__main__':
    import argparse
    parser=argparse.ArgumentParser()
    parser.add_argument('pid',type=int)
    parser.add_argument('output')
    parser.add_argument('stop')
    parser.add_argument('sha256')
    args=parser.parse_args()
    monitor(args.pid,args.output,args.stop,args.sha256)
