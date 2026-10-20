#!/usr/bin/env python3
"""Prepare startup-commit ABI, then build server with final static loader pin. Never installs."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import tools.prepare_native_server as server
from tools.build_exec_witness_v55_server import patches as v55_patches


def patches():
    return [*v55_patches(), ROOT / 'native/patches/darlingserver-startup-binding-v57.patch']


def hashes(directory):
    return {name: hashlib.sha256((directory / name).read_bytes()).hexdigest() for name in (
        'server/include/darlingserver/rpc.h', 'server/internal-include/darlingserver/rpc.internal.h', 'server/src/rpc.c')}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source-root', type=Path, required=True)
    parser.add_argument('--protocol-dir', type=Path, required=True)
    parser.add_argument('--build-dir', type=Path)
    parser.add_argument('--loader', type=Path)
    parser.add_argument('--builder-image', default='xsim-native-builder:24.04')
    parser.add_argument('--jobs', type=int, default=6)
    args = parser.parse_args()
    for path in (args.source_root, args.protocol_dir, args.build_dir, args.loader):
        if path and not path.resolve().is_relative_to((ROOT / '.cache/large').resolve()):
            raise ValueError('Sources and artifacts must stay under .cache/large')
    server.PATCHES = patches()
    manifest = server.prepare(args.source_root.resolve())
    protocol = args.protocol_dir
    if not (protocol / 'protocol.json').exists():
        if protocol.exists():
            raise ValueError('Use a new protocol directory')
        command = [sys.executable, str(args.source_root / 'darlingserver/scripts/generate-rpc-wrappers.py'),
                   str(protocol / 'server/include/darlingserver/rpc.h'),
                   str(protocol / 'server/internal-include/darlingserver/rpc.internal.h'),
                   str(protocol / 'server/src/rpc.c'), '"../include/darlingserver/rpc.h"']
        subprocess.run(command, check=True)
        (protocol / 'include').mkdir()
        shutil.copyfile(ROOT / '.cache/large/native-exec-witness-v55-server-build-r2/include/darling-config.h',
                        protocol / 'include/darling-config.h')
        (protocol / 'protocol.json').write_text(json.dumps({'command': command, 'sha256': hashes(protocol)}, indent=2) + '\n')
    recorded = json.loads((protocol / 'protocol.json').read_text())
    if hashes(protocol) != recorded['sha256']:
        raise ValueError('Protocol inputs changed')
    if bool(args.build_dir) != bool(args.loader):
        raise ValueError('Build needs both --build-dir and --loader')
    if args.loader:
        header_names = ['exec_witness.hpp', 'startup_binding.hpp', 'loader_sha256.hpp']
        before = {name: hashlib.sha256((ROOT / 'native' / name).read_bytes()).hexdigest() for name in header_names}
        pin = hashlib.sha256(args.loader.read_bytes()).hexdigest()
        manifest = server.build(args.source_root.resolve(), args.build_dir.resolve(), args.builder_image,
                                args.jobs, manifest, startup_loader_sha256=pin)
        if hashes(args.build_dir) != recorded['sha256']:
            raise RuntimeError('Server regenerated a different RPC ABI than the pinned loader inputs')
        after = {name: hashlib.sha256((ROOT / 'native' / name).read_bytes()).hexdigest() for name in header_names}
        if before != after:
            raise RuntimeError('Startup helper changed during build')
        manifest.update(startup_loader_sha256=pin, startup_headers_sha256=before, startup_protocol_sha256=recorded['sha256'])
        (args.build_dir / 'build-provenance.json').write_text(json.dumps(manifest, indent=2) + '\n')
    print(json.dumps({k:v for k,v in manifest.items() if k != 'builder_packages'}, indent=2))


if __name__ == '__main__':
    main()
