#!/usr/bin/env python3
"""Build the v76 per-thread Darwin credential server over the v68 server.

The patch adds the calling-thread credential routine, the group authority
and the thread, fork and exec inheritance records; the routine itself is
native/darlingserver/thread-credentials.c. The loader RPC protocol does not
change, so the v59 protocol and loader pins still apply. Never installs.
"""
import argparse
import hashlib
import json
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import tools.build_iokit_power_v68_server as v68
import tools.build_csops_status_v59 as previous
ROOT = Path(__file__).resolve().parents[1]
HEADER = ROOT / 'native/iokit_power_bridge.h'


def patches():
    return [*v68.patches(), ROOT / 'native/patches/darlingserver-thread-credentials-v76.patch',
            ROOT / 'native/patches/darlingserver-credential-fork-v77.patch']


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
