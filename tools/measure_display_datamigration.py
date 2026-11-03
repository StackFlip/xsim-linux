"""Read-only migration and store-save sites for the owned display lifecycle.

Offsets come from R5's retained REA/Ghidra decompiles. Each independent
backboardd sequence occupies one hardware slot, even when threads interleave.
The existing signal-qualified mapdb renderer supplies snapshots and detach.
"""
import copy
from tools import measure_bootstrap_springboard_mapdb as observer


BACKBOARD = dict(image='/RuntimeRoot/usr/libexec/backboardd',
    sha256='f4e3c56c8368e2903fcb032197252e238a0670c716aadc50911b4bd4b0c5a64f',
    text_vm=0x100000000, fat_offset=16384)
DM = dict(image='/System/Library/PrivateFrameworks/DataMigration.framework/DataMigration',
    sha256='2fe30005daf6cebaecf7831eea9e763d5e645d8d130975a0f0f4e1e8a720ac89', text_vm=0, fat_offset=16384)
STORE = dict(image='/System/Library/PrivateFrameworks/CoreServicesStore.framework/CoreServicesStore',
    sha256='688fb8d8cbb2fe6cf49d233294d3cfba6dbf238cc345a5a2161298704e9cf400',
    text_vm=0, fat_offset=16384)
CSI = dict(image='/System/Library/PrivateFrameworks/CoreServicesInternal.framework/CoreServicesInternal',
    sha256='291d08eefd4157b20fc158d860876a90fd31c0e3a1f365be9cdb81e18fe3c9c2', text_vm=0, fat_offset=16384)


