#!/usr/bin/env python3
"""Build the pinned Darling ELF loader with retired-thread socket lifecycle repair.

Source preparation is explicit: supply a clean Darling checkout at the revision
below. Only generated output is patched; this builder never installs a loader.
"""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import time

ROOT = Path(__file__).resolve().parents[1]
REVISION = 'e947f0d5a3c6bba27e3631d9bf0da2a9840e6894'


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def build(source, destination, image, ui_spawn_server_build=None,
          observe_main_image=False, static=False, retain_main_image=False,
          commit_main_image=False):
    retain_main_image = retain_main_image or observe_main_image or commit_main_image
    if retain_main_image and not ui_spawn_server_build:
        raise ValueError('Main-image observation requires the qualified UI-spawn loader base')
    source, destination = source.resolve(), destination.resolve()
    if ui_spawn_server_build:
        ui_spawn_server_build = ui_spawn_server_build.absolute()
    large = (ROOT / '.cache/large').resolve()
    if not source.is_relative_to(large) or not destination.is_relative_to(large):
        raise ValueError('Loader sources and artifacts must stay under .cache/large')
    revision = subprocess.check_output(['git', '-C', str(source), 'rev-parse', 'HEAD'], text=True).strip()
    if revision != REVISION:
        raise ValueError('Unexpected Darling source revision')
    if subprocess.check_output(['git', '-C', str(source), 'diff', 'HEAD', '--', 'src/startup/mldr', 'src/startup/rtsig.c'], text=True):
        raise ValueError('Loader source contains unrecorded edits')
    destination.mkdir(parents=True, exist_ok=True)
    generated = destination / 'source'
    if generated.exists():
        raise ValueError('Use a new build output directory')
    shutil.copytree(source / 'src/startup/mldr', generated, symlinks=True)
    headers = ROOT / '.cache/evidence/workqueue-source/header-tree'
    # The sparse checkout contains SDK links. Resolve them against the same
    # pinned header tree used by our kernel builder, retaining only real files.
    for link in list((generated / 'include').rglob('*')):
        if not link.is_symlink():
            continue
        original = source / 'src/startup/mldr/include' / link.relative_to(generated / 'include')
        relative = original.resolve().relative_to(source)
        target = headers / relative
        if not target.exists():
            raise ValueError(f'Missing pinned header: {target}')
        link.unlink()
        if target.is_dir():
            shutil.copytree(target, link, ignore_dangling_symlinks=True)
        else:
            shutil.copyfile(target, link)
    patch = ROOT / 'native/mldr-thread-lifecycle.patch'
    subprocess.run(['patch', '--batch', '--fuzz=0', '-p4', '-d', str(generated), '-i', str(patch)], check=True)
    if ui_spawn_server_build:
        subprocess.run(['patch', '--batch', '--fuzz=0', '-p4', '-d', str(generated), '-i', str(ROOT / 'native/mldr-ui-spawn-state-v31.patch')], check=True)
    if retain_main_image:
        subprocess.run(['patch', '--batch', '--fuzz=0', '-p4', '-d', str(generated), '-i', str(ROOT / 'native/mldr-main-image-descriptor.patch')], check=True)
        shutil.copyfile(ROOT / 'native/main_image_descriptor.h', generated / 'main_image_descriptor.h')
    if commit_main_image:
        if observe_main_image or not static:
            raise ValueError('Startup commits require the silent static loader')
        subprocess.run(['patch', '--batch', '--fuzz=0', '-p4', '-d', str(generated), '-i',
                        str(ROOT / 'native/mldr-main-image-commit.patch')], check=True)
        shutil.copyfile(ROOT / 'native/startup_commit.h', generated / 'startup_commit.h')
    base = ['docker', 'run', '--rm', '--user', '1000:1000',
            '--mount', f'type=bind,source={ROOT},target=/workspace,readonly',
            '--mount', f'type=bind,source={destination},target=/build',
            '--mount', f'type=bind,source={large},target=/mnt/DATA/xsim-linux-cache,readonly', image]
    def workspace(path):
        return '/workspace/' + str(path.relative_to(ROOT))
    # Keep source paths visible even if the caller supplied their resolved path.
    source_in_container = str(source)
    includes = ['-I/build/source/include',
                '-I/workspace/.cache/evidence/workqueue-source/header-tree/src/external/xnu/EXTERNAL_HEADERS',
                '-I/workspace/.cache/large/native-server-build/server/include',
                '-I/workspace/.cache/large/native-server-sources/darlingserver/include',
                '-I/build', '-I/workspace/.cache/large/native-proc-credentials-initialized-server-build/include']
    if ui_spawn_server_build:
        includes = ['-I' + workspace(ui_spawn_server_build / 'server/include'), '-I' + workspace(ui_spawn_server_build / 'include')] + includes
    flags = ['clang-18', '-g', '-O0', '-D_GNU_SOURCE', '-MMD', '-DINSTALL_PREFIX="/usr"', *includes, '-pthread']
    if observe_main_image:
        flags.append('-DXSIM_MAIN_DESCRIPTOR_DIAGNOSTIC=1')
    rpc = ROOT / '.cache/large/native-server-build/server/src/rpc.c'
    if ui_spawn_server_build:
        rpc = ui_spawn_server_build / 'server/src/rpc.c'
    commands = [base + ['clang-18', source_in_container + '/src/startup/rtsig.c', '-o', '/build/rtsig'],
                base + ['/build/rtsig', '/build/rtsig.h'],
                base + flags + ['-include', '/build/source/resources/dserver-rpc-defs.h', '-c', workspace(rpc), '-o', '/build/rpc.o']]
    names = ['mldr', 'commpage', 'elfcalls/elfcalls', 'elfcalls/threads']
    for name in names:
        commands.append(base + flags + ['-c', '/build/source/' + name + '.c', '-o', '/build/' + name.replace('/', '_') + '.o'])
    commands.append(base + ['clang-18', *(['-static'] if static else []), '-g', '-pthread', *['/build/' + n.replace('/', '_') + '.o' for n in names],
                            '/build/rpc.o', '-lrt', '-ldl', '-lm', '-o', '/build/mldr'])
    records = []
    for command in commands:
        started = time.monotonic()
        result = subprocess.run(command, capture_output=True, text=True)
        records.append(dict(command=command, exit_code=result.returncode, stdout=result.stdout,
                            stderr=result.stderr, elapsed_seconds=time.monotonic() - started))
        (destination / 'build.json').write_text(json.dumps(records, indent=2) + '\n')
        if result.returncode:
            raise RuntimeError(result.stderr)
    dependencies = {}
    for depfile in destination.glob('*.d'):
        for name in depfile.read_text().replace('\\\n', ' ').split()[1:]:
            if name.startswith('/build/'):
                actual = destination / name.removeprefix('/build/')
            elif name.startswith('/workspace/'):
                actual = ROOT / name.removeprefix('/workspace/')
            else:
                actual = Path(name)
            dependencies[name] = digest(actual)
    manifest = dict(darling_revision=revision, dependencies_sha256=dependencies, patch_sha256=digest(patch), rpc_source_sha256=digest(rpc),
                    builder_image=image, builder_image_id=subprocess.check_output(['docker', 'image', 'inspect', '--format', '{{.Id}}', image], text=True).strip(),
                    source_sha256={str(p.relative_to(generated)): digest(p) for p in generated.rglob('*') if p.is_file()},
                    mldr_sha256=digest(destination / 'mldr'), build_record_sha256=digest(destination / 'build.json'))
    manifest['static_link_requested'] = static
    manifest['main_image_observation'] = observe_main_image
    manifest['main_image_descriptor_retained'] = retain_main_image
    manifest['main_image_commit'] = commit_main_image
    if commit_main_image:
        manifest['main_image_commit_patch_sha256'] = digest(ROOT / 'native/mldr-main-image-commit.patch')
    if retain_main_image:
        manifest['main_image_patch_sha256'] = digest(ROOT / 'native/mldr-main-image-descriptor.patch')
    (destination / 'manifest.json').write_text(json.dumps(manifest, indent=2) + '\n')
    print(json.dumps(manifest, indent=2))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', type=Path, default=ROOT / '.cache/large/native-mldr-source')
    parser.add_argument('--destination', type=Path, required=True)
    parser.add_argument('--builder-image', default='xsim-native-builder:24.04')
    parser.add_argument('--ui-spawn-server-build', type=Path)
    parser.add_argument('--observe-main-image', action='store_true', help='Observe and close the actual main descriptor before guest entry; grants no status')
    parser.add_argument('--retain-main-image', action='store_true', help='Retain the actual main descriptor until pre-entry close, without diagnostic I/O')
    parser.add_argument('--commit-main-image', action='store_true', help='Transfer the actual preguest main FD to the server; grants no status')
    parser.add_argument('--static', action='store_true', help='Link the ELF loader statically')
    args = parser.parse_args()
    build(args.source, args.destination, args.builder_image, args.ui_spawn_server_build,
          args.observe_main_image, args.static, args.retain_main_image, args.commit_main_image)
