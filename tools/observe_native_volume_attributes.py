"""Aux-owned volume contract observation using the qualified registration engine."""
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


def capture(controller, stop):
    r=controller
    deadline=time.monotonic()+420
    while time.monotonic()<deadline and not stop.is_set():
        for p in r.processes():
            if p['comm']!='mldr':continue
            try:maps=Path('/proc',str(p['pid']),'maps').read_text()
            except FileNotFoundError:continue
            if '/RuntimeRoot/usr/libexec/lsd' not in maps or '/CoreServices.framework/CoreServices' not in maps:continue
            original=json.loads((r.DATA/'bootstrap-container-manager-startup-20261027-r1/capture/registration-config.json').read_text())
            config=configure(original,r.PREPARED)
            config.update(pid=p['pid'],start_ticks=p['start'],main_image=dict(suffix='/RuntimeRoot/usr/libexec/lsd',sha256=r.sha(r.RT/'usr/libexec/lsd')))
            r.save('selected-original',dict(process=p,maps=maps,image_sha256=r.sha(r.RT/'usr/libexec/lsd')))
            r.save('volume-config',config)
            script=r.OUT/'volume.gdb';script.write_text(render(config,r.ROOT))
            debugger=r.DATA/'bootstrap-sqlite-lock-20261024-r36/observer-development/host-gdb/gdb'
            assert r.sha(debugger)=='fe31575e5f07065869db9d9b1e1b49892370a18dd8771d019443aa2fd59d2074'
            record=controlled_debugger([str(debugger),'-q','-nx','-batch','-p',str(p['pid']),'-x',str(script)],r.OUT/'observer-stop-request.json',360,r.OUT/'volume.stdout',r.OUT/'volume.stderr')
            r.save('volume-observer',record)
            text=(r.OUT/'volume.stdout').read_text()
            status=Path('/proc',str(p['pid']),'status').read_text()
            result=json.loads(next(line.split('XSIM_REGISTRATION_RESULT ',1)[1] for line in text.splitlines() if line.startswith('XSIM_REGISTRATION_RESULT ')))
            if result['outcome']=='fault':
                tracer=next(int(line.split()[1]) for line in status.splitlines() if line.startswith('TracerPid:'))
                assert record['exit_code']==0 and not result['error'] and result.get('detach') and tracer==0
                r.save('detach-validation',dict(validated=True,tracer_pid=tracer,outcome='fault',scope='detach only; registration incomplete'))
            else:r.save('detach-validation',validate_detach(text,record,status))
            return
        time.sleep(.1)
    raise RuntimeError('original lsd CoreServices not observed')
