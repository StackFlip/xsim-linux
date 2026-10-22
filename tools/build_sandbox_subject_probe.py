#!/usr/bin/env python3
"""Build only the subject diagnostic with a pinned accepted kernel and v75 adapter.

The native dependencies are used as authenticated binaries. No adapter, server,
anonymous VM source, or recovered test is compiled or executed by this builder.
"""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from xsim.macho import MachO

KERNEL_SHA = '87ed8754ce7402548c90cac6d1589232933b7642f1e8d4abbfe9ff138d37f2c2'
ADAPTER_SHA = '2ccc49f6431bff58fe68165274550091ed9bf08a491837ee7c5f8249e85ce307'


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def build(output, kernel, adapter):
    if sha(kernel) != KERNEL_SHA or sha(adapter) != ADAPTER_SHA:
        raise ValueError('the diagnostic requires the authenticated accepted kernel and v75 simulator adapter')
    output.mkdir(parents=True, exist_ok=False)
    source = ROOT / 'native/sandbox_subject_probe.c'
    frozen_source = output / source.name
    frozen_source.write_bytes(source.read_bytes())
    frozen_source.chmod(0o444)
    rpc_vm = MachO.open(kernel).symbols['_dserver_rpc_groups']
    commands = []

    def run(argv):
        started = time.monotonic()
        result = subprocess.run([str(x) for x in argv], capture_output=True, text=True, timeout=30)
        commands.append(dict(command=[str(x) for x in argv], exit_code=result.returncode,
                             stdout=result.stdout, stderr=result.stderr, elapsed_seconds=time.monotonic()-started))
        if result.returncode:
            (output / 'failed-build.json').write_text(json.dumps(commands, indent=2) + '\n')
            raise RuntimeError(result.stderr)
        return result.stdout

    obj = output / 'probe.o'
    program = output / 'sandbox_subject_probe_sim'
    run(['clang-19', '--target=x86_64-apple-ios26.5-simulator', '-ffreestanding', '-std=c11',
         '-O2', '-Wall', '-Wextra', '-Werror', '-fno-stack-protector',
         '-DXSIM_GROUPS_RPC_VM=' + str(rpc_vm) + 'ULL', '-c', frozen_source, '-o', obj])
    symbols = sorted(set(run(['llvm-nm-19', '--undefined-only', '--just-symbol-name', obj]).split()))
    tbd = output / 'system.tbd'
    tbd.write_text('--- !tapi-tbd\ntbd-version: 4\ntargets: [ x86_64-ios-simulator ]\n'
                   'install-name: /usr/lib/libSystem.B.dylib\nexports:\n'
                   '  - targets: [ x86_64-ios-simulator ]\n    symbols: [ ' + ', '.join(symbols) + ' ]\n...\n')
    run(['ld64.lld', '-arch', 'x86_64', '-platform_version', 'ios-simulator', '26.5', '26.5',
         tbd, obj, '-o', program])
    report = dict(source_sha256=sha(source), frozen_source_sha256=sha(frozen_source),
                  builder_sha256=sha(Path(__file__).resolve()), kernel=str(kernel), kernel_sha256=sha(kernel),
                  adapter=str(adapter), adapter_sha256=sha(adapter), groups_rpc_vm=rpc_vm,
                  executable=str(program), executable_sha256=sha(program), commands=commands,
                  compiled_native_dependencies=False, vfs_subject_qualified=False, call12_backend_qualified=False)
    (output / 'manifest.json').write_text(json.dumps(report, indent=2) + '\n')
    print(json.dumps(report, indent=2))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--kernel', type=Path, required=True)
    parser.add_argument('--adapter', type=Path, required=True)
    args = parser.parse_args()
    build(args.output.resolve(), args.kernel.resolve(), args.adapter.resolve())
