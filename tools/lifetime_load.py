"""Ten-second host load and PSI samples, with interval-weighted averages."""
import json
from pathlib import Path
import time


def sample(proc=Path('/proc')):
    row = {'unix': time.time(), 'monotonic': time.monotonic()}
    row['loadavg'] = [float(x) for x in (proc/'loadavg').read_text().split()[:3]]
    row['pressure'] = {}
    for kind in ('cpu', 'io', 'memory'):
        row['pressure'][kind] = {
            fields[0]: {k: float(v) for k, v in (f.split('=') for f in fields[1:])}
            for fields in (line.split() for line in (proc/'pressure'/kind).read_text().splitlines())}
    disks = [line.split() for line in (proc/'diskstats').read_text().splitlines()]
    row['sda_busy_ms'] = next(int(f[12]) for f in disks if f[2] == 'sda')
    return row


def summarize(rows):
    duration = rows[-1]['monotonic'] - rows[0]['monotonic'] if len(rows) > 1 else 0
    out = {'samples': len(rows), 'seconds': duration}
    if duration <= 0:
        return out
    weights = [b['monotonic']-a['monotonic'] for a, b in zip(rows, rows[1:])]
    out['loadavg'] = [sum(a['loadavg'][i]*w for a, w in zip(rows, weights))/duration for i in range(3)]
    out['sda_busy_percent'] = (rows[-1]['sda_busy_ms']-rows[0]['sda_busy_ms'])/duration/10
    out['pressure_percent'] = {kind: {mode: (rows[-1]['pressure'][kind][mode]['total']-rows[0]['pressure'][kind][mode]['total'])/duration/10000
        for mode in rows[0]['pressure'][kind]} for kind in rows[0]['pressure']}
    return out


def monitor(output, stop):
    rows = []
    with Path(output).open('w') as stream:
        while True:
            row = sample()
            rows.append(row)
            stream.write(json.dumps(row)+'\n'); stream.flush()
            if Path(stop).exists():
                break
            deadline = time.monotonic()+10
            while time.monotonic() < deadline and not Path(stop).exists():
                time.sleep(.2)
    Path(str(output)+'.summary.json').write_text(json.dumps(summarize(rows), indent=2)+'\n')


if __name__ == '__main__':
    import sys
    monitor(*sys.argv[1:])
