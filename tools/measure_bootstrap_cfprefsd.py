"""Bootstrap request/handler/unload capture using existing qualified engines."""
import json
import sys
import time
import threading
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tools import measure_bootstrap_mapdb as prior
from tools.observe_lsd_registration import render
from tools.observe_bootstrap_container_result import controlled_debugger
c = prior.receiver.c
OUT = c.LARGE/'bootstrap-cfprefsd-handler-measured-20261102-r1'
SELF = '/workspace/tools/measure_bootstrap_cfprefsd.py'
CF = dict(image='/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation',sha256='ec19d9e032c9bb066183cdcc90b40b1519002f5eaf62d264685f423932ecfbc9',text_vm=0,fat_offset=16384)
DEBUGGER = c.LARGE/'bootstrap-sqlite-lock-20261024-r36/observer-development/host-gdb/gdb'

def stage(vm, capture=None, **kw):
    return dict(vm=vm,capture=dict(stack='opaque(rsp,8192)',frame='rbp',**(capture or {})),**kw)

def configuration(process, maps, daemon):
    from xsim.macho import MachO
    provider=next(l.split(maxsplit=5)[5] for l in maps.splitlines() if 'r-x' in l and l.endswith('/libsystem_kernel.dylib'))
    backing=Path('/proc',str(process['pid']),'root')/provider.lstrip('/')
    kernel=dict(image=provider,sha256=c.sha(backing),text_vm=0,fat_offset=0)
    symbol=MachO.open(backing).symbols['_mach_msg_overwrite_trap_impl']
    cfg=dict(CF,pid=process['pid'],start_ticks=process['start'],max_events=20000,images=dict(kernel=kernel))
    if daemon:
        cfg['main_image']=dict(suffix='/RuntimeRoot/usr/sbin/cfprefsd',sha256='ab021660863b43efc2cc35e8be7e8d54866d0607be1f5930fa9fbf1ccea8d58e')
        cfg['initial']=['callback','handler','accept','mach']
        cfg['stages']=dict(callback=stage(0x19b6a5,dict(block='opaque(rdi,128)',event='opaque(rsi,1024)'),once=False),handler=stage(0x199c87,dict(daemon='rdi',message='opaque(rsi,4096)',peer='opaque(rdx,512)',reply_block='opaque(rcx,128)'),once=False),accept=stage(0x192be3,dict(source='opaque(rdi,512)',message='opaque(rdx,4096)'),static_add=['reply']),reply=stage(0x19b888,dict(block='opaque(rdi,128)',message='opaque(rsi,4096)'),once=False))
    else:
        cfg['image']='/System/Library/Frameworks/CoreServices.framework/CoreServices';cfg['sha256']='f5c71c6e76b7564fac5342fb7be146862975ee07694aac8bd2c32f0f3e5207be'
        cfg['images']['cf']=CF
        cfg['initial']=['registration_return','mach','xpc_return']
        cfg['images']['xpc']=dict(image='/usr/lib/system/libxpc.dylib',sha256='e039e79b5d2ab833472a0c0b091117b83c8ce30104e83dc2e3d17dbbe4d3a313',text_vm=0,fat_offset=16384)
        cfg['stages']=dict(registration_return=stage(0xabfe0,dict(status='rax & 0xffffffff'),static_add=['registration_log']),registration_log=stage(0xac01d,dict(status='rdi & 0xffffffff',path='string(rsi)')),xpc_return=stage(0xde1d,dict(object='opaque(rax,512)'),image='xpc'))
    cfg['stages']['mach']=stage(symbol,dict(buffer='rdi',options='rsi',send_size='rdx',receive_size='rcx',port='r8',wire='opaque(rdi,rdx) if 0 < rdx < 65536 else opaque(rdi,64)',receive_buffer='word(rsp+16)'),image='kernel',remember=True,select_thread=True,next_address='word(rsp)',add=['mach_return'])
    cfg['stages']['mach_return']=stage(0,dict(result='rax & 0xffffffff',entry="saved['mach']",wire="opaque(saved['mach']['receive_buffer'] or saved['mach']['buffer'],4096)"),selected_only=True,static_add=['mach'])
    return cfg

