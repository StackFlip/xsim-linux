"""Read-only original installd admission and table publication observation."""
from tools.observe_display_bootstrap_domain import SHA
NAME = 'com.apple.mobile.installd'


def config(trigger=None):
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
            record_bytes='opaque(rax,1280)'), static_add=['activation']),
        'activation': dict(vm=0x1675f, accept='rdi == saved["admission_return"]["record"]',
            remember=True, capture=dict(common, record='rdi', reason='rsi & 0xffffffff',
            chain='return_chain(rbp)'), next_address='word(rbp+8)', add=['activation_return']),
        'activation_return': dict(capture=dict(common, result='rax & 0xffffffff'), static_add=['activation']),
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

        'inserted': dict(vm=0x29c10, remember=True, static_add=['job_event'], accept='string(rbx+0xa8) == %r' % NAME,
            capture=dict(common, domain='r12', record='rbx', name='string(rbx+0xa8)',
                         bucket_address='rax', bucket='word(rax)', record_bytes='opaque(rbx,256)')),
    }
    return dict(image='/sbin/launchd_sim', sha256=SHA, text_vm=0, fat_offset=16384,
                bootstrap_domain=True, initial=['admission','inserted'], stages=stages, max_events=32)


def main():
    from tools import observe_display_container_error as observer
    from tools import observe_display_notifyd as watcher
    original=observer.config
    observer.config=lambda service='lsd': config() if service=='bootstrap-domain' else original(service)
    watcher.main()

if __name__=='__main__': main()
