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
    work.mkdir(parents=True)
    cmd_dir = BASE / 'logs/adapters/commands'

    # Replay the exact recorded v1/b1 compile command for anonymous_vm.c
    anon_json = sorted(cmd_dir.glob('*base-anonymous_vm.json'))
    assert len(anon_json) == 1, f'expected 1 base-anonymous_vm.json, got {anon_json}'
    anon_cmd = json.loads(anon_json[0].read_text())['command']
    anon_obj = work / 'anonymous_vm.o'
    if '-MF' in anon_cmd:
        anon_cmd[anon_cmd.index('-MF') + 1] = str(work / 'anonymous_vm.o.d')
    anon_cmd[anon_cmd.index('-c') + 1] = str(ROOT / 'native/anonymous_vm.c')
    anon_cmd[anon_cmd.index('-o') + 1] = str(anon_obj)
    common.command(f'{tag}-compile-anonymous-vm', anon_cmd)

    # Replay the exact recorded v1/b1 base-link command, swapping only anonymous_vm.o and -o
    base_json = sorted(cmd_dir.glob('*base-link.json'))
    assert len(base_json) == 1, f'expected 1 base-link.json, got {base_json}'
    base_cmd = json.loads(base_json[0].read_text())['command']
    orig_anon_obj = str(BASE / 'adapters/work/kernel-base/objects/anonymous_vm.o')
    assert orig_anon_obj in base_cmd, 'original anonymous_vm.o not in base-link command'
    linked = work / 'linked.dylib'
    base_cmd = [str(anon_obj) if a == orig_anon_obj else a for a in base_cmd]
    base_cmd[base_cmd.index('-o') + 1] = str(linked)
    common.command(f'{tag}-link-kernel-base', base_cmd)

    out_base = work / 'libxsim_kernel_base.dylib'
    out_base_sim = work / 'libxsim_kernel_base_sim.dylib'
    shutil.copyfile(linked, out_base)
    shutil.copyfile(linked, out_base_sim)
    clients.set_platform(out_base_sim, 7)

    platform1 = work / 'libxsim_kernel_base_sim-platform1.dylib'
    shutil.copyfile(out_base_sim, platform1)
    clients.set_platform(platform1, 1)

    outputs = {
        'libxsim_kernel_base.dylib': out_base,
        'libxsim_kernel_base_sim.dylib': out_base_sim,
    }
    for variant, orig_base, new_base in (
        (
            'libxsim_kernel.dylib',
            str(BASE / 'adapters/libxsim_kernel_base.dylib'),
            str(out_base),
        ),
        (
            'libxsim_kernel_sim.dylib',
            str(BASE / 'adapters/work/kernel/libxsim_kernel_base_sim-platform1.dylib'),
            str(platform1),
        ),
    ):
        k_json = sorted(cmd_dir.glob(f'*kernel-link-{variant}.json'))
        assert len(k_json) == 1, f'expected 1 kernel-link-{variant}.json, got {k_json}'
        k_cmd = json.loads(k_json[0].read_text())['command']
        dest = work / variant
        k_cmd = [new_base if a == orig_base else a for a in k_cmd]
        k_cmd[k_cmd.index('-o') + 1] = str(dest)
        common.command(f'{tag}-link-{variant}', k_cmd)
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
