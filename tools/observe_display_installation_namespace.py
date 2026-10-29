"""Observe only the received installation lookup, without inferior calls."""
from tools.observe_display_bootstrap_domain import SHA


def config(trigger):
    s = {}
    def add(name, vm, capture, following=(), **options):
        s[name] = dict(vm=vm, capture=dict(birth='thread_birth()', **capture),
                       static_add=list(following), **options)
    add('receive', 0x3b21a, dict(port='rbx & 0xffffffff', wire='mach_message(rax)',
        dispatch_message='r12', entry='word(slide+0x5f970)'), ['decoded'],
        accept='domain_ready(%r) and (word(rax+16) >> 32) == 0x40000324 and %r in mach_message(rax).get("bytes","")' % (str(trigger), b'com.apple.mobile.installd'.hex()),
        remember=True, select_thread=True)
    add('decoded', 0x3b27c, dict(port='rdi & 0xffffffff', routine='rsi & 0xffffffff',
        request='rdx', request_bytes='opaque(rdx,512)'), ['namespace_entry'], remember=True, selected_only=True)
    add('namespace_entry', 0x28d41, dict(request='rdi', create='rsi & 255', error_out='rdx'),
        ['namespace_parsed'], remember=True, selected_only=True)
    add('namespace_parsed', 0x28d87, dict(parse_result='rax & 0xffffffff',
        type='word(rbp-0x50)', handle='word(rbp-0x48)', audit='opaque(rbp-0x70,32)'),
        ['namespace_lookup','resolved'], remember=True, selected_only=True)
    add('namespace_lookup', 0x28da8, dict(type='rdi', type_bytes='opaque(rdi,144)',
        handle='rsi', audit='opaque(rdx,32)', current='word(slide+0x5f970)', root='word(slide+0x5f850)'),
        ['namespace_result'], remember=True, selected_only=True)
    add('namespace_result', 0x28dad, dict(domain='rax', domain_bytes='opaque(rax,1024)'), selected_only=True)
    add('resolved', 0x28030, dict(domain='rax', error='word(rbp-0x24) & 0xffffffff',
        request='r14', routine='r12 & 0xffffffff', reply_out='rbx'),
        ['service','demux_return'], remember=True, selected_only=True,
        remove=['namespace_lookup','namespace_result'])
    add('service', 0x26438, dict(domain='rdi',name='string(rsi)',handle='rdx',flags='rcx',
        instance='r8',audit='opaque(word(rsp+8),32)'), ['table'],
        selected_only=True,remember=True,next_address='word(rsp)',add=['service_result'])
    add('table', 0x25b95, dict(domain='r14',name='string(rbx)',index='rcx',
        bucket='word(r14+0x2b8+8*rcx)',redirect='word(r14+0x3c8)'),
        selected_only=True,next_address='word(rbp+8)',add=['table_result'])
    add('table_result', 0, dict(record='rax',status='rdx & 0xffffffff'), selected_only=True)
    add('service_result', 0, dict(record='rax',status='rdx & 0xffffffff'),
        ['backend_error'],selected_only=True,remove=['table','table_result'])
    add('backend_error', 0x2e980, dict(reply='rdi',key='string(rsi)',error='rdx'),remember=True,selected_only=True)
    add('demux_return', 0x3aff3, dict(result='rax & 0xffffffff',request='rbx',reply='word(rbp-0x78)'),
        ['demux_error','reply_send'],selected_only=True,remove=['service','backend_error'])
    add('demux_error', 0x3b02a, dict(reply='rdi',key='string(rsi)',error='rdx'),remember=True,selected_only=True)
    add('reply_send', 0x3b097, dict(reply='rdi',request='rbx'), ['reply_sent'],
        remember=True,selected_only=True,remove=['demux_error'])
    add('reply_sent', 0x3b09c, dict(result='rax & 0xffffffff'),selected_only=True,finish=True)
    return dict(image='/sbin/launchd_sim',sha256=SHA,text_vm=0,fat_offset=16384,
                bootstrap_domain=True,initial=['receive'],stages=s,max_events=64)


def main():
    import os
    from tools import observe_display_container_error as observer
    from tools import observe_display_notifyd as watcher
    original = observer.config
    def selected(service='lsd'):
        if service == 'bootstrap-domain':
            return config(os.environ['XSIM_DISPLAY_DOMAIN_TRIGGER'])
        return original(service)
    observer.config = selected
    watcher.main()


if __name__ == '__main__':
    main()
