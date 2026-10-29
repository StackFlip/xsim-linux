#!/usr/bin/env python3
"""Measure the large cache and append one row to the cache size ledger.

Usage:
    python3 tools/cache_inventory.py [--cache-root DIR] [--ledger CSV] [--receipt-dir DIR]

Measures each top-level entry of the cache root with `du` twice: apparent
bytes (what the files claim to hold, unchanged by btrfs compression) and
allocated bytes (what the disk gives up). It also lists every darlingserver
log (`dserver*.log*`) and records the filesystem free space. Outputs go to the
receipt directory; one summary row is appended to the ledger CSV, replacing
an earlier row for the same date. Nothing in the cache is modified.
"""
import argparse
import csv
import datetime
import json
import os
from pathlib import Path
import subprocess
import time

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_CACHE = Path('/mnt/DATA/xsim-linux-cache')
DEFAULT_LEDGER = ROOT / 'docs/metrics/cache-size.csv'
LOG_GLOB = 'dserver*.log*'
FIELDS = ('date', 'entries', 'apparent_bytes', 'allocated_bytes', 'dserver_log_files',
          'dserver_log_apparent_bytes', 'disk_used_bytes', 'disk_avail_bytes', 'receipt')


def run(command, cwd=None):
    """Run a command and return (returncode, stdout, stderr, elapsed_seconds)."""
    started = time.monotonic()
    completed = subprocess.run(command, cwd=cwd, capture_output=True, text=True, errors='replace')
    return completed.returncode, completed.stdout, completed.stderr, round(time.monotonic() - started, 3)


def du_entries(cache_root, apparent):
    """Bytes per top-level entry of cache_root as a sorted list of (bytes, name)."""
    names = sorted(os.listdir(cache_root))
    if not names:
        return [], (0, '', '', 0.0)
    command = ['du', '-sx', '--block-size=1'] + (['--apparent-size'] if apparent else []) + ['--'] + names
    code, out, err, elapsed = run(command, cwd=cache_root)
    rows = []
    for line in out.splitlines():
        size, _, name = line.partition('\t')
        if name:
            rows.append((int(size), name))
    rows.sort(reverse=True)
    return rows, (code, out, err, elapsed)


def find_logs(cache_root, pattern=LOG_GLOB):
    """Darlingserver logs under cache_root as (apparent_bytes, mtime, relative path), largest first.

    Does not cross filesystems or follow symlinks, so a mounted runtime image
    inside the cache is not scanned.
    """
    code, out, err, elapsed = run(['find', '.', '-xdev', '-type', 'f', '-name', pattern,
                                   '-printf', '%s\t%T@\t%p\n'], cwd=cache_root)
    rows = []
    for line in out.splitlines():
        size, mtime, path = line.split('\t', 2)
        rows.append((int(size), float(mtime), path[2:] if path.startswith('./') else path))
    rows.sort(reverse=True)
    return rows, (code, out, err, elapsed)


def disk_space(path):
    stat = os.statvfs(path)
    return {'used_bytes': (stat.f_blocks - stat.f_bfree) * stat.f_frsize,
            'avail_bytes': stat.f_bavail * stat.f_frsize,
            'size_bytes': stat.f_blocks * stat.f_frsize}


def write_tsv(path, rows):
    with open(path, 'w') as handle:
        for row in rows:
            handle.write('\t'.join(str(item) for item in row) + '\n')


def append_ledger(ledger, row):
    """Append row to the ledger CSV, replacing any existing row with the same date."""
    rows = []
    if ledger.exists():
        with open(ledger, newline='') as handle:
            rows = [existing for existing in csv.DictReader(handle) if existing['date'] != row['date']]
    rows.append(row)
    ledger.parent.mkdir(parents=True, exist_ok=True)
    with open(ledger, 'w', newline='') as handle:
        writer = csv.DictWriter(handle, fieldnames=FIELDS)
        writer.writeheader()
        writer.writerows(rows)


def inventory(cache_root, receipt_dir, ledger, date):
    cache_root = Path(cache_root)
    receipt_dir = Path(receipt_dir)
    receipt_dir.mkdir(parents=True, exist_ok=True)
    started = time.monotonic()

    apparent, apparent_run = du_entries(cache_root, apparent=True)
    allocated, allocated_run = du_entries(cache_root, apparent=False)
    logs, logs_run = find_logs(cache_root)
    space = disk_space(cache_root)

    write_tsv(receipt_dir / 'du-apparent-bytes.tsv', apparent)
    write_tsv(receipt_dir / 'du-allocated-bytes.tsv', allocated)
    write_tsv(receipt_dir / 'dserver-logs.tsv',
              [(size, datetime.datetime.fromtimestamp(mtime).isoformat(timespec='seconds'), path)
               for size, mtime, path in logs])

    row = {
        'date': date,
        'entries': len(apparent),
        'apparent_bytes': sum(size for size, _ in apparent),
        'allocated_bytes': sum(size for size, _ in allocated),
        'dserver_log_files': len(logs),
        'dserver_log_apparent_bytes': sum(size for size, _, _ in logs),
        'disk_used_bytes': space['used_bytes'],
        'disk_avail_bytes': space['avail_bytes'],
        'receipt': os.path.relpath(receipt_dir, ROOT),
    }
    summary = {
        'cache_root': str(cache_root),
        'row': row,
        'disk': space,
        'commands': [
            {'name': 'du --apparent-size', 'exit': apparent_run[0], 'stderr': apparent_run[2], 'elapsed_s': apparent_run[3]},
            {'name': 'du', 'exit': allocated_run[0], 'stderr': allocated_run[2], 'elapsed_s': allocated_run[3]},
            {'name': 'find dserver logs', 'exit': logs_run[0], 'stderr': logs_run[2], 'elapsed_s': logs_run[3]},
        ],
        'elapsed_s': round(time.monotonic() - started, 3),
    }
    (receipt_dir / 'summary.json').write_text(json.dumps(summary, indent=2) + '\n')
    append_ledger(Path(ledger), row)
    return row, summary


def gib(value):
    return f'{int(value) / 2**30:.1f} GiB'


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--cache-root', default=DEFAULT_CACHE, type=Path)
    parser.add_argument('--ledger', default=DEFAULT_LEDGER, type=Path)
    parser.add_argument('--receipt-dir', type=Path,
                        help='default .cache/evidence/cache-inventory-<YYYYMMDD>')
    parser.add_argument('--date', default=datetime.date.today().isoformat())
    args = parser.parse_args()
    receipt_dir = args.receipt_dir or ROOT / f".cache/evidence/cache-inventory-{args.date.replace('-', '')}"
    row, summary = inventory(args.cache_root, receipt_dir, args.ledger, args.date)
    print(f"{row['date']}: {row['entries']} entries, apparent {gib(row['apparent_bytes'])}, "
          f"allocated {gib(row['allocated_bytes'])}; {row['dserver_log_files']} dserver logs "
          f"{gib(row['dserver_log_apparent_bytes'])}; disk used {gib(row['disk_used_bytes'])}, "
          f"free {gib(row['disk_avail_bytes'])}; {summary['elapsed_s']} s")
    print(f"receipt: {row['receipt']}  ledger: {os.path.relpath(args.ledger, ROOT)}")
    for command in summary['commands']:
        if command['exit'] != 0:
            print(f"warning: {command['name']} exited {command['exit']}: {command['stderr'].strip()[:200]}")


if __name__ == '__main__':
    main()
