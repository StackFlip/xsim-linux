"""Authenticated display-only container error capture, using the qualified renderer."""
import hashlib
import json
import os
from pathlib import Path
import signal
import subprocess
import time
from tools.observe_lsd_registration import render as registration_render

def render(config):
    for name, address, size in config.get("retained_reads", []):
        if not isinstance(address, int) or address < 0 or not 0 < size <= 4096:
            raise ValueError("retained read extent exceeds bound")
    from tools.observe_display_preferences_exchange import extend as exchange_extend
    script = exchange_extend(registration_render(config))
    if config.get("bootstrap_owner"):
        from tools.observe_display_bootstrap_owner import extend
        script = extend(script)
    if config.get("bootstrap_domain"):
        from tools.observe_display_bootstrap_domain import extend
        script = extend(script)
    if config.get('ca_transformer'):
        from tools.observe_display_ca_startup import extend_transformer_renderer
        script=extend_transformer_renderer(script)
    # Publish validated readiness inside GDB before a fast fixture can finish.
    # The polling parent can otherwise miss the complete armed lifetime.
    script = script.replace("    print('XSIM_REGISTRATION_ARMED '", "    if CONFIG.get('observer_ready_path'): pathlib.Path(CONFIG['observer_ready_path']).write_text(json.dumps(dict(target=CONFIG['observer_ready_target'],unix=time.time())))\n    print('XSIM_REGISTRATION_ARMED '")
    # Capture pending callers before debugger detach, including bounded waits.
    snapshot = r"""    if gdb.selected_inferior().pid:
        print('XSIM_PENDING_THREADS\n'+gdb.execute('thread apply all bt 24',to_string=True),flush=True)
        for name, address, size in CONFIG.get('retained_reads', []):
            print('XSIM_RETAINED_READ '+json.dumps(dict(name=name,unix_time=time.time(),scope='observer-owned read of retained memory; not original request entry',value=opaque(address,size))),flush=True)
        for thread in gdb.selected_inferior().threads():
            thread.switch()
            registers={n:int(gdb.parse_and_eval('$'+n)) for n in ('rip','rsp','rbp','rax','rdi','rsi','rdx','rcx','r8','r9')}
            frames=[]; address=registers['rbp']
            for index in range(24):
                frame=opaque(address,32); frames.append(frame)
                if not address or 'bytes' not in frame: break
                parent=word(address)
                if parent<=address or parent-address>1048576: break
                address=parent
            print('XSIM_PENDING_RAW '+json.dumps(dict(thread=list(thread.ptid),registers=registers,frames=frames,stack=opaque(registers['rsp'],512))),flush=True)
        if last_signal"""
    return script.replace("    if gdb.selected_inferior().pid:\n        if last_signal", snapshot)


ROOT = Path('/ios-mount-root/root/Library/Developer/CoreSimulator/Profiles/Runtimes/iOS 26.5.simruntime/Contents/Resources/RuntimeRoot')

