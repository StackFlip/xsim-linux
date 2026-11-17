"""Count leaf and inclusive server samples in perf script's call-chain format."""
from collections import Counter
import re

HEADER = re.compile(r'^\s*(.+?)\s+(\d+)/(\d+)\s+([\d.]+):\s+cpu-clock:')
FRAME = re.compile(r'^\s+[0-9a-f]+\s+(.+)\s+\((.+)\)$')


def reduce(text, pids, start, end):
    leaf, inclusive, callers = Counter(), Counter(), Counter()
    count = 0
    for block in re.split(r'\n\s*\n', text):
        lines = block.splitlines()
        if not lines: continue
        header = HEADER.match(lines[0])
        if not header or int(header[2]) not in pids or not start <= float(header[4]) <= end: continue
        frames = [m.groups() for line in lines[1:] if (m := FRAME.match(line))]
        if not frames: continue
        count += 1
        leaf[frames[0]] += 1
        inclusive.update(set(frames))
        for a, b in zip(frames, frames[1:]): callers[(a[0], b[0])] += 1
    return dict(samples=count,leaf=[dict(function=f,dso=d,samples=n,estimated_cpu_seconds=n/49) for (f,d),n in leaf.most_common()],inclusive=[dict(function=f,dso=d,samples=n) for (f,d),n in inclusive.most_common()],callers=[dict(callee=a,caller=b,samples=n) for (a,b),n in callers.most_common()])
