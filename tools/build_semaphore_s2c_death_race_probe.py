#!/usr/bin/env python3
"""Build the S2C interrupt-exchange death-race probe for the original Simulator libSystem."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / 'native/semaphore_s2c_death_race_probe.c'


def build(destination):
    destination.mkdir(parents=True, exist_ok=True)
    commands = []
    artifacts = {}
    stem = 'semaphore_s2c_death_race_probe_sim'
    obj = destination / (stem + '.o')
    command = ['clang-19', '--target=x86_64-apple-ios26.5-simulator', '-ffreestanding', '-std=c11', '-O2',
               '-Wall', '-Wextra', '-Werror', '-fno-stack-protector', '-c', str(SOURCE), '-o', str(obj)]
    subprocess.run(command, check=True)
    commands.append(command)
    symbols = subprocess.check_output(
        ['llvm-nm-19', '--undefined-only', '--just-symbol-name', str(obj)], text=True).splitlines()
    commands.append(['llvm-nm-19', '--undefined-only', '--just-symbol-name', str(obj)])
    symbols.append('dyld_stub_binder')
    tbd = destination / (stem + '.tbd')
    tbd.write_text('--- !tapi-tbd\ntbd-version: 4\ntargets: [ x86_64-ios-simulator ]\n'
                   'install-name: /usr/lib/libSystem.B.dylib\nexports:\n  - targets: [ x86_64-ios-simulator ]\n'
                   '    symbols: [ ' + ', '.join(symbols) + ' ]\n...\n')
    command = ['ld64.lld', '-arch', 'x86_64', '-platform_version', 'ios-simulator', '26.5', '26.5',
               str(tbd), str(obj), '-o', str(destination / stem)]
    subprocess.run(command, check=True)
    commands.append(command)
    artifacts[stem] = hashlib.sha256((destination / stem).read_bytes()).hexdigest()
    manifest = {'source_sha256': hashlib.sha256(SOURCE.read_bytes()).hexdigest(),
                'artifacts': artifacts, 'commands': commands,
                'interfaces': 'public fork/task_for_pid/mach_vm_allocate on an idle task, kill SIGKILL at '
                              'swept delays, mach_port_allocate liveness checks'}
    (destination / 'manifest.json').write_text(json.dumps(manifest, indent=2) + '\n')
    print(json.dumps(manifest))
    return manifest


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    build(parser.parse_args().output)
