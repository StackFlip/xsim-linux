#!/usr/bin/env python3
"""Build the platform-7 fork credential registration contract probe.

Only the probe is compiled. It links against a generated libSystem stub, so at
run time every call resolves through the simulator's original libraries. The
probe and the shared header are frozen beside the executable with hashes.
"""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import time

ROOT = Path(__file__).resolve().parents[1]


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def build(output):
    output.mkdir(parents=True, exist_ok=False)
    frozen = {}
    for name in ('credential_fork_contract_probe.c', 'xsim-credentials.h'):
        source = ROOT / 'native' / name
        copy = output / name
        copy.write_bytes(source.read_bytes())
        copy.chmod(0o444)
        frozen[name] = dict(source_sha256=sha(source), frozen_sha256=sha(copy))
    commands = []

    def run(argv):
        started = time.monotonic()
        result = subprocess.run([str(x) for x in argv], capture_output=True, text=True, timeout=60)
        commands.append(dict(command=[str(x) for x in argv], exit_code=result.returncode,
                             stdout=result.stdout, stderr=result.stderr,
                             elapsed_seconds=time.monotonic() - started))
        if result.returncode:
            (output / 'failed-build.json').write_text(json.dumps(commands, indent=2) + '\n')
            raise RuntimeError(result.stderr)
        return result.stdout

    obj = output / 'probe.o'
    program = output / 'credential_fork_contract_probe_sim'
    run(['clang-19', '--target=x86_64-apple-ios26.5-simulator', '-ffreestanding', '-std=c11',
         '-O2', '-Wall', '-Wextra', '-Werror', '-fno-stack-protector', '-I', output,
         '-c', output / 'credential_fork_contract_probe.c', '-o', obj])
    symbols = sorted(set(run(['llvm-nm-19', '--undefined-only', '--just-symbol-name', obj]).split()))
    tbd = output / 'system.tbd'
    tbd.write_text('--- !tapi-tbd\ntbd-version: 4\ntargets: [ x86_64-ios-simulator ]\n'
                   'install-name: /usr/lib/libSystem.B.dylib\nexports:\n'
                   '  - targets: [ x86_64-ios-simulator ]\n    symbols: [ ' + ', '.join(symbols) + ' ]\n...\n')
    run(['ld64.lld', '-arch', 'x86_64', '-platform_version', 'ios-simulator', '26.5', '26.5',
         tbd, obj, '-o', program])
    report = dict(frozen=frozen, builder_sha256=sha(Path(__file__).resolve()), imports=symbols,
                  executable=str(program), executable_sha256=sha(program), commands=commands,
                  compiled_native_dependencies=False)
    (output / 'manifest.json').write_text(json.dumps(report, indent=2) + '\n')
    print(json.dumps(report, indent=2))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    build(parser.parse_args().output.resolve())
