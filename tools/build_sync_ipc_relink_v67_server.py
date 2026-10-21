#!/usr/bin/env python3
"""Build the v67 relinked special-reply attach server over the v65 server."""
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import tools.build_sync_ipc_bind_v65_server as v65
import tools.build_csops_status_v59 as previous
ROOT = Path(__file__).resolve().parents[1]

def patches():
    return [*v65.patches(), ROOT / 'native/patches/darlingserver-workloop-sync-ipc-relink-v67.patch']

if __name__ == '__main__':
    previous.patches = patches
    previous.main()
