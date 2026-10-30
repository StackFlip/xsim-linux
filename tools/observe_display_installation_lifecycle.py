"""Read-only original installd admission and table publication observation."""
from tools.observe_display_bootstrap_domain import SHA
NAME = 'com.apple.mobile.installd'


def config(trigger=None):
    from tools.observe_display_database_bootstrap import install_readiness_renderer
    install_readiness_renderer()
    common = dict(birth='thread_birth()', current='word(slide+0x5f970)', root='word(slide+0x5f850)')
    stages = {
        'admission': dict(vm=0x6fac, accept='string(rax) == %r' % NAME,
            select_thread=True, remember=True,
            capture=dict(common, label='string(rax)', dictionary='r12',
                         argument2='word(rbp-0x480)', argument3='r14', error_out='r15'),
            next_address='word(rbp+8)', add=['admission_return']),
        'admission_return': dict(selected_only=True, remember=True, capture=dict(common,
            import_error_out='word(rbp+0x10)', import_domain='word(rbp-0x30)',
            record='rax', error='word(saved["admission"]["error_out"]) & 0xffffffff',
            record_bytes='opaque(rax,512)'), next_address='word(rbp+8)', add=['import_return'], static_add=['attach_return','job_removal']),
        'attach_return': dict(vm=0x415c, selected_only=True, capture=dict(common,
            result='rax & 0xffffffff', record='rbx')),
        'import_return': dict(selected_only=True, capture=dict(common, record='rax',
            error='word(saved["admission_return"]["import_error_out"]) & 0xffffffff',
            record_bytes='opaque(rax,1280)'), static_add=['activation','receive']),
        'activation': dict(vm=0x1675f, accept='rdi == saved["admission_return"]["record"]',
            remember=True, capture=dict(common, record='rdi', reason='rsi & 0xffffffff',
            chain='return_chain(rbp)'), next_address='word(rbp+8)', add=['activation_return']),
        'activation_return': dict(capture=dict(common, result='rax & 0xffffffff'), static_add=['activation','receive']),
        'job_event': dict(vm=0x16563, once=False, accept='rdi == saved["admission_return"]["record"]',
            capture=dict(common, record='rdi', event='rsi & 0xffffffff', code='rdx',
                         record_bytes='opaque(rdi,1280)', chain='return_chain(rbp)')),
        'job_removal': dict(vm=0x2237c, remember=True, accept='rsi == saved["admission_return"]["record"]',
            capture=dict(common, record='rsi', domain='rdi',
                         record_bytes='opaque(rsi,1280)', chain='return_chain(rbp)'),
            next_address='word(rsp)', add=['removal_return']),
        'removal_return': dict(capture=dict(common,
            bucket='word(saved["inserted"]["bucket_address"])',
            domain='saved["job_removal"]["domain"]', record='saved["job_removal"]["record"]')),

        'inserted': dict(vm=0x29c10, remember=True, accept='string(rbx+0xa8) == %r' % NAME,
            capture=dict(common, domain='r12', record='rbx', name='string(rbx+0xa8)',
                         bucket_address='rax', bucket='word(rax)', record_bytes='opaque(rbx,256)')),
    }
    # Refresh the admitted service ownership during genuine host registration.
    stages['host_registration'] = dict(vm=0x26bfb,
        accept='string(rsi) == "com.apple.CoreSimulator.host.bootstrap_port" and "inserted" in saved',
        capture=dict(name='string(rsi)'), next_address='word(rsp)', add=['ownership'])
    stages['ownership'] = dict(capture=dict(common,
        result='rax & 0xffffffff', record='saved["admission_return"]["record"]',
        service='saved["inserted"]["record"]',
        owner='word(saved["inserted"]["record"]+0x60)',
        domain='saved["inserted"]["domain"]',
        bucket='word(saved["inserted"]["bucket_address"])',
        import_record='saved["import_return"]["record"]',
        import_error='saved["import_return"]["error"]'))
    stages['import_return']['remember']=True
    # One staged lookup route leaves room for selected activation/removal hooks.
    from tools.observe_display_installation_namespace import config as namespace
    ns=namespace(trigger or '/tmp/unset')['stages']
    for name, following in [('receive',['resolved']),('resolved',['service']),
                             ('service',['table']),('table',[]),
                             ('service_result',['reply_sent']),('reply_sent',[])]:
        spec=dict(ns[name]); spec['capture']=dict(spec['capture'])
        spec.pop('finish',None);spec.pop('remove',None)
        spec['static_add']=following
        if name=='table':
            spec.pop('next_address',None);spec.pop('add',None)
            spec['capture'].update(owner='word(word(r14+0x2b8+8*rcx)+0x60) if word(r14+0x2b8+8*rcx) else 0')
        stages[name]=spec
    stages['import_return']['static_add'] += ['host_registration']
    import os
    if os.environ.get('XSIM_DISPLAY_POST_DIAGNOSTICD') == '1':
        stages['ownership'].update(finish=True, remove=['receive','activation','activation_return','job_removal','removal_return','attach_return'])
        images={}
    elif os.environ.get('XSIM_DISPLAY_DATABASE_BOOTSTRAP') == '1':
        # Ownership remains the installation admission gate. Retire its completed
        # watches before selecting a distinct diagnostic lookup candidate.
        stages['ownership'].update(remove=['receive','activation','activation_return',
            'job_removal','removal_return','attach_return'], static_add=['diagnostic_receive'])
        def diagnostic(name, reference, following=(), **kw):
            spec=dict(ns[reference]); spec['capture']=dict(spec['capture'])
            spec.pop('finish',None);spec.pop('remove',None)
            spec['static_add']=list(following);spec.update(kw)
            stages[name]=spec
        diagnostic('diagnostic_receive','receive',['diagnostic_decoded'],
            accept='selected_send_ready() and domain_ready(%r) and mach_message(rax).get("complete",False) and (word(rax+16) >> 32) == 0x40000324 and %r in mach_message(rax).get("bytes", "")' % (str(trigger), b'com.apple.diagnosticd'.hex()))
        stages['diagnostic_receive']['capture'].update(
            wire_extent='opaque(rax,256)', receiver_birth='thread_birth()')
        diagnostic('diagnostic_decoded','decoded',
            ['diagnostic_demux_return','diagnostic_backend_error'])
        diagnostic('diagnostic_backend_error','backend_error')
        diagnostic('diagnostic_demux_return','demux_return',
            ['diagnostic_demux_error','diagnostic_reply_send'],
            remove=['diagnostic_backend_error'])
        diagnostic('diagnostic_demux_error','demux_error')
        for name in ('diagnostic_backend_error','diagnostic_demux_error'):
            stages[name]['capture'].update(key_raw='opaque(rsi,16)',reply_raw='opaque(rdi,128)')
        diagnostic('diagnostic_reply_send','reply_send',['diagnostic_reply_sent'],
            remove=['diagnostic_demux_error'])
        stages['diagnostic_reply_send']['capture']['reply_raw']='opaque(rdi,128)'
        diagnostic('diagnostic_reply_sent','reply_sent',finish=True)
        for name in ('diagnostic_decoded','diagnostic_backend_error','diagnostic_demux_return',
                     'diagnostic_demux_error','diagnostic_reply_send','diagnostic_reply_sent'):
            stages[name]['accept']='thread_birth() == saved["diagnostic_receive"]["receiver_birth"]'
        stages['diagnostic_decoded']['accept'] += ' and (rsi & 0xffffffff) == 804'
        stages['diagnostic_demux_return']['accept'] += ' and rbx == saved["diagnostic_decoded"]["request"]'
        stages['diagnostic_reply_send']['accept'] += ' and rbx == saved["diagnostic_decoded"]["request"]'
        # The original libdispatch handoff from the kevent buffer into the message
        # object the handler receives; retired once the handler has the object.
        from tools.observe_display_bootstrap_owner import DISPATCH_IMAGE, dispatch_handoff_stages
        stages.update(dispatch_handoff_stages(trigger))
        stages['ownership']['static_add'].append('diagnostic_merge')
        stages['diagnostic_receive']['remove']=['diagnostic_merge','diagnostic_created','diagnostic_dispose']
        images=dict(dispatch=DISPATCH_IMAGE)
    else: images={}

    c=dict(image='/sbin/launchd_sim', sha256=SHA, text_vm=0, fat_offset=16384,
           bootstrap_domain=True, initial=['admission','inserted'], stages=stages, max_events=32)
    if images: c['images']=images
    return c


def main():
    from tools import observe_display_container_error as observer
    from tools import observe_display_notifyd as watcher
    original=observer.config
    observer.config=lambda service='lsd': config(__import__('os').environ.get('XSIM_DISPLAY_DOMAIN_TRIGGER')) if service=='bootstrap-domain' else original(service)
    watcher.main()

if __name__=='__main__': main()
