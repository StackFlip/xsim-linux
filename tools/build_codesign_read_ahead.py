"""Rebuild only Darling dyld's verifier on cb54fdc0; never install or launch."""
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from tools import patch_darling_dyld as builder
from tools.build_filesystem_identity import sha, verify_snapshot
from tools.observe_native_getcwd import record
from xsim.macho import MachO

PARENT = ROOT / '.cache/large/kernel-dataless-iopolicy-20261109-r1/provider'
PIN = 'cb54fdc0e9a4888a0155c55a7eca398c846b4efa9b4578377fbdbf61a6089d75'
OUT = ROOT / '.cache/large/kernel-codesign-read-ahead-20261110-r1'
EVIDENCE = ROOT / '.cache/evidence/kernel-codesign-read-ahead-20261110-r1'
TRAILER = 'Co-Authored-By: OpenAI gpt-6.1-sol <noreply@openai.com>'


def replace_verified_payload(original, offset, legacy, candidate):
    end = offset + 0x10000
    if offset < 0 or end + 13 > len(original) or len(candidate) > 0x10000:
        raise ValueError('adapter or trampoline is outside the reserved segment')
    if len(legacy) > 0x10000 or original[offset:offset + len(legacy)] != legacy:
        raise ValueError('legacy verifier does not reproduce parent dyld payload')
    if any(original[offset + len(legacy):end]):
        raise ValueError('nonzero bytes beyond the legacy payload')
    changed = bytearray(original)
    changed[offset:end] = candidate + bytes(0x10000 - len(candidate))
    return changed


