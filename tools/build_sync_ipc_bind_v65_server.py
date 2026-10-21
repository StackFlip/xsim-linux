#!/usr/bin/env python3
"""Build the v65 named-BIND-check and donor query server over the v64 server."""
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import tools.build_sync_ipc_unbound_v64_server as v64
import tools.build_csops_status_v59 as previous
ROOT = Path(__file__).resolve().parents[1]

def patches():
    return [*v64.patches(), ROOT / 'native/patches/darlingserver-workloop-sync-ipc-bind-v65.patch']

if __name__ == '__main__':
    previous.patches = patches
    previous.main()
