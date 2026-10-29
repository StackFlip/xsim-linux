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

The run can be stopped with Ctrl-C at any time and resumed later with the
same command: results are appended to the receipt as each file finishes,
later runs read every earlier receipt and skip logs recorded as done with an
unchanged mtime, and as root compsize also skips logs already compressed on
disk. The file being rewritten at the interrupt is left partly compressed,
which is consistent, and is redone next time. --redo ignores both checks.

The receipt directory gets plan.tsv (bytes, mtime, action, path), results.tsv
(exit code, elapsed seconds, mtime, path), compsize-before.txt,
df-before.txt, df-after.txt and summary.json. Nothing is written to the
cache besides the in-place rewrite of the planned files.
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


def previous_results(receipts_root):
    """{relative path: mtime or None} of logs an earlier receipt recorded as compressed (exit 0).

    results.tsv rows are `exit, elapsed, mtime_iso, path`; rows from the first
    version of this tool lack the mtime column and map to None.
    """
    done = {}
    for results in sorted(Path(receipts_root).glob('cache-compress-logs-*/results.tsv')):
        for line in results.read_text().splitlines():
            fields = line.split('\t')
            if len(fields) < 3 or fields[0] != '0':
                continue
            if len(fields) == 3:
                done.setdefault(fields[2], None)
            else:
                try:
                    done[fields[3]] = datetime.datetime.fromisoformat(fields[2]).timestamp()
                except ValueError:
                    done.setdefault(fields[3], None)
    return done


def compression_ratio(path, compsize_command):
    """Disk/uncompressed ratio of one file from compsize, or None when unknown.

    compsize needs root (it uses the btrfs tree search ioctl); without it,
    or without the command, the ratio is unknown.
    """
    if not compsize_command or os.geteuid() != 0 and compsize_command == ['compsize']:
        return None
    if shutil.which(compsize_command[0]) is None:
        return None
    completed = subprocess.run(compsize_command + [str(path)], capture_output=True, text=True, errors='replace')
    for line in completed.stdout.splitlines():
        fields = line.split()
        if fields and fields[0] == 'TOTAL' and len(fields) >= 2 and fields[1].endswith('%'):
            try:
                return int(fields[1].rstrip('%')) / 100
            except ValueError:
                return None
    return None


def plan(cache_root, now, idle_minutes, min_bytes, excludes, server_prefixes=frozenset(), done=None,
         compsize_command=None, compressed_below=0.6):
    """Return [(bytes, mtime, action, relative path)] for every darlingserver log.

    A log an earlier receipt recorded as compressed with the same mtime, or
    one compsize shows already below `compressed_below` of its size, is
    `skip:done`; an interrupted earlier rewrite leaves a file partly
    compressed, above that ratio, and it is redone.
    """
    logs, _ = cache_inventory.find_logs(cache_root)
    done = done or {}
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
        elif path in done and (done[path] is None or abs(done[path] - mtime) < 1):
            action = 'skip:done'
        else:
            ratio = compression_ratio(Path(cache_root) / path, compsize_command)
            action = 'skip:done' if ratio is not None and ratio < compressed_below else 'compress'
        rows.append((size, mtime, action, path))
    return rows


def compsize_report(cache_root, paths, compsize_command):
    if not paths:
        return 'no planned files'
    if shutil.which(compsize_command[0]) is None:
        return f'skipped: {compsize_command[0]} not installed'
    if os.geteuid() != 0 and compsize_command == ['compsize']:
        return 'skipped: compsize needs root'
    completed = subprocess.run(compsize_command + [str(cache_root / path) for path in paths],
                               capture_output=True, text=True, errors='replace')
    return completed.stdout + completed.stderr


def df_text(path):
    completed = subprocess.run(['df', '-B1', str(path)], capture_output=True, text=True, errors='replace')
    return completed.stdout + completed.stderr


INTERRUPTED = 130


