"""Offline-only dataless-policy build; never starts or installs a process."""
import json
from pathlib import Path
import shlex
import shutil
import subprocess
import sys
import os

from tools.build_filesystem_identity import sha, verify_snapshot
from tools.build_workloop_registry_provider import without_uuid
from tools.observe_native_getcwd import record
from tools.patch_darling_kernel import set_platform

ROOT = Path(__file__).resolve().parents[1]
DATA = Path('/mnt/DATA/xsim-linux-cache')
PARENT = DATA / 'kernel-spawn-darwin-roles-20261109-r1/provider'
PIN = '7a0725a1a1bb8007320571828760b4c88446d1b8fe888c14f12d4559ab38d9c8'
BASE = DATA / 'perf-springboard-cpu-20261109-r1'
OUT = DATA / 'kernel-dataless-iopolicy-20261109-r1'
EVIDENCE = ROOT / '.cache/evidence/kernel-dataless-iopolicy-20261109-r1'
CHANGED = ('darlingserver', 'libxsim_kernel_base.dylib', 'libxsim_kernel_base_sim.dylib')


def run(label, args, **kwargs):
    previous = Path.cwd()
    try:
        if 'cwd' in kwargs:
            os.chdir(kwargs.pop('cwd'))
        result = record(EVIDENCE, label, args, **kwargs)
    finally:
        os.chdir(previous)
    result.check_returncode()
    return result


def build():
    verify_snapshot(PARENT)
    assert sha(PARENT / 'snapshot.json') == PIN
    OUT.mkdir(exist_ok=True)
    source = OUT / 'source'
    shutil.copytree(BASE / 'source/darlingserver', source, symlinks=True)
    shutil.copyfile(PARENT.parent / 'source/duct-tape/src/task.c', source / 'duct-tape/src/task.c')
    run('server-patch', ['patch', '--batch', '--fuzz=0', '-p1', '-d', str(source),
                         '-i', str(ROOT / 'native/patches/darlingserver-dataless-iopolicy.patch')])
    commands = run('server-commands', ['ninja', '-C', str(BASE / 'build'), '-t',
                                      'commands', 'server/darlingserver']).stdout.decode().splitlines()
    link = shlex.split(commands[-1])[2:-2]
    archive = OUT / 'libdarlingserver_duct_tape.a'
    shutil.copyfile(BASE / 'build/server/duct-tape/libdarlingserver_duct_tape.a', archive)
    run('baseline-archive', ['ar', 'r', str(archive), str(PARENT.parent / 'task.c.o')])
    link[link.index('server/duct-tape/libdarlingserver_duct_tape.a')] = str(archive)
    link[link.index('-o')+1] = str(OUT / 'server-baseline')
    run('server-baseline-link', link, cwd=BASE / 'build')
    assert sha(OUT / 'server-baseline') == sha(PARENT / 'darlingserver')
    for name in ('task.c', 'thread.c', 'call.cpp'):
        cmd = next(shlex.split(line) for line in commands if line.endswith('/src/'+name) and ' -c ' in line)
        target = cmd[cmd.index('-o')+1]
        for flag in ('-MT', '-MF'):
            i=cmd.index(flag); del cmd[i:i+2]
        cmd.remove('-MD')
        cmd=[arg.replace(str(BASE / 'source/darlingserver'),str(source)) for arg in cmd]
        obj=OUT / (name+'.o'); cmd[cmd.index('-o')+1]=str(obj)
        run(name+'-compile',cmd,cwd=BASE / 'build')
        if name=='call.cpp': link[link.index(target)] = str(obj)
        else: run(name+'-archive',['ar','r',str(archive),str(obj)])
    link[link.index('-o')+1]=str(OUT / 'darlingserver')
    run('server-link',link,cwd=BASE / 'build')

    work = OUT / 'adapter'
    shutil.copytree(PARENT.parent / 'adapter', work)
    for p in [work, *work.rglob('*')]:
        p.chmod(0o755 if p.is_dir() else 0o644)
    previous = json.loads((work / 'adapter-build.json').read_text())
    old = str(Path(previous['command'][previous['command'].index('-o') + 1]).parent)
    command = [arg.replace(old, str(work)) for arg in previous['command']]
    def link_adapter(label):
        run(label + '-link', command)
        run(label + '-id', ['llvm-install-name-tool-19', '-id',
                           '/usr/lib/system/libxsim_kernel_base.dylib', str(work / 'linked.dylib')])
    link_adapter('adapter-baseline')
    assert without_uuid(work / 'linked.dylib') == without_uuid(PARENT / CHANGED[1])
    before = {str(p.relative_to(work)): sha(p) for p in work.rglob('*.o')}
    shutil.copyfile(ROOT / 'native/spawnattr.h', work / 'source/spawnattr.h')
    for name in ('spawnattr', 'spawn_ports'):
        shutil.copyfile(ROOT / 'native' / (name + '.c'), work / 'source' / (name + '.c'))
        run(name + '-compile', ['clang-19', '--target=x86_64-apple-macos11.0', '-std=c11',
            '-O2', '-ffreestanding', '-fPIC', '-Wall', '-Wextra', '-Werror',
            '-fno-stack-protector', '-DXSIM_WATCHPORTS_ENABLED', '-c',
            str(work / 'source' / (name + '.c')), '-o', str(work / 'objects' / (name + '.o'))])
    from tools.build_watchports import build_objects
    from xsim.macho import MachO
    build_objects(OUT / 'raw-spawn', MachO.open(PARENT / 'libsystem_kernel.dylib'), source)
    shutil.copyfile(OUT / 'raw-spawn/posix_spawn.o', work / 'objects/watchports/posix_spawn.o')
    link_adapter('adapter-candidate')
    changed = sorted(n for n, h in before.items() if sha(work / n) != h)
    assert changed == ['objects/spawn_ports.o', 'objects/spawnattr.o', 'objects/watchports/posix_spawn.o'], changed
    for name in CHANGED[1:]:
        shutil.copyfile(work / 'linked.dylib', OUT / name)
    set_platform(OUT / CHANGED[2], 7)
    (OUT / 'build-receipt.json').write_text(json.dumps(dict(parent=str(PARENT), parent_sha256=PIN,
        server_baseline_equal=True, adapter_baseline_equal_except_uuid=True,
        adapter_changed_objects=changed, unchanged_adapter_objects={n:h for n,h in before.items() if n not in changed},
        task_source_before=sha(PARENT.parent / 'source/duct-tape/src/task.c'),
        task_source_after=sha(source / 'duct-tape/src/task.c'), live_run=False), indent=2) + '\n')


