#!/usr/bin/env python3
"""Rebuild the accepted v44 darlingserver plus only the AF_UNIX /v alias patch.

The accepted v44 server (ELF 16698759) was built from the first 27 recorded
patches. The later auxiliary signal-knote patch is not part of that
production server, so it stays excluded. This tool never installs anything.
"""
import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import tools.prepare_native_server as server

ALIAS_PATCH = ROOT / "native/patches/darlingserver-afunix-prefix-alias-v45.patch"
EXCLUDED = {"darlingserver-signal-knote.patch"}


def patches():
    selected = [patch for patch in server.PATCHES if patch.name not in EXCLUDED]
    return [*selected, ALIAS_PATCH]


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
