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
    script = registration_render(config)
    # Capture pending callers before debugger detach, including bounded waits.
    snapshot = r"""    if gdb.selected_inferior().pid:
        print('XSIM_PENDING_THREADS\n'+gdb.execute('thread apply all bt 24',to_string=True),flush=True)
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
    def image(rel):
        return dict(image='/RuntimeRoot/'+rel, sha256=hashlib.sha256((root/rel).read_bytes()).hexdigest(), text_vm=0, fat_offset=16384)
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
    c.update(max_events=128)
    return c

def dependencies_mapped(c, maps):
    return all(image['image'] in maps for image in [c,*c.get('images',{}).values()])

def attach(pid, output, timeout=1800, expected_birth=None, service='lsd', config_override=None):
    from tools.run_display_owned_server import identity, enable_subreaper
    from tools.observe_display_send import tracers
    enable_subreaper()
    out=Path(output); before=identity(pid)
    if before['birth']!=expected_birth or any(tracers(pid).values()):
        raise ValueError('target lifetime changed or target already traced')
    c=config_override if config_override is not None else config(service); c.update(pid=pid,start_ticks=expected_birth)
    # Loaded image must be present before debugger attachment; no loader ancestor tracing.
    maps=Path('/proc',str(pid),'maps').read_text()
    if not dependencies_mapped(c,maps):
        raise ValueError('capture dependency not yet mapped')
    (out/'error-config.json').write_text(json.dumps(c,indent=2))
    script=out/'error.gdb';script.write_text(render(c))
    argv=['gdb','-q','-nx','-batch','-p',str(pid),'-x',str(script)]
    started=time.time();reason='completed'
    with (out/'gdb.stdout').open('w') as stdout,(out/'gdb.stderr').open('w') as stderr:
        child=subprocess.Popen(argv,stdout=stdout,stderr=stderr)
        while child.poll() is None:
            if 'XSIM_REGISTRATION_ARMED ' in (out/'gdb.stdout').read_text() and not (out/'ready.json').exists():
                (out/'ready.json').write_text(json.dumps(dict(target=before,unix=time.time())))
            if (out.parent/'stop').exists() or time.time()-started>timeout:
                reason='cleanup' if (out.parent/'stop').exists() else 'deadline'
                child.send_signal(signal.SIGINT)
                child.wait(timeout=20)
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
    (out/'command.json').write_text(json.dumps(dict(command=argv,exit_code=code,target=before,after=after,started_unix=started,finished_unix=time.time(),elapsed_seconds=time.time()-started,reason=reason,echild=True,reaped=reaped),indent=2))
    rows=[json.loads(line.split(' ',1)[1]) for line in (out/'gdb.stdout').read_text().splitlines() if line.startswith('XSIM_REGISTRATION_RESULT ')]
    if code or len(rows)!=1 or rows[0].get('error') is not None:raise RuntimeError('container error debugger failed')
    return code
