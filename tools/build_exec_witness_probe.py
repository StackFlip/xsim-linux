#!/usr/bin/env python3
"""Build a diagnostic with checked local entries in the frozen owned kernel."""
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
from tools.run_simulator_bootstrap import verify_snapshot


def build(snapshot, destination):
    snapshot, destination = snapshot.resolve(), destination.resolve()
    manifest = verify_snapshot(snapshot)
    library = snapshot / 'provider/libsystem_kernel.dylib'
    digest = hashlib.sha256(library.read_bytes()).hexdigest()
    if digest != manifest['production_sha256']['libsystem_kernel.dylib']:
        raise ValueError('owned kernel does not match frozen production identity')
    image = MachO.open(library)
    anchor = image.symbols['___linux_syscall']
    source = ROOT / 'native/exec_witness_probe.c'
    destination.mkdir(parents=True, exist_ok=False)
    copied = destination / 'exec_witness_probe.c'
    copied.write_bytes(source.read_bytes())
    uuid_command = next(at for kind, at, _ in image.commands if kind == 0x1b)
    uuid = image.data[uuid_command+8:uuid_command+24]
    flags = ['-DXSIM_RPC_ANCHOR_VM=' + str(anchor) + 'ULL',
             '-DXSIM_RPC_KERNEL_UUID=' + ','.join(hex(byte) for byte in uuid)]
    entries = {}
    for name, symbol in [('CHECKIN', '_dserver_rpc_checkin'), ('CHECKOUT', '_dserver_rpc_checkout')]:
        address = image.symbols[symbol]
        offset = image.file_offset(address)
        guard = image.data[offset:offset+16]
        if len(guard) != 16:
            raise ValueError('local RPC entry is not backed by sixteen bytes')
        delta = address - anchor
        flags += ['-DXSIM_RPC_' + name + '_DELTA=' + str(delta) + 'LL',
                  '-DXSIM_RPC_' + name + '_BYTES=' + ','.join(hex(byte) for byte in guard)]
        entries[symbol] = dict(address=address, file_offset=offset, delta=delta, bytes=guard.hex())
    records = []

    def run(command):
        began = time.monotonic()
        result = subprocess.run(command, capture_output=True, text=True)
        records.append(dict(command=command, exit_code=result.returncode,
                            stdout=result.stdout, stderr=result.stderr,
                            elapsed_seconds=time.monotonic()-began))
        (destination / 'build.json').write_text(json.dumps(records, indent=2) + '\n')
        if result.returncode:
            raise RuntimeError(result.stderr)
        return result.stdout

    obj = destination / 'exec_witness_probe_sim.o'
    run(['clang-19', '--target=x86_64-apple-ios26.5-simulator', '-ffreestanding',
         '-std=c11', '-O2', '-Wall', '-Wextra', '-Werror', '-fno-stack-protector',
         *flags, '-c', str(copied), '-o', str(obj)])
    undefined = run(['llvm-nm-19', '--undefined-only', '--just-symbol-name', str(obj)]).splitlines()
    interface = destination / 'exec_witness_probe_sim-system.tbd'
    interface.write_text('--- !tapi-tbd\ntbd-version: 4\ntargets: [ x86_64-ios-simulator ]\n'
                         'install-name: /usr/lib/libSystem.B.dylib\nexports:\n'
                         '  - targets: [ x86_64-ios-simulator ]\n    symbols: [ ' +
                         ', '.join(undefined) + ' ]\n...\n')
    executable = destination / 'exec_witness_probe_sim'
    run(['ld64.lld', '-arch', 'x86_64', '-platform_version', 'ios-simulator', '26.5',
         '26.5', str(interface), str(obj), '-o', str(executable)])
    report = dict(provider_snapshot_sha256=hashlib.sha256((snapshot/'snapshot.json').read_bytes()).hexdigest(),
                  owned_kernel_sha256=digest, exported_anchor='___linux_syscall', anchor_address=anchor,
                  owned_kernel_uuid=uuid.hex(),
                  local_rpc_entries=entries, entry_guards_required_before_calls=True,
                  source_sha256=hashlib.sha256(copied.read_bytes()).hexdigest(),
                  executable_sha256=hashlib.sha256(executable.read_bytes()).hexdigest(),
                  original_apple_files_modified=False, new_exports=False)
    (destination / 'probe.json').write_text(json.dumps(report, indent=2) + '\n')
    print(json.dumps(report, indent=2))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--provider-snapshot', type=Path, required=True)
    parser.add_argument('--destination', type=Path, required=True)
    args = parser.parse_args()
    build(args.provider_snapshot, args.destination)
