#!/usr/bin/env python3
"""Build frozen forwarding-only Darwin fixture artifacts and retain command receipts."""
import argparse, json, os
from pathlib import Path
from tools import run_bootstrap_lsd_user_container as c
ROOT=Path(__file__).resolve().parents[1]
DATA=c.LARGE/'bootstrap-filesystem-interposition-20261029-r1'
EVIDENCE=ROOT/'.cache/evidence/bootstrap-filesystem-interposition-20261029-r1'

def build():
    out=DATA/'build5';out.mkdir(exist_ok=False)
    c.OUT=EVIDENCE/'build5';c.OUT.mkdir(exist_ok=False)
    for stem in ('filesystem_interpose_counter','filesystem_interpose_fixture'):
        source=ROOT/'tools'/(stem+'.c');obj=out/(stem+'.o')
        c.run('compile-'+stem,['clang-19','--target=x86_64-apple-macos11','-ffreestanding','-fPIC','-O0','-g','-Wall','-Wextra','-Werror','-fno-stack-protector','-c',str(source),'-o',str(obj)])
        import subprocess
        symbols=subprocess.check_output(['llvm-nm-19','--undefined-only','--just-symbol-name',str(obj)],text=True).splitlines()+['dyld_stub_binder']
        tbd=out/(stem+'.tbd');tbd.write_text('--- !tapi-tbd\ntbd-version: 4\ntargets: [ x86_64-macos ]\ninstall-name: /usr/lib/libSystem.B.dylib\nexports:\n  - targets: [ x86_64-macos ]\n    symbols: [ '+', '.join(json.dumps(s) for s in symbols)+' ]\n...\n')
        dest=out/('counter.dylib' if stem.endswith('counter') else 'fixture')
        c.run('link-'+stem,['ld64.lld','-arch','x86_64','-platform_version','macos','11.0','11.0',*(['-dylib','-install_name','/xsim-filesystem-counter.dylib'] if stem.endswith('counter') else []),str(tbd),str(obj),'-o',str(dest)])
    sim=out/'counter-sim.dylib'
    tbd=out/'counter-sim.tbd'
    tbd.write_text((out/'filesystem_interpose_counter.tbd').read_text().replace('x86_64-macos','x86_64-ios-simulator'))
    c.run('compile-counter-sim',['clang-19','--target=x86_64-apple-ios26.0-simulator','-DXSIM_SIMULATOR_PUBLIC','-ffreestanding','-fPIC','-O0','-g','-fno-stack-protector','-c',str(ROOT/'tools/filesystem_interpose_counter.c'),'-o',str(out/'counter-sim.o')])
    c.run('link-counter-sim',['ld64.lld','-arch','x86_64','-platform_version','ios-simulator','26.0','26.0','-dylib','-install_name','/xsim-filesystem-counter.dylib',str(tbd),str(out/'counter-sim.o'),'-o',str(sim)])
    files={str(p.relative_to(out)):c.sha(p) for p in out.iterdir()}
    c.save(out/'snapshot.json',dict(files=files,inputs={str(ROOT/'tools'/(s+'.c')):c.sha(ROOT/'tools'/(s+'.c')) for s in ('filesystem_interpose_counter','filesystem_interpose_fixture')}))
    for p in out.iterdir():p.chmod(0o444)
    out.chmod(0o555)
    c.save(EVIDENCE/'build.json',dict(snapshot_sha256=c.sha(out/'snapshot.json'),files=files))

def stage():
    """Clone authored child configuration only; preserve existing provider and prefix."""
    import shutil, plistlib, subprocess
    from tools import receive_bootstrap_volume_attributes as r
    target=DATA/'staging5';target.mkdir(exist_ok=False)
    config=target/'configuration';shutil.copytree(r.PREPARED/'configuration',config)
    def relocate(v):
        if isinstance(v,str):return v.replace(str(r.PREPARED/'configuration'),str(config))
        if isinstance(v,list):return [relocate(x) for x in v]
        if isinstance(v,dict):return {k:relocate(x) for k,x in v.items()}
        return v
    library=DATA/'build5/counter-sim.dylib'
    frozen=json.loads((library.parent/'snapshot.json').read_text())
    assert all(c.sha(library.parent/n)==h for n,h in frozen['files'].items())
    for path in config.rglob('*'):
        if path.suffix=='.plist':path.write_bytes(plistlib.dumps(relocate(plistlib.loads(path.read_bytes())),sort_keys=False))
        elif path.suffix=='.json':c.save(path,relocate(json.loads(path.read_text())))
    job=config/'jobs/com.apple.lsd.plist';value=plistlib.loads(job.read_bytes())
    assert 'DYLD_INSERT_LIBRARIES' not in value['EnvironmentVariables']
    value['EnvironmentVariables']['DYLD_INSERT_LIBRARIES']='/Volumes/SystemRoot'+str(library)
    job.write_bytes(plistlib.dumps(value,sort_keys=False))
    spec=relocate(json.loads((r.PREPARED/'run-spec.json').read_text()))
    spec.update(manifest_sha256=c.sha(config/'manifest.json'),job_sha256=c.sha(job))
    c.save(target/'run-spec.json',spec)
    state=json.loads((r.PREPARED/'candidate-state.json').read_text())
    state.update(configuration=str(config),run_spec=str(target/'run-spec.json'))
    c.save(target/'candidate-state.json',state)
    symbols=subprocess.check_output(['llvm-nm-19','--defined-only',str(library)],text=True)
    vm=int(next(l.split()[0] for l in symbols.splitlines() if l.endswith(' _xsim_fs_getfsstat')),16)
    c.save(DATA/'loader-selection.json',dict(library=str(library),sha256=c.sha(library),wrapper_vm=vm,
        provider_snapshot=r.PROVIDER,prefix=str(r.PREFIX),job=str(job),job_sha256=c.sha(job),
        base_state_sha256=c.sha(r.PREPARED/'candidate-state.json'),staged_state_sha256=c.sha(target/'candidate-state.json'),
        operation='original launchd_sim job EnvironmentVariables DYLD_INSERT_LIBRARIES'))

def complete_fixture():
    """Retain full initialized buffers, including legacy ABI reserved bytes."""
    import shutil
    out=DATA/'complete-fixture';out.mkdir(exist_ok=False)
    c.OUT=EVIDENCE
    source=ROOT/'tools/filesystem_interpose_fixture.c'
    shutil.copyfile(source,out/source.name)
    obj=out/'fixture.o';exe=out/'fixture'
    c.run('complete-fixture-compile',['clang-19','--target=x86_64-apple-macos11','-ffreestanding','-fPIC','-O0','-g','-Wall','-Wextra','-Werror','-fno-stack-protector','-c',str(source),'-o',str(obj)])
    tbd=DATA/'build5/filesystem_interpose_fixture.tbd'
    c.run('complete-fixture-link',['ld64.lld','-arch','x86_64','-platform_version','macos','11.0','11.0',str(tbd),str(obj),'-o',str(exe)])
    c.save(out/'snapshot.json',dict(files={p.name:c.sha(p) for p in out.iterdir()},tbd=str(tbd),tbd_sha256=c.sha(tbd)))
    for p in out.iterdir():p.chmod(0o444)
    out.chmod(0o555)

if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--build',action='store_true');parser.add_argument('--stage',action='store_true');parser.add_argument('--complete-fixture',action='store_true');args=parser.parse_args()
    if args.build:build()
    if args.stage:stage()
    if args.complete_fixture:complete_fixture()
