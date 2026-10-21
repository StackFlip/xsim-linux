#!/usr/bin/env python3
"""Build the original IOKit system-power registration probe for the iOS 26.5 Simulator runtime."""
import argparse
import hashlib
import json
from pathlib import Path
import struct
import subprocess

from build_apple_surface_probe import RUNTIME, uuid_x86_64

ROOT = Path(__file__).resolve().parents[1]
SOURCES = [ROOT / 'native/systemwake_power_probe.c', ROOT / 'native/display/bootstrap_legacy.c']
HEADERS = [ROOT / 'native/display/bootstrap_legacy.h']
IOKIT = RUNTIME / 'System/Library/Frameworks/IOKit.framework/Versions/A/IOKit'
SYSTEMWAKE = RUNTIME / 'System/Library/PrivateFrameworks/SystemWake.framework/SystemWake'
IOKIT_SHA256 = '4cac30afd2948d5841b41dee2fc4d9cda63b670efaaee20e98dfc5f2eba9081f'
IOKIT_UUID = '1bf481cdb4ff359bbeeee9ec17c6ef3c'
SYSTEMWAKE_SHA256 = '10d3b401b22a09a4d301df0de3c94c9a28dfe5009d89a89e2300f20858f6de98'
# VM address -> first bytes in the original Intel slice; the probe checks the same bytes in memory.
IOKIT_CODE = {0xb025: '554889e54157415641554154534883ec184889cb4989d448',
              0x6dad6: '554889e5415741564154534881ec300200004889d34989f7'}


def intel_slice(data):
    if data[:4] != b'\xca\xfe\xba\xbe':
        return data
    for index in range(struct.unpack_from('>I', data, 4)[0]):
        cpu, _, offset, size, _ = struct.unpack_from('>5I', data, 8 + index * 20)
        if cpu == 0x01000007:
            return data[offset:offset + size]
    raise ValueError('no Intel slice')


def text_bytes(path, vm, count):
    data = intel_slice(path.read_bytes())
    cursor = 32
    for _ in range(struct.unpack_from('<I', data, 16)[0]):
        command, length = struct.unpack_from('<2I', data, cursor)
        if command == 0x19:
            vmaddr, vmsize, fileoff = struct.unpack_from('<3Q', data, cursor + 24)
            if vmaddr <= vm < vmaddr + vmsize:
                return data[fileoff + vm - vmaddr:fileoff + vm - vmaddr + count]
        cursor += length
    raise ValueError('address outside every segment')


def tbd(path, install, symbols):
    target = 'x86_64-ios-simulator'
    path.write_text('--- !tapi-tbd\ntbd-version: 4\ntargets: [ ' + target + ' ]\ninstall-name: \'' + install +
                    '\'\nexports:\n  - targets: [ ' + target + ' ]\n    symbols: [ ' + ', '.join(sorted(symbols)) + ' ]\n...\n')


def build(destination):
    sha = lambda path: hashlib.sha256(path.read_bytes()).hexdigest()
    if sha(IOKIT) != IOKIT_SHA256 or uuid_x86_64(IOKIT) != IOKIT_UUID:
        raise ValueError('unexpected original IOKit')
    for vm, expected in IOKIT_CODE.items():
        if text_bytes(IOKIT, vm, len(expected) // 2).hex() != expected:
            raise ValueError('original IOKit code differs at %#x' % vm)
    destination.mkdir(parents=True, exist_ok=True)
    commands, objects, undefined, defined = [], [], set(), set()
    for source in SOURCES:
        obj = destination / (source.stem + '_sim.o')
        command = ['clang-19', '--target=x86_64-apple-ios26.5-simulator', '-ffreestanding', '-std=c11', '-O2', '-Wall', '-Wextra',
                   '-Werror', '-fno-stack-protector', '-I', str(ROOT / 'native'), '-c', str(source), '-o', str(obj)]
        subprocess.run(command, check=True); commands.append(command); objects.append(obj)
        for option, names in (('--undefined-only', undefined), ('--defined-only', defined)):
            inventory = ['llvm-nm-19', option, '--just-symbol-name', str(obj)]
            names.update(subprocess.check_output(inventory, text=True).split()); commands.append(inventory)
    undefined -= defined
    iokit_symbols = {name for name in undefined if name.startswith('_IO')}
    system_symbols = undefined - iokit_symbols
    tbd(destination / 'IOKit.tbd', '/System/Library/Frameworks/IOKit.framework/Versions/A/IOKit', iokit_symbols)
    tbd(destination / 'libSystem.tbd', '/usr/lib/libSystem.B.dylib', system_symbols)
    program = destination / 'systemwake_power_probe_sim'
    command = ['ld64.lld', '-arch', 'x86_64', '-platform_version', 'ios-simulator', '26.5', '26.5', '-o', str(program),
               *map(str, objects), str(destination / 'libSystem.tbd'), str(destination / 'IOKit.tbd')]
    subprocess.run(command, check=True); commands.append(command)
    manifest = {'sources': {str(path.relative_to(ROOT)): sha(path) for path in SOURCES + HEADERS},
                'artifact': {'path': str(program), 'sha256': sha(program)},
                'original_images': {'IOKit': {'path': str(IOKIT), 'sha256': IOKIT_SHA256, 'intel_uuid': IOKIT_UUID,
                                              'checked_code': {hex(vm): code for vm, code in IOKIT_CODE.items()}},
                                    'SystemWake': {'path': str(SYSTEMWAKE), 'sha256': sha(SYSTEMWAKE)}},
                'imports': {'IOKit': sorted(iokit_symbols), 'libSystem': sorted(system_symbols)},
                'commands': commands}
    if manifest['original_images']['SystemWake']['sha256'] != SYSTEMWAKE_SHA256:
        raise ValueError('unexpected original SystemWake')
    (destination / 'manifest.json').write_text(json.dumps(manifest, indent=2) + '\n')
    print(json.dumps(manifest, indent=2))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    build(parser.parse_args().output.resolve())
