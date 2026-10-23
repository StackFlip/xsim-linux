#!/usr/bin/env python3
"""Build the narrow call-12 server from an authenticated isolated v78 tree.

Never builds adapters, the kernel library or the default native target.
Never installs. Unsupported filesystems, policy and membership stay errors.
"""
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tools import build_sandbox_subject_v78_server as v78
from tools import build_csops_status_v59 as previous


def patches():
    return [*v78.patches(), ROOT / "native/patches/darlingserver-sandbox-call12-v79.patch"]


if __name__ == "__main__":
    previous.patches = patches
    previous.main()
