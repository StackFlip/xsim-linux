#!/usr/bin/env python3
"""Replace only the simulator host-version initializer in a runtime overlay."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tools.patch_darling_kernel import set_platform


def build(runtime_root, destination, mounted_root, system_root):
    runtime_root = runtime_root.resolve()
    destination = destination.resolve()
    system_root = system_root.resolve()
    destination.mkdir(parents=True, exist_ok=True)
    original = runtime_root/'usr/lib/system/libsystem_sim_kernel.dylib'
    original_id = str(mounted_root/'usr/lib/system/libsystem_sim_kernel.dylib')
    exports = subprocess.run(['llvm-objdump-19', '--macho', '--arch=x86_64',
                             '--exports-trie', str(original)], capture_output=True,
                             text=True, check=True).stdout
    names = re.findall(r'^0x[0-9A-Fa-f]+\s+(\S+)', exports, re.M)
    if '___init_libsystem_sim_kernel' not in names:
        raise ValueError('expected the actual Simulator initializer export')
    # A text stub changes the dependency's load path, not the Apple dylib.
    # Reexporting its full library retains resolver and interposition behavior.
    stub = destination/'original-sim-kernel.tbd'
    stub.write_text('--- !tapi-tbd\ntbd-version: 4\ntargets: [ x86_64-macos ]\n'
                    f'install-name: {json.dumps(original_id)}\n'
                    'exports:\n  - targets: [ x86_64-macos ]\n'
                    f'    symbols: [ {", ".join(names)} ]\n...\n')
    obj = destination/'sim_kernel_init.o'
    subprocess.run(['clang-19', '--target=x86_64-apple-macos11.0', '-std=c11',
                    '-O2', '-ffreestanding', '-fPIC', '-Wall', '-Wextra', '-Werror',
                    '-fno-stack-protector', '-c', str(ROOT/'native/sim_kernel_init.c'),
                    '-o', str(obj)], check=True)
    library = destination/'libsystem_sim_kernel.dylib'
    subprocess.run(['ld64.lld', '-dylib', '-arch', 'x86_64', '-platform_version',
                    'macos', '11.0', '11.0', '-syslibroot', str(system_root),
                    '-L'+str(system_root/'usr/lib/system'),
                    '-L'+str(system_root/'usr/lib'), '-lsystem_kernel', '-ldyld',
                    '-reexport_library', str(stub), '-install_name',
                    '/usr/lib/system/libsystem_sim_kernel.dylib',
                    '-compatibility_version', '1.0', '-current_version', '1.0',
                    '-o', str(library), str(obj)], check=True)
    set_platform(library, 7)
    manifest = {
        'original': str(original), 'original_load_path': original_id,
        'original_sha256': hashlib.sha256(original.read_bytes()).hexdigest(),
        'bridge': str(library), 'bridge_sha256': hashlib.sha256(library.read_bytes()).hexdigest(),
        'initializer_override': '___init_libsystem_sim_kernel',
        'reexported_library': original_id, 'original_export_names': names,
        'validation': 'real mach_port_type(task_self, task_self) send-right query',
        'source_sha256': hashlib.sha256((ROOT/'native/sim_kernel_init.c').read_bytes()).hexdigest(),
        'claims_macos_version': False,
    }
    (destination/'manifest.json').write_text(json.dumps(manifest, indent=2)+'\n')
    print(json.dumps(manifest, indent=2))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('runtime_root', type=Path)
    parser.add_argument('--destination', type=Path, default=Path('.cache/native-sim-kernel'))
    parser.add_argument('--mounted-root', type=Path, required=True)
    parser.add_argument('--system-root', type=Path, default=Path('.cache/darling-root/usr/libexec/darling'))
    args = parser.parse_args()
    build(args.runtime_root, args.destination, args.mounted_root, args.system_root)
