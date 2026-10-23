#!/usr/bin/env python3
"""Build only the Sandbox subject diagnostic over qualified v77 inputs.

Use an authenticated isolated workspace and source root. Never installs.
The client protocol, adapters and kernel library are unchanged from v77.
"""
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tools import build_thread_credentials_v76_server as v77
from tools import build_csops_status_v59 as previous


def patches():
    return [*v77.patches(), ROOT / 'native/patches/darlingserver-sandbox-subject-v78.patch']


if __name__ == '__main__':
    previous.patches = patches
    previous.main()
