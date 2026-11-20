"""Build darlingserver (with duct-tape memory.c) and libxsim_kernel* (with anonymous_vm.c)
into a frozen candidate snapshot under /mnt/DATA/xsim-linux-cache/v1b-neon/."""
import json
import os
from pathlib import Path
import shlex
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tools import build_clean_clients as clients
from tools import run_image_cache_lifetime as common
from tools.build_server_hash_perf import sha

CACHE_ROOT = Path('/mnt/DATA/xsim-linux-cache/v1b-neon')
SERVER_SOURCE = Path('/mnt/DATA/xsim-linux-cache/rb1/server-sbx-neon')
BASE = Path('/mnt/DATA/xsim-linux-cache/v1/b1')
PARENT = CACHE_ROOT / 'b-candidate'
EVIDENCE = Path('/home/sal/dev/xsim-linux/.cache/evidence/robustness/20261120-token-service-race/neon')


def build_darlingserver(tag: str) -> Path:
    out = CACHE_ROOT / f'objects-{tag}'
    if out.exists():
        raise ValueError(f'output exists: {out}')
    shutil.copytree(CACHE_ROOT / 'objects-candidate', out)

    build = BASE / 'darling/build'
    compile_db = json.loads((build / 'compile_commands.json').read_text())
    mem_rows = [r for r in compile_db if r.get('file', '').endswith('duct-tape/src/memory.c')]
    assert len(mem_rows) == 1, f'expected 1 memory.c compile row, got {len(mem_rows)}'
    row = mem_rows[0]

    def docker(cwd: str, args: list[str]) -> list[str]:
        return [
            'docker', 'run', '--rm', '--name', 'xsim-token-build-neon',
            '--network', 'none', '--user', f'{os.getuid()}:{os.getgid()}',
            '--mount', 'type=bind,source=/mnt/DATA/xsim-linux-cache/rb1/darling,target=/src/darling,readonly',
            '--mount', f'type=bind,source={SERVER_SOURCE},target=/src/darling/src/external/darlingserver,readonly',
            '--mount', f'type=bind,source={build},target=/build,readonly',
            '--mount', f'type=bind,source={out},target=/out',
            '-w', cwd, 'xsim-darling-builder:24.04', *args,
        ]

    # Compile duct-tape/src/memory.c into /out/memory.c.o
    mem_args = shlex.split(row['command'])
    mem_args[mem_args.index('-o') + 1] = '/out/memory.c.o'
    common.command(f'{tag}-compile-memory', docker(row['directory'], mem_args))

    # Update a local copy of libdarlingserver_duct_tape.a with the new memory.c.o
    dtape_orig = build / 'src/external/darlingserver/duct-tape/libdarlingserver_duct_tape.a'
    dtape_copy = out / 'libdarlingserver_duct_tape.a'
    shutil.copy2(dtape_orig, dtape_copy)
    common.command(f'{tag}-ar-duct-tape', ['ar', 'r', str(dtape_copy), str(out / 'memory.c.o')])

    # Link darlingserver using our updated objects-candidate + updated libdarlingserver_duct_tape.a
    link_args = shlex.split(
        (build / 'src/external/darlingserver/CMakeFiles/darlingserver.dir/link.txt').read_text()
    )
    link_args = [
        a.replace('duct-tape/libdarlingserver_duct_tape.a', '/out/libdarlingserver_duct_tape.a')
         .replace('../../libsimple-linux/liblibsimple_darlingserver.a',
                  '/build/src/libsimple-linux/liblibsimple_darlingserver.a')
        for a in link_args
    ]
    common.command(f'{tag}-link', docker('/out', link_args))
    return out / 'darlingserver'


