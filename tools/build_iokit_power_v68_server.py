#!/usr/bin/env python3
"""Build the v68 IOKit power root-domain server over the v67 server.

The second patch lets an empty physical-copy out-of-line descriptor through
message copyin as XNU does; original IOServiceOpen always sends one.

The server includes native/iokit_power_bridge.h, so its hash is checked across
the build and recorded in build-provenance.json.
"""
import argparse
import hashlib
import json
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import tools.build_sync_ipc_relink_v67_server as v67
import tools.build_csops_status_v59 as previous
ROOT = Path(__file__).resolve().parents[1]
HEADER = ROOT / 'native/iokit_power_bridge.h'


def patches():
    return [*v67.patches(), ROOT / 'native/patches/darlingserver-iokit-power-v68.patch',
            ROOT / 'native/patches/darlingserver-ool-zero-length-v68.patch']


if __name__ == '__main__':
    parser = argparse.ArgumentParser(add_help=False)
    parser.add_argument('--build-dir', type=Path)
    build_dir = parser.parse_known_args()[0].build_dir
    header = hashlib.sha256(HEADER.read_bytes()).hexdigest()
    previous.patches = patches
    previous.main()
    if hashlib.sha256(HEADER.read_bytes()).hexdigest() != header:
        raise RuntimeError('native/iokit_power_bridge.h changed during the build')
    if build_dir:
        path = build_dir / 'build-provenance.json'
        provenance = json.loads(path.read_text())
        provenance['iokit_power_bridge_header_sha256'] = header
        path.write_text(json.dumps(provenance, indent=2) + '\n')
