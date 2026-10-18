#!/usr/bin/env python3
"""Rebuild the accepted v45 darlingserver plus only the fileport backend patch.

The accepted v45 server (ELF d3ab2acf) is v44's 27 recorded patches plus the
AF_UNIX /v alias patch; the auxiliary signal-knote patch stays excluded. This
adds `darlingserver-fileport-v46.patch` last, which appends one RPC after
watchports, so every existing call number is unchanged. Never installs.
"""
import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import tools.prepare_native_server as server
from tools.build_afunix_v45_server import patches as v45_patches

FILEPORT_PATCH = ROOT / "native/patches/darlingserver-fileport-v46.patch"


def patches():
    return [*v45_patches(), FILEPORT_PATCH]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-root", type=Path, required=True)
    parser.add_argument("--build-dir", type=Path, required=True)
    parser.add_argument("--builder-image", default="xsim-native-builder:24.04")
    parser.add_argument("--jobs", type=int, default=6)
    parser.add_argument("--verify-only", action="store_true")
    args = parser.parse_args()
    server.PATCHES = patches()
    manifest = server.prepare(args.source_root.resolve(), args.verify_only)
    if not args.verify_only:
        manifest = server.build(args.source_root.resolve(), args.build_dir.resolve(),
                                args.builder_image, args.jobs, manifest)
    print(json.dumps({key: value for key, value in manifest.items() if key != "builder_packages"}, indent=2))


if __name__ == "__main__":
    main()
