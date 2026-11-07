"""Measure original registration and volume lookup with authenticated hardware sites."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tools import measure_display_render_present as display
from tools import measure_display_mapdb as lifecycle
from tools.observe_lsd_registration import render

CS = dict(image='/System/Library/Frameworks/CoreServices.framework/CoreServices',
          sha256='f5c71c6e76b7564fac5342fb7be146862975ee07694aac8bd2c32f0f3e5207be', text_vm=0, fat_offset=16384)
CSI = dict(image='/System/Library/PrivateFrameworks/CoreServicesInternal.framework/CoreServicesInternal',
           sha256='f5c71c6e76b7564fac5342fb7be146862975ee07694aac8bd2c32f0f3e5207beI', text_vm=0, fat_offset=16384)
SIGNED = '(rax & 0xffffffff)-0x100000000 if rax & 0x80000000 else rax & 0xffffffff'

def configuration(process, role='lsd'):
    stages = dict(
        fs_call=dict(vm=0x42736, remember=True, capture=dict(path_object='opaque(r15,96)',
            path_storage='opaque(word(r15+16),512)', url='opaque(rdi,96)'), static_add=['fs_return']),
        fs_return=dict(vm=0x4273b, capture=dict(result=SIGNED, request="saved['fs_call']"),
            next_stage="'context_return' if (rax & 0xffffffff)==0 else 'fs_call'"),
        context_return=dict(vm=0x42756, capture=dict(result=SIGNED, request="saved['fs_call']"),
            next_stage="'bundle_return' if (rax & 0xffffffff)==0 else 'fs_call'"),
        bundle_return=dict(vm=0x42791, capture=dict(result=SIGNED, request="saved['fs_call']"), static_add=['fs_call']),
        volume_entry=dict(vm=0x1eb3f,image='csi',once=False, capture=dict(attributes='opaque(rdx,256)',
            fsid='word(rdx+0x68)',mount_id='word(rdx+0x70) & 0xffffffff',path_field='word(rdx+0xe8)',caller='word(rsp)')),
        mount_return=dict(vm=0x1ebe4,image='csi',once=False,capture=dict(result='rax & 255')),
        fsid_return=dict(vm=0x1ec15,image='csi',once=False,capture=dict(result=SIGNED)))
    return dict(CS,pid=process['pid'],start_ticks=process['start'],images=dict(csi=CSI),
                initial=['fs_call','volume_entry','mount_return','fsid_return'],stages=stages,max_events=10000)

def main():
    display.select_lifecycle()
    if sys.argv[1]=='observe':
        lifecycle.observer.render=render
        lifecycle.observe(configuration_factory=configuration,role_pairs=[('lsd','usr/libexec/lsd')],add_mapped_images=False)
    elif sys.argv[1]=='execute':
        lifecycle.execute(observer_command=['python3',str(Path(__file__).resolve()),'observe'])
    else:
        raise ValueError('expected execute or observe')

if __name__=='__main__':
    main()
