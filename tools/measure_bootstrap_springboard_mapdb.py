"""Stage original SpringBoard and observe its first mapdb exchange on bootstrap."""
import json
from pathlib import Path
import shutil
import sys
import threading
import time
import traceback

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tools import measure_bootstrap_log_stream as previous
from tools.observe_native_getcwd import record

c = previous.c
prior = previous.prior
ROOT = c.LARGE / 'bootstrap-springboard-mapdb-20261102-r11'
SELF = '/workspace/tools/measure_bootstrap_springboard_mapdb.py'
BEFORE = '26e49b8d8aa0a910b1b48583f568302b8bf51ed63bc2331c320f32781c27c3e0'
PROVIDER = '68103aa787c26aa93493b8b603b91baaa43e44769b56b7c5c4315579b6d9e1ed'
CS = dict(image='/System/Library/Frameworks/CoreServices.framework/CoreServices',
    sha256='f5c71c6e76b7564fac5342fb7be146862975ee07694aac8bd2c32f0f3e5207be', text_vm=0, fat_offset=16384)
XPC = dict(image='/usr/lib/system/libxpc.dylib',
    sha256='e039e79b5d2ab833472a0c0b091117b83c8ce30104e83dc2e3d17dbbe4d3a313', text_vm=0, fat_offset=16384)
FN = dict(image='/System/Library/Frameworks/Foundation.framework/Foundation',
    sha256='1cb3f62a9e8ccfb1b01e456beefb6affc2f6d1ba22c7c8c401f5c7b76e1618c6', text_vm=0, fat_offset=16384)
DISPATCH = dict(image='/usr/lib/system/libdispatch.dylib',
    sha256='c8916ca8cc53d106df692b89a087324a6ce0b7b74e0772d95b6f1fbf3351c459', text_vm=0, fat_offset=16384)
SPRINGBOARD = '/RuntimeRoot/System/Library/CoreServices/SpringBoard.app/SpringBoard'
SIGNED = '(rax & 0xffffffff)-0x100000000 if rax & 0x80000000 else rax & 0xffffffff'


