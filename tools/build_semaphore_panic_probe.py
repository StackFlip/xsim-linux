#!/usr/bin/env python3
"""Build the owned semaphore probe against original Simulator libSystem."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess

ROOT = Path(__file__).resolve().parents[1]


def build(output):
    output = output.resolve()
    if not output.is_relative_to((ROOT / '.cache/large').resolve()):
        raise ValueError('Keep build artifacts under .cache/large')
    output.mkdir(parents=True, exist_ok=False)
    source = output / 'semaphore_panic_probe.c'
    shutil.copyfile(ROOT / 'native/semaphore_panic_probe.c', source)
    obj, program = output / 'probe.o', output / 'semaphore_panic_probe_sim'
    commands = []
    command = ['clang-19', '--target=x86_64-apple-ios26.5-simulator', '-ffreestanding',
               '-std=c11', '-O2', '-Wall', '-Wextra', '-Werror', '-fno-stack-protector',
               '-c', str(source), '-o', str(obj)]
    subprocess.run(command, check=True)
    commands.append(command)
    command = ['llvm-nm-19', '--undefined-only', '--just-symbol-name', str(obj)]
    symbols = subprocess.check_output(command, text=True).splitlines()
    commands.append(command)
    tbd = output / 'libSystem.tbd'
    tbd.write_text('--- !tapi-tbd\ntbd-version: 4\ntargets: [ x86_64-ios-simulator ]\n'
                   'install-name: /usr/lib/libSystem.B.dylib\nexports:\n'
                   '  - targets: [ x86_64-ios-simulator ]\n    symbols: [ ' + ', '.join(symbols) + ' ]\n...\n')
    command = ['ld64.lld', '-arch', 'x86_64', '-platform_version', 'ios-simulator',
               '26.5', '26.5', str(tbd), str(obj), '-o', str(program)]
    subprocess.run(command, check=True)
    commands.append(command)
    (output / 'manifest.json').write_text(json.dumps(dict(commands=commands,
        source_sha256=hashlib.sha256(source.read_bytes()).hexdigest(),
        executable_sha256=hashlib.sha256(program.read_bytes()).hexdigest()), indent=2) + '\n')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    build(parser.parse_args().output)
