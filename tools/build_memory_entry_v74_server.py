#!/usr/bin/env python3
"""Build the memory-entry page/data-address backend over the accepted power server."""
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import tools.build_memory_entry_data_v71_server as v71
import tools.build_csops_status_v59 as previous


def patches():
    return [*v71.patches(), ROOT / 'native/patches/darlingserver-memory-entry-map-v74.patch']


if __name__ == '__main__':
    previous.patches = patches
    previous.main()