def configuration(process, role):
    cfg = dict(CS, pid=process['pid'], start_ticks=process['start'],
        images=dict(cs=CS, xpc=XPC, foundation=FN, dispatch=DISPATCH),
        max_events=256, profile_seconds=750, sample_interval=5, stages={})
    s = cfg['stages']
    def site(name, vm, capture=None, **options):
        s[name] = dict(vm=vm, capture=dict(birth='thread_birth()', **(capture or {})), **options)
    if role == 'lsd':
        cfg['initial'] = ['listener', 'read_request', 'wire_receive']
        site('listener', 0xf7e3c, dict(listener='rdx', connection='rcx', caller='word(rsp)'),
            next_address='word(rsp)', add=['listener_return'])
        site('listener_return', 0, dict(accepted='rax & 255'))
        site('wire_receive', 0x14f7, dict(connection='r15', wire='mach_message(rsi)'),
            image='xpc', once=False)
        site('read_request', 0xf0a3a, dict(client='rdi', completion='rdx',
            completion_head='opaque(rdx,80)', chain='return_chain(rbp)'), remember=True,
            static_add=['reply_bridge'], next_address='word(rsp)', add=['handler_return'])
        site('handler_return', 0, dict(result='rax'))
        site('reply_bridge', 0xf0be6, dict(block='rdi', store='rsi', node='rdx', error='rcx'),
            next_address="word(saved['read_request']['completion']+16)", add=['server_completion'])
        site('server_completion', 0, dict(block='rdi', store='rsi', url='rdx',
            endpoint='rcx', blocking='r8', error='r9'), static_add=['reply_wire'])
        site('reply_wire', 0xcd56, dict(connection='rbx', serializer='r15', wire='mach_message(rax)'),
            image='xpc', remove=['wire_receive'], static_add=['reply_sent'])
        site('reply_sent', 0xcde8, dict(reason='word(rbp-0x38)', mach_result='word(rbp-0x2c) & 0xffffffff'),
            image='xpc')
    elif role == 'springboard':
        cfg['initial'] = ['copy_store', 'completion', 'lookup', 'sync']
        site('copy_store', 0xfa21d, dict(args='[rdi,rsi,rdx,rcx,r8]', chain='return_chain(rbp)'), select_thread=True)
        site('completion', 0xfaeaa, dict(block='rdi', store='rsi', url='rdx',
            endpoint='rcx', blocking='r8', error='r9', chain='return_chain(rbp)'),
            remove=['lookup','sync','serialized','send','sent','receive','received','xpc_return','foundation_error'])
        site('sync', 0xdd31, dict(connection='rdi', dictionary='rsi', caller='word(rsp)'),
            image='xpc', selected_only=True, remember=True, static_add=['serialized'])
        site('serialized', 0xdda2, dict(connection='r15', serializer='r14',
            wire='mach_message(rax)'), image='xpc', selected_only=True, static_add=['send'])
        site('lookup', 0x3862, dict(name='string(rdi)', caller='word(rsp)', chain='return_chain(rbp)'),
            image='xpc', accept='string(rdi) == "com.apple.lsd.mapdb"', remember=True,
            remove=['send'], static_add=['lookup_request'], next_address='word(rsp)', add=['endpoint_return'])
        lookup_thread = "thread_birth()['ptid']==saved['lookup']['thread']"
        site('lookup_request', 0x395e, dict(routine='rdi & 0xffffffff', reply_out='rdx'),
            image='xpc', accept=lookup_thread, remember=True, static_add=['pipe'])
        site('pipe', 0x32db, dict(pipe='rdi', routine='rsi', reply_out='rcx'),
            image='xpc', accept=lookup_thread, remember=True, static_add=['lookup_mach','pipe_return'])
        site('lookup_mach', 0x242a6, dict(message='rdi', wire='mach_message(rdi)', options='rsi',
            send_size='rdx', receive_size='rcx', receive_name='r8'), image='xpc',
            accept=lookup_thread, remember=True, static_add=['lookup_mach_return'])
        site('lookup_mach_return', 0x242ab, dict(mach_result='rax & 0xffffffff',
            wire='mach_message(saved["lookup_mach"]["message"])'), image='xpc',
            accept=lookup_thread, static_add=['lookup_mach'])
        site('pipe_return', 0x32e0, dict(result=SIGNED), image='xpc', accept=lookup_thread,
            remove=['lookup_mach','lookup_mach_return'], static_add=['lookup_api_return'])
        site('lookup_api_return', 0x3963, dict(code=SIGNED), image='xpc', accept=lookup_thread)
        site('endpoint_return', 0, dict(code=SIGNED), accept=lookup_thread,
            static_add=['send','receive','xpc_return'])
        site('send', 0x20d84, dict(vectors='opaque(rdi,48)', wire='mach_message(word(rdi))',
            packed='[rdi,rsi,rdx,rcx,r8,r9]', stack_args='opaque(rsp,16)'),
            image='dispatch', selected_only=True, static_add=['sent'])
        site('sent', 0x20d89, dict(mach_result='rax & 0xffffffff'), image='dispatch',
            selected_only=True, static_add=['send'])
        site('receive', 0x1cb46, dict(buffer='rdi', options='rsi', send_size='rdx',
            capacity='rcx', receive_name='r8', timeout='r9'), image='dispatch', selected_only=True,
            remember=True, static_add=['received'])
        site('received', 0x1cb4b, dict(mach_result='rax & 0xffffffff',
            wire='mach_message(saved["receive"]["buffer"]) if rax==0 else None'),
            image='dispatch', selected_only=True, static_add=['receive'])
        site('xpc_return', 0xde1d, dict(message='rax', reason='word(rbp-0x40)',
            mach_result='word(rbp-0x2c) & 0xffffffff'), image='xpc', selected_only=True,
            remove=['send','sent','receive','received'], static_add=['foundation_error'])
        site('foundation_error', 0xb6fd5c, dict(event='opaque(r15,64)', code_instruction='opaque(rip,24)',
            args='[rdi,rsi,rdx,rcx,r8,r9]'), image='foundation')
    else:
        raise ValueError('unknown original role')
    return cfg