def capture_one(output, daemon, target_pid=None):
    end=time.monotonic()+600
    while time.monotonic()<end:
        if (output/'wire-stop.json').exists():raise RuntimeError('capture cancelled before target')
        for p in c.census():
            if p['comm']!='mldr' or p['state']=='Z' or (target_pid is not None and p['pid']!=target_pid):continue
            maps=Path('/proc',str(p['pid']),'maps').read_text()
            suffix='/RuntimeRoot/'+('usr/sbin/cfprefsd' if daemon else 'usr/libexec/lsd')
            if suffix not in maps or '/CoreFoundation.framework/CoreFoundation' not in maps or '/libsystem_kernel.dylib' not in maps or '/usr/lib/system/libxpc.dylib' not in maps:continue
            # Both daemons are retained separately, each authenticated below.
            if daemon:
                name='cfprefsd-'+str(p['pid'])
            else:name='lsd'
            pin='ab021660863b43efc2cc35e8be7e8d54866d0607be1f5930fa9fbf1ccea8d58e' if daemon else 'c80519c237800dbb3e5c06a19f2c8dcd354cff96799ff1166ebf149d95eb66a1'
            proof=c.authenticate_original(p,maps,suffix,pin)
            c.save(output/(name+'-identity.json'),dict(process=p,maps=maps,proof=proof,time=time.time()))
            cfg=configuration(p,maps,daemon)
            c.save(output/(name+'-config.json'),cfg)
            script=output/(name+'.gdb');script.write_text(render(cfg,c.ROOT))
            rec=controlled_debugger([str(DEBUGGER),'-q','-nx','-batch','-p',str(p['pid']),'-x',str(script)],output/'wire-stop.json',900,output/(name+'.stdout'),output/(name+'.stderr'))
            c.save(output/(name+'-debugger.json'),rec)
            return
        time.sleep(.1)
    raise RuntimeError('target unavailable: '+str(daemon))

def capture(output):
    c.OUT=Path(output)
    c.save(c.OUT/'observer-required.json',dict(time=time.time()))
    errors=[]
    def daemon():
        seen=set(); workers=[]
        while not (c.OUT/'wire-stop.json').exists():
            for proc in c.census():
                try:
                    if proc['pid'] in seen or proc['comm']!='mldr':continue
                    maps=Path('/proc',str(proc['pid']),'maps').read_text()
                    if '/RuntimeRoot/usr/sbin/cfprefsd' not in maps:continue
                    seen.add(proc['pid'])
                    def observe(pid=proc['pid']):
                        try:capture_one(c.OUT,True,pid)
                        except BaseException as e:errors.append(repr(e))
                    w=threading.Thread(target=observe);w.start();workers.append(w)
                except OSError:pass
            time.sleep(.1)
        for w in workers:w.join(25)
    worker=threading.Thread(target=daemon);worker.start()
    try:capture_one(c.OUT,False)
    finally:
        (c.OUT/'wire-stop.json').write_text('{}')
        worker.join(30)
        c.save(c.OUT/'observer-errors.json',dict(errors=errors,alive=worker.is_alive()))
        c.save(c.OUT/'observer-finished.json',dict(time=time.time()))

def main():
    prior.OUT=OUT;prior.SELF=SELF
    if '--observe' in sys.argv:return capture(sys.argv[sys.argv.index('--observe')+1])
    if '--setup' in sys.argv:return prior.setup()
    original_marker=prior.receiver.candidate_marker_lifetime
    def marker(output, prepared, prefix):
        try:return original_marker(output,prepared,prefix)
        except AssertionError:
            paths=[c.LARGE/'bootstrap-lsd-mapdb-measured-20261102-r1/artifacts/run2/candidate-owner.stdout',*OUT.glob('pre-shutdown/artifacts/run*/candidate-owner.stdout')]
            pid=int((Path(prefix)/'.init.pid').read_text())
            rows=[json.loads(p.read_text())['server'][0] for p in paths if p.exists()]
            matches=[r for r in rows if r['pid']==pid and r['argv'][1]==prefix]
            assert len(matches)==1, 'candidate marker lacks unique retained lifetime'
            return matches[0]
    prior.receiver.candidate_marker_lifetime=marker
    prior.ORIGINAL_RUN=original_run
    prior.main()

