#!/usr/bin/env python3
"""Build the integrated v80 server: the v78 lineage plus call 12 plus the memory-entry patches.

The chain is the authenticated v78 server chain (per-thread credentials,
the credential fork corrections and the Sandbox subject diagnostic) plus the
committed v79 call-12 backend patch, plus exactly the two memory-entry server
patches that the frozen memory-entry server 61ce632a carried (the v71
six-byte share/data-offset correction and the v74 named data-address mapping,
both touching only duct-tape/src/memory.c, which no credential-lineage patch
touches). Never builds adapters or the kernel library. Never installs.
Unsupported filesystems, policy and membership stay errors.
"""
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tools import build_sandbox_call12_v79_server as v79
from tools import build_csops_status_v59 as previous

MEMORY_ENTRY_PATCHES = [
    ROOT / 'native/patches/darlingserver-memory-entry-data-v71.patch',
    ROOT / 'native/patches/darlingserver-memory-entry-map-v74.patch',
]


def patches():
    return [*v79.patches(), *MEMORY_ENTRY_PATCHES]


if __name__ == '__main__':
    previous.patches = patches
    previous.main()
