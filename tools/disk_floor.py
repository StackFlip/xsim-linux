#!/usr/bin/env python3
"""Refuse a live run when the large cache disk has less than 50 GiB free.

Usage:
    python3 tools/disk_floor.py [--path DIR] [--floor-gib N]

Exit 0 when the filesystem holding DIR (default the large cache,
/mnt/DATA/xsim-linux-cache) has at least the floor available to unprivileged
writers, 1 when it is below the floor, 2 when DIR cannot be read. One
debug-logging darlingserver round has written a 43 GiB log by itself, so a
smaller floor can fill the disk mid-round; Apple processes then see ENOSPC on
their own writes and the round records a false blocker. Run this before every
launch of original Apple processes. The floor is a refusal, not a cleanup:
logs are kept.
"""
import argparse
import os
from pathlib import Path
import sys

DEFAULT_PATH = Path('/mnt/DATA/xsim-linux-cache')
FLOOR_GIB = 50
GIB = 2**30


def available_bytes(path, statvfs=os.statvfs):
    stats = statvfs(path)
    return stats.f_bavail * stats.f_frsize


def check(path=DEFAULT_PATH, floor_gib=FLOOR_GIB, statvfs=os.statvfs):
    """Return (ok, available bytes, floor bytes) for the filesystem holding path."""
    available = available_bytes(path, statvfs)
    floor = floor_gib * GIB
    return available >= floor, available, floor


def describe(path, available, floor):
    verdict = 'ok' if available >= floor else 'BELOW FLOOR: start no live run'
    return f'disk floor: {available / GIB:.1f} GiB free on {path}, floor {floor / GIB:.0f} GiB, {verdict}'


def summary(path=DEFAULT_PATH, floor_gib=FLOOR_GIB, statvfs=os.statvfs):
    """(ok, one status line); an unreadable path is not ok."""
    try:
        ok, available, floor = check(path, floor_gib, statvfs)
    except OSError as error:
        return False, f'disk floor: cannot read {path}: {error}'
    return ok, describe(path, available, floor)


def main(argv=None, statvfs=os.statvfs):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--path', type=Path, default=DEFAULT_PATH)
    parser.add_argument('--floor-gib', type=float, default=FLOOR_GIB)
    args = parser.parse_args(argv)
    try:
        ok, available, floor = check(args.path, args.floor_gib, statvfs)
    except OSError as error:
        print(f'disk floor: cannot read {args.path}: {error}', file=sys.stderr)
        return 2
    print(describe(args.path, available, floor), file=sys.stdout if ok else sys.stderr)
    return 0 if ok else 1


if __name__ == '__main__':
    sys.exit(main())
