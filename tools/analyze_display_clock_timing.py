#!/usr/bin/env python3
"""Decode the fixed timing footer of retained CA messages (no live access)."""
import argparse
import collections
import hashlib
import json
import math
from pathlib import Path
import statistics
import struct


def footer(raw):
    """Return a unique terminal 1d/[22]/1e footer, without decoding its prefix."""
    matches = []
    for start in range(44, len(raw)):
        if raw[start] != 0x1d:
            continue
        at = start
        result = {}
        for op in (0x1d, 0x22, 0x1e):
            if op == 0x22 and at + 2 <= len(raw) and raw[at] == 0x1b:
                at += 2  # optional one-byte transaction flag
            if op == 0x22 and (at >= len(raw) or raw[at] != op):
                continue
            if at + 9 > len(raw) or raw[at] != op:
                break
            result[hex(op)] = struct.unpack_from('<d', raw, at + 1)[0]
            at += 9
        else:
            if at < len(raw) and not any(raw[at:]) and all(math.isfinite(v) for v in result.values()):
                matches.append(result)
    return matches[0] if len(matches) == 1 else None


def distribution(values):
    values = sorted(values)
    if not values:
        return None
    return dict(n=len(values), minimum=values[0], median=statistics.median(values),
                p90=values[int((len(values)-1)*.9)], maximum=values[-1])


def analyze(path, owner=102):
    rows, excluded = [], collections.Counter()
    for line in path.open():
        if not line.startswith('XSIM_REGISTRATION_EVENT '):
            continue
        event = json.loads(line.split(' ', 1)[1])
        if event.get('kind') != 'commit_receive' or event.get('owner_pid') != owner:
            continue
        wire = event.get('wire', {})
        if not wire.get('complete') or wire.get('id') != 40002 or wire.get('descriptors'):
            excluded['non-inline-or-incomplete'] += 1
            continue
        raw = bytes.fromhex(wire['bytes'])
        values = footer(raw)
        if values is None:
            excluded['no-unique-footer'] += 1
            continue
        rows.append(dict(unix=event['unix_time'], context=event['context_id'], size=wire['size'],
                         envelope_time=struct.unpack_from('<d', raw, 36)[0], **values))
    groups = {}
    for context in sorted({r['context'] for r in rows}):
        selected = sorted((r for r in rows if r['context'] == context), key=lambda r: r['unix'])
        pairs = list(zip(selected, selected[1:]))
        span = selected[-1]['unix'] - selected[0]['unix']
        media = selected[-1]['0x1d'] - selected[0]['0x1d']
        groups[str(context)] = dict(count=len(selected), first=selected[0], last=selected[-1],
            host_span=span, media_span=media, media_per_host=media/span if span else None,
            interarrival=distribution([b['unix']-a['unix'] for a,b in pairs]),
            media_step=distribution([b['0x1d']-a['0x1d'] for a,b in pairs]),
            duration_1e=distribution([r['0x1e'] for r in selected]),
            deadline_minus_begin=distribution([r['0x22']-r['0x1d'] for r in selected if '0x22' in r]))
    late = sorted((r for r in rows if r['unix'] >= 1794206717.054 and r['size'] == 80), key=lambda r:r['unix'])
    gaps = [b['unix']-a['unix'] for a,b in zip(late,late[1:])]
    return dict(input=str(path), sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
        exclusions=excluded, groups=groups, rows=rows,
        late_80=dict(count=len(late), interarrival=distribution(gaps),
                     under_1_second=sum(g<1 for g in gaps), over_60_seconds=sum(g>60 for g in gaps)))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('input', type=Path)
    args = parser.parse_args()
    print(json.dumps(analyze(args.input), indent=2))
