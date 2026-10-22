#!/usr/bin/env python3
"""Build the platform-7 workloop lifecycle probe against the original runtime.

Usage: build_workloop_lifecycle_probe.py DESTINATION

The probe links through canonical libSystem names only. It embeds the UUIDs
of the runtime's original libsystem_c and libdispatch and checks them at
startup, so a run proves which Apple images served it. Writes the executable,
its link interface and a JSON build record into DESTINATION.
"""
import hashlib
import json
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from xsim.macho import MachO

RUNTIME = ROOT / ('.cache/large/runtime26-mount/root/Library/Developer/CoreSimulator/Profiles/Runtimes/'
                  'iOS 26.5.simruntime/Contents/Resources/RuntimeRoot')


def uuid_of(path):
    image = MachO(path.read_bytes())
    command = next(offset for kind, offset, _ in image.commands if kind == 0x1b)
    return image.data[command + 8:command + 24]


def build(destination):
    destination = Path(destination).resolve()
    destination.mkdir(parents=True, exist_ok=True)
    source = ROOT / 'native/workloop_lifecycle_probe.c'
    images = {name: RUNTIME / 'usr/lib/system' / name for name in ('libsystem_c.dylib', 'libdispatch.dylib')}
    libc, dispatch = uuid_of(images['libsystem_c.dylib']), uuid_of(images['libdispatch.dylib'])
    stem = 'workloop_lifecycle_probe_sim'
    obj, executable = destination / (stem + '.o'), destination / stem
    tbd = destination / (stem + '-link-interface.tbd')
    commands = [['clang-19', '--target=x86_64-apple-ios26.5-simulator', '-ffreestanding', '-std=c11', '-O2', '-Wall',
                 '-Wextra', '-Werror', '-fno-stack-protector', '-I', str(ROOT / 'native'),
                 '-DXSIM_APPLE_LIBC_UUID=' + ','.join(hex(x) for x in libc),
                 '-DXSIM_APPLE_DISPATCH_UUID=' + ','.join(hex(x) for x in dispatch),
                 '-c', str(source), '-o', str(obj)]]
    subprocess.run(commands[0], check=True)
    nm = ['llvm-nm-19', '--undefined-only', '--just-symbol-name', str(obj)]
    undefined = subprocess.check_output(nm, text=True).splitlines()
    tbd.write_text('--- !tapi-tbd\ntbd-version: 4\ntargets: [ x86_64-ios-simulator ]\ninstall-name: /usr/lib/libSystem.B.dylib\n'
                   'exports:\n  - targets: [ x86_64-ios-simulator ]\n    symbols: [ ' + ', '.join(undefined) + ' ]\n...\n')
    commands.append(['ld64.lld', '-arch', 'x86_64', '-platform_version', 'ios-simulator', '26.5', '26.5', str(tbd), str(obj),
                     '-o', str(executable)])
    subprocess.run(commands[1], check=True)
    report = {'executable': str(executable), 'sha256': hashlib.sha256(executable.read_bytes()).hexdigest(), 'platform': 7,
              'source_sha256': hashlib.sha256(source.read_bytes()).hexdigest(),
              'workloop_h_sha256': hashlib.sha256((ROOT / 'native/workloop.h').read_bytes()).hexdigest(),
              'apple_images': {name: {'path': str(path), 'sha256': hashlib.sha256(path.read_bytes()).hexdigest(),
                                      'uuid': uuid_of(path).hex()} for name, path in images.items()},
              'commands': commands, 'symbol_inventory_command': nm, 'undefined_symbols': undefined}
    (destination / (stem + '.json')).write_text(json.dumps(report, indent=2) + '\n')
    print(json.dumps(report, indent=2))
    return executable


if __name__ == '__main__':
    build(sys.argv[1])
