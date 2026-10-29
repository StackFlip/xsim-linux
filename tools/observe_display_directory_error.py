"""Observe original directory enumeration and its error producer without calls."""

def extend_config(c, image):
    c['images']['csi'] = image('System/Library/PrivateFrameworks/CoreServicesInternal.framework/CoreServicesInternal')
    s=c['stages']
    s['directory_request'].update(remember=True,remove=['prefs_sync','prefs_create','prefs_lookup'],
        static_add=['directory_result','directory_conversion','directory_producer'])
    def stage(vm, capture=None, **kw):
        return dict(image='csi',vm=vm,capture=dict(birth='thread_birth()',**(capture or {})),**kw)
    s.update(
        directory_conversion=stage(0x2100b,dict(url='rdi',resolve='rsi',buffer='rdx',length='rcx'),remember=True,
            static_add=['directory_converted']),
        directory_converted=stage(0x21010,dict(result='rax & 255',path='string(saved["directory_conversion"]["buffer"])'),
            static_add=['directory_lower']),
        directory_lower=stage(0x2105f,dict(path='string(rdi)',attributes='opaque(rsi,24)',size='rcx',options='r8'),
            static_add=['directory_lower_return']),
        directory_lower_return=stage(0x21064,dict(result='rax & 0xffffffff',errno='tsd_errno()')),
        directory_producer=stage(0x211ac,dict(domain='rsi',code='rdx',url='r8',
            posix_constant='word(word(rip+0x337d8-0x211ac))'),remember=True,
            static_add=['directory_error_create','directory_produced']),
        directory_error_create=stage(0x15077,dict(domain='rsi',code='rdx',count='r9',
            cocoa_constant='word(word(rip+0x337c0-0x15077))'),remember=True,static_add=['directory_error_created']),
        directory_error_created=stage(0x1507c,dict(error='rax')),
        directory_produced=stage(0x211b1,dict(error='rax')),
        error_domain=dict(image='cf',vm=0x49af2,once=False,capture=dict(error='rbx',domain='rax',birth='thread_birth()')),
        error_code=dict(image='cf',vm=0x49b32,once=False,capture=dict(error='rbx',code='rax',birth='thread_birth()')),
        directory_next=dict(vm=0x17068e,capture=dict(birth='thread_birth()',chain='return_chain(rbp)'),static_add=['directory_next_result']),
        directory_next_result=dict(vm=0x170693,once=False,capture=dict(value='rax',birth='thread_birth()'),finish=True))
    # Keep the terminal stop armed to preserve GDB's later signal handling.
    s['directory_result'].update(static_add=['after_log','error_domain','error_code'])
    s['after_log'].update(finish=False,once=True,remove=['error_domain','error_code'],static_add=['directory_next'])
    return c