def render(config, source_root=None):
    script = previous.render(config, source_root)
    script = script.replace("emit('fault_delivery',signal=last_signal)",
        "emit('fault_delivery',signal=last_signal,pc=int(gdb.parse_and_eval('$pc')),chain=return_chain(int(gdb.parse_and_eval('$rbp'))),stack=opaque(int(gdb.parse_and_eval('$rsp')),1024))")
    # A fatal original trap can reap a thread between the final snapshot's
    # thread list and register read. Preserve that refusal and the final receipt.
    marker = 'finally:\n    signal.signal(signal.SIGINT, signal.SIG_IGN)\n    profile_stop.set()\n'
    head, cleanup = script.rsplit(marker, 1)
    cleanup, result = cleanup.split("    state['elapsed_seconds']=", 1)
    guarded = '    try:\n' + ''.join('    '+line if line.strip() else line
                                     for line in cleanup.splitlines(keepends=True))
    guarded += '''    except Exception as cleanup_error:
        state['cleanup_error']=repr(cleanup_error)
        state['error']=state.get('error') or repr(cleanup_error)
        state['outcome']='observer-error'
        try:
            if gdb.selected_inferior().pid:
                state['detach']=gdb.execute('detach',to_string=True)
        except Exception as detach_error:
            state['detach_error']=repr(detach_error)
'''
    return head + marker + guarded + "    state['elapsed_seconds']=" + result


def stage():
    from tools.prepare_simulator_bootstrap import regenerate_springboard_service
    config = prior.PREPARED/'configuration'
    assert c.sha(config/'manifest.json') == BEFORE
    assert c.sha(prior.PREPARED/'provider/snapshot.json') == PROVIDER
    shutil.copytree(config, ROOT/'configuration-before')
    shutil.copy2(prior.PREPARED/'run-spec.json', ROOT/'run-spec-before.json')
    regenerate_springboard_service(config, ROOT/'regenerated')
    before = {str(p.relative_to(config)):c.sha(p) for p in config.rglob('*') if p.is_file()}
    for source in (ROOT/'regenerated').rglob('*'):
        if source.is_file():
            target = config/source.relative_to(ROOT/'regenerated')
            if target.exists() and c.sha(target) == c.sha(source): continue
            target.parent.mkdir(parents=True, exist_ok=True)
            if target.exists(): target.chmod(0o644)
            shutil.copyfile(source,target); target.chmod(0o444)
    spec = json.loads((prior.PREPARED/'run-spec.json').read_text())
    spec['manifest_sha256'] = c.sha(config/'manifest.json')
    c.save(prior.PREPARED/'run-spec.json',spec)
    after = {str(p.relative_to(config)):c.sha(p) for p in config.rglob('*') if p.is_file()}
    assert {n for n in before if before[n] != after[n]} == {'manifest.json'}
    assert set(after)-set(before) == {'jobs/com.apple.SpringBoard.plist'}
    c.save(ROOT/'composition.json',dict(before=BEFORE,after=spec['manifest_sha256'],
        installed_snapshot_sha256=PROVIDER,prefix=str(prior.PREFIX),files_before=before,files_after=after))


