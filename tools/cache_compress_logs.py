#!/usr/bin/env python3
"""Compress cold darlingserver logs in place with btrfs zstd, leaving a receipt.

Usage:
    python3 tools/cache_compress_logs.py [--cache-root DIR]            # plan only
    sudo python3 tools/cache_compress_logs.py --execute [--cache-root DIR]

A log is cold when it was last modified more than --idle-minutes ago (default
60) and is not matched by any --exclude pattern. Cold logs at least
--min-bytes large (default 64 MiB) are rewritten with
`btrfs filesystem defragment -czstd FILE`. The bytes, path and SHA-256 of a
log do not change; only the space it occupies does. Running darlingservers
append to their own log, so a log inside a prefix named on a visible
`darlingserver <prefix>` command line, or touched inside the idle window, is
left alone. --include-running lifts the first rule: rewriting a log the server
is appending to is safe for the data, the rewrite just competes with the
server for the disk and the newest bytes may stay uncompressed. Defragmentation breaks reflink sharing, so when compsize is available
and the process is root its report on the planned files is saved first.

The receipt directory gets plan.tsv (bytes, mtime, action, path), results.tsv
(exit code, elapsed seconds, path), compsize-before.txt, df-before.txt,
df-after.txt and summary.json. Nothing is written to the cache besides the
in-place rewrite of the planned files.
"""
import argparse
import datetime
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
import cache_inventory  # noqa: E402

ROOT = cache_inventory.ROOT
DEFAULT_COMMAND = ['btrfs', 'filesystem', 'defragment', '-czstd']


def running_server_prefixes(proc='/proc'):
    """Prefix paths of every darlingserver visible in proc (container processes included).

    darlingserver's command line is `darlingserver <prefix> ...`; cmdline is
    world readable, so no root is needed.
    """
    prefixes = set()
    for entry in Path(proc).iterdir():
        if not entry.name.isdigit():
            continue
        try:
            words = (entry / 'cmdline').read_bytes().split(b'\0')
        except OSError:
            continue
        if len(words) > 1 and words[1] and Path(words[0].decode(errors='replace')).name == 'darlingserver':
            prefixes.add(Path(words[1].decode(errors='replace')))
    return prefixes


def under_running_server(cache_root, path, server_prefixes):
    full = (Path(cache_root) / path).resolve()
    return any(prefix.resolve() == full or prefix.resolve() in full.parents for prefix in server_prefixes)


def plan(cache_root, now, idle_minutes, min_bytes, excludes, server_prefixes=frozenset()):
    """Return [(bytes, mtime, action, relative path)] for every darlingserver log."""
    logs, _ = cache_inventory.find_logs(cache_root)
    rows = []
    for size, mtime, path in logs:
        if any(Path(path).match(pattern) or Path(path).parts[0] == pattern for pattern in excludes):
            action = 'skip:excluded'
        elif under_running_server(cache_root, path, server_prefixes):
            action = 'skip:server-running'
        elif now - mtime < idle_minutes * 60:
            action = 'skip:live'
        elif size < min_bytes:
            action = 'skip:small'
        else:
            action = 'compress'
        rows.append((size, mtime, action, path))
    return rows


def compsize_report(cache_root, paths):
    if not paths:
        return 'no planned files'
    if shutil.which('compsize') is None:
        return 'skipped: compsize not installed'
    if os.geteuid() != 0:
        return 'skipped: compsize needs root'
    completed = subprocess.run(['compsize'] + [str(cache_root / path) for path in paths],
                               capture_output=True, text=True, errors='replace')
    return completed.stdout + completed.stderr


def df_text(path):
    completed = subprocess.run(['df', '-B1', str(path)], capture_output=True, text=True, errors='replace')
    return completed.stdout + completed.stderr


