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


def reduce_threads(text, pid, start, end, frequency=49):
    """Rank each Linux thread; sample/frequency is an estimate, not wall time."""
    blocks = {}
    seconds = {}
    for block in re.split(r'\n\s*\n', text):
        lines = block.splitlines()
        header = HEADER.match(lines[0]) if lines else None
        if not header or int(header[2]) != pid or not start <= float(header[4]) <= end:
            continue
        tid = int(header[3])
        blocks.setdefault(tid, []).append(block)
        bucket = int(float(header[4]))
        seconds.setdefault(tid, Counter())[bucket] += 1
    result = {}
    for tid, items in blocks.items():
        row = reduce('\n\n'.join(items), {pid}, start, end)
        for kind in ('leaf', 'inclusive', 'callers'):
            for entry in row[kind]:
                entry['estimated_cpu_seconds'] = entry['samples'] / frequency
        row['estimated_cpu_seconds'] = row['samples'] / frequency
        row['per_second'] = [dict(second=s, samples=seconds[tid][s],
            estimated_cpu_seconds=seconds[tid][s]/frequency) for s in range(int(start), int(end)+1)]
        row['seconds_at_90_percent'] = sum(r['estimated_cpu_seconds'] >= .9 for r in row['per_second'])
        result[str(tid)] = row
    return result


def task_cpu(rows, start, end):
    """Integrate task counters across the same clipped phase as process CPU."""
    totals, busy, series = Counter(), Counter(), []
    for before, after in zip(rows, rows[1:]):
        dt = after['unix'] - before['unix']
        overlap = max(0, min(end, after['unix']) - max(start, before['unix']))
        if dt <= 0 or not overlap:
            continue
        old = {(p['pid'], p['start_ticks']): p for p in before['processes']}
        for p in after['processes']:
            if 'darlingserver' not in p.get('argv', '').split(' ')[0]:
                continue
            previous = old.get((p['pid'], p['start_ticks']), {})
            tasks = {(t['pid'], t['start_ticks']): t for t in previous.get('tasks', [])}
            for task in p.get('tasks', []):
                prior = tasks.get((task['pid'], task['start_ticks']))
                if prior is None:
                    continue
                cpu = max(0, task['utime'] + task['stime'] - prior['utime'] - prior['stime']) / after['hz']
                key = str(task['pid'])
                totals[key] += cpu * overlap / dt
                if cpu / dt >= .9:
                    busy[key] += overlap
                series.append(dict(unix=after['unix'], tid=task['pid'], main=task['pid']==p['pid'], cpu_cores=cpu/dt))
    return dict(cpu_seconds=dict(totals), seconds_at_90_percent=dict(busy), series=series)