def execute(cache_root, rows, command, log, results_path):
    """Run the defragment command on every planned file.

    Returns ([(exit, elapsed, mtime_iso, path)], interrupted). Each result is
    appended to results_path as soon as the file finishes, so a run stopped
    with Ctrl-C keeps its record; the file being rewritten at that moment is
    recorded with exit 130 and the loop stops. A partly rewritten log is
    consistent (the rewrite is copy-on-write) and is simply redone next time.
    """
    results = []
    with open(results_path, 'a') as handle:
        for size, mtime, action, path in rows:
            if action != 'compress':
                continue
            stamp = datetime.datetime.fromtimestamp(mtime).isoformat(timespec='seconds')
            started = time.monotonic()
            try:
                completed = subprocess.run(command + [str(cache_root / path)], capture_output=True, text=True,
                                           errors='replace')
            except KeyboardInterrupt:
                elapsed = round(time.monotonic() - started, 3)
                results.append((INTERRUPTED, elapsed, stamp, path))
                handle.write(f'{INTERRUPTED}\t{elapsed}\t{stamp}\t{path}\n')
                log(f"INTERRUPTED {cache_inventory.gib(size):>10} {elapsed:8.1f}s {path}  (partly rewritten; redone next run)")
                return results, True
            elapsed = round(time.monotonic() - started, 3)
            results.append((completed.returncode, elapsed, stamp, path))
            handle.write(f'{completed.returncode}\t{elapsed}\t{stamp}\t{path}\n')
            handle.flush()
            log(f"{'ok ' if completed.returncode == 0 else 'FAIL'} {cache_inventory.gib(size):>10} {elapsed:8.1f}s {path}"
                + (f"  {completed.stderr.strip()[:200]}" if completed.returncode else ''))
    return results, False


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
    parser.add_argument('--receipts-root', default=ROOT / '.cache/evidence', type=Path,
                        help='where earlier cache-compress-logs-* receipts are read to skip finished logs')
    parser.add_argument('--redo', action='store_true',
                        help='ignore earlier receipts and compsize ratios; rewrite every cold log again')
    parser.add_argument('--compsize-command', default='compsize',
                        help='command used to read per-file compression ratios (space separated); for tests')
    args = parser.parse_args(argv)

    cache_root = Path(args.cache_root)
    stamp = datetime.datetime.now().strftime('%Y%m%d-%H%M')
    receipt_dir = args.receipt_dir or ROOT / f'.cache/evidence/cache-compress-logs-{stamp}'
    receipt_dir.mkdir(parents=True, exist_ok=True)
    command = args.defragment_command.split() if args.defragment_command else DEFAULT_COMMAND
    compsize_command = args.compsize_command.split()

    server_prefixes = running_server_prefixes(args.proc)
    for prefix in sorted(server_prefixes):
        print(f"running darlingserver on {prefix}; its logs are "
              + ('included (--include-running)' if args.include_running else 'skipped'))
    done = {} if args.redo else previous_results(args.receipts_root)
    rows = plan(cache_root, time.time(), args.idle_minutes, args.min_bytes, args.exclude,
                frozenset() if args.include_running else server_prefixes, done=done,
                compsize_command=None if args.redo else compsize_command)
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

    (receipt_dir / 'compsize-before.txt').write_text(
        compsize_report(cache_root, [row[3] for row in planned], compsize_command))
    (receipt_dir / 'df-before.txt').write_text(df_text(cache_root))
    started = time.monotonic()
    results, interrupted = execute(cache_root, rows, command, print, receipt_dir / 'results.tsv')
    summary['elapsed_s'] = round(time.monotonic() - started, 3)
    summary['interrupted'] = interrupted
    summary['failed'] = sum(1 for code, _, _, _ in results if code not in (0, INTERRUPTED))
    summary['ok'] = sum(1 for code, _, _, _ in results if code == 0)
    (receipt_dir / 'df-after.txt').write_text(df_text(cache_root))
    (receipt_dir / 'summary.json').write_text(json.dumps(summary, indent=2) + '\n')
    remaining = len(planned) - len(results)
    print(f"{'interrupted' if interrupted else 'done'}: {summary['ok']} ok, {summary['failed']} failed, "
          f"{remaining + (1 if interrupted else 0)} left for the next run, {summary['elapsed_s']} s; "
          f"receipt {os.path.relpath(receipt_dir, ROOT)}")
    if interrupted:
        return INTERRUPTED
    return 1 if summary['failed'] else 0


if __name__ == '__main__':
    sys.exit(main())
