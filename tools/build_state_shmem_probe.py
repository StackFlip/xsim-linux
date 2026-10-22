#!/usr/bin/env python3
"""Build the QuartzCore display-state Shmem probe for the Simulator and host closures.

The probe only calls public Mach APIs with original QuartzCore's tuples; it
replaces no Apple code. Outputs go to a new directory under .cache/large.
"""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tools.build_simulator_workqueue_probe import build_simple


def build(output):
    if not output.is_relative_to((ROOT / '.cache/large').resolve()):
        raise ValueError('Keep probe artifacts under .cache/large')
    output.mkdir(parents=True, exist_ok=False)
    source = ROOT / 'native/state_shmem_probe.c'
    frozen = output / source.name
    frozen.write_bytes(source.read_bytes())
    sim = build_simple(frozen, output, 'state_shmem_probe_sim')
    obj = output / 'state_shmem_probe_host.o'
    subprocess.run(['clang-19', '--target=x86_64-apple-macos11', '-ffreestanding', '-std=c11', '-O2', '-Wall',
                    '-Wextra', '-Werror', '-fno-stack-protector', '-c', str(frozen), '-o', str(obj)], check=True)
    symbols = subprocess.check_output(['llvm-nm-19', '--undefined-only', '--just-symbol-name', str(obj)],
                                      text=True).splitlines()
    symbols.append('dyld_stub_binder')
    tbd = output / 'host-libSystem.tbd'
    tbd.write_text('--- !tapi-tbd\ntbd-version: 4\ntargets: [ x86_64-macos ]\ninstall-name: /usr/lib/libSystem.B.dylib\n'
                   'exports:\n  - targets: [ x86_64-macos ]\n    symbols: [ ' + ', '.join(symbols) + ' ]\n...\n')
    host = output / 'state_shmem_probe_host'
    subprocess.run(['ld64.lld', '-arch', 'x86_64', '-platform_version', 'macos', '11', '11', str(tbd), str(obj),
                    '-o', str(host)], check=True)
    report = {'source_sha256': hashlib.sha256(frozen.read_bytes()).hexdigest(),
              'artifacts': {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in (sim, host)},
              'component_only': True}
    (output / 'manifest.json').write_text(json.dumps(report, indent=2) + '\n')
    print(json.dumps(report, indent=2))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    build(parser.parse_args().output.resolve())
