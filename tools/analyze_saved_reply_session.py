"""Summarize darlingserver dserver.log sessions for the saved-reply work.

The prefix's dserver.log is append-only across server runs (rounds). This
tool splits it into sessions at ``dtape_processor_init`` lines and reports,
per session and per client process:

- interrupt_enter / interrupt_exit / sigprocess call counts,
- semaphore_wait / semaphore_signal / thread_self_trap / mach_port_deallocate
  call counts (the probe's handler RPC signature),
- ``Going to send saved reply`` counts (completed interrupt rounds that
  re-sent a saved reply),
- the client-side fault inventory from ``sigexc`` captures (``have RIP``
  sites with per-process counts; in this runtime one capture per interrupted
  RPC receive is normal, so the *distribution* of sites is what matters),
- collision markers (``Client-pushed reply overwriting``, ``outside of
  interrupt``, ``Upon deactivating the active call``).

Usage: python3 -m tools.analyze_saved_reply_session <log> [--json out.json]
"""
import argparse
import json
import re
from pathlib import Path

SESSION_START = re.compile(r'^\[(\d+\.\d+)\].*dtape_processor_init')
CALL = re.compile(r'Received call #(\d+) \(dserver_callnum_([a-z_]+)\) from PID (\d+) \((\d+)\), TID (\d+)')
FAULT = re.compile(r'\[P:(\d+)\(\d+\)\].*have RIP (0x[0-9A-Fa-f]+)')
SAVED = re.compile(r'\[P:(\d+)\(\d+\)\].*Going to send saved reply')
DESTROYED = re.compile(r'\[P:(\d+)\(\d+\)\]: process being destroyed')
COLLISION_MARKERS = (
    'Client-pushed reply overwriting',
    'outside of interrupt',
    'Upon deactivating the active call',
)
TRACKED = ('interrupt_enter', 'interrupt_exit', 'sigprocess',
           'semaphore_wait', 'semaphore_signal', 'thread_self_trap',
           'mach_port_deallocate', 'pthread_kill')


def parse_log(text):
    sessions = []
    current = None
    for line in text.splitlines():
        start = SESSION_START.match(line)
        if start:
            if current is not None:
                current['last_timestamp'] = current['_ts']
                sessions.append(current)
            current = {'start_timestamp': float(start.group(1)),
                       'last_timestamp': float(start.group(1)),
                       '_ts': float(start.group(1)), 'calls': {},
                       'saved_reply_sends': {}, 'faults': {},
                       'destroyed': [], 'markers': {}}
            continue
        if current is None:
            continue
        ts = re.match(r'^\[(\d+\.\d+)\]', line)
        if ts:
            current['_ts'] = float(ts.group(1))
        call = CALL.search(line)
        if call:
            _num, name, pid, _nspid, _tid = call.groups()
            if name in TRACKED:
                per = current['calls'].setdefault(pid, {})
                per[name] = per.get(name, 0) + 1
            continue
        fault = FAULT.search(line)
        if fault:
            pid, rip = fault.groups()
            per = current['faults'].setdefault(pid, {})
            per[rip] = per.get(rip, 0) + 1
            continue
        saved = SAVED.search(line)
        if saved:
            pid = saved.group(1)
            current['saved_reply_sends'][pid] = current['saved_reply_sends'].get(pid, 0) + 1
            continue
        destroyed = DESTROYED.search(line)
        if destroyed:
            current['destroyed'].append(destroyed.group(1))
            continue
        for marker in COLLISION_MARKERS:
            if marker in line:
                current['markers'][marker] = current['markers'].get(marker, 0) + 1
    if current is not None:
        current['last_timestamp'] = current['_ts']
        sessions.append(current)
    return sessions


def summarize(sessions):
    out = []
    for i, s in enumerate(sessions):
        processes = []
        pids = set(s['calls']) | set(s['faults']) | set(s['saved_reply_sends'])
        for pid in sorted(pids, key=int):
            calls = s['calls'].get(pid, {})
            faults = s['faults'].get(pid, {})
            enter = calls.get('interrupt_enter', 0)
            exit_ = calls.get('interrupt_exit', 0)
            processes.append({
                'pid': pid,
                'interrupt_enter': enter,
                'interrupt_exit': exit_,
                'interrupt_rounds_completed': min(enter, exit_),
                'sigprocess': calls.get('sigprocess', 0),
                'semaphore_wait': calls.get('semaphore_wait', 0),
                'semaphore_signal': calls.get('semaphore_signal', 0),
                'thread_self_trap': calls.get('thread_self_trap', 0),
                'mach_port_deallocate': calls.get('mach_port_deallocate', 0),
                'saved_reply_sends': s['saved_reply_sends'].get(pid, 0),
                'sigexc_fault_captures': {k: v for k, v in sorted(faults.items(), key=lambda kv: -kv[1])},
            })
        out.append({
            'session_index': i,
            'start_timestamp': s['start_timestamp'],
            'last_timestamp': s['last_timestamp'],
            'duration_seconds': round(s['last_timestamp'] - s['start_timestamp'], 6),
            'collision_markers': s['markers'],
            'processes_destroyed': s['destroyed'],
            'processes': processes,
        })
    return out


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('log')
    parser.add_argument('--json')
    args = parser.parse_args()
    summary = summarize(parse_log(Path(args.log).read_text(errors='replace')))
    rendered = json.dumps(summary, indent=1)
    if args.json:
        Path(args.json).write_text(rendered + '\n')
    else:
        print(rendered)


if __name__ == '__main__':
    main()