def lifecycle_original_run():
    import threading
    import shutil
    s=owned_state('candidate');prefix=s['names']['prefix'];config=Path(s['configuration'])
    log=Path(prefix)/'private/var/log/dserver.log';offset=log.stat().st_size
    save(OUT/'original-pins.json',dict(provider=s['source_snapshot_sha256'],runtime_dmg=sha('/runtime-image.dmg'),
                                     lsd=sha(RT/'usr/libexec/lsd'),agent=sha(RT/'usr/libexec/containermanagerd')))
    spec=json.loads(Path(s.get('run_spec',OLD/'future-run-spec.json')).read_text())
    assert sha(spec['helper'])==spec['helper_sha256'] and sha(spec['numeric_wrapper'])==spec['numeric_wrapper_sha256']
    assert sha(config/'manifest.json')==spec['manifest_sha256'] and sha(config/'jobs/com.apple.lsd.plist')==spec['job_sha256']
    caller=['env','DPREFIX='+prefix,'timeout','--kill-after=3','60','darling','shell','/bin/launchctl']
    if PARENT_START_OBSERVATION:
        from tools.observe_bootstrap_parent_start import cursor, delta, inputs
        parent_inputs=inputs(config,prefix)
        save(OUT/'parent-inputs.json',parent_inputs)
        label=parent_inputs['job']['Label']
        logs=([log] if not CONTAINER_RESULT else [])+[*sorted((config.parent/'device/data/Library/Logs').rglob('*'))]
        cursors=[cursor(p) for p in logs if not p.is_dir()]
        save(OUT/'parent-log-cursors.json',cursors)
        run('parent-list-before',caller+['list',label],90,False)
    stop=threading.Event();watch=threading.Thread(target=observe_originals,args=(stop,log,offset),daemon=True)
    watch.start();loaded=time.time()
    validator_watch=None
    if CLIENT_IDENTITY_OBSERVATION:
        from tools.observe_bootstrap_client_identity import watch as watch_validator
        server=json.loads((OUT/'candidate-owner.stdout').read_text())['server'][0]
        validator_watch=threading.Thread(target=watch_validator,args=(stop,OUT/'validator-samples.jsonl',server['pid']),daemon=True)
        validator_watch.start()
    try:
        run('load-original',caller+['load','/Volumes/SystemRoot'+str(config/'parent-job.plist')])
        if PARENT_START_OBSERVATION:
            run('parent-list-after-load',caller+['list',label],90,False)
            time.sleep(3)
            first=[delta(r) for r in cursors]
            save(OUT/'parent-first-disposition.json',first)
            text='\n'.join(r.get('text','') for r in first)
            # Require this attempt's concrete wrapper failure and wrong expansion.
            if ('numeric_darwin_exec exec_failed errno=2' in text and
                    prefix+'/ios-mount-root/' in text and
                    not list(OUT.glob('identity-*-launchd_sim.json'))):
                from tools.receive_bootstrap_resource_identifier import repair_overlay_links
                overlay=Path(s['names']['overlay'])
                assert overlay==LARGE/'bootstrap-lsd-resource-consumer-20261028-r1/overlay'
                run('unload-failed-parent',caller+['unload','/Volumes/SystemRoot'+str(config/'parent-job.plist')],90,False)
                repair_overlay_links(overlay,OUT/'overlay-link-repair.json')
                run('load-original-repaired',caller+['load','/Volumes/SystemRoot'+str(config/'parent-job.plist')])
                run('parent-list-after-repair',caller+['list',label],90,False)
        deadline=time.monotonic()+90
        while time.monotonic()<deadline:
            if list(OUT.glob('identity-*-launchd_sim.json')):break
            time.sleep(.1)
        else:raise RuntimeError('original launchd_sim authentication absent')
        command=spec['exact_command']
        command=[v.replace(str(OLD/'capture/caller'),str(OUT/'caller')) for v in command]
        assert command[1]=='DPREFIX='+prefix and command[8]=='-i'
        (OUT/'caller').mkdir()
        save(OUT/'request-issued.json',dict(command=command,unix_time=time.time(),requests=1,darwin_uid=1000,darwin_gid=1000))
        run('genuine-request',command,150,False)
        # Allow the loose-image loader and later agent exchange to progress.
        # The helper's alarm is not the observation deadline.
        save(OUT/'post-helper.json',dict(unix_time=time.time(),seconds=POST_HELPER_SECONDS))
        deadline=time.monotonic()+POST_HELPER_SECONDS
        while time.monotonic()<deadline:
            observation=OUT/'registration-observer.stdout'
            if RESOURCE_IDENTIFIER and observation.exists():
                text=observation.read_text()
                if 'XSIM_REGISTRATION_RESULT ' in text:
                    save(OUT/'observation-completed.json',dict(unix_time=time.time()))
                    break
            time.sleep(1)
    finally:
        if PARENT_START_OBSERVATION:
            run('parent-list-before-cleanup',caller+['list',label],90,False)
            try:
                save(OUT/'parent-current-logs.json',[delta(r) for r in cursors])
            except (OSError,ValueError) as error:
                save(OUT/'parent-current-logs-refusal.json',dict(error=repr(error)))
        if CONTAINER_RESULT:
            from tools.observe_bootstrap_container_result import join_samples
            save(OUT/'container-result-before-cleanup.json',join_samples(OUT))
        stop.set();watch.join(20)
        if validator_watch:validator_watch.join(20)
        assert not watch.is_alive(), 'passive sampler did not join before cleanup'
        assert not validator_watch or not validator_watch.is_alive()
        save(OUT/'unload-boundary.json',dict(unix_time=time.time(),load_unix=loaded))
        run('unload-original',caller+['unload','/Volumes/SystemRoot'+str(config/'parent-job.plist')],100,False)
        save(OUT/'wire-stop.json',dict(unix_time=time.time()))
        end=time.monotonic()+30
        while not (OUT/'observer-finished.json').exists() and time.monotonic()<end:time.sleep(.1)
        if (OUT/'overlay-link-repair.json').exists():
            from tools.receive_bootstrap_resource_identifier import repair_overlay_links
            repair_overlay_links(Path(s['names']['overlay']),OUT/'overlay-link-repair.json',reverse=True)
            save(OUT/'overlay-link-reversed.json',dict(passed=True,unix_time=time.time()))
        save(OUT/'dserver-windows.json',preserve_log_windows(log,OUT/'dserver.log',offset))
        if not CONTAINER_RESULT:
            shutil.copytree(config.parent/'device/data/Library/Logs',OUT/'original-logs')
        save(OUT/'original-complete.json',dict(unix_time=time.time(),log_windows_sha256=sha(OUT/'dserver-windows.json')))

from types import FunctionType
original_run = FunctionType(lifecycle_original_run.__code__, vars(c))
if __name__=='__main__':main()
