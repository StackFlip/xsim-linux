#!/usr/bin/env python3
"""Build genuine host and platform7 public WATCHPORTS probes."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import time
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tools.build_posix_spawn_probe import identity


def build(runtime, destination, source, name, app=False, role2=False):
    destination.mkdir(parents=True, exist_ok=False)
    source_copy = destination / source.name
    source_copy.write_bytes(source.read_bytes())
    headers = destination / 'headers'
    headers.mkdir()
    for header in (ROOT / 'native').glob('*.h'):
        (headers / header.name).write_bytes(header.read_bytes())
    libc_uuid, libc_sha = identity(runtime / 'usr/lib/system/libsystem_c.dylib')
    records = []
    outputs = {}

    def run(command):
        started = time.monotonic()
        result = subprocess.run(command, capture_output=True, text=True)
        records.append(dict(command=command, exit_code=result.returncode,
                            stdout=result.stdout, stderr=result.stderr,
                            elapsed_seconds=time.monotonic() - started))
        (destination / 'commands.json').write_text(json.dumps(records, indent=2) + '\n')
        if result.returncode:
            raise RuntimeError(result.stderr or result.stdout)
        return result.stdout

    for suffix, target, platform, version in (
            ('', 'x86_64-macos', 'macos', '11.0'),
            ('_sim', 'x86_64-ios-simulator', 'ios-simulator', '26.5')):
        stem = name + suffix
        obj = destination / (stem + '.o')
        triple = 'x86_64-apple-macos11.0' if not suffix else 'x86_64-apple-ios26.5-simulator'
        run(['clang-19', '--target=' + triple, '-ffreestanding', '-std=c11', '-O2',
             '-Wall', '-Wextra', '-Werror', '-fno-stack-protector',
             '-I' + str(headers),
             *(['-DXSIM_WATCH_APPTYPE=0x100'] if app else []),
             *(['-DXSIM_WATCH_ROLE=2', '-DXSIM_WATCH_COUNT=3'] if role2 else []),
             '-DXSIM_APPLE_LIBC_UUID=' + ','.join(hex(x) for x in libc_uuid),
             *(['-DXSIM_SIMULATOR'] if suffix else []),
             '-c', str(source_copy), '-o', str(obj)])
        symbols = run(['llvm-nm-19', '--undefined-only', '--just-symbol-name', str(obj)]).splitlines()
        if not suffix:
            symbols.append('dyld_stub_binder')
        tbd = destination / (stem + '.tbd')
        tbd.write_text('--- !tapi-tbd\ntbd-version: 4\ntargets: [ ' + target +
                       ' ]\ninstall-name: /usr/lib/libSystem.B.dylib\nexports:\n  - targets: [ ' +
                       target + ' ]\n    symbols: [ ' + ', '.join(symbols) + ' ]\n...\n')
        program = destination / stem
        run(['ld64.lld', '-arch', 'x86_64', '-platform_version', platform, version, version,
             str(tbd), str(obj), '-o', str(program)])
        outputs[stem] = hashlib.sha256(program.read_bytes()).hexdigest()
    manifest = dict(runtime_apple_files_modified=False, source=str(source.resolve()),
                    source_sha256=hashlib.sha256(source_copy.read_bytes()).hexdigest(),
                    headers={p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in headers.iterdir()},
                    apple_libc_sha256=libc_sha, apple_libc_uuid=libc_uuid.hex(), programs=outputs,
                    interfaces='Canonical public original spawn/fork/signal APIs; private actual watch-count diagnostic',
                    compiler=run(['clang-19', '--version']), linker=run(['ld64.lld', '--version']))
    (destination / 'manifest.json').write_text(json.dumps(manifest, indent=2) + '\n')
    print(json.dumps(manifest, indent=2))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--runtime-root', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--source', type=Path, default=ROOT / 'native/watchports_probe.c')
    parser.add_argument('--name', default='watchports_probe')
    parser.add_argument('--app', action='store_true')
    parser.add_argument('--role2', action='store_true')
    args = parser.parse_args()
    if not args.name.replace('_', '').replace('-', '').isalnum():
        parser.error('name must be a filename stem')
    build(args.runtime_root.resolve(), args.output.resolve(), args.source.resolve(), args.name, args.app, args.role2)
