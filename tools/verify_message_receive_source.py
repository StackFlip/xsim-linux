#!/usr/bin/env python3
"""Verify dormant receive ownership with standalone host sockets, never Darling."""
import argparse
import hashlib
import json
import pathlib
import re
import shlex
import subprocess
import time

ROOT = pathlib.Path(__file__).resolve().parents[1]
BASE = ROOT / '.cache/large/native-task-special-v27-sources/darlingserver'
BUILD = ROOT / '.cache/large/native-task-special-v27-server-build'
PATCH = ROOT / 'native/patches/darlingserver-message-receive-ownership.patch'
PINS = {
    'src/message.cpp': '592261404526418646c526f18aa7479f25f3f30d4fefa71068d6c1b1d9567078',
    'internal-include/darlingserver/message.hpp': 'b6b825bb34a67c38e95113a88f6a072c431d623eced068f70cae4a7957ca610e',
}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--output', required=True)
    args = parser.parse_args()
    out = pathlib.Path(args.output).resolve()
    if not out.is_relative_to((ROOT / '.cache/large').resolve()):
        raise SystemExit('Output must be under .cache/large')
    out.mkdir(exist_ok=False)
    source = out / 'source'
    records = []

    def run(command, expected=0):
        start = time.monotonic()
        result = subprocess.run(command, capture_output=True, text=True, timeout=60)
        records.append(dict(command=list(map(str, command)), exit_code=result.returncode,
                            stdout=result.stdout, stderr=result.stderr,
                            elapsed_seconds=time.monotonic() - start))
        (out / 'commands.json').write_text(json.dumps(records, indent=2) + '\n')
        if result.returncode != expected:
            raise RuntimeError(result.stderr or result.stdout or str(result.returncode))

    for relative, expected in PINS.items():
        data = (BASE / relative).read_bytes()
        if hashlib.sha256(data).hexdigest() != expected:
            raise RuntimeError('Source hash mismatch: ' + relative)
        target = source / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
    run(['patch', '--batch', '--fuzz=0', '-p1', '-d', str(source), '-i', str(PATCH)])
    ninja = (BUILD / 'build.ninja').read_text()
    block = next(b for b in ninja.split('\n\n') if b.startswith('build ') and 'src/message.cpp.o:' in b.splitlines()[0])
    flags = []
    for tag in ('DEFINES', 'FLAGS', 'INCLUDES'):
        flags += shlex.split(re.search(r'^  ' + tag + r' = (.*)$', block, re.M).group(1))
    for i, flag in enumerate(flags):
        for old, new in {'/build': str(BUILD), '/sources': str(BASE.parent), '/workspace': str(ROOT)}.items():
            flag = flag.replace(old, new)
        flags[i] = flag
    common = ['-I' + str(source / 'internal-include'), *flags]
    run(['clang++-19', '--version'])
    for unit in ('message', 'received-rights'):
        run(['clang++-19', *common, '-MMD', '-MF', str(out / (unit + '.d')),
             '-c', str(source / ('src/' + unit + '.cpp')), '-o', str(out / (unit + '.o'))])
        run(['clang++-19', *common, '-E', str(source / ('src/' + unit + '.cpp')),
             '-o', str(out / (unit + '.i'))])
    run(['clang++-19', *common, '-Wall', '-Wextra', '-Wno-sign-compare',
         '-fsanitize=undefined', '-fno-sanitize-recover=all',
         str(source / 'src/message.cpp'), str(source / 'src/received-rights.cpp'),
         str(ROOT / 'native/message_receive_probe.cpp'), '-Wl,--wrap=recvmmsg',
         '-Wl,--wrap=close', '-Wl,--wrap=malloc', '-o', str(out / 'probe')])
    run([str(out / 'probe')])
    # External/synthetic callers cannot invoke the ownership-minting method.
    negative = out / 'private-owner.cpp'
    negative.write_text('#include <darlingserver/received-rights.hpp>\n'
                        'void bad(){DarlingServer::ReceivedRights r;r.adoptKernelResult(nullptr,0,0);}\n')
    run(['clang++-19', *common, '-fsyntax-only', str(negative)], expected=1)
    if "private member" not in records[-1]['stderr']:
        raise RuntimeError('Negative compilation did not reject private ownership API')
    dependencies = {}
    for depfile in out.glob('*.d'):
        for name in shlex.split(depfile.read_text().replace('\\\n', ' '))[1:]:
            dependencies[name] = hashlib.sha256(pathlib.Path(name).read_bytes()).hexdigest()
    (out / 'dependencies.json').write_text(json.dumps(dependencies, indent=2) + '\n')
    (out / 'verification.json').write_text(json.dumps(dict(
        passed=True, source_only=True, host_socket_fixture=True,
        runtime_apple_files_modified=False, original_apple_executed=False,
        darling_executed=False, provider_linked=False, root_activated=False,
        source_pins=PINS, patch_sha256=hashlib.sha256(PATCH.read_bytes()).hexdigest(),
        fixture_sha256=hashlib.sha256((ROOT / 'native/message_receive_probe.cpp').read_bytes()).hexdigest(),
        verifier_sha256=hashlib.sha256(pathlib.Path(__file__).read_bytes()).hexdigest(),
    ), indent=2) + '\n')
    print(out / 'verification.json')


if __name__ == '__main__':
    main()
