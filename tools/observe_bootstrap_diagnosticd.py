"""Bounded, read-only hardware capture of both diagnosticd lookup boundaries."""
from tools.observe_display_container_error import render as pending_render

XPC = dict(image='/RuntimeRoot/usr/lib/system/libxpc.dylib',
           sha256='e039e79b5d2ab833472a0c0b091117b83c8ce30104e83dc2e3d17dbbe4d3a313', text_vm=0, fat_offset=16384)
LAUNCHD = dict(image='/sbin/launchd_sim',
               sha256='8ec3fd5577d59c4b44a0b18c3b60790ea5834ec99a8751254eb94f8e4b7a34c3', text_vm=0, fat_offset=16384)


def configuration(process, role):
    cfg = dict(XPC if role == 'lsd' else LAUNCHD,
               pid=process['pid'], start_ticks=process['start'], max_events=1024)
    s = cfg['stages'] = {}
    def stage(name, vm, capture, following=(), **kw):
        s[name] = dict(vm=vm, capture=dict(birth='thread_birth()', **capture),
                       remember=True, static_add=list(following), **kw)
    if role == 'lsd':
        cfg['images'] = dict(cs=dict(image='/System/Library/Frameworks/CoreServices.framework/CoreServices',
            sha256='f5c71c6e76b7564fac5342fb7be146862975ee07694aac8bd2c32f0f3e5207be', text_vm=0, fat_offset=16384))
        cfg['initial'] = ['registration_entry', 'registration_return']
        stage('registration_entry', 0xabfdb, dict(args='[rdi,rsi,rdx,rcx,r8,r9]',
              chain='return_chain(rbp)'), ['lookup'], image='cs')
        stage('registration_return', 0xabfe0, dict(status='(rax & 0xffffffff)-0x100000000 if rax & 0x80000000 else rax & 0xffffffff',
              chain='return_chain(rbp)'), image='cs', finish=True)
        stage('lookup', 0x3862, dict(name='string(rdi)', args='[rsi,rdx,rcx,r8,r9]',
              caller='word(rsp)', chain='return_chain(rbp)', reply_out='word(rsp+16)'),
              ['request'], accept='string(rdi) == "com.apple.diagnosticd"',
              select_thread=True, next_address='word(rsp)', add=['endpoint_return'])
        stage('request', 0x395e, dict(routine='rdi & 0xffffffff', request='rsi',
              reply_out='rdx', before='opaque(rdx,8)'), ['pipe_call'], selected_only=True)
        stage('pipe_call', 0x32db, dict(pipe='rdi', pipe_head='opaque(rdi,64)',
              routine='rsi & 0xffffffff', request='rdx', reply_out='rcx', flags='r8'),
              ['mach_call', 'pipe_return'], selected_only=True)
        stage('mach_call', 0x242a6, dict(message='rdi', wire='mach_message(rdi)',
              options='rsi & 0xffffffff', send_size='rdx & 0xffffffff',
              receive_limit='rcx & 0xffffffff', receive_port='r8 & 0xffffffff',
              timeout='r9 & 0xffffffff', notify='word(rsp) & 0xffffffff'),
              ['mach_return'], selected_only=True)
        stage('mach_return', 0x242ab, dict(status='rax & 0xffffffff',
              wire='mach_message(saved["mach_call"]["message"])', entry='saved["mach_call"]'),
              ['mach_call'], selected_only=True)
        stage('pipe_return', 0x32e0, dict(status='rax & 0xffffffff',
              slot='opaque(saved["pipe_call"]["reply_out"],8)'), ['api_return'],
              selected_only=True, remove=['mach_call', 'mach_return'])
        stage('api_return', 0x3963, dict(status='rax & 0xffffffff',
              slot='opaque(saved["request"]["reply_out"],8)'), selected_only=True)
        stage('endpoint_return', 0, dict(status='rax & 0xffffffff',
              entry='saved["lookup"]'), ['lookup'], selected_only=True,
              remove=['request', 'pipe_call', 'pipe_return', 'api_return', 'mach_call', 'mach_return'])
    else:
        cfg['initial'] = ['receive']
        stage('receive', 0x3b21a, dict(port='rbx & 0xffffffff', wire='mach_message(rax)',
              trailer='opaque(rax+((word(rax) >> 32)+3 & ~3),68)'), ['decoded'],
              accept='registration_ready() and mach_message(rax).get("id") == 0x40000324 and "636f6d2e6170706c652e646961676e6f737469636400" in mach_message(rax).get("bytes","")', select_thread=True)
        stage('decoded', 0x3b27c, dict(port='rdi & 0xffffffff', routine='rsi & 0xffffffff',
              request='rdx'), ['handler', 'demux_return'], selected_only=True)
        stage('handler', 0x2bb94, dict(domain='rdi', audit='opaque(rsi,32)', request='rdx',
              reply_out='rcx', domain_flags='opaque(rdi+0x3e0,4)', pending='opaque(rdi+0xc4,2)'),
              ['service'], selected_only=True)
        stage('service', 0x26438, dict(domain='rdi', name='string(rsi)', flags='rcx',
              audit='opaque(word(rsp+8),32)'), selected_only=True,
              next_address='word(rsp)', add=['service_return'])
        stage('service_return', 0, dict(record='rax', status='rdx & 0xffffffff'),
              ['backend_error'], selected_only=True)
        stage('backend_error', 0x2e980, dict(reply='rdi', key='string(rsi)', error='rdx'), selected_only=True)
        stage('demux_return', 0x3aff3, dict(status='rax & 0xffffffff', request='rbx',
              reply='word(rbp-0x78)'), ['reply_send'], selected_only=True,
              remove=['handler', 'service', 'service_return', 'backend_error'])
        stage('reply_send', 0x3b097, dict(reply='rdi', request='rbx'),
              ['reply_sent'], selected_only=True)
        stage('reply_sent', 0x3b09c, dict(status='rax & 0xffffffff'), ['receive'],
              selected_only=True)
    return cfg


def render(config, source_root=None):
    script = pending_render(config)
    if source_root is not None:
        # The shared renderer's default is the repo containing its own module.
        assert str(source_root) == str(__import__('pathlib').Path(__file__).resolve().parents[1])
    helper = '''def registration_ready():
    path=CONFIG.get('registration_ready')
    return path is None or pathlib.Path(path).exists()
'''
    script=script.replace('def evaluate(expression, registers):',helper+'\ndef evaluate(expression, registers):')
    script=script.replace('word=word, string=string,','registration_ready=registration_ready, word=word, string=string,')
    script=script.replace('            emit(self.role,registers=r,thread=tid,**values)',
        "            emit(self.role,registers=r,thread=tid,**values)\n            if self.role=='registration_entry' and CONFIG.get('registration_ready'):\n                pathlib.Path(CONFIG['registration_ready']).write_text(json.dumps(dict(pid=pid,start=start,monotonic_ns=time.monotonic_ns())))")
    needle = "            if spec.get('select_thread'): selected_thread=tid"
    assert needle in script
    return script.replace(needle,
        "            if spec.get('accept') and not evaluate(spec['accept'],r): return False\n" + needle)
