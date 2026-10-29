#!/usr/bin/env python3
"""Print the project's current state: open Status blocks, ledger row, recent commits.

Usage: python3 tools/status.py [--since 2026-10-27]
"""
import argparse
import csv
from pathlib import Path
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
FIELDS = ('Blocker', 'Evidence', 'Next')


def status_block(text):
    """Return the Blocker/Evidence/Next lines of a progress note, or None."""
    match = re.search(r'^## Status\n(.*?)(?=^## |\Z)', text, re.M | re.S)
    if not match:
        return None
    found = {}
    for line in match.group(1).splitlines():
        key, sep, value = line.partition(':')
        if sep and key in FIELDS and key not in found:
            found[key] = value.strip()
    return found if set(found) == set(FIELDS) else None


def is_open(block):
    return not block['Blocker'].lower().startswith('none')


def evidence_path(block):
    """The Evidence value as a path, without markdown backticks or a trailing period."""
    return block['Evidence'].strip('`').rstrip('.').strip('`')


def notes(docs):
    for path in sorted(Path(docs).glob('*-progress.md')):
        yield path, status_block(path.read_text())


def last_changed(path):
    """Commit date (YYYY-MM-DD) of the last change to path, or '' if untracked."""
    return subprocess.run(['git', 'log', '-1', '--format=%cs', '--', str(path)], cwd=ROOT,
                          capture_output=True, text=True).stdout.strip()


def ledger_row(path):
    with open(path, newline='') as handle:
        rows = list(csv.DictReader(handle))
    return rows[-1] if rows else None


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--since', default='36 hours ago', help='git --since value for the commit list')
    args = parser.parse_args()

    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import disk_floor
    print(f'# {disk_floor.summary()[1]}\n')
    print('# Open blockers (docs/*-progress.md Status), most recently changed first')
    closed, open_notes = [], []
    for path, block in notes(ROOT/'docs'):
        if block is None:
            continue
        if is_open(block):
            open_notes.append((last_changed(path), path, block))
        else:
            closed.append(path.name)
    for changed, path, block in sorted(open_notes, key=lambda item: item[0], reverse=True):
        print(f'\n{path.name} (changed {changed})')
        for key in FIELDS:
            print(f'  {key}: {block[key]}')
    print(f'\nClosed notes: {len(closed)}')

    row = ledger_row(ROOT/'docs/metrics/blockers.csv')
    if row:
        print(f"\n# Ledger {row['date']}: cleared {row['blockers_cleared']}, new {row['new_blockers']}, "
              f"remaining {row['remaining_blockers']}")

    log = subprocess.run(['git', 'log', f'--since={args.since}', '--format=%h %ad %s', '--date=format:%m-%d %H:%M'],
                         cwd=ROOT, capture_output=True, text=True, check=True).stdout
    commits = log.splitlines()
    print(f'\n# Commits since {args.since}: {len(commits)}')
    print('\n'.join(commits))


if __name__ == '__main__':
    main()
