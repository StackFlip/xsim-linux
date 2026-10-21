#!/usr/bin/env python3
"""Build the measured unbound sync-IPC attachment over the v61 server."""
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import tools.build_task_name_policy_v61 as v61
import tools.build_csops_status_v59 as previous
ROOT = Path(__file__).resolve().parents[1]

def patches():
    return [*v61.patches(), ROOT / 'native/patches/darlingserver-workloop-sync-ipc-unbound-v64.patch']

if __name__ == '__main__':
    previous.patches = patches
    previous.main()
