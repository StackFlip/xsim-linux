#!/usr/bin/env python3
"""Reduce XSIM_CALL_TIMING v1 records (nanoseconds); use the fork's rpc.h."""
import argparse
import json
import math
from pathlib import Path
import re
import struct

MAGIC = 0x31544D49534D4958
FIELDS = ('pid', 'tid', 'number', 'admitted', 'constructed', 'started', 'queued',
          'sent', 'suspended_ns', 'suspensions', 'kind_mask', 'parked_at', 'dropped')
MEASURES = ('queue', 'service', 'suspended', 'delivery')


def call_names(header):
    text = Path(header).read_text()
    names = {}
    for name, expr in re.findall(r'dserver_callnum_(\w+)\s*=\s*([^,\n]+)', text):
        expr = re.sub(r'(?<=[0-9a-fA-F])[uUlL]+\b', '', expr)
        expr = expr.replace('DSERVER_CALL_UNMANAGED_FLAG', '0x80000000')
        if not re.fullmatch(r'[\s0-9a-fA-FxX|()]+', expr):
            raise ValueError(f'unsupported call-number expression: {expr}')
        names[eval(expr, {'__builtins__': {}}, {})] = name
    if not names:
        raise ValueError('no generated call number definitions')
    return names


def distribution(values):
    ordered = sorted(values)
    def percentile(p):
        return ordered[max(0, math.ceil(len(ordered) * p) - 1)] if ordered else None
    return {'count': len(values), 'total_ns': sum(values), 'p50_ns': percentile(.5),
            'p95_ns': percentile(.95), 'p99_ns': percentile(.99),
            'max_ns': max(values, default=None)}


def reduce(path, header):
    names = call_names(header)
    with Path(path).open('rb') as stream:
        raw = stream.read(72)
        if len(raw) != 72:
            raise ValueError('truncated header')
        magic, version, width, start, pid, count, overflow, dropped, end = struct.unpack('<9Q', raw)
        if (magic, version, width) != (MAGIC, 1, len(FIELDS)):
            raise ValueError('unsupported timing format')
        rows = []
        for index in range(count):
            raw = stream.read(width * 8)
            if len(raw) != width * 8:
                raise ValueError('truncated record')
            row = dict(zip(FIELDS, struct.unpack('<13Q', raw)))
            row.update(id=index, name=names.get(row['number'], 'unknown'))
            row['queue'] = row['started'] - row['admitted'] if row['started'] else None
            row['service'] = max(0, row['queued'] - row['started'] - row['suspended_ns']) if row['queued'] and row['started'] else None
            row['suspended'] = row['suspended_ns'] + (max(0, end - row['parked_at']) if row['parked_at'] else 0)
            row['delivery'] = row['sent'] - row['queued'] if row['sent'] and row['queued'] else None
            rows.append(row)
        if stream.read(1):
            raise ValueError('trailing bytes')
    def groups(key):
        result = {}
        for row in rows:
            group = result.setdefault(str(row[key]), {'count': 0, 'name': row['name'] if key == 'number' else None,
                                                     **{m: [] for m in MEASURES}})
            group['count'] += 1
            for m in MEASURES:
                if row[m] is not None:
                    group[m].append(row[m])
        for group in result.values():
            for m in MEASURES:
                group[m] = distribution(group[m])
        return result
    # Endpoint sweep: backlog at each second boundary, not events per second.
    events = []
    for r in rows:
        events.append((r['admitted'], 1, 0))
        if r['constructed']:
            events.append((r['constructed'], -1, 1))
        if r['started']:
            events.append((r['started'], 0, -1))
    events.sort()
    series, index, main, worker = [], 0, 0, 0
    for second in range(max(0, (end - start) // 1_000_000_000) + 1):
        boundary = start + second * 1_000_000_000
        while index < len(events) and events[index][0] <= boundary:
            _, dm, dw = events[index]
            main += dm
            worker += dw
            index += 1
        series.append({'second': second, 'main_backlog': main, 'worker_backlog': worker,
                       'admitted_not_started': main + worker})
    return {'version': version, 'clock': 'CLOCK_MONOTONIC', 'start_ns': start, 'end_ns': end,
            'server_pid': pid, 'count': count, 'overflow': overflow, 'dropped': dropped,
            'incomplete': sum(not r['sent'] for r in rows),
            'by_call': groups('number'), 'by_process': groups('pid'), 'backlog': series,
            'slowest': {m: sorted((r for r in rows if r[m] is not None), key=lambda r: r[m], reverse=True)[:50] for m in MEASURES}}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('capture', type=Path)
    parser.add_argument('--rpc-header', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    args.output.write_text(json.dumps(reduce(args.capture, args.rpc_header), indent=2) + '\n')


if __name__ == '__main__':
    main()
