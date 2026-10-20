#!/usr/bin/env python3
"""Build real Linux exec-witness lifecycle integration. Never installs."""
import argparse
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import tools.prepare_native_server as server
from tools.build_sandbox_v54_server import patches as v54_patches


def patches():
    return [*v54_patches(), ROOT / 'native/patches/darlingserver-exec-witness-v55.patch']


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source-root', type=Path, required=True)
    parser.add_argument('--build-dir', type=Path, required=True)
    parser.add_argument('--builder-image', default='xsim-native-builder:24.04')
    parser.add_argument('--jobs', type=int, default=6)
    parser.add_argument('--verify-only', action='store_true')
    args = parser.parse_args()
    header = ROOT / 'native/exec_witness.hpp'
    before = hashlib.sha256(header.read_bytes()).hexdigest()
    server.PATCHES = patches()
    manifest = server.prepare(args.source_root.resolve(), args.verify_only)
    if not args.verify_only:
        manifest = server.build(args.source_root.resolve(), args.build_dir.resolve(),
                                args.builder_image, args.jobs, manifest)
        if hashlib.sha256(header.read_bytes()).hexdigest() != before:
            raise RuntimeError('exec witness header changed while compiling')
        manifest['wrapper_headers_sha256']['exec_witness.hpp'] = before
        (args.build_dir / 'exec-witness-header.hpp').write_bytes(header.read_bytes())
        (args.build_dir / 'build-provenance.json').write_text(json.dumps(manifest, indent=2) + '\n')
    print(json.dumps({key: value for key, value in manifest.items()
                      if key != 'builder_packages'}, indent=2))


if __name__ == '__main__':
    main()
