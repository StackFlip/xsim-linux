#!/usr/bin/env python3
"""Preserve a registered wait across scheduler entry over the sealed v89 lineage."""
import argparse
from pathlib import Path
from tools.build_semaphore_wait_result_v90_server import build


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    build(args.output.resolve(), 'darlingserver-semaphore-entry-wait-v92.patch',
          'semaphore_entry_wait_v92')


if __name__ == '__main__':
    main()
