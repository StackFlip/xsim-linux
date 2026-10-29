"""Sample the frozen display adapter route, without changing errno or copyout."""
import hashlib
from pathlib import Path

CAPSULE = Path('/mnt/DATA/xsim-linux-cache/display-lsd-r10/capsule')

def extend_config(c):
    s = c['stages']
    for role, name, suffix in (
        ('adapter', 'libxsim_kernel_sim.dylib', '/display-lsd-r10-overlay/usr/lib/system/libxsim_kernel.dylib'),
        ('kernel', 'libsystem_kernel.dylib', '/usr/lib/system/libsystem_kernel.dylib')):
        c['images'][role] = dict(image=suffix, sha256=hashlib.sha256((CAPSULE/name).read_bytes()).hexdigest(), text_vm=0, fat_offset=0)
    def stage(image, vm, capture, **kw):
        return dict(image=image, vm=vm, capture=dict(birth='thread_birth()', **capture), **kw)
    s['directory_lower'].update(remember=True, remove=['directory_result','directory_producer'], static_add=['filter_branch','directory_lower_return'])
    s['directory_lower']['capture'].update(request='attr_request("getattrlist",r)',errno='tsd_errno()')
    s['directory_lower_return']['capture'].update(copyout='attr_result(saved["directory_lower"]["request"],rax)')
    s['directory_lower_return'].update(remove=['public_entry','public_return','adapter_entry','legacy_call','option_filter','adapter_return'],static_add=['directory_result','directory_producer'])
    s.update(
        filter_branch=stage('csi',0x261a0,dict(jazz='word(rip+0x37cc8-0x261a0) & 255',attributes='opaque(r12,24)',errno='tsd_errno()'),static_add=['filter_tail']),
        filter_tail=stage('csi',0x261cf,dict(request='attr_request("getattrlist",r)',errno='tsd_errno()'),static_add=['public_entry','adapter_entry']),
        public_entry=stage('kernel',0x42d5c,dict(request='attr_request("getattrlist",r)',errno='tsd_errno()'),static_add=['public_return']),
        public_return=stage('kernel',0x42d66,dict(result='rax',errno='tsd_errno()')),
        adapter_entry=stage('adapter',0x2c70,dict(request='attr_request("getattrlist",r)',errno='tsd_errno()'),remove=['public_entry'],static_add=['adapter_at']),
        adapter_at=stage('adapter',0x2330,dict(request='attr_request("getattrlistat",r)',errno='tsd_errno()'),static_add=['attribute_copy']),
        attribute_copy=stage('adapter',0x23cb,dict(result='rax',local_attributes='opaque(rbp-0x74,24)',errno='tsd_errno()'),static_add=['legacy_call','option_filter']),
        legacy_call=stage('adapter',0x2402,dict(target='rax',request='attr_request("getattrlistat",r)'),once=False,finish=True),
        option_filter=stage('adapter',0x2527,dict(options='rbx',raw_result='rax',path='string(rbp-0x3178)',errno='tsd_errno()'),remove=['legacy_call'],static_add=['adapter_return']),
        adapter_return=stage('adapter',0x2810,dict(result='rax',errno='tsd_errno()',copyout='attr_result(saved["directory_lower"]["request"],rax)')))
    s['directory_next_result'].update(finish=False,once=True,static_add=['next_request'])
    s['next_request']=dict(vm=0x1706a5,remember=True,capture=dict(birth='thread_birth()',receiver='rdi',selector='string(rsi)'),static_add=['next_result'])
    s['next_result']=dict(vm=0x1706ab,once=False,capture=dict(birth='thread_birth()',value='rax'),finish=True)
    if __import__('os').environ.get('XSIM_DISPLAY_DATABASE_BOOTSTRAP'):
        from tools.observe_display_database_bootstrap import extend_config
        c = extend_config(c)
    return c
