import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
"""Bootstrap-owned volume contract observation using the qualified registration engine."""
import json
import time
from pathlib import Path
from tools.observe_bootstrap_container_result import mount_attributes_config, controlled_debugger, validate_detach
from tools.observe_lsd_resource_identifier import render as base_render
from tools.observe_lsd_volume_selection import fd_identity


def render(config, source_root=None):
    script=base_render(config,source_root)
    return script.replace("emit('fault_delivery',signal=last_signal)",
        "emit('fault_delivery',signal=last_signal,registers=gdb.execute('info registers',to_string=True),backtrace=gdb.execute('bt 24',to_string=True),maps=pathlib.Path('/proc/%d/maps'%pid).read_text(),instruction=opaque(int(gdb.parse_and_eval('$pc')),64),stack=opaque(int(gdb.parse_and_eval('$rsp')),256))")


def configure(original, prepared):
    config=mount_attributes_config(original,prepared)
    s=config['stages']
    # A successful raw return never enters cerror. Keep only the public return.
    s['lower_raw']['static_add']=[]
    # Cached preparation can return without the lower request that removes
    # these roles. Re-arm them after removing either existing role.
    s['preparation_prepare_return']['remove']+=['volume_producer','resource_return']
    s['lower_linux_return']['capture']['fd_identity']="fd_identity(pid,saved['lower_linux']['args'][0]) if saved['lower_linux']['number']==332 else None"
    # Joined fd association immediately after the original openat itself, from
    # observer-owned proc reads only (never an inferior call).
    s['lower_linux_return']['capture']['openat_identity']="fd_identity(pid,rax) if saved['lower_linux']['number']==257 and (rax & 0xffffffff)<0x80000000 else None"
    # The actual FSID getter: MountInfoGetMountID loads f_fsid.val[0] from the
    # matched row's statfs copy at +0x30 and the mount name at +0x58. Its return
    # value is captured by preparation_mount_return at the 0x1cf50 store site.
    s['volume_getter']=dict(vm=0x26a4f,image='csi',selected_only=True,remember=True,
        capture=dict(statfs_fsid="opaque(rdi+0x30,8)",statfs_prefix="opaque(rdi,96)",
                     selected_mount="string(rdi+0x58)"))
    s['preparation_mount']['static_add']=['volume_getter','preparation_mount_return']
    s['preparation_mount_return']['capture']['field_before']="word(rbx+0x70) & 0xffffffff"
    for name in ('preparation_prepare_return','resource_return','url_return'):
        s[name].setdefault('remove',[]).append('volume_getter')
    return config


def validate_capture_detach(text, record, status):
    results=[json.loads(line.split('XSIM_REGISTRATION_RESULT ',1)[1]) for line in text.splitlines() if line.startswith('XSIM_REGISTRATION_RESULT ')]
    if len(results)!=1:raise ValueError('missing unique actual observer result')
    result=results[0]
    tracer=next(int(line.split()[1]) for line in status.splitlines() if line.startswith('TracerPid:'))
    if record['exit_code'] or result.get('error') or not result.get('detach') or tracer:
        raise ValueError('observer did not cleanly detach')
    return dict(validated=True,tracer_pid=tracer,outcome=result['outcome'],detach=result['detach'],
                completed=result['outcome']=='following-operation',scope='actual detach only; completion is separate')


def capture(output):
    from tools import run_bootstrap_lsd_user_container as c
    if '--binding-repair' in sys.argv:
        from tools.receive_bootstrap_volume_attributes import binding_repair_mode
        binding_repair_mode()
    if 'bootstrap-descriptor-filesystem-identity-' in str(output) or 'bootstrap-filesystem-table-producer-' in str(output) or '--binding-repair' in sys.argv:
        from tools.receive_bootstrap_volume_attributes import descriptor_mode
        descriptor_mode()
    from tools.receive_bootstrap_volume_attributes import PREPARED, install_routing
    install_routing()
    c.OUT=Path(output)
    c.save(c.OUT/'observer-required.json',dict(unix_time=time.time()))
    try:
        deadline=time.monotonic()+600
        while time.monotonic()<deadline:
            if (c.OUT/'observer-stop-request.json').exists():raise RuntimeError('cleanup before attach')
            receipts=list(c.OUT.glob('identity-*-lsd.json'))
            if receipts:
                identity=json.loads(receipts[0].read_text());p=identity['process']
                maps=Path('/proc',str(p['pid']),'maps').read_text()
                if '/CoreServices.framework/CoreServices' in maps:break
            time.sleep(.2)
        else:raise RuntimeError('current CoreServices unavailable')
        c.authenticate_original(p,maps,'/RuntimeRoot/usr/libexec/lsd',identity['image_sha256'])
        if 'bootstrap-runtime-mount-identity-' in str(c.OUT):
            probe=c.OUT.parent/'probe/mount-probe'
            paths=['/Volumes/SystemRoot'+str(c.LARGE/'runtime26-mount'),
                   '/Volumes/SystemRoot/ios-mount-root','/','/dev','/no-such-runtime-identity']
            for attempt in (1,2):
                c.run('darwin-api-'+str(attempt),['env','DPREFIX='+str(c.LARGE/'bv1p'),
                    'timeout','60','darling','shell','/Volumes/SystemRoot'+str(probe),*paths],90)
        original=json.loads((c.OLD/'capture/registration-config.json').read_text())
        config=configure(original,PREPARED)
        config.update(pid=p['pid'],start_ticks=p['start'])
        c.save(c.OUT/'user-resource-config.json',config)
        script=c.OUT/'user-resource.gdb';script.write_text(render(config,c.ROOT))
        debugger=c.LARGE/'bootstrap-sqlite-lock-20261024-r36/observer-development/host-gdb/gdb'
        assert c.sha(debugger)=='fe31575e5f07065869db9d9b1e1b49892370a18dd8771d019443aa2fd59d2074'
        record=controlled_debugger([str(debugger),'-q','-nx','-batch','-p',str(p['pid']),'-x',str(script)],c.OUT/'observer-stop-request.json',480,c.OUT/'user-resource.stdout',c.OUT/'user-resource.stderr')
        c.save(c.OUT/'user-resource-observer.json',record)
        c.save(c.OUT/'observer-detach-validation.json',validate_capture_detach((c.OUT/'user-resource.stdout').read_text(),record,Path('/proc',str(p['pid']),'status').read_text()))
    finally:c.save(c.OUT/'observer-finished.json',dict(unix_time=time.time()))

if __name__=='__main__':
    import sys
    capture(sys.argv[1])
