#!/usr/bin/env python3
"""Compile dormant Call envelope source and run local socket-only controls."""
import argparse
import hashlib
import json
import pathlib
import shlex
import subprocess
import time

ROOT = pathlib.Path(__file__).resolve().parents[1]
COMPOSITION = ROOT / '.cache/large/native-dormant-server-composition-v30'
BASE = ROOT / '.cache/large/native-dormant-server-composition-v30-work/sources/darlingserver'
PATCH = ROOT / 'native/patches/darlingserver-call-envelope.patch'
PINS = {'src/call.cpp': 'f81e303e05c7d32640319629268cb03d26ab3982fc3e0afa4601a1fd14db701b', 'src/message.cpp': '7ebfaf83fe7a114fe235f72636d44232577937b105db5534a8abe46c17507a44', 'src/received-rights.cpp': '25776d98ae4a1ad81d68ec9db0c2e6e7186905437cd75cf7cf5077c60c2b5966', 'internal-include/darlingserver/message.hpp': '36aba8438fb90ef163d8ca040144cc154cf44e74590dd67a0631f80b6698d5f9', 'internal-include/darlingserver/received-rights.hpp': '77927575c556c4eae164f56dd7ea01139c74f4a93584fdcbc1a1630c8f83515d'}


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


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

    def run(command):
        begin = time.monotonic()
        result = subprocess.run(list(map(str, command)), capture_output=True, text=True, timeout=60)
        records.append(dict(command=list(map(str, command)), exit_code=result.returncode,
                            stdout=result.stdout, stderr=result.stderr,
                            elapsed_seconds=time.monotonic() - begin))
        (out / 'commands.json').write_text(json.dumps(records, indent=2) + '\n')
        if result.returncode:
            raise RuntimeError(result.stderr or result.stdout)

    for relative, expected in PINS.items():
        if sha(BASE / relative) != expected:
            raise RuntimeError('Pinned input mismatch: ' + relative)
        target = source / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes((BASE / relative).read_bytes())
    run(['patch', '--batch', '--forward', '--fuzz=0', '-p1', '-d', source, '-i', PATCH])
    # Use the exact already-reviewed offline composition compiler/flags, without
    # invoking a builder or generator. Local modified headers precede baseline.
    plan = json.loads((COMPOSITION / 'evidence/compile-plan.json').read_text())
    original = next(p['argv'] for p in plan if p['source'].endswith('/src/message.cpp'))
    compiler, flags = original[0], []
    skip = False
    for arg in original[1:]:
        if skip:
            skip = False
        elif arg in ('-o', '-c', '-MF', '-MT'):
            skip = True
        elif arg not in ('-MD', '-MMD'):
            flags.append(arg)
    flags.insert(0, '-I' + str(source / 'internal-include'))
    run([compiler, '--version'])
    for unit in ('message', 'received-rights', 'call-envelope', 'call', 'server'):
        path = source / ('src/' + unit + '.cpp')
        if not path.exists():
            path = BASE / ('src/' + unit + '.cpp')
        run([compiler, *flags, '-MMD', '-MF', out / (unit + '.d'), '-c', path, '-o', out / (unit + '.o')])
        run([compiler, *flags, '-E', path, '-o', out / (unit + '.i')])
    # Execute the exact production entry prefix with a controlled continuation.
    # This is not a substitute for executing full Call factories/lifecycles.
    text = (source / 'src/call.cpp').read_text()
    marker = 'std::shared_ptr<DarlingServer::Call> DarlingServer::Call::callFromMessage(Message&& requestMessage) {'
    prefix = text.split(marker, 1)[1].split('\n\tdserver_rpc_callhdr_t* header', 1)[0]
    if 'validateCallEnvelope(requestMessage)' not in prefix or 'registerIfAbsent' in prefix:
        raise RuntimeError('Call entry prefix no longer matches reviewed validation boundary')
    entry = out / 'call-entry.cpp'
    entry.write_text('#include <darlingserver/message.hpp>\n#include <darlingserver/call-envelope.hpp>\n'
                     'using namespace DarlingServer; extern int factoryEntries;\n'
                     'void* callEntryForFixture(Message&& requestMessage) {' + prefix +
                     '\n ++factoryEntries; return &factoryEntries; }\n')
    run([compiler, *flags, '-Wall', '-Wextra', '-Wno-sign-compare', '-fsanitize=undefined',
         '-fno-sanitize-recover=all', source / 'src/message.cpp', source / 'src/received-rights.cpp',
         source / 'src/call-envelope.cpp', entry, ROOT / 'native/call_envelope_probe.cpp',
         '-Wl,--wrap=recvmmsg', '-Wl,--wrap=close', '-o', out / 'probe'])
    run([out / 'probe'])
    dependencies = {}
    for depfile in out.glob('*.d'):
        for name in shlex.split(depfile.read_text().replace('\\\n', ' '))[1:]:
            dependencies[name] = sha(pathlib.Path(name))
    (out / 'dependencies.json').write_text(json.dumps(dependencies, indent=2) + '\n')
    (out / 'verification.json').write_text(json.dumps(dict(
        passed=True, source_only=True, host_socket_fixture=True,
        runtime_apple_files_modified=False, original_apple_executed=False,
        darling_executed=False, provider_linked=False, root_activated=False,
        full_call_executed=False, exact_call_entry_prefix_control=True,
        source_pins=PINS, patch_sha256=sha(PATCH),
        fixture_sha256=sha(ROOT / 'native/call_envelope_probe.cpp'),
        verifier_sha256=sha(pathlib.Path(__file__)),
    ), indent=2) + '\n')
    print(out / 'verification.json')


if __name__ == '__main__':
    main()
