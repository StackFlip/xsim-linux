#!/usr/bin/env python3
"""Build the measured no-profile task-name policy and real target UID check."""
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import tools.build_csops_status_v59 as previous
import tools.prepare_native_server as server
ROOT = Path(__file__).resolve().parents[1]
original_patches = previous.patches

def patches():
    return [*original_patches(), ROOT / 'native/patches/darlingserver-task-name-policy-v61.patch']

if __name__ == '__main__':
    previous.patches = patches
    previous.main()
