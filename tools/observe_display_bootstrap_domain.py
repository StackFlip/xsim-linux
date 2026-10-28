"""Read-only staged join of original launchd ingress and endpoint table lookup."""
from pathlib import Path

NAME = 'com.apple.CoreSimulator.host.bootstrap_port'
SHA = '8ec3fd5577d59c4b44a0b18c3b60790ea5834ec99a8751254eb94f8e4b7a34c3'


def ready(path):
    return bool(list(Path(path).glob('*/authentication.json')))


def extend(script):
    script = script.replace('def memory(a, n):', 'from tools.observe_display_bootstrap_domain import ready as domain_ready\ndef memory(a, n):')
    script = script.replace('word=word, string=string,', 'domain_ready=domain_ready, word=word, string=string,')
    script = script.replace("            if spec.get('select_thread'):", "            if spec.get('accept') and not evaluate(spec['accept'],r): return False\n            if spec.get('choose') and not evaluate(spec['choose'],r): spec=spec['otherwise']\n            if spec.get('select_thread'):")
    return script


def config(trigger):
    ingress = ['ingress_mig', 'ingress_dispatched', 'ingress_mach']
    common = dict(current='word(slide+0x5f970)', root='word(slide+0x5f850)')
    stages = {}
    for role, vm, port, entry in [('ingress_mig',0x3ab47,'r14','rax'),
                                  ('ingress_dispatched',0x3a979,'r15','rax'),
                                  ('ingress_mach',0x3b14a,'r14','rbx')]:
        stages[role]=dict(vm=vm,once=False,accept='domain_ready(%r)' % str(trigger),
            capture=dict(common,port=port,entry=entry,entry_bytes='opaque('+entry+',48)',
                         entry_domain='word('+entry+'+0x20) if '+entry+' else 0'))
    stages['resolved']=dict(vm=0x28432,accept='r13 == 207 and domain_ready(%r)' % str(trigger),
        remember=True,capture=dict(common,domain='rax',domain_bytes='opaque(rax,1024)',request='rbx',routine='r13'),
        remove=ingress,static_add=['lookup_call'])
    stages['lookup_call']=dict(vm=0x2fecf,choose='string(rsi) == %r' % NAME,
        otherwise=dict(capture=dict(name='string(rsi)'),static_add=ingress+['resolved']),
        remember=True,select_thread=True,capture=dict(common,domain='rdi',name='string(rsi)',targetpid='rdx',
        lookup_flags='rcx',instance='r8',audit_pointer='word(rsp)',audit='opaque(word(rsp),32)',
        redirect='word(rdi+0x3c8)',domain_bytes='opaque(rdi,1024)',resolved='saved["resolved"]'),
        static_add=['table','lookup_result'])
    stages['table']=dict(vm=0x25b95,selected_only=True,remember=True,
        capture=dict(domain='r14',name='string(rbx)',index='rcx',bucket_address='r14+0x2b8+8*rcx',
            bucket='word(r14+0x2b8+8*rcx)',redirect='word(r14+0x3c8)',domain_bytes='opaque(r14,1024)'),
        next_address='word(rbp+8)',add=['table_result'])
    stages['table_result']=dict(selected_only=True,capture=dict(record='rax',status='rdx & 0xffffffff',record_bytes='opaque(rax,256)'))
    stages['lookup_result']=dict(vm=0x2fed4,selected_only=True,capture=dict(record='rax',status='rdx & 0xffffffff',record_bytes='opaque(rax,256)'),finish=True)
    return dict(image='/sbin/launchd_sim',sha256=SHA,text_vm=0,fat_offset=16384,
                bootstrap_domain=True,initial=ingress+['resolved'],stages=stages,max_events=2048)


def registration_config(trigger):
    c=config(trigger);stages=c['stages'];lookup_initial=list(c['initial'])
    stages['lookup_result'].pop('finish',None)
    stages['lookup_result']['static_add']=lookup_initial
    stages.update(
        register_entry=dict(vm=0x26bfb,accept='string(rsi) == %r' % NAME,select_thread=True,remember=True,capture=dict(name='string(rsi)',right='rdx & 0xffffffff',current='word(slide+0x5f970)',root='word(slide+0x5f850)'),next_address='word(rsp)',add=['register_result'],static_add=['selector_probe','register_policy']),
        selector_probe=dict(vm=0x37181,selected_only=True,capture=dict(selector_override='rax & 0xffffffff'),static_add=['server_uid']),
        server_uid=dict(vm=0x3718a,selected_only=True,capture=dict(actual_getuid='rax & 0xffffffff')),
        register_policy=dict(vm=0x26c5d,selected_only=True,remember=True,capture=dict(domain='rdi',operation='rsi',flags='rdx',handle='rcx',audit='opaque(r8,32)',policy='word(rax+0x68)',redirect='word(rdi+0x3c8)',domain_bytes='opaque(rdi,1024)'),static_add=['policy_result']),
        policy_result=dict(vm=0x26c60,selected_only=True,capture=dict(result='rax & 0xffffffff'),static_add=['inserted']),
        inserted=dict(vm=0x29c10,selected_only=True,capture=dict(domain='r12',record='rbx',bucket_address='rax',bucket='word(rax)',redirect='word(r12+0x3c8)',record_bytes='opaque(rbx,256)',name='string(rbx+0xa8)')),
        register_result=dict(selected_only=True,capture=dict(result='rax & 0xffffffff'),remove=['selector_probe','server_uid','register_policy','policy_result','inserted'],static_add=lookup_initial))
    c['initial']=['register_entry']
    # Continuation capture beyond the first miss: the registration round keeps
    # watching the endpoint table through the consuming lookup and later traffic.
    c['max_events']=6144
    return c
