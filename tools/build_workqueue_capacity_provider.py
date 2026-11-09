"""Offline-only rebuild and freeze of the workqueue capacity adapter."""
import json
from pathlib import Path
import shutil
import subprocess
import sys
from tools.build_filesystem_identity import sha, verify_snapshot
from tools.build_workloop_registry_provider import without_uuid
from tools.observe_native_getcwd import record
from tools.patch_darling_kernel import set_platform

ROOT = Path(__file__).resolve().parents[1]
DATA = Path('/mnt/DATA/xsim-linux-cache')
PARENT = DATA / 'perf-springboard-cpu-20261109-r1/provider-lock'
PIN = '1e85f2cdc4ec6044c85f7d90484c1e5b04a5de2a21e78d3ad7a3fb652d76de21'
BASE = PARENT.parent / 'lock-adapter'
OUT = DATA / 'kernel-workqueue-starvation-20261109-r1'
EVIDENCE = ROOT / '.cache/evidence/kernel-workqueue-starvation-20261109-r1'
CHANGED = ('libxsim_kernel_base.dylib', 'libxsim_kernel_base_sim.dylib')


def build():
    verify_snapshot(PARENT)
    assert sha(PARENT / 'snapshot.json') == PIN
    OUT.mkdir(exist_ok=True)
    work = OUT / 'build'
    shutil.copytree(BASE, work, dirs_exist_ok=True)
    for p in [work, *work.rglob('*')]:
        p.chmod(0o755 if p.is_dir() else 0o644)
    prior = json.loads((work / 'adapter-build.json').read_text())
    old = str(Path(prior['command'][prior['command'].index('-o') + 1]).parent)
    command = [x.replace(old, str(work)) for x in prior['command']]
    def link(label):
        record(EVIDENCE, label + '-link', command).check_returncode()
        record(EVIDENCE, label + '-id', ['llvm-install-name-tool-19', '-id',
            '/usr/lib/system/libxsim_kernel_base.dylib', work / 'linked.dylib']).check_returncode()
    link('baseline')
    assert without_uuid(work / 'linked.dylib') == without_uuid(PARENT / CHANGED[0])
    before = {str(p.relative_to(work)): sha(p) for p in work.rglob('*.o')}
    for name in ('workqueue.c', 'local_mutex.h'):
        shutil.copyfile(ROOT / 'native' / name, work / 'source' / name)
    record(EVIDENCE, 'workqueue-compile', ['clang-19', '--target=x86_64-apple-macos11.0',
        '-std=c11', '-O2', '-ffreestanding', '-fPIC', '-Wall', '-Wextra', '-Werror',
        '-fno-stack-protector', '-DXSIM_WORKQUEUE_ENABLE_FEATURES',
        '-DXSIM_WORKLOOP_ENABLE_FEATURES', '-c', work / 'source/workqueue.c',
        '-o', work / 'objects/workqueue.o']).check_returncode()
    link('candidate')
    changed = [n for n, h in before.items() if sha(work / n) != h]
    assert changed == ['objects/workqueue.o'], changed
    for n in CHANGED:
        shutil.copyfile(work / 'linked.dylib', work / n)
    set_platform(work / CHANGED[1], 7)
    receipt = dict(parent_path=str(PARENT), parent_sha256=PIN,
        baseline_equal_except_uuid=True, changed_objects=changed,
        command=command, sources={n:sha(ROOT/'native'/n) for n in ('workqueue.c','local_mutex.h')},
        live_run=False, qualification='offline host scheduling tests only')
    (EVIDENCE / 'build-provenance.json').write_text(json.dumps(receipt, indent=2)+'\n')


def freeze():
    parent = verify_snapshot(PARENT)
    assert sha(PARENT / 'snapshot.json') == PIN
    work, out = OUT / 'build', OUT / 'provider'
    out.mkdir()
    for n in parent['files']:
        dest = out / n
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(work/n if n in CHANGED else PARENT/n, dest)
    for src in (ROOT/'native/workqueue.c', ROOT/'native/local_mutex.h',
                ROOT/'tests/workqueue_host.c', ROOT/'tests/test_workqueue_host.py',
                Path(__file__), EVIDENCE/'build-provenance.json'):
        shutil.copyfile(src, out/('workqueue-'+src.name if src.name=='build-provenance.json' else src.name))
    handoff = json.loads((out/'handoff.json').read_text())
    handoff.update(kind='Workqueue callback capacity; offline candidate', qualified_for_receiving=False,
        predecessor_snapshot_sha256=PIN, changed_roles=list(CHANGED),
        limits=['No live run; r12 causality unconfirmed.',
                'Constrained in-flight callbacks conservatively count as active even when blocked.'])
    handoff['provider_sha256'] = {n:sha(out/n) for n in handoff['host_install_mapping'].keys() | handoff['overlay_install_mapping'].keys()}
    (out/'handoff.json').write_text(json.dumps(handoff,indent=2)+'\n')
    meta = {k:v for k,v in parent.items() if k!='files'}
    meta.update(parent_snapshot_sha256=PIN, source_commit=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),
        model_id='gpt-6.1-sol', runtime_changed=list(CHANGED), live_run=False,
        qualification='offline host scheduling tests only',
        files={str(p.relative_to(out)):sha(p) for p in sorted(out.rglob('*')) if p.is_file()})
    (out/'snapshot.json').write_text(json.dumps(meta,indent=2)+'\n')
    for p in [*out.rglob('*'),out]:
        p.chmod(0o555 if p.is_dir() else 0o444)
    verify_snapshot(out)
    result=dict(path=str(out),sha256=sha(out/'snapshot.json'),
        host_install_mapping=handoff['host_install_mapping'],overlay_install_mapping=handoff['overlay_install_mapping'])
    (EVIDENCE/'freeze.json').write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps(result,indent=2))

if __name__ == '__main__':
    {'build':build,'freeze':freeze}[sys.argv[1]]()