def build_kernel_adapters(tag: str) -> dict[str, Path]:
    work = CACHE_ROOT / f'adapters-{tag}'
    if work.exists():
        raise ValueError(f'adapter work exists: {work}')
    base_work = work / 'kernel-base'
    objects = base_work / 'objects'
    shutil.copytree(BASE / 'adapters/work/kernel-base/objects', objects)

    system = BASE / 'adapters/inputs/stock/usr/libexec/darling'
    fork_headers = BASE / 'adapters/inputs/fork-headers'
    _, extra, _, _ = clients.image_defines(system)

    # Recompile only anonymous_vm.c from this worktree
    cmd = [
        'clang-19', *clients.BASE_FLAGS, *extra['anonymous_vm'],
        '-I', str(fork_headers),
        '-c', str(ROOT / 'native/anonymous_vm.c'),
        '-o', str(objects / 'anonymous_vm.o'),
    ]
    common.command(f'{tag}-compile-anonymous-vm', cmd)

    linked = base_work / 'linked.dylib'
    common.command(
        f'{tag}-link-kernel-base',
        [
            'ld64.lld', '-dylib', '-arch', 'x86_64', '-platform_version', 'macos', '11.0', '11.0',
            '-syslibroot', str(system),
            '-L' + str(system / 'usr/lib/system'), '-L' + str(system / 'usr/lib'),
            '-lsystem_kernel', '-ldyld', '-lsystem_c', '-lsystem_malloc',
            '-lsystem_pthread', '-lsystem_platform',
            '-current_version', '1.0', '-compatibility_version', '1.0',
            '-install_name', '/usr/lib/system/libxsim_kernel.dylib',
            '-o', str(linked),
            *[str(objects / (n + '.o')) for n in clients.BASE_OBJECTS],
        ],
    )
    common.command(
        f'{tag}-id-kernel-base',
        ['llvm-install-name-tool-19', '-id', '/usr/lib/system/libxsim_kernel_base.dylib', str(linked)],
    )

    out_base = work / 'libxsim_kernel_base.dylib'
    out_base_sim = work / 'libxsim_kernel_base_sim.dylib'
    shutil.copyfile(linked, out_base)
    shutil.copyfile(linked, out_base_sim)
    clients.set_platform(out_base_sim, 7)

    # Relink libxsim_kernel.dylib and libxsim_kernel_sim.dylib against updated base
    kwork = BASE / 'adapters/work/kernel'
    platform1 = work / 'libxsim_kernel_base_sim-platform1.dylib'
    shutil.copyfile(out_base_sim, platform1)
    clients.set_platform(platform1, 1)

    outputs = {
        'libxsim_kernel_base.dylib': out_base,
        'libxsim_kernel_base_sim.dylib': out_base_sim,
    }
    for variant, base_lib, interpose in (
        ('libxsim_kernel.dylib', out_base, 'interpose-host'),
        ('libxsim_kernel_sim.dylib', platform1, 'interpose-sim'),
    ):
        dest = work / variant
        common.command(
            f'{tag}-link-{variant}',
            [
                'ld64.lld', '-dylib', '-arch', 'x86_64', '-platform_version', 'macos', '11.0', '11.0',
                '-syslibroot', str(system),
                '-L' + str(system / 'usr/lib/system'), '-L' + str(system / 'usr/lib'),
                '-lsystem_kernel', '-lsystem_c', '-lsystem_platform', '-lsystem_malloc', '-ldyld',
                '-reexport_library', str(base_lib),
                '-install_name', '/usr/lib/system/libxsim_kernel.dylib',
                '-o', str(dest),
                str(kwork / 'rpc/watchports_rpc.o'),
                str(kwork / 'rpc/helpers.o'),
                str(kwork / 'filesystem.o'),
                str(kwork / 'filesystem_identity.o'),
                str(kwork / 'filesystem_private_dispatch.o'),
                str(kwork / f'{interpose}.o'),
            ],
        )
        outputs[variant] = dest
    clients.set_platform(outputs['libxsim_kernel_sim.dylib'], 7)
    return outputs


def build(tag: str = 'shmem') -> Path:
    common.EVIDENCE = EVIDENCE
    CACHE_ROOT.mkdir(exist_ok=True)
    bundle = CACHE_ROOT / f'b-{tag}'
    if bundle.exists():
        raise ValueError(f'bundle exists: {bundle}')

    server_bin = build_darlingserver(tag)
    kernel_libs = build_kernel_adapters(tag)
    replacements = {'darlingserver': server_bin, **kernel_libs}

    bundle.mkdir()
    for p in PARENT.iterdir():
        if p.name == 'provider':
            continue
        if p.name == 'helpers':
            shutil.copytree(p, bundle / p.name)
        else:
            (bundle / p.name).symlink_to(
                os.path.relpath(p.resolve(), bundle), target_is_directory=p.is_dir()
            )

    dest = bundle / 'provider'
    dest.mkdir()
    manifest = json.loads((PARENT / 'provider/snapshot.json').read_text())
    for name in manifest['files']:
        p = dest / name
        p.parent.mkdir(parents=True, exist_ok=True)
        src = replacements.get(name, PARENT / 'provider' / name)
        shutil.copy2(src, p)

    files = {n: sha(dest / n) for n in manifest['files']}
    changed = sorted(n for n in files if files[n] != manifest['files'][n])
    expected = sorted(replacements.keys())
    assert set(changed).issubset(set(expected)), f'unexpected changed files: {changed}'
    assert 'darlingserver' in changed and 'libxsim_kernel_base.dylib' in changed, (
        f'expected core binaries to change, got {changed}'
    )
    (dest / 'snapshot.json').write_text(
        json.dumps(
            {
                **manifest,
                'files': files,
                'parent_snapshot_sha256': sha(PARENT / 'provider/snapshot.json'),
            },
            indent=2,
        )
        + '\n'
    )
    for p in [*dest.rglob('*'), dest]:
        p.chmod(p.stat().st_mode & ~0o222)
    snap_sha = sha(dest / 'snapshot.json')
    common.note(f'{tag} frozen {snap_sha} changed={changed}')
    print(f'bundle={bundle} snapshot_sha256={snap_sha} changed={changed}')
    return bundle


if __name__ == '__main__':
    tag = sys.argv[1] if len(sys.argv) > 1 else 'shmem'
    build(tag)
