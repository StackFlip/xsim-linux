"""Read original store syscalls and the subsequent NSXPC seeding decision."""
from tools import measure_bootstrap_springboard_mapdb as ui
from tools.measure_bootstrap_applications_scan import ICL
from tools.observe_bootstrap_store_replace import STORE, SIGNED
from tools.measure_bootstrap_log_stream import render


# The server maps its prefix alias, not the container installation pathname.
# The hardware engine authenticates the selected backing against this exact hash.
KERNEL = dict(image='/libsystem_kernel.dylib',
              sha256='46f6160404cf871e976b520e00ff854059785526e8aba507e7b5f32dcc0a0b83',
              text_vm=0, fat_offset=0)


def configuration(process, role='lsd'):
    if role != 'lsd':
        raise ValueError('only original lsd is observed')
    cfg = dict(ui.CS, pid=process['pid'], start_ticks=process['start'],
               images=dict(cs=ui.CS, icl=ICL, store=STORE, kernel=KERNEL, xpc=ui.XPC),
               initial=['store_replace'], stages={}, max_events=4096,
               profile_seconds=5400, observer_seconds=5400, sample_interval=10)
    s = cfg['stages']
    s['store_replace'] = dict(image='store', vm=0x18b8c, select_thread=True,
        capture=dict(selector='string(rsi)', original_url='rdx', temporary_url='rcx', options='r9',
                     chain='return_chain(rbp)'), static_add=['store_return', 'bsd_entry'])
    s['bsd_entry'] = dict(image='kernel', vm=0x5002c, selected_only=True, remember=True,
        capture=dict(number='rax', arguments='[rdi,rsi,rdx,rcx,r8,r9]',
            path='string(rdi) if rax in (5,10,12,15,16,33,34,128,188,190,220,221,234,236,238,240,242) else None',
            at_path='string(rsi) if rax in (463,464,469,470,488) else None',
            attribute_name='string(rsi) if rax in (234,235,236,237,238,239) else None',
            attributes='attrlist(rsi) if rax in (220,221) else None',
            buffer='opaque(rdx,256 if rcx>256 else rcx) if rax in (220,221,234,236) else None',
            chain='return_chain(rbp)'), next_address='word(rsp)', add=['bsd_return'])
    s['bsd_return'] = dict(vm=0, selected_only=True,
        capture=dict(raw_result=SIGNED, request="saved['bsd_entry']"), static_add=['bsd_entry'])
    s['store_return'] = dict(image='store', vm=0x18b92, selected_only=True,
        capture=dict(success='rax & 255', error='opaque(word(rbp-0xa8),128)'),
        remove=['bsd_entry', 'bsd_return'],
        static_add=['installd_lookup', 'request_send', 'seeding_complete'])
    s['installd_lookup'] = dict(image='xpc', vm=0x3862, remember=True,
        accept='string(rdi)=="com.apple.mobile.installd"',
        capture=dict(name='string(rdi)', caller='word(rsp)', chain='return_chain(rbp)'),
        next_address='word(rsp)', add=['installd_lookup_return'])
    s['installd_lookup_return'] = dict(vm=0,
        accept="thread_birth()['ptid']==saved['installd_lookup']['thread']",
        capture=dict(code=ui.SIGNED, request="saved['installd_lookup']"))
    # This is the actual Objective-C send to the original remote proxy.
    s['request_send'] = dict(image='icl', vm=0x3d07a, remember=True,
        capture=dict(proxy='rdi', selector='string(rsi)', options='rdx',
                     options_bytes='opaque(rdx,16)', target_uid='word(rdx+8) & 0xffffffff',
                     completion='rcx', completion_invoke='word(rcx+16)', chain='return_chain(rbp)'),
        next_address='word(rcx+16)', add=['container_reply'])
    s['container_reply'] = dict(vm=0,
        capture=dict(block='rdi', error='rsi', error_bytes='opaque(rsi,128)',
                     request="saved['request_send']", chain='return_chain(rbp)'))
    s['seeding_complete'] = dict(vm=0xb7f66,
        capture=dict(builder='rdi', complete='rdx & 255', chain='return_chain(rbp)'),
        static_add=['seed_check', 'seed_store'])
    s['seed_store'] = dict(image='store', vm=0x18b8c,
        capture=dict(selector='string(rsi)', original_url='rdx', temporary_url='rcx'),
        static_add=['seed_store_return'])
    s['seed_store_return'] = dict(image='store', vm=0x18b92,
        capture=dict(success='rax & 255', error='opaque(word(rbp-0xa8),128)'))
    s['seed_check'] = dict(vm=0x1c1802, remember=True,
        capture=dict(database='rdi', caller='word(rsp)', chain='return_chain(rbp)'),
        next_address='word(rsp)', add=['seed_check_return'])
    s['seed_check_return'] = dict(vm=0,
        accept="thread_birth()['ptid']==saved['seed_check']['thread']",
        capture=dict(complete='rax & 255', request="saved['seed_check']"))
    return cfg
