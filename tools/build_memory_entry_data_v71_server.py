#!/usr/bin/env python3
"""Build the six-byte share/data-offset correction over the accepted v68 server."""
import argparse
import hashlib
import json
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import tools.build_iokit_power_v68_server as v68
import tools.build_csops_status_v59 as previous

ROOT = Path(__file__).resolve().parents[1]


def patches():
    return [*v68.patches(), ROOT / 'native/patches/darlingserver-memory-entry-data-v71.patch']


if __name__ == '__main__':
    parser = argparse.ArgumentParser(add_help=False)
    parser.add_argument('--build-dir', type=Path)
    output = parser.parse_known_args()[0].build_dir
    header = hashlib.sha256(v68.HEADER.read_bytes()).hexdigest()
    previous.patches = patches
    previous.main()
    if hashlib.sha256(v68.HEADER.read_bytes()).hexdigest() != header:
        raise RuntimeError('power bridge header changed during build')
    if output:
        path = output / 'build-provenance.json'
        report = json.loads(path.read_text())
        report['iokit_power_bridge_header_sha256'] = header
        path.write_text(json.dumps(report, indent=2) + '\n')