def freeze():
    parent = verify_snapshot(PARENT)
    assert sha(PARENT / 'snapshot.json') == PIN
    out = OUT / 'provider'
    out.mkdir()
    for name in parent['files']:
        dest = out / name
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(OUT / name if name in CHANGED else PARENT / name, dest)
    for src in (Path(__file__), ROOT / 'native/patches/darlingserver-dataless-iopolicy.patch',
                ROOT / 'native/spawnattr.c', ROOT / 'native/spawn_ports.c', ROOT / 'native/spawnattr.h',
                ROOT / 'tools/build_watchports.py', ROOT / 'tests/dataless_server_prelude.h',
                ROOT / 'tests/dataless_iopolicy_fixture.c',
                ROOT / 'tests/test_dataless_iopolicy.py', OUT / 'build-receipt.json'):
        shutil.copyfile(src, out / src.name)
    handoff = json.loads((out / 'handoff.json').read_text())
    handoff.update(kind='Dataless process/thread policy; offline candidate',
        predecessor_snapshot_sha256=PIN, changed_dataless_policy=list(CHANGED), qualified_for_receiving=False,
        limits=['No live run.', 'No backing filesystem supports dataless materialization.',
                'Other iopolicy types and explicit QoS clamps remain unsupported.'])
    handoff['provider_sha256'] = {n:sha(out / n) for n in handoff['host_install_mapping'].keys() | handoff['overlay_install_mapping'].keys()}
    (out / 'handoff.json').write_text(json.dumps(handoff, indent=2) + '\n')
    meta = {k:v for k,v in parent.items() if k != 'files'}
    meta.update(parent_snapshot_sha256=PIN, model_id='gpt-6.1-sol',
        source_commit=subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip(),
        runtime_changed=list(CHANGED), live_run=False, qualification='offline host tests and reproducible baseline links',
        files={str(p.relative_to(out)):sha(p) for p in sorted(out.rglob('*')) if p.is_file()})
    (out / 'snapshot.json').write_text(json.dumps(meta, indent=2) + '\n')
    for p in [*out.rglob('*'), out]:
        p.chmod(0o555 if p.is_dir() else 0o444)
    verify_snapshot(out)
    result = dict(path=str(out), sha256=sha(out / 'snapshot.json'),
                  host_install_mapping=handoff['host_install_mapping'], overlay_install_mapping=handoff['overlay_install_mapping'])
    (EVIDENCE / 'freeze.json').write_text(json.dumps(result, indent=2) + '\n')
    print(json.dumps(result, indent=2))


if __name__ == '__main__':
    {'build': build, 'freeze': freeze}[sys.argv[1]]()
