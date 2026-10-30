"""Read-only hardware observation of the frozen display identity backend."""
import argparse
import os
from pathlib import Path
from tools.observe_display_container_error import attach
from tools.observe_lsd_registration import render

SERVER_SHA = 'b8940fae0ffc5d261b76994967769cb6a342d1286ddbc139faeac158a73ee406'

def config():
    capture=dict(target_pid='word(rbp-84) & 0xffffffff',operation='word(rbp-88) & 0xffffffff',
                 usersize='word(rbp-104)',audit_pointer='word(rbp-112)',
                 token='opaque(rbp-1056,32)',target_identity='opaque(rbp-1616,32)',
                 caller_identity='opaque(rbp-1024,32)',valid='word(rbp-1705) & 1',
                 vector='opaque(rbp-1568,24)')
    return dict(image='/usr/bin/darlingserver',sha256=SERVER_SHA,text_vm=0,fat_offset=0,
                max_events=128,initial=['identity_gate','identity_result','identity_reject','validator_spawn'],stages={
        'validator_spawn':dict(vm=0xe5380,remember=True,capture=dict(path='string(rsi)', argv='opaque(r8,144)', environment='opaque(r9,64)', file_actions='opaque(rdx,128)'),static_add=['validator_spawn_return']),
        'validator_spawn_return':dict(vm=0xe5385,capture=dict(result='rax & 0xffffffff',child='word(rbp-0xad4) & 0xffffffff'),static_add=['validator_wait_done']),
        'validator_wait_done':dict(vm=0xe547e,capture=dict(waited='rax & 0xffffffff',child='word(rbp-0xad4) & 0xffffffff',status='word(rbp-0xad8) & 0xffffffff')),
        'identity_gate':dict(vm=0xcde3c,once=False,capture=capture),
        'identity_result':dict(vm=0xcdeb0,once=False,capture=dict(capture,result='rax & 0xffffffff')),
        'identity_reject':dict(vm=0xcdeea,once=False,capture=dict(capture,result='rax & 0xffffffff'))})

def main():
    p=argparse.ArgumentParser();p.add_argument('--pid',type=int,required=True)
    p.add_argument('--birth',required=True);p.add_argument('--output',required=True)
    a=p.parse_args();Path(a.output).mkdir(parents=True,exist_ok=False)
    c=config()
    if os.environ.get("XSIM_DISPLAY_BOOTSTRAP_OWNER"):
        from tools.observe_display_bootstrap_owner import config as owner_config
        c=owner_config(Path(a.output).parent/"cfprefsd-observer")
    if os.environ.get("XSIM_DISPLAY_HOST_CONTEXT"):
        from tools.observe_display_bootstrap_owner import host_context_config
        c=host_context_config()
    if os.environ.get('XSIM_DISPLAY_REGISTER_HOST') and not os.environ.get('XSIM_DISPLAY_DATABASE_BOOTSTRAP'):
        from tools.observe_display_bootstrap_owner import host_context_config
        c=host_context_config()
        for kind,stage in c['stages'].items():
            stage['capture']['owner']='owner_snapshot(%r,rdi,rsi,None,(418,518,404,504,701,801,702,802,0x400000cf,0x20000000))' % kind
        c['max_events']=6144
    if os.environ.get('XSIM_DISPLAY_REGISTER_HOST') and os.environ.get('XSIM_DISPLAY_DATABASE_BOOTSTRAP'):
        from tools.observe_display_bootstrap_owner import transaction_config
        c=transaction_config(Path(a.output).parent/'selected-send.json')
    attach(a.pid,a.output,1800,a.birth,config_override=c)

if __name__=='__main__':main()