def capture(output):
    from tools.observe_bootstrap_container_result import controlled_debugger
    from tools.observe_bootstrap_bundle_node import configuration as mapped_config
    output = Path(output); c.OUT = output
    c.save(output/'observer-required.json',dict(unix_time=time.time()))
    (output/'launchd-armed').touch()
    errors = []
    def observe(role, suffix):
        try:
            deadline = time.monotonic()+650
            while time.monotonic() < deadline:
                if (output/'observer-stop-request.json').exists():
                    raise RuntimeError('owner cleanup before '+role+' discovery')
                selected = None
                for process in c.census():
                    if process['comm'] != 'mldr' or process['state'] == 'Z': continue
                    try: maps = Path('/proc',str(process['pid']),'maps').read_text()
                    except OSError: continue
                    cfg = configuration(process,role)
                    if all(any('r-x' in row and row.endswith(image['image']) for row in maps.splitlines())
                           for image in [cfg,*cfg['images'].values()]) and any(
                           'r-x' in row and row.endswith(suffix) for row in maps.splitlines()):
                        selected = process,maps,cfg; break
                if selected: break
                time.sleep(.1)
            else: raise RuntimeError('no original '+role+' mappings')
            process,maps,cfg = selected
            source = c.RT/suffix.removeprefix('/RuntimeRoot/')
            digest = c.sha(source)
            proof = c.authenticate_original(process,maps,suffix,digest)
            c.save(output/(role+'-identity.json'),dict(process=process,maps=maps,proof=proof,sha256=digest))
            cfg['images'].update(mapped_config(process,maps)['images'])
            cfg.update(stop_path=str(output/'observer-stop-request.json'),release_path=str(output/(role+'-armed')))
            c.save(output/(role+'-config.json'),cfg)
            script = output/(role+'.gdb'); script.write_text(render(cfg,c.ROOT))
            debugger = prior.prior.m.DEBUGGER
            assert c.sha(debugger) == 'fe31575e5f07065869db9d9b1e1b49892370a18dd8771d019443aa2fd59d2074'
            result = controlled_debugger([str(debugger),'-q','-nx','-batch','-p',str(process['pid']),'-x',str(script)],
                output/'observer-stop-request.json',800,output/(role+'.stdout'),output/(role+'.stderr'))
            c.save(output/(role+'-debugger.json'),result)
            rows = [json.loads(line.split(' ',1)[1]) for line in (output/(role+'.stdout')).read_text().splitlines()
                    if line.startswith('XSIM_REGISTRATION_RESULT ')]
            assert result['exit_code']==0 and len(rows)==1 and rows[0]['error'] is None, (role,result,rows)
            status = Path('/proc',str(process['pid']),'status').read_text()
            assert '\nTracerPid:\t0\n' in status
            c.save(output/(role+'-detach.json'),dict(process=process,validated=True,tracer_pid=0,outcome=rows[0]['outcome']))
        except BaseException as error:
            errors.append(dict(role=role,error=repr(error),traceback=traceback.format_exc()))
    workers = [threading.Thread(target=observe,args=pair) for pair in (
        ('lsd','/RuntimeRoot/usr/libexec/lsd'),('springboard',SPRINGBOARD))]
    for worker in workers: worker.start()
    for worker in workers: worker.join()
    c.save(output/'dual-observer.json',dict(errors=errors))
    if not errors:
        text = (output/'lsd.stdout').read_text()
        for name in ('user-resource.stdout','registration-observer.stdout'):(output/name).write_text(text)
        c.save(output/'observer-detach-validation.json',dict(completed=True,validated=True,tracer_pid=0))
    c.save(output/'observer-finished.json',dict(unix_time=time.time(),errors=errors))
    if errors: raise RuntimeError(errors)


def marker_lifetime(output, prepared, prefix):
    marker = Path(prefix)/'.init.pid'
    if not marker.exists(): return None
    pid = int(marker.read_text())
    roots = [ROOT,c.LARGE/'bootstrap-diagnosticd-filter-20261102-r10',previous.ROOT]
    rows = [json.loads(p.read_text())['server'][0] for root in roots
            for p in root.glob('artifacts/run*/candidate-owner.stdout')]
    matches = {(r['pid'],r['start']):r for r in rows if r['pid']==pid and r['argv'][1]==prefix}
    if len(matches)==1: return next(iter(matches.values()))
    return BASE_MARKER(output,prepared,prefix)


BASE_MARKER = previous.marker_lifetime


def main():
    ROOT.mkdir(exist_ok=True)
    if '--record' in sys.argv:
        i=sys.argv.index('--record'); return record(ROOT,sys.argv[i+1],sys.argv[i+2:],10800).returncode
    if '--stage' in sys.argv: return stage()
    previous.ROOT = ROOT; previous.SELF = SELF
    previous.capture = capture; prior.stage.capture = capture
    previous.marker_lifetime = marker_lifetime
    original_run = c.run
    def routed(label,command,*args,**kwargs):
        if label in ('original-run','volume-observation') and args: args=(1300,*args[1:])
        if label=='original-run':
            command=list(command);command[command.index('--post-helper-seconds')+1]='1000'
        return original_run(label,command,*args,**kwargs)
    c.run=routed
    return previous.main()


if __name__=='__main__': sys.exit(main())
