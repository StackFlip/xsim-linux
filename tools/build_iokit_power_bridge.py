#!/usr/bin/env python3
"""Build the Linux host power bridge (native/iokit_power_bridge.c) and record its inputs.

The bridge runs on the host, not in a container, and links the host's
libsystemd for sd-bus.
"""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parents[1]
SOURCES = [ROOT / 'native/iokit_power_bridge.c', ROOT / 'native/iokit_power_bridge.h']


def build(destination):
    sha = lambda path: hashlib.sha256(Path(path).read_bytes()).hexdigest()
    destination.mkdir(parents=True, exist_ok=True)
    program = destination / 'iokit_power_bridge'
    command = ['cc', '-std=c11', '-O2', '-Wall', '-Wextra', '-Werror', '-I', str(ROOT / 'native'), str(SOURCES[0]),
               '-lsystemd', '-o', str(program)]
    subprocess.run(command, check=True)
    libraries = subprocess.check_output(['ldd', str(program)], text=True)
    libsystemd = next(line.split('=>')[1].split()[0] for line in libraries.splitlines() if 'libsystemd.so' in line)
    manifest = {'sources': {str(path.relative_to(ROOT)): sha(path) for path in SOURCES},
                'artifact': {'path': str(program), 'sha256': sha(program)},
                'compiler': subprocess.check_output(['cc', '--version'], text=True).splitlines()[0],
                'libsystemd': {'path': str(Path(libsystemd).resolve()), 'sha256': sha(Path(libsystemd).resolve()),
                               'version': subprocess.check_output(['pkg-config', '--modversion', 'libsystemd'], text=True).strip()},
                'ldd': libraries.splitlines(), 'command': command}
    (destination / 'manifest.json').write_text(json.dumps(manifest, indent=2) + '\n')
    print(json.dumps(manifest, indent=2))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    build(parser.parse_args().output.resolve())
