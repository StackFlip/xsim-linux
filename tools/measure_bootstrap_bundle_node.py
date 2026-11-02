"""One bootstrap bundle-node capture on the unchanged 297d977 composition."""
import json
import os
from pathlib import Path
import sys
import time
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from tools import receive_bootstrap_stat_family as receiving
from tools.observe_bootstrap_bundle_node import configuration, render
from tools.observe_bootstrap_volume_attributes import validate_capture_detach
from tools.observe_native_getcwd import record

m=receiving.measurement
r=m.prior.receiver
c=r.c
ROOT=c.LARGE/'bootstrap-lsd-bundle-node-20261102-r3'
SELF='/workspace/tools/measure_bootstrap_bundle_node.py'
ANALYSIS_VIEW=False
ANALYSIS_MOUNT=c.LARGE/'host-runtime-mount'


def analysis_view_commands(pid, reverse=False):
    namespace=['nsenter','--target',str(pid),'--mount','--']
    if reverse:return [namespace+['umount',str(ANALYSIS_MOUNT)]]
    return [namespace+['mount','--no-canonicalize','--make-private',str(ANALYSIS_MOUNT)],
            namespace+['mount','--no-canonicalize','--bind','/ios-mount-root',str(ANALYSIS_MOUNT)],
            namespace+['mount','--no-canonicalize','-o','remount,bind,ro',str(ANALYSIS_MOUNT)]]


def analysis_view(reverse=False):
    """Cover the unreadable analysis alias only in this owned server namespace."""
    expected=json.loads((c.OUT/'candidate-owner.stdout').read_text())['server'][0]
    current=next(p for p in c.census() if p['pid']==expected['pid'])
    prefix=c.owned_state('candidate')['names']['prefix']
    assert prefix==str(c.LARGE/'bsfr2p') and current['argv'][1]==prefix
    assert current['start']==expected['start'] and current['state']!='Z'
    proc=Path('/proc',str(current['pid']))
    assert c.sha(proc/'exe')==c.owned_state('candidate')['providers']['darlingserver']
    assert os.readlink(proc/'ns/mnt')!=os.readlink('/proc/self/ns/mnt')
    receipt=c.OUT/'analysis-view.json'
    before=(proc/'mountinfo').read_text()
    source=proc/'root/ios-mount-root'
    target=proc/'root'/str(ANALYSIS_MOUNT).lstrip('/')
    src=source.stat()
    if reverse:
        saved=json.loads(receipt.read_text())
        assert saved['server']['pid']==current['pid'] and saved['server']['start']==current['start'] and saved['installed']
        actual=target.stat()
        assert (actual.st_dev,actual.st_ino)==(src.st_dev,src.st_ino)
    else:
        try:target.stat()
        except OSError as error:
            assert error.errno==13
            refusal=dict(errno=error.errno,error=str(error))
        else:raise RuntimeError('analysis alias no longer has the measured access refusal')
        c.save(receipt,dict(server=current,prefix=prefix,source='/ios-mount-root',target=str(ANALYSIS_MOUNT),before=before,refusal=refusal,installed=False))
    for i,command in enumerate(analysis_view_commands(current['pid'],reverse)):
        c.run(('analysis-view-reverse-' if reverse else 'analysis-view-install-')+str(i),command,60)
    if reverse:
        c.save(c.OUT/'analysis-view-reversed.json',dict(server=current,mountinfo=(proc/'mountinfo').read_text(),unix_time=time.time()))
    else:
        actual=target.stat();assert (actual.st_dev,actual.st_ino)==(src.st_dev,src.st_ino)
        after=(proc/'mountinfo').read_text()
        rows=[l for l in after.splitlines() if l.split()[4]==str(ANALYSIS_MOUNT)]
        assert rows and 'ro' in rows[-1].split()[5].split(',')
        value=json.loads(receipt.read_text());value.update(installed=True,after=after,device=actual.st_dev,inode=actual.st_ino)
        c.save(receipt,value)


def mode(pin=None):
    result=receiving.mode(pin)
    r.OUT=ROOT/'artifacts'
    return result


def select_lsd(processes, read_maps):
    """A vanished unrelated child must not abort discovery of the target."""
    for process in processes:
        if process['comm']!='mldr' or process['state']=='Z':continue
        try:maps=read_maps(process['pid'])
        except OSError:continue
        if all(name in maps for name in ('/RuntimeRoot/usr/libexec/lsd','/CoreServices.framework/CoreServices','/CoreFoundation.framework/CoreFoundation','/libsystem_kernel.dylib','/usr/lib/system/libxpc.dylib')):
            return process,maps
    return None


def publish_completion(directory):
    """The container already published these root-owned files; verify only."""
    directory=Path(directory)
    value=json.loads((directory/'observer-detach-validation.json').read_text())
    if not value.get('completed'):return False
    if not value.get('validated') or value.get('tracer_pid')!=0:
        raise ValueError('capture did not validate its detach')
    if c.sha(directory/'user-resource.stdout')!=c.sha(directory/'registration-observer.stdout'):
        raise ValueError('published capture differs from authenticated source')
    return True