def config(service, root=ROOT):
    if service=='springboard':
        from tools.observe_display_ca_startup import producer_config
        return producer_config()
    def image(rel):
        return dict(image='/RuntimeRoot/'+rel, sha256=hashlib.sha256((root/rel).read_bytes()).hexdigest(), text_vm=0, fat_offset=16384)
    if service == 'bootstrap-domain':
        from tools.observe_display_bootstrap_domain import config, registration_config
        domain_config=registration_config if os.environ.get('XSIM_DISPLAY_REGISTER_HOST') else config
        return domain_config(os.environ['XSIM_DISPLAY_DOMAIN_TRIGGER'])
    if service == 'cfprefsd':
        c=image('usr/lib/system/libxpc.dylib')
        init=Path('/mnt/DATA/xsim-linux-cache/display-host-bridge-installable-v3/bridge/XsimRuntimeHostInitSim.dylib')
        c.update(images=dict(daemon=image('usr/sbin/cfprefsd'),initializer=dict(image='/XsimRuntimeHostInitSim.dylib',sha256=hashlib.sha256(init.read_bytes()).hexdigest(),text_vm=0,fat_offset=0)),
                 initial=['initializer','checkin'],stages={
            'initializer':dict(image='initializer',vm=0x4d0,capture=dict(caller='word(rsp)',frames='opaque(rbp,256)'),static_add=['parent_lookup','lookup_routine']),
            'parent_lookup':dict(vm=0x161ca,remember=True,capture=dict(bootstrap='rdi & 0xffffffff',name='string(rsi)',output='rdx',output_before='opaque(rdx,4)',caller='word(rsp)',frames='opaque(rbp,256)'),next_address='word(rsp)',add=['parent_return']),
            'parent_return':dict(capture=dict(result='rax & 0xffffffff',output='opaque(saved["parent_lookup"]["output"],4)',frames='opaque(rbp,256)'),static_add=['sfb_lookup']),
            'lookup_routine':dict(vm=0x32db,capture=dict(pipe='rdi',pipe_bytes='opaque(rdi,128)',routine='rsi',request='rdx',request_bytes='opaque(rdx,512)',flags='r8',global_state='opaque(word(word(slide+0x441b8)+0x18),64)'),static_add=['namespace_return','pipe_ready']),
            'pipe_ready':dict(vm=0x23720,capture=dict(pipe='r13',pipe_bytes='opaque(r13,128)',routine='r14',request='rbx'),static_add=['lookup_send']),
            'lookup_send':dict(vm=0x237ef,remember=True,capture=dict(message='rsi',send_size='rcx',options='rdx',reply_port='r8',request_wire='opaque(rsi,4096)'),remove=['namespace_return'],static_add=['lookup_receive']),
            'lookup_receive':dict(vm=0x237f4,capture=dict(result='rax & 0xffffffff',reply_wire='opaque(saved["lookup_send"]["message"],4096)'),static_add=['namespace_return']),
            'namespace_return':dict(vm=0x32e0,capture=dict(result='rax & 0xffffffff',reply='opaque(word(rbp-0x30),512)'),static_add=['lookup_error']),
            'lookup_error':dict(vm=0x3319,capture=dict(internal_error='rax',reply='word(rbp-0x30)')),
            'checkin':dict(vm=0x16187,remember=True,capture=dict(bootstrap='rdi & 0xffffffff',name='string(rsi)',output='rdx',caller='word(rsp)'),next_address='word(rsp)',add=['checkin_return']),
            'checkin_return':dict(capture=dict(result='rax & 0xffffffff',output='opaque(saved["checkin"]["output"],4)')),
            # Continuation after a successful parent lookup: the initializer's
            # actual SFB host lookup, configured-authorities record and completion,
            # then the daemon's own received XPC wire and reply sends.
            'sfb_lookup':dict(image='initializer',vm=0xac9,capture=dict(parent='rdi & 0xffffffff',name='string(rsi)'),static_add=['sfb_lookup_return']),
            'sfb_lookup_return':dict(image='initializer',vm=0xac9+5,capture=dict(result='rax & 0xffffffff',server='word(rbp-0x3c) & 0xffffffff'),static_add=['sfb_configured']),
            'sfb_configured':dict(image='initializer',vm=0xbdb,capture=dict(pid='rsi & 0xffffffff',parent='rdx & 0xffffffff',refs_before='rcx & 0xffffffff',refs_after='r8 & 0xffffffff',sfb='r9 & 0xffffffff',child_before='word(rsp) & 0xffffffff',child_after='word(rsp+8) & 0xffffffff'),static_add=['initializer_completed']),
            'initializer_completed':dict(image='initializer',vm=0x81b,capture=dict(pid='rsi & 0xffffffff',phase='string(rdx)',result='rcx & 0xffffffff',ready_mask='r8 & 0xffffffff'),remove=['checkin'],static_add=['listener_init','listener_activate','prefs_receive','prefs_reply']),
            'listener_init':dict(vm=0xf21e,once=False,capture=dict(connection='rdi',state='opaque(rdi,256)',caller='word(rsp)')),
            'listener_activate':dict(vm=0xf66e,remember=True,capture=dict(connection='rbx',name='string(rdi)',operation='rsi',flags='rcx',port_out='r8',state='opaque(rbx,256)'),remove=['listener_init'],static_add=['listener_activated']),
            'listener_activated':dict(vm=0xf673,capture=dict(result='rax & 0xffffffff',connection='rbx',port='word(rbx+0x44) & 0xffffffff',state='opaque(rbx,256)')),
            'prefs_receive':dict(vm=0x14f7,once=False,capture=dict(message='rsi',connection='r15',dispatch_message='r13',wire='mach_message(rsi)')),
            'prefs_reply':dict(vm=0xcd56,once=False,capture=dict(connection='rbx',serializer='r15',state='opaque(rbx,256)',wire='mach_message(rax)'))},max_events=128)
        return c
    if service == 'container-system':
        c=image('System/Library/PrivateFrameworks/ContainerManagerCommon.framework/ContainerManagerCommon')
        c.update(images={'mcm':image('usr/lib/system/libsystem_containermanager.dylib')},initial=['error','client_return','identity_return','platform_return'],stages={
            'error':dict(vm=0x4ba01,once=False,capture=dict(error_type='rdx',category='rcx',posix='r9',path='opaque(r8)',message='opaque(word(rsp+8))',caller='word(rsp)',frames='opaque(rbp,256)',parent_frame='opaque(word(rbp),256)')),
            'client_return':dict(vm=0x6ecd6,once=False,capture=dict(native_client='rax',error='word(rbp-0x68)',audit='opaque(rbp-0x50,32)',context='opaque(rbx,256)',frames='opaque(rbp,256)')),
            'identity_return':dict(vm=0x4da8,image='mcm',once=False,capture=dict(identity='string(rax)',identity_address='rax',audit='opaque(rbp+16,32)',client='opaque(r14,96)')),
            'platform_return':dict(vm=0x4d80,image='mcm',once=False,capture=dict(platform='rax & 0xffffffff',audit='opaque(rbp+16,32)'))})
    else:
        c=image('System/Library/Frameworks/CoreServices.framework/CoreServices')
        c.update(initial=['result','description','throw'],stages={
            'result':dict(vm=0xc0f9e,capture=dict(path='string(rax)',path_address='rax',error='word(rbp-0x448)',caller='word(rbp+8)',frames='opaque(rbp,256)')),
            'description':dict(vm=0xc102b,capture=dict(description='string(rax)',error='word(rbp-0x448)')),
            'throw':dict(vm=0xc1153,capture=dict(exception='opaque(rdi,128)',name='opaque(r12)',error='word(rbp-0x448)',caller='word(rbp+8)',frames='opaque(rbp,256)'),finish=True)})
    if service == 'lsd':
        stages = c['stages']
        stages['result'].update(remove=['description','throw'],
                                static_add=['url_constructed','user_entry'])
        stages.update(
            url_constructed=dict(vm=0xc0ff1, capture=dict(url='rax',caller='word(rbp+8)',frames='opaque(rbp,256)'),
                                 next_address='word(rbp+8)',add=['system_caller']),
            system_caller=dict(capture=dict(value='rax',frames='opaque(rbp,256)')),
            user_entry=dict(vm=0xc15b0,remember=True,capture=dict(caller='word(rbp+8)',frames='opaque(rbp,256)'),
                            remove=['system_caller'],static_add=['user_query','user_return']),
            user_query=dict(vm=0xc166b,capture=dict(query='rbx',frames='opaque(rbp,256)'),static_add=['query_result']),
            query_result=dict(vm=0xc1673,capture=dict(result='rax',frames='opaque(rbp,256)'),static_add=['user_path']),
            user_path=dict(vm=0xc1687,capture=dict(path='string(rax)',path_address='rax')),
            user_return=dict(vm=0xc15fd,capture=dict(value='rax',caller='word(rbp+8)',frames='opaque(rbp,256)'),
                             next_address='word(rbp+8)',add=['user_consumed']),
            user_consumed=dict(capture=dict(value='rax',frames='opaque(rbp,256)')))
    if service == 'lsd':
        c['images'] = dict(xpc=image('usr/lib/system/libxpc.dylib'), cf=image('System/Library/Frameworks/CoreFoundation.framework/CoreFoundation'))
        stages['system_caller'].update(remove=['user_entry'], static_add=['prefs_sync','prefs_create','prefs_lookup','directory_request'])
        stages.update(
            directory_request=dict(vm=0x170143,capture=dict(receiver='rdi',selector='string(rsi)',path='rdx',path_head='opaque(rdx,128)',error_out='r9',birth='thread_birth()'),static_add=['directory_result']),
            directory_result=dict(vm=0x170149,capture=dict(value='rax',error='word(rbp-0x198)',error_head='opaque(word(rbp-0x198),128)',birth='thread_birth()')),
            after_log=dict(vm=0x1701bf,once=False,remove=['consumer_return'],capture=dict(error='word(rbp-0x128)',contents='word(rbp-0x120)',birth='thread_birth()',chain='return_chain(rbp)'),finish=True),
            prefs_create=dict(image='xpc',vm=0xd558,once=False,
                capture=dict(name='string(rdi)',flags='rdx',caller='word(rsp)',frames='opaque(rbp,384)')),
            prefs_sync=dict(image='xpc',vm=0xdd31,remember=True,
                capture=dict(connection='rdi',dictionary='rsi',connection_bytes='opaque(rdi,320)',entry_dictionary='opaque(rsi,512)',caller='word(rsp)',frames='opaque(rbp,512)'),
                next_address='word(rsp)',add=['prefs_return'],static_add=['prefs_serialized']),
            prefs_serialized=dict(image='xpc',vm=0xddb7,
                capture=dict(connection='r15',dictionary='word(rbp-0x38)',dispatch_message='r14',message='r13',wire='mach_message(rax)',connection_bytes='opaque(r15,320)',frames='opaque(rbp,512)'),remove=['prefs_create'],static_add=['prefs_reply_wire']),
            prefs_reply_wire=dict(image='xpc',vm=0xde66,capture=dict(connection='r15',wire='mach_message(rax)')),
            prefs_lookup=dict(image='xpc',vm=0x3862,remember=True,
                capture=dict(name='string(rdi)',bootstrap='rsi',lookup_type='rdx',handle='rcx',flags='r9',output='word(rsp+8)',caller='word(rsp)',frames='opaque(rbp,512)'),
                remove=['prefs_create'],next_address='word(rsp)',add=['prefs_lookup_return']),
            prefs_lookup_return=dict(capture=dict(result='rax',output='opaque(saved["prefs_lookup"]["output"],64)',frames='opaque(rbp,512)')),
            prefs_return=dict(capture=dict(reply='rax',reply_object='xpc_object(rax)',frames='opaque(rbp,512)',
                birth='thread_birth()',chain='return_chain(rbp)'),static_add=['list_reply','generation_return']),
            # Original CF consumer of that reply: the search-list handler, each
            # plist source, its shared-memory open/map and entry, then the
            # executed generation read and the next return into CoreServices.
            list_reply=dict(image='cf',vm=0x163f89,
                capture=dict(source='rdi',reply='rdx',message='rcx',connection='r8',retry='r9 & 0xffffffff',
                             error_out='word(rsp+8)',reply_object='xpc_object(rdx)',birth='thread_birth()'),
                static_add=['plist_reply','shm_open_return','shmem_return']),
            plist_reply=dict(image='cf',vm=0x1b3352,once=False,
                capture=dict(source='rdi',reply='rdx',message='rcx',connection='r8',retry='r9 & 0xffffffff',
                             error_out='word(rsp+8)',reply_head='opaque(rdx,64)',birth='thread_birth()')),
            shm_open_return=dict(image='cf',vm=0x1ca32a,
                capture=dict(fd='rax & 0xffffffff',name='string(rbx)',role='r15 & 0xffffffff',errno='tsd_errno()',birth='thread_birth()')),
            shmem_return=dict(image='cf',vm=0x1b3534,
                capture=dict(base='rax',mapping='mapping_row(rax)',source='r13',role='word(rbp-0x168) & 0xffffffff',
                             name='string(word(rbp-0x188))',birth='thread_birth()'),
                remove=['shm_open_return'],static_add=['generation_read'],
                next_stage="'entry_store' if rax else 'shmem_failed'"),
            entry_store=dict(image='cf',vm=0x1b355e,once=False,
                capture=dict(entry='rax',source='r13',ivar='r12',word='mapped_word(rax)')),
            shmem_failed=dict(image='cf',vm=0x1b383b,once=False,
                capture=dict(role='r12 & 0xffffffff',name='string(rbx)',source='r13')),
            generation_read=dict(image='cf',vm=0x164749,once=False,
                capture=dict(value='rcx & 0xffffffff',sentinel='rax & 0xffffffff',source='r14',birth='thread_birth()')),
            generation_return=dict(image='cf',vm=0x1c5289,
                capture=dict(generation='rax',birth='thread_birth()',chain='return_chain(rbp)'),
                remove=['list_reply','plist_reply','shm_open_return','shmem_return','entry_store','shmem_failed','generation_read'],
                next_address='first_return_in(rbp)',add=['consumer_return']),
            # Kept armed: this GDB stops intercepting traps/faults after a stop
            # deletes its own hardware site; finish detaches immediately.
            consumer_return=dict(once=False,capture=dict(value='rax',frames='opaque(rbp,512)',birth='thread_birth()',chain='return_chain(rbp)'),static_add=['after_log']))
    if service == 'lsd' and os.environ.get("XSIM_DISPLAY_DIRECTORY_ERROR"):
        from tools.observe_display_directory_error import extend_config
        c = extend_config(c, image)
    if service == "lsd" and os.environ.get("XSIM_DISPLAY_GETATTRLIST_BACKEND"):
        from tools.observe_display_getattrlist_backend import extend_config
        c = extend_config(c)
    c.update(max_events=128)
    return c