def main():
    parent = verify_snapshot(PARENT)
    if sha(PARENT / 'snapshot.json') != PIN:
        raise ValueError('parent snapshot changed')
    OUT.mkdir(exist_ok=False)
    EVIDENCE.mkdir(exist_ok=True, parents=True)
    image = MachO.open(PARENT / 'dyld')
    segment = next(s for s in image.segments if s.name == '__XSIM')
    pread = image.symbols['_sys_pread_nocancel']
    original = bytes(image.data)
    original_subprocess = builder.subprocess
    commands = []

    def run(command, **kwargs):
        label = 'build-%02d' % len(commands)
        result = record(EVIDENCE, label, command)
        commands.append(json.loads((EVIDENCE / (label + '.json')).read_text()))
        if kwargs.get('check'):
            result.check_returncode()
        if kwargs.get('text'):
            result.stdout = result.stdout.decode()
            result.stderr = result.stderr.decode()
        return result

    # Record the existing builder's exact compiler/linker commands and outputs.
    builder.subprocess = SimpleNamespace(run=run)
    try:
        old, trampoline = builder.build_payload(OUT / 'baseline', segment.address, pread,
                                                ROOT / 'tests/codesign_legacy.c')
        replace_verified_payload(original, segment.file_offset, old, old)
        new, new_trampoline = builder.build_payload(OUT / 'candidate', segment.address, pread)
    finally:
        builder.subprocess = original_subprocess
    if new_trampoline != trampoline:
        raise ValueError('trampoline moved')

    # Measure the actual freestanding compiler's static stack allocation.
    flags = next(c['command'][1:].copy() for c in commands
                 if c['command'][-1] == str(OUT / 'candidate/codesign.o'))
    flags[flags.index('-o') + 1] = str(OUT / 'stack.o')
    run(['cc', '-fstack-usage', *flags], check=True)
    stack = (OUT / 'stack.su').read_text()
    frames = [int(line.split('\t')[1]) for line in stack.splitlines()]
    if not frames or max(frames) > 20 * 1024:
        raise ValueError('verifier stack exceeds 20 KiB')

    provider = OUT / 'provider'
    shutil.copytree(PARENT, provider)
    for p in [provider, *provider.rglob('*')]:
        p.chmod(0o755 if p.is_dir() else 0o644)
    changed = replace_verified_payload(original, segment.file_offset, old, new)
    begin, end = segment.file_offset, segment.file_offset + 0x10000
    (provider / 'dyld').write_bytes(changed)
    if changed[:begin] != original[:begin] or changed[end:] != original[end:]:
        raise ValueError('changed bytes outside the adapter payload')
    MachO(bytes(changed))
    unchanged = {name: digest for name, digest in parent['files'].items()
                 if name != 'dyld'}
    if any(sha(provider / name) != digest for name, digest in unchanged.items()):
        raise ValueError('unrelated provider payload changed')
    sources = ['native/codesign.c', 'native/codesign.h', 'native/darling_fcntl.c',
               'tests/codesign_legacy.c', 'tests/test_codesign.py',
               'tests/test_codesign_differential.py', 'tools/patch_darling_dyld.py',
               'tools/build_codesign_read_ahead.py']
    source_hashes = {name: sha(ROOT / name) for name in sources}
    for name in sources:
        dest = provider / 'codesign-read-ahead' / name
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / name, dest)
    receipt = dict(parent=str(PARENT.resolve()), parent_snapshot_sha256=PIN,
        source_base_commit=subprocess.check_output(['git', 'rev-parse', 'HEAD'], text=True).strip(),
        source_sha256=source_hashes, legacy_payload_matches_parent=True,
        old_payload_sha256=hashlib.sha256(old).hexdigest(), old_payload_bytes=len(old),
        new_payload_sha256=hashlib.sha256(new).hexdigest(), new_payload_bytes=len(new),
        segment_file_offset=begin, segment_address=segment.address, pread_address=pread,
        changed_runtime_files=['dyld'], unchanged_parent_payloads=unchanged,
        stack_usage=stack, max_static_stack_bytes=max(frames), commands=commands,
        live_run=False, installed=False, original_apple_files_modified=False,
        attribution=TRAILER)
    (provider / 'codesign-read-ahead/build-receipt.json').write_text(json.dumps(receipt, indent=2) + '\n')
    (EVIDENCE / 'build-receipt.json').write_text(json.dumps(receipt, indent=2) + '\n')
    handoff = json.loads((provider / 'handoff.json').read_text())
    handoff.update(kind='Batched signature verification; offline candidate',
        predecessor_snapshot_sha256=PIN, changed_roles=['dyld'],
        qualified_for_receiving=False, attribution=TRAILER,
        limits=['No live run or prefix installation.',
                'Existing integrity-only validation; no new Apple trust-policy support.'])
    handoff['provider_sha256'] = {name: sha(provider / name) for name in
        handoff['host_install_mapping'].keys() | handoff['overlay_install_mapping'].keys()}
    (provider / 'handoff.json').write_text(json.dumps(handoff, indent=2) + '\n')
    manifest = {k: v for k, v in parent.items() if k != 'files'}
    manifest.update(kind=handoff['kind'], parent_snapshot_sha256=PIN,
        source_base_commit=receipt['source_base_commit'], source_sha256=source_hashes,
        runtime_changed=['dyld'], live_run=False, installed=False,
        qualification='Offline differential verification and exact legacy payload reconstruction',
        files={str(p.relative_to(provider)): sha(p) for p in sorted(provider.rglob('*'))
               if p.is_file() and p != provider / 'snapshot.json'})
    (provider / 'snapshot.json').write_text(json.dumps(manifest, indent=2) + '\n')
    for p in [*provider.rglob('*'), provider]:
        p.chmod(0o555 if p.is_dir() else 0o444)
    verify_snapshot(provider)
    result = dict(path=str(provider.resolve()), sha256=sha(provider / 'snapshot.json'),
                  runtime_changed=['dyld'], max_static_stack_bytes=max(frames))
    (EVIDENCE / 'freeze.json').write_text(json.dumps(result, indent=2) + '\n')
    print(json.dumps(result, indent=2))


if __name__ == '__main__':
    main()
