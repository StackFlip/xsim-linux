#!/usr/bin/env python3
"""Compose a display-only, one-library receiving capsule without live actions."""
from __future__ import annotations
import argparse
import copy
import hashlib
import json
from pathlib import Path
import shutil
import tarfile

BASE_SHA = '8249ce4f5a3f36af1fabf53d6089df72e56df580ab1fc1c2863ab9d5d5300da0'
OFD_SHA = '664fe3ee7d6be939b38bbca1629aa5b2868bb5d23cce5e93131e44d3ea959b07'
KERNEL_SHA = '8a2a96f9533d19acc1c1d907ee463585d0a916fc8280d8ee4bbf948268bb69a0'
KERNEL = 'libsystem_kernel.dylib'
ARTIFACTS = ('darlingserver', 'dyld', 'mldr', 'host-launchd', KERNEL,
             'libsystem_pthread.dylib', 'libsystem_platform.dylib',
             'libxsim_kernel.dylib', 'libxsim_kernel_sim.dylib', 'libsystem_sim_kernel.dylib')
TRAILER = 'Co-Authored-By: OpenAI gpt-6.1-sol <noreply@openai.com>'

def sha(path):
    with Path(path).open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()

def verify(root, expected=None):
    root = Path(root)
    if expected is not None and sha(root/'snapshot.json') != expected:
        raise ValueError('source snapshot hash mismatch')
    manifest = json.loads((root/'snapshot.json').read_text())
    if manifest.get('runtime_apple_files_modified') is not False:
        raise ValueError('Apple preservation declaration missing')
    files = manifest['files']
    actual = set()
    archives = {}
    for p in root.rglob('*'):
        if p.is_symlink() or not (p.is_file() or p.is_dir()):
            raise ValueError('nonregular capsule entry: '+str(p))
        if p.is_file():
            name = p.relative_to(root).as_posix()
            if p.stat().st_mode & 0o222:
                raise ValueError('writable payload: '+name)
            if name == 'snapshot.json':
                continue
            actual.add(name)
            if name not in files or sha(p) != files[name]:
                raise ValueError('unlisted or changed payload: '+name)
            if name.endswith('.tar'):
                with tarfile.open(p) as archive:
                    archives[name] = len(archive.getmembers())
    if actual != set(files):
        raise ValueError('incomplete inventory')
    return dict(snapshot_sha256=sha(root/'snapshot.json'), files=len(files), archives=archives)

def write_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2)+'\n')

def compose(base, ofd, output, report, prior_report, prefix):
    base, ofd, output, report = map(Path, (base, ofd, output, report))
    audits = dict(baseline=verify(base, BASE_SHA), ofd=verify(ofd, OFD_SHA))
    if sha(ofd/KERNEL) != KERNEL_SHA:
        raise ValueError('wrong OFD client')
    build = json.loads((ofd/'ofd/build.json').read_text())
    if (build['original_sha256'] != sha(base/KERNEL) or
        build['patched_sha256'] != KERNEL_SHA or
        build['source_sha256'] != sha(ofd/'ofd/fcntl_ofd.c')):
        raise ValueError('OFD build provenance does not join these bytes')
    if output.exists() or report.exists():
        raise ValueError('receiving destination already exists')
    if not output.name.startswith('display-') or not Path(prefix).name.startswith('display-'):
        raise ValueError('display ownership required')
    previous = json.loads(Path(prior_report).read_text())
    if Path(previous['coherent_source_snapshot']).parent.resolve() != base.resolve():
        raise ValueError('installed report baseline differs')
    for name in ARTIFACTS:
        if previous['files'][name]['sha256'] != sha(base/name):
            raise ValueError('baseline installed report mismatch: '+name)
    output.mkdir(parents=True)
    base_manifest = json.loads((base/'snapshot.json').read_text())
    for name in base_manifest['files']:
        target = output/name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(base/name, target)
    (output/'sources').mkdir(exist_ok=True)
    shutil.copyfile(base/'snapshot.json', output/'sources/baseline-snapshot.json')
    shutil.copyfile(ofd/'snapshot.json', output/'sources/ofd-snapshot.json')
    shutil.copyfile(base/'manifest.json', output/'sources/baseline-manifest.json')
    shutil.copyfile(base/'composition.json', output/'sources/baseline-composition.json')
    for name in ('ofd/build.json', 'ofd/fcntl_ofd.c', 'ofd/patch_fcntl_ofd.py', KERNEL):
        target = output/name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ofd/name, target)
    provenance = {}
    for name in ARTIFACTS:
        source = ofd if name == KERNEL else base
        provenance[name] = dict(path=str(output/name), sha256=sha(output/name),
            source=str(source/name), source_snapshot_sha256=OFD_SHA if name == KERNEL else BASE_SHA,
            bytes_modified=False, rebuilt=False)
    write_json(output/'manifest.json', dict(kind='display OFD receiving, exact frozen bytes',
        architecture='x86_64', artifacts=provenance, source_snapshots=dict(baseline=BASE_SHA, ofd=OFD_SHA)))
    write_json(output/'composition.json', dict(kind='display one-client OFD adoption', artifacts=provenance,
        changed_installed_files=[KERNEL], rollback_snapshot=str(base), rollback_snapshot_sha256=BASE_SHA,
        historical_metadata='sources/baseline-composition.json', runtime_apple_files_modified=False,
        co_author=TRAILER))
    (output/'receiving.md').write_text(
        'Receive only top-level libsystem_kernel.dylib into xsim-display after an authenticated idle-owner audit.\n'
        'Do not extract any upstream tar. Stop only the authenticated old display prefix, retain it, and clone once to '+prefix+'.\n'
        'Retain the existing overlay, display assets and real display power bridge. Verify all ten hashes and original read-only mount before load.\n'
        'If startup/receiving fails, preserve the attempt, stop only the new owned server after cleanup, restore the top-level library from '+str(base)+',\n'
        'and restart the previous prefix with its prior report and real bridge. Measure that rollback.\n'
        'Source manifests and historical metadata are provenance only, never installation inputs.\n')
    files = {p.relative_to(output).as_posix(): sha(p) for p in sorted(output.rglob('*')) if p.is_file()}
    write_json(output/'snapshot.json', dict(kind='frozen display OFD receiving capsule', files=files,
        runtime_apple_files_modified=False, component_only=True,
        original_apple_image_sha256=base_manifest['original_apple_image_sha256'],
        source_snapshots=dict(baseline=BASE_SHA, ofd=OFD_SHA), models=['OpenAI gpt-6.1-sol'], co_author=TRAILER))
    for p in output.rglob('*'):
        p.chmod(0o555 if p.is_dir() else 0o444)
    output.chmod(0o555)
    audit = verify(output)
    installed = copy.deepcopy(previous)
    installed.update(prefix=prefix, coherent_source_snapshot=str(output/'snapshot.json'),
        source_manifest=str(output/'manifest.json'), installed=False,
        installation_scope='candidate report, set installed only after measured ten-hash verification', commands=[])
    for name in ARTIFACTS:
        installed['files'][name] = dict(source=str(output/name), snapshot=str(output/name), sha256=sha(output/name))
    write_json(report, installed)
    return dict(inputs=audits, capsule=audit, installed_report=str(report), changed=[KERNEL])

def main():
    p=argparse.ArgumentParser(description=__doc__)
    for name in ('base','ofd','output','report','prior-report','prefix'):
        p.add_argument('--'+name, required=True)
    a=p.parse_args()
    print(json.dumps(compose(a.base,a.ofd,a.output,a.report,a.prior_report,a.prefix),indent=2))

if __name__ == '__main__':
    main()
