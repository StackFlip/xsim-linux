#!/usr/bin/env python3
"""Build the original-IOKit power lifecycle probe for the iOS 26.5 Simulator runtime.

Checks the original IOKit's SHA-256, UUID and IORegisterForSystemPower bytes
like the frozen registration probe, then links against build-only TAPI stubs.
No IOKit code is replaced.
"""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess

from build_systemwake_power_probe import IOKIT, IOKIT_CODE, IOKIT_SHA256, IOKIT_UUID, SYSTEMWAKE, SYSTEMWAKE_SHA256, tbd, text_bytes
from build_apple_surface_probe import uuid_x86_64

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / 'native/iokit_power_lifecycle_probe.c'


def build(destination):
    sha = lambda path: hashlib.sha256(path.read_bytes()).hexdigest()
    if sha(IOKIT) != IOKIT_SHA256 or uuid_x86_64(IOKIT) != IOKIT_UUID:
        raise ValueError('unexpected original IOKit')
    if text_bytes(IOKIT, 0xb025, 24).hex() != IOKIT_CODE[0xb025]:
        raise ValueError('original IOKit code differs at 0xb025')
    if sha(SYSTEMWAKE) != SYSTEMWAKE_SHA256:
        raise ValueError('unexpected original SystemWake')
    destination.mkdir(parents=True, exist_ok=True)
    obj = destination / 'iokit_power_lifecycle_probe_sim.o'
    commands = [['clang-19', '--target=x86_64-apple-ios26.5-simulator', '-ffreestanding', '-std=c11', '-O2', '-Wall',
                 '-Wextra', '-Werror', '-fno-stack-protector', '-c', str(SOURCE), '-o', str(obj)]]
    subprocess.run(commands[-1], check=True)
    inventory = ['llvm-nm-19', '--undefined-only', '--just-symbol-name', str(obj)]
    commands.append(inventory)
    undefined = set(subprocess.check_output(inventory, text=True).split())
    iokit_symbols = {name for name in undefined if name.startswith('_IO')}
    system_symbols = undefined - iokit_symbols
    tbd(destination / 'IOKit.tbd', '/System/Library/Frameworks/IOKit.framework/Versions/A/IOKit', iokit_symbols)
    tbd(destination / 'libSystem.tbd', '/usr/lib/libSystem.B.dylib', system_symbols)
    program = destination / 'iokit_power_lifecycle_probe_sim'
    commands.append(['ld64.lld', '-arch', 'x86_64', '-platform_version', 'ios-simulator', '26.5', '26.5', '-o', str(program),
                     str(obj), str(destination / 'libSystem.tbd'), str(destination / 'IOKit.tbd')])
    subprocess.run(commands[-1], check=True)
    manifest = {'sources': {str(SOURCE.relative_to(ROOT)): sha(SOURCE)},
                'artifact': {'path': str(program), 'sha256': sha(program)},
                'original_images': {'IOKit': {'path': str(IOKIT), 'sha256': IOKIT_SHA256, 'intel_uuid': IOKIT_UUID},
                                    'SystemWake': {'path': str(SYSTEMWAKE), 'sha256': SYSTEMWAKE_SHA256}},
                'imports': {'IOKit': sorted(iokit_symbols), 'libSystem': sorted(system_symbols)},
                'commands': commands}
    (destination / 'manifest.json').write_text(json.dumps(manifest, indent=2) + '\n')
    print(json.dumps(manifest, indent=2))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    build(parser.parse_args().output.resolve())
