"""Build logging-only descendant of the measured named-create provider."""
from pathlib import Path
import json
import os
import shutil
import subprocess
import sys
from tools.build_filesystem_identity import ROOT, sha, verify_snapshot
from tools.build_semaphore_wait_result_v90_server import inventory
from tools import build_mk_timer_leeway as receipt
BASE=Path('/mnt/DATA/xsim-linux-cache/kernel-memory-entry-named-create-20261109-r1')
WORK=Path('/mnt/DATA/xsim-linux-cache/perf-springboard-cpu-20261109-r1')
PARENT=BASE/'provider-final'
PIN='705d45a9030c32c9f6412170a0d3ff746fd38766d91bf2f6b06c26d5cf48b783'
EVIDENCE=ROOT/'.cache/evidence/perf-springboard-cpu-20261109-r1'
receipt.EVIDENCE=EVIDENCE
run=receipt.run

def prepare():
    verify_snapshot(PARENT);assert sha(PARENT/'snapshot.json')==PIN
    prior=json.loads((PARENT/'build-provenance.json').read_text())
    assert inventory(BASE/'source')==prior['named_create_source_after']
    WORK.mkdir(exist_ok=True)
    for name in ('source','wrapper'):
        if (WORK/name).exists():raise ValueError('already prepared')
        run('copy-'+name,['cp','-a','--reflink=always',str(BASE/name),str(WORK/name)])
    source=WORK/'source/darlingserver'
    shutil.copy2(ROOT/'native/darlingserver/warning-rate.hpp',source/'internal-include/darlingserver/warning-rate.hpp')
    p=source/'src/server.cpp';s=p.read_text();s='#include <darlingserver/warning-rate.hpp>\n'+s
    anchor='\t\tswitch (level) {'
    add='''        if (level == dtape_log_level_warning) {
            int kind = -1;
            if (strstr(message, "stub: proc_get_effective_thread_policy:")) kind = 0;
            else if (!strcmp(message, "Trying to lock mutex without an active thread!")) kind = 1;
            else if (!strcmp(message, "Trying to unlock mutex without an active thread!")) kind = 2;
            if (kind >= 0) {
                uint64_t count = xsim_warning_count(process, kind);
                if (!XsimWarningRate::emit(count)) return;
                if (count > 5) {
                    log.warning() << pid << "(" << nspid << "): repeated warning kind=" << kind
                        << " total=" << count << " suppressed=" << count - 5 - count/10000
                        << " latest=" << message << log.endLog;
                    return;
                }
            }
        }
'''
    assert s.count(anchor)==1;s=s.replace(anchor,add+anchor);p.write_text(s)
    p=source/'src/call.cpp';s=p.read_text();s='#include <darlingserver/warning-rate.hpp>\n'+s
    start=s.index('void DarlingServer::Call::PthreadCanceled::processCall()');end=s.index('\n};',start)
    part=s[start:end];old='\tcallLog.warning() << "TODO: " << __PRETTY_FUNCTION__ << callLog.endLog;'
    assert old in part
    part=part.replace(old,'''    uint64_t count = xsim_warning_count(Process::currentProcess(), 3);
    if (XsimWarningRate::emit(count))
        callLog.warning() << "TODO: " << __PRETTY_FUNCTION__ << " total=" << count
            << " suppressed=" << (count > 5 ? count - 5 - count/10000 : 0) << callLog.endLog;''')
    s=s[:start]+part+s[end:];p.write_text(s)
    p=source/'duct-tape/src/stubs.c';s=p.read_text();a=s.index('int proc_get_effective_thread_policy(');b=s.index('\n};',a)
    part=s[a:b].replace('dtape_stub("unimplemented flavor");','dtape_log_warning("stub: proc_get_effective_thread_policy:unimplemented flavor=%d caller=%p", flavor, __builtin_return_address(0));')
    assert part!=s[a:b];p.write_text(s[:a]+part+s[b:])
    patches=[]
    for name in ('src/server.cpp','src/call.cpp','duct-tape/src/stubs.c'):
        r=subprocess.run(['diff','-u','--label','a/'+name,'--label','b/'+name,str(BASE/'source/darlingserver'/name),str(source/name)],capture_output=True,text=True)
        assert r.returncode==1;patches.append(r.stdout)
    (EVIDENCE/'logging.patch').write_text(''.join(patches))

def build():
    prior=json.loads((PARENT/'build-provenance.json').read_text())
    cmd=[a.replace(str(BASE),str(WORK)) for a in prior['named_create_configure']]
    env=dict(os.environ,PATH='/mnt/DATA/xsim-linux-cache/kernel-springboard-csidentity-20261109-r1/host-tools/usr/bin:'+os.environ['PATH'],BISON_PKGDATADIR='/mnt/DATA/xsim-linux-cache/kernel-springboard-csidentity-20261109-r1/host-tools/usr/share/bison')
    run('configure',cmd,env=env)
    run('build-server',['cmake','--build',str(WORK/'build'),'--target','darlingserver','--parallel','4'],env=env)
    prior.update(perf_parent_sha256=PIN,perf_source_after=inventory(WORK/'source'),perf_configure=cmd,binary_sha256=sha(WORK/'build/server/darlingserver'))
    (WORK/'build/build-provenance.json').write_text(json.dumps(prior,indent=2)+'\n')

