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
        'admission_return': dict(selected_only=True, capture=dict(common,
            record='rax', error='word(saved["admission"]["error_out"]) & 0xffffffff',
            record_bytes='opaque(rax,512)')),
        'inserted': dict(vm=0x29c10, once=False, accept='string(rbx+0xa8) == %r' % NAME,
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