def dependencies_mapped(c, maps):
    # Dyld can map a whole input file read-only before creating its executable
    # segments. Match the executable row the hardware-site resolver needs.
    executable=[fields[5] for line in maps.splitlines()
                if len(fields:=line.split(maxsplit=5))==6 and 'r-x' in fields[1]]
    return all(any(path.endswith(image['image']) for path in executable)
               for image in [c,*c.get('images',{}).values()])

def attach(pid, output, timeout=1800, expected_birth=None, service='lsd', config_override=None):
    from tools.run_display_owned_server import identity, enable_subreaper
    from tools.observe_display_send import tracers
    enable_subreaper()
    out=Path(output); before=identity(pid)
    if before['birth']!=expected_birth or any(tracers(pid).values()):
        raise ValueError('target lifetime changed or target already traced')
    c=config_override if config_override is not None else config(service); c.update(pid=pid,start_ticks=expected_birth,observer_ready_path=str(out/"ready.json"),observer_ready_target=before)
    # Loaded image must be present before debugger attachment; no loader ancestor tracing.
    maps=Path('/proc',str(pid),'maps').read_text()
    (out/'pre-attachment-maps.txt').write_text(maps)
    if not dependencies_mapped(c,maps):
        raise ValueError('capture dependency not yet mapped')
    (out/'error-config.json').write_text(json.dumps(c,indent=2))
    script=out/'error.gdb';script.write_text(render(c))
    argv=['gdb','-q','-nx','-batch','-p',str(pid),'-x',str(script)]
    started=time.time();reason='completed'; observer_signals=[]
    with (out/'gdb.stdout').open('w') as stdout,(out/'gdb.stderr').open('w') as stderr:
        child=subprocess.Popen(argv,stdout=stdout,stderr=stderr)
        while child.poll() is None:
            if (out.parent/'stop').exists() or time.time()-started>timeout:
                reason='cleanup' if (out.parent/'stop').exists() else 'deadline'
                child.send_signal(signal.SIGINT)
                try:
                    child.wait(timeout=20)
                except subprocess.TimeoutExpired:
                    # Retain the wait owner when GDB misses its interrupt.
                    # SIGSTOP forces a ptrace stop; SIGINT requests the snapshot.
                    assert identity(pid)['birth'] == expected_birth
                    for target, sig in ((pid, signal.SIGSTOP), (child.pid, signal.SIGINT)):
                        os.kill(target, sig)
                        observer_signals.append(dict(pid=target,signal=int(sig),unix=time.time()))
                    try:
                        child.wait(timeout=20)
                    except subprocess.TimeoutExpired:
                        (out/'interrupt-timeout.json').write_text(json.dumps(dict(
                            command=argv,target=before,observer_pid=child.pid,
                            wait_owner=os.getpid(),observer_signals=observer_signals,
                            elapsed_seconds=time.time()-started,echild=False,
                            reason='fallback interrupt deadline exceeded'),indent=2))
                        raise
                break
            time.sleep(.02)
        code=child.wait()
    reaped=[]; deadline=time.monotonic()+5
    while True:
        try:
            orphan,status=os.waitpid(-1,os.WNOHANG)
        except ChildProcessError:break
        if orphan:reaped.append(dict(pid=orphan,status=status));continue
        if time.monotonic()>deadline:raise RuntimeError("debugger helper survived wait owner")
        time.sleep(.01)
    after=None
    try:
        after=identity(pid)
        if after['birth']==expected_birth and any(tracers(pid).values()):raise RuntimeError('debugger did not detach')
    except FileNotFoundError:pass
    (out/'command.json').write_text(json.dumps(dict(command=argv,exit_code=code,target=before,after=after,started_unix=started,finished_unix=time.time(),elapsed_seconds=time.time()-started,reason=reason,observer_signals=observer_signals,echild=True,reaped=reaped),indent=2))
    rows=[json.loads(line.split(' ',1)[1]) for line in (out/'gdb.stdout').read_text().splitlines() if line.startswith('XSIM_REGISTRATION_RESULT ')]
    if code or len(rows)!=1 or rows[0].get('error') is not None:raise RuntimeError('container error debugger failed')
    return code
