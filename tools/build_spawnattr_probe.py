#!/usr/bin/env python3
"""Build the public spawnattr probe without installing or running it."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parents[1]


def build(output, host=False):
    output.mkdir(parents=True, exist_ok=True)
    source = ROOT/'native/spawnattr_probe.c'
    target = 'x86_64-apple-macos11' if host else 'x86_64-apple-ios14.0-simulator'
    tapi_target = 'x86_64-macos' if host else 'x86_64-ios-simulator'
    platform, version = ('macos', '11.0') if host else ('ios-simulator', '14.0')
    commands = [['clang-19', '--target='+target, *(['-DXSIM_SPAWNATTR_HOST'] if host else []), '-ffreestanding',
                 '-std=c11', '-O2', '-Wall', '-Wextra', '-Werror', '-fno-stack-protector',
                 '-c', str(source), '-o', str(output/'probe.o')]]
    subprocess.run(commands[0], check=True)
    symbols = subprocess.check_output(['llvm-nm-19', '--undefined-only', '--just-symbol-name',
                                       str(output/'probe.o')], text=True).splitlines()+['dyld_stub_binder']
    stub = output/'system.tbd'
    stub.write_text(f'--- !tapi-tbd\ntbd-version: 4\ntargets: [ {tapi_target} ]\n'
                    'install-name: /usr/lib/libSystem.B.dylib\nexports:\n'
                    f'  - targets: [ {tapi_target} ]\n'
                    '    symbols: [ '+', '.join(symbols)+' ]\n...\n')
    commands.append(['ld64.lld', '-arch', 'x86_64', '-platform_version', platform,
                     version, version, str(stub), str(output/'probe.o'), '-o', str(output/'probe')])
    subprocess.run(commands[-1], check=True)
    report = {'commands': commands, 'source_sha256': hashlib.sha256(source.read_bytes()).hexdigest(),
              'program_sha256': hashlib.sha256((output/'probe').read_bytes()).hexdigest(),
              'executed': False}
    (output/'manifest.json').write_text(json.dumps(report, indent=2)+'\n')
    print(json.dumps(report, indent=2))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--host', action='store_true')
    args = parser.parse_args()
    build(args.output, args.host)