def execute(cache_root, rows, command, log):
    """Run the defragment command on every planned file; return [(exit, elapsed, path)]."""
    results = []
    for size, _, action, path in rows:
        if action != 'compress':
            continue
        started = time.monotonic()
        completed = subprocess.run(command + [str(cache_root / path)], capture_output=True, text=True,
                                   errors='replace')
        elapsed = round(time.monotonic() - started, 3)
        results.append((completed.returncode, elapsed, path))
        log(f"{'ok ' if completed.returncode == 0 else 'FAIL'} {cache_inventory.gib(size):>10} {elapsed:8.1f}s {path}"
            + (f"  {completed.stderr.strip()[:200]}" if completed.returncode else ''))
    return results


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--cache-root', default=cache_inventory.DEFAULT_CACHE, type=Path)
    parser.add_argument('--receipt-dir', type=Path,
                        help='default .cache/evidence/cache-compress-logs-<YYYYMMDD-HHMM>')
    parser.add_argument('--idle-minutes', type=float, default=60.0,
                        help='a log modified within this window counts as live and is skipped')
    parser.add_argument('--min-bytes', type=int, default=64 * 2**20)
    parser.add_argument('--exclude', action='append', default=[],
                        help='top-level entry name or glob of a relative path to leave alone; repeatable')
    parser.add_argument('--execute', action='store_true', help='run the compression; default is plan only')
    parser.add_argument('--defragment-command', default=None,
                        help='override the compression command (space separated); for tests')
    parser.add_argument('--proc', default='/proc', type=Path,
                        help='proc filesystem scanned for running darlingserver prefixes; for tests')
    parser.add_argument('--include-running', action='store_true',
                        help='also compress logs under prefixes with a running darlingserver; '
                             'safe for the data, but the appending server still competes for the disk')
    args = parser.parse_args(argv)

    cache_root = Path(args.cache_root)
    stamp = datetime.datetime.now().strftime('%Y%m%d-%H%M')
    receipt_dir = args.receipt_dir or ROOT / f'.cache/evidence/cache-compress-logs-{stamp}'
    receipt_dir.mkdir(parents=True, exist_ok=True)
    command = args.defragment_command.split() if args.defragment_command else DEFAULT_COMMAND

    server_prefixes = running_server_prefixes(args.proc)
    for prefix in sorted(server_prefixes):
        print(f"running darlingserver on {prefix}; its logs are "
              + ('included (--include-running)' if args.include_running else 'skipped'))
    rows = plan(cache_root, time.time(), args.idle_minutes, args.min_bytes, args.exclude,
                frozenset() if args.include_running else server_prefixes)
    cache_inventory.write_tsv(receipt_dir / 'plan.tsv',
                              [(size, datetime.datetime.fromtimestamp(mtime).isoformat(timespec='seconds'),
                                action, path) for size, mtime, action, path in rows])
    planned = [row for row in rows if row[2] == 'compress']
    skipped = {}
    for row in rows:
        skipped[row[2]] = skipped.get(row[2], 0) + 1
    print(f"{len(planned)} logs to compress, {cache_inventory.gib(sum(row[0] for row in planned))} apparent; "
          + ', '.join(f'{count} {action}' for action, count in sorted(skipped.items()) if action != 'compress'))
    for size, mtime, action, path in rows:
        if action == 'skip:live':
            print(f"  live {cache_inventory.gib(size):>10} {path}")

    summary = {'cache_root': str(cache_root), 'command': command, 'execute': args.execute,
               'idle_minutes': args.idle_minutes, 'min_bytes': args.min_bytes, 'exclude': args.exclude,
               'include_running': args.include_running, 'running_server_prefixes': sorted(map(str, server_prefixes)),
               'planned_files': len(planned), 'planned_apparent_bytes': sum(row[0] for row in planned),
               'skipped': skipped, 'euid': os.geteuid()}
    if not args.execute:
        print(f"plan only; receipt {os.path.relpath(receipt_dir, ROOT)}. Re-run with --execute (as root) to compress.")
        (receipt_dir / 'summary.json').write_text(json.dumps(summary, indent=2) + '\n')
        return 0

    (receipt_dir / 'compsize-before.txt').write_text(compsize_report(cache_root, [row[3] for row in planned]))
    (receipt_dir / 'df-before.txt').write_text(df_text(cache_root))
    started = time.monotonic()
    results = execute(cache_root, rows, command, print)
    summary['elapsed_s'] = round(time.monotonic() - started, 3)
    summary['failed'] = sum(1 for code, _, _ in results if code != 0)
    cache_inventory.write_tsv(receipt_dir / 'results.tsv', results)
    (receipt_dir / 'df-after.txt').write_text(df_text(cache_root))
    (receipt_dir / 'summary.json').write_text(json.dumps(summary, indent=2) + '\n')
    print(f"done: {len(results) - summary['failed']} ok, {summary['failed']} failed, {summary['elapsed_s']} s; "
          f"receipt {os.path.relpath(receipt_dir, ROOT)}")
    return 1 if summary['failed'] else 0


if __name__ == '__main__':
    sys.exit(main())