def freeze():
    original=verify_snapshot(PARENT);out=WORK/'provider-final';out.mkdir()
    replacements={'darlingserver':WORK/'build/server/darlingserver','build-provenance.json':WORK/'build/build-provenance.json'}
    for name in original['files']:
        dest=out/name;dest.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(replacements.get(name,PARENT/name),dest)
    for src in (ROOT/'native/darlingserver/warning-rate.hpp',Path(__file__),ROOT/'tests/test_warning_rate.py',EVIDENCE/'logging.patch'):shutil.copy2(src,out/src.name)
    meta={k:v for k,v in original.items() if k!='files'}
    meta.update(parent_snapshot_sha256=PIN,model_id='gpt-6.1-sol',runtime_changed=['darlingserver'],source_commit=subprocess.check_output(['git','rev-parse','HEAD'],text=True).strip(),files={str(p.relative_to(out)):sha(p) for p in sorted(out.rglob('*')) if p.is_file()})
    (out/'snapshot.json').write_text(json.dumps(meta,indent=2)+'\n')
    for p in [*out.rglob('*'),out]:p.chmod(p.stat().st_mode & ~0o222)
    verify_snapshot(out)
    result=dict(path=str(out),sha256=sha(out/'snapshot.json'),changed=[n for n in original['files'] if meta['files'][n]!=original['files'][n]])
    (EVIDENCE/'freeze.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result))

if __name__=='__main__': {'prepare':prepare,'build':build,'freeze':freeze}[sys.argv[1]]()

# Called via import so the earlier logging-only CLI remains reproducible.
def lock_adapter():
    from tools.build_workloop_registry_provider import without_uuid
    from tools.patch_darling_kernel import set_platform
    base=Path('/mnt/DATA/xsim-linux-cache/kernel-workloop-registry-20261108-r1/build')
    work=WORK/'lock-adapter'
    shutil.copytree(base,work)
    for p in [work,*work.rglob('*')]:p.chmod(0o755 if p.is_dir() else 0o644)
    prior=json.loads((work/'adapter-build.json').read_text())
    old=str(Path(prior['command'][prior['command'].index('-o')+1]).parent)
    cmd=[x.replace(old,str(work)) for x in prior['command']]
    def link(label):
        run(label+'-link',cmd)
        run(label+'-id',['llvm-install-name-tool-19','-id','/usr/lib/system/libxsim_kernel_base.dylib',str(work/'linked.dylib')])
    link('lock-baseline')
    assert without_uuid(work/'linked.dylib')==without_uuid(PARENT/'libxsim_kernel_base.dylib')
    before={str(p.relative_to(work)):sha(p) for p in work.rglob('*.o')}
    shutil.copy2(ROOT/'native/workloop.c',work/'source/workloop.c')
    shutil.copy2(ROOT/'native/local_mutex.h',work/'source/local_mutex.h')
    run('lock-compile',['clang-19','--target=x86_64-apple-macos11.0','-std=c11','-O2','-ffreestanding','-fPIC','-Wall','-Wextra','-Werror','-fno-stack-protector','-DXSIM_SYNC_IPC_VALIDATION','-DXSIM_SYNC_IPC_BACKEND','-c',str(work/'source/workloop.c'),'-o',str(work/'objects/workloop.o')])
    link('lock-candidate')
    changed=[n for n,v in before.items() if sha(work/n)!=v];assert changed==['objects/workloop.o']
    for n in ('libxsim_kernel_base.dylib','libxsim_kernel_base_sim.dylib'):shutil.copy2(work/'linked.dylib',work/n)
    set_platform(work/'libxsim_kernel_base_sim.dylib',7)
    parent=WORK/'provider-final';manifest=verify_snapshot(parent);out=WORK/'provider-lock';out.mkdir()
    replace={'libxsim_kernel_base.dylib','libxsim_kernel_base_sim.dylib'}
    for n in manifest['files']:
        dest=out/n;dest.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(work/n if n in replace else parent/n,dest)
    for src in (ROOT/'native/local_mutex.h',ROOT/'native/workloop.c',ROOT/'tests/test_local_mutex.py',Path(__file__)):
        dest=out/('perf-'+src.name if src.name==Path(__file__).name else src.name);shutil.copy2(src,dest)
    meta={k:v for k,v in manifest.items() if k!='files'}
    meta.update(parent_snapshot_sha256=PIN,logging_only_intermediate_sha256=sha(parent/'snapshot.json'),runtime_changed=['darlingserver',*sorted(replace)],source_commit=subprocess.check_output(['git','rev-parse','HEAD'],text=True).strip(),files={str(p.relative_to(out)):sha(p) for p in sorted(out.rglob('*')) if p.is_file()})
    (out/'snapshot.json').write_text(json.dumps(meta,indent=2)+'\n')
    for p in [*out.rglob('*'),out]:p.chmod(p.stat().st_mode & ~0o222)
    verify_snapshot(out)
    (EVIDENCE/'lock-freeze.json').write_text(json.dumps(dict(path=str(out),sha256=sha(out/'snapshot.json'),baseline_equal_except_uuid=True,changed_objects=changed),indent=2)+'\n')