def capture(output):
    output=Path(output)
    c.OUT=output
    c.save(output/'observer-required.json',dict(time=time.time()))
    try:
        from tools.observe_bootstrap_container_result import controlled_debugger
        deadline=time.monotonic()+600
        while time.monotonic()<deadline:
            if (output/'wire-stop.json').exists():raise RuntimeError('owner cleanup before target')
            selected=select_lsd(c.census(),lambda pid:Path('/proc',str(pid),'maps').read_text())
            if selected:break
            time.sleep(.1)
        else:raise RuntimeError('authenticated lsd mappings unavailable')
        process,maps=selected
        proof=c.authenticate_original(process,maps,'/RuntimeRoot/usr/libexec/lsd','c80519c237800dbb3e5c06a19f2c8dcd354cff96799ff1166ebf149d95eb66a1')
        c.save(output/'lsd-identity.json',dict(process=process,maps=maps,proof=proof,time=time.time()))
        config=configuration(process,maps)
        c.save(output/'lsd-config.json',config)
        script=output/'lsd.gdb';script.write_text(render(config,c.ROOT))
        assert c.sha(m.DEBUGGER)=='fe31575e5f07065869db9d9b1e1b49892370a18dd8771d019443aa2fd59d2074'
        result=controlled_debugger([str(m.DEBUGGER),'-q','-nx','-batch','-p',str(process['pid']),'-x',str(script)],output/'wire-stop.json',900,output/'lsd.stdout',output/'lsd.stderr')
        c.save(output/'lsd-debugger.json',result)
        identity=json.loads((output/'lsd-identity.json').read_text())
        text=(output/'lsd.stdout').read_text()
        status=Path('/proc',str(identity['process']['pid']),'status').read_text()
        c.save(output/'observer-detach-validation.json',validate_capture_detach(text,result,status))
        (output/'user-resource.stdout').write_text(text)
        (output/'registration-observer.stdout').write_text(text)
    finally:
        c.save(output/'observer-finished.json',dict(time=time.time()))


def build_probe():
    out=ROOT/'probe';out.mkdir(parents=True,exist_ok=True)
    source=c.ROOT/'tools/bootstrap_bundle_probe.c';obj=out/'probe.o';exe=out/'bundle_probe_sim'
    record(out,'compile',['clang-19','--target=x86_64-apple-ios26.5-simulator','-ffreestanding','-std=c11','-O2','-Wall','-Wextra','-Werror','-fno-stack-protector','-c',source,'-o',obj]).check_returncode()
    imports=record(out,'imports',['llvm-nm-19','--undefined-only','--just-symbol-name',obj]);imports.check_returncode()
    stub=out/'system.tbd'
    stub.write_text('--- !tapi-tbd\ntbd-version: 4\ntargets: [ x86_64-ios-simulator ]\ninstall-name: /usr/lib/libSystem.B.dylib\nexports:\n  - targets: [ x86_64-ios-simulator ]\n    symbols: [ '+', '.join(imports.stdout.decode().split())+' ]\n...\n')
    record(out,'link',['ld64.lld','-arch','x86_64','-platform_version','ios-simulator','26.5','26.5',stub,obj,'-o',exe]).check_returncode()
    c.save(out/'pins.json',dict(source_sha256=c.sha(source),executable_sha256=c.sha(exe)))


def probe_then_original():
    state=c.owned_state('candidate');prefix=state['names']['prefix'];overlay=state['names']['overlay']
    guest='/Volumes/SystemRoot'+overlay
    bundle='/System/Library/CoreServices/MobileCoreTypes.bundle'
    paths=[bundle,guest+bundle,guest+bundle+'/Info.plist',guest+bundle+'/MobileCoreTypes','/Volumes/SystemRoot'+str(c.LARGE/'bootstrap-covered-mount-repair-receiving-20261030-r5/prepared/overlay')+bundle]
    if ANALYSIS_VIEW:analysis_view()
    c.run('disk-floor-probe',['python3','/workspace/tools/disk_floor.py'])
    command=['env','DPREFIX='+prefix,'timeout','--kill-after=3','90','darling','shell','/usr/bin/env',*[n+'='+guest for n in ('DYLD_ROOT_PATH','IPHONE_SIMULATOR_ROOT','SIMULATOR_ROOT')],'/Volumes/SystemRoot'+str(ROOT/'probe/bundle_probe_sim'),*paths]
    c.run('authored-bundle-probe',command,100,False)
    c.run('disk-floor-original',['python3','/workspace/tools/disk_floor.py'])
    try:m.original_run()
    finally:
        if ANALYSIS_VIEW:analysis_view(reverse=True)


def main():
    global ANALYSIS_VIEW
    ANALYSIS_VIEW='--analysis-mount-view' in sys.argv
    sys.argv=[v for v in sys.argv if v!='--analysis-mount-view']
    ROOT.mkdir(exist_ok=True)
    if '--build-probe' in sys.argv:return build_probe()
    r.descriptor_mode=mode
    r.publish_completion=publish_completion
    m.OUT=ROOT;m.SELF=SELF;m.configuration=configuration;m.render=render;m.capture=capture
    m.prior.original_with_captures=probe_then_original
    oldrun=c.run
    def routed(label,command,*args,**kwargs):
        command=[str(c.ROOT/'tools/measure_bootstrap_bundle_node.py') if str(v)==str(c.ROOT/'tools/measure_bootstrap_mapdb.py') else v for v in command]
        if ANALYSIS_VIEW and any(str(v) in (SELF,str(c.ROOT/'tools/measure_bootstrap_bundle_node.py')) for v in command):command.append('--analysis-mount-view')
        return oldrun(label,command,*args,**kwargs)
    c.run=routed
    m.main()


if __name__=='__main__':main()
