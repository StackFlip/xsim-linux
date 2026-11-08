"""Stream existing darlingserver logs; retain interrupted semaphore episodes.

This is offline analysis, not an observer. Reply log records precede routing;
they do not prove that a reply was sent to a client or identify push payloads.
"""
import argparse
from collections import Counter
import json
from pathlib import Path
import re


CALL = re.compile(r"Received call #(\d+) \(([^)]+)\) from PID (\d+) \((\d+)\), TID (\d+) \((\d+)\)")
REPLY = re.compile(r"\[P:(\d+)\((\d+)\)\]\[T:(\d+)\((\d+)\)\] Replying to call #(\d+).*result code (-?\d+)")
PUSH = 195938833


def analyze(lines):
    outstanding = {}
    episodes = {}
    retained = []
    counts = Counter()
    for lineno, line in enumerate(lines, 1):
        call = CALL.search(line)
        reply = REPLY.search(line)
        if call:
            number, name, pid, npid, tid, ntid = call.groups()
            number = int(number)
            key = (pid, npid, tid, ntid)
            if number == 14:
                counts['interrupt_enter'] += 1
                if outstanding.get(key) == 60:
                    if key in episodes:
                        retained.append(episodes.pop(key))
                    episodes[key] = dict(pid=int(pid), tid=int(tid), events=[], closed=False)
                    counts['enter_with_wait_outstanding'] += 1
            if key in episodes:
                episodes[key]['events'].append(dict(line=lineno, text=line.rstrip()))
                if number == PUSH:
                    counts['push_in_wait_episode'] += 1
            if number not in (14, 15, PUSH):
                outstanding[key] = number
        elif reply:
            pid, npid, tid, ntid, number, code = reply.groups()
            key = (pid, npid, tid, ntid)
            number, code = int(number), int(code)
            if key in episodes:
                episodes[key]['events'].append(dict(line=lineno, text=line.rstrip()))
                if number == 60 and code == 14:
                    episodes[key]['aborted_wait'] = True
                    counts['aborted_wait_in_episode'] += 1
                if number == 15:
                    episode = episodes.pop(key)
                    episode['closed'] = True
                    retained.append(episode)
            if outstanding.get(key) == number:
                outstanding.pop(key)
    retained.extend(episodes.values())
    return dict(counts=dict(counts), episodes=retained)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('log', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    with args.log.open(errors='replace') as stream:
        result = analyze(stream)
    result['log'] = str(args.log.resolve())
    args.output.write_text(json.dumps(result, indent=2) + '\n')


if __name__ == '__main__':
    main()