def configuration(process, role):
    if role == 'lsd':
        cfg = observer.configuration(process, 'lsd')
        cfg['images'].update(store=STORE, csi=CSI)
        cfg['initial'] = ['store_replace', 'seeding_complete', 'installd_lookup']
        cfg['stages'] = dict(
            store_replace=dict(image='store', vm=0x18b8c, select_thread=True,
                capture=dict(selector='string(rsi)', original_url='rdx', temporary_url='rcx',
                    options='r9', chain='return_chain(rbp)'),
                static_add=['store_return', 'renamex']),
            renamex=dict(image='csi', vm=0x2449b, selected_only=True, remember=True,
                capture=dict(source='string(rdi)', destination='string(rsi)', flags='rdx',
                    chain='return_chain(rbp)'), static_add=['renamex_return']),
            renamex_return=dict(image='csi', vm=0x244a0, selected_only=True,
                capture=dict(result=observer.SIGNED, errno='tsd_errno()', request="saved['renamex']")),
            store_return=dict(image='store', vm=0x18b92, selected_only=True,
                capture=dict(success='rax & 255', error='opaque(word(rbp-0xa8),128)'),
                remove=['renamex', 'renamex_return']),
            seeding_complete=dict(vm=0xb7f66,
                capture=dict(builder='rdi', complete='rdx & 255', caller='word(rsp)',
                    chain='return_chain(rbp)'), static_add=['seed_check']),
            seed_check=dict(vm=0x1c1802, remember=True,
                capture=dict(database='rdi', caller='word(rsp)', chain='return_chain(rbp)'),
                next_address='word(rsp)', add=['seed_check_return']),
            seed_check_return=dict(vm=0,
                accept="thread_birth()['ptid']==saved['seed_check']['thread']",
                capture=dict(complete='rax & 255', request="saved['seed_check']")),
            installd_lookup=dict(image='xpc', vm=0x3862, remember=True,
                accept='string(rdi) in ("com.apple.mobile.installd", "com.apple.mobile.installd.containerized")',
                capture=dict(name='string(rdi)', caller='word(rsp)', chain='return_chain(rbp)'),
                next_address='word(rsp)', add=['installd_lookup_return']),
            installd_lookup_return=dict(vm=0,
                accept="thread_birth()['ptid']==saved['installd_lookup']['thread']",
                capture=dict(code=observer.SIGNED, request="saved['installd_lookup']")))
    elif role == 'backboardd':
        cfg = dict(BACKBOARD, pid=process['pid'], start_ticks=process['start'],
            images=dict(dm=DM, xpc=observer.XPC, dispatch=observer.DISPATCH),
            initial=['dm_create', 'dm_entry', 'checkin_connection', 'lookup'], stages={})
        stages = cfg['stages']
        def site(name, vm, capture, **options):
            stages[name] = dict(vm=vm, capture=capture, **options)
        # Channel 1: creation, then all synchronous DM requests and their replies.
        site('dm_create', 0x7313, dict(service='string(rdi)', flags='rdx', queue='rsi'),
            image='dm', static_add=['dm_created'])
        site('dm_created', 0x7318, dict(connection='rax'), image='dm', static_add=['dm_sync'])
        site('dm_sync', 0x7611, dict(wrapper='rdi', connection='word(rdi+16)',
            message='rdx', dictionary='opaque(rdx,256)', caller='word(rsp)',
            chain='return_chain(rbp)'), image='dm', remember=True,
            next_address='word(rsp)', add=['dm_sync_return'])
        site('dm_sync_return', 0, dict(reply='rax', reply_bytes='opaque(rax,256)',
            request="saved['dm_sync']"), static_add=['dm_sync'])
        # Channel 2: migration call and the original caller's continuation.
        site('dm_entry', 0x1f46, dict(caller='word(rsp)', chain='return_chain(rbp)'),
            image='dm', next_address='word(rsp)', add=['dm_return'])
        site('dm_return', 0, dict(result='rax', chain='return_chain(rbp)'))
        # Channel 3: accepted connection, handler, then the remote reply block.
        site('checkin_connection', 0x10000c66b,
            dict(connection='rcx', listener='rdx', context='r8', chain='return_chain(rbp)'),
            static_add=['checkin_handler'])
        site('checkin_handler', 0x100079fe6,
            dict(sentinel='rdi', completion='rdx', blocked='word(rdi+0x50) & 255',
                selector='string(rsi)', chain='return_chain(rbp)'),
            static_add=['checkin_reply'])
        site('checkin_reply', 0x10007aa45,
            dict(completion='rdi', invoke='rax', error='rsi', chain='return_chain(rbp)'))
        # Channel 4: name -> request -> full Mach envelope/return -> API return.
        site('lookup', 0x3862,
            dict(name='string(rdi)', caller='word(rsp)', chain='return_chain(rbp)'),
            image='xpc', accept='string(rdi)=="com.apple.datamigrator"',
            remember=True, static_add=['lookup_request'])
        same = "thread_birth()['ptid']==saved['lookup']['thread']"
        site('lookup_request', 0x395e, dict(routine='rdi & 0xffffffff', reply_out='rdx'),
            image='xpc', accept=same, remember=True, static_add=['lookup_mach'])
        site('lookup_mach', 0x242a6,
            dict(message='rdi', wire='mach_message(rdi)', options='rsi',
                send_size='rdx', receive_size='rcx', receive_name='r8'),
            image='xpc', accept=same, remember=True, static_add=['lookup_mach_return'])
        site('lookup_mach_return', 0x242ab,
            dict(mach_result='rax & 0xffffffff', wire='mach_message(saved["lookup_mach"]["message"])'),
            image='xpc', accept=same, static_add=['lookup_api_return'])
        site('lookup_api_return', 0x3963, dict(code=observer.SIGNED,
            reply_pointer='word(saved["lookup_request"]["reply_out"])'),
            image='xpc', accept=same, static_add=['lookup'])
    else:
        raise ValueError('unsupported display migration role: '+role)
    cfg.update(max_events=512, profile_seconds=10800, sample_interval=10)
    return cfg


def resume_configuration(config, role):
    """Renew after the captured initial requests on the same original PIDs.

    Pending continuations use static original caller sites, so no transient
    saved dictionary or heap block from the detached debugger is assumed.
    """
    cfg=copy.deepcopy(config)
    if role=='backboardd':
        cfg['initial']=['dm_return','checkin_handler','lookup','pending_migration_reply']
        cfg['stages']['dm_return']['vm']=0x100098f3c
        cfg['stages']['pending_migration_reply']=dict(image='dm',vm=0x65cf,
            capture=dict(reply='rax',reply_bytes='opaque(rax,256)',chain='return_chain(rbp)'))
    elif role=='springboard':
        cfg['initial']=['completion','vm_mapped','migration_reply','client_receive']
    elif role!='lsd':
        raise ValueError('unsupported resume role: '+role)
    return cfg
