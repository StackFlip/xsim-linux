"""Follow the retained R9/R11 registration sites with three lower-call slots.

One high-level stage rotates alongside getattrlistat, getattrlistbulk and Linux
syscall entry/return pairs. All sites authenticate their mapped original bytes.
"""
from copy import deepcopy
from pathlib import Path
from tools.observe_bootstrap_bundle_node import configuration as bundle_configuration
from tools.observe_bootstrap_bundle_node import render as bundle_render, SIGNED32, FILE_SYSCALLS
from tools.observe_bootstrap_stat_route import bundle_access_condition


def render(config, source_root=None):
    script = bundle_render(config, source_root)
    helpers = '''def bound(address):
    raw=memory(address,6)
    if raw[:2]!=b'\\xff\\x25': raise ValueError('expected authenticated import stub')
    return word(address+6+int.from_bytes(raw[2:6],'little',signed=True))
def follow(address,offsets,length):
    try:
        for offset in offsets: address=word(address+offset)
        return opaque(address,length)
    except gdb.error as error: return dict(address=address,unavailable=str(error))
def fd_link(fd):
    try: return str(pathlib.Path('/proc/%d/fd/%d'%(pid,fd)).readlink())
    except OSError as error: return dict(unavailable=str(error))
'''
    script = script.replace('def add(name, address=None):', helpers+'def add(name, address=None):')
    script = script.replace('attr_result=attr_result))', 'attr_result=attr_result, bound=bound, follow=follow, fd_link=fd_link, bounded_buffer=bounded_buffer))')
    needle = "            if spec.get('select_thread'): selected_thread=tid"
    guard = '''            if self.role in CONFIG.get('access_return_abi',{}):
                abi=CONFIG['access_return_abi'][self.role]
                selector=word(slide+abi['selref'])
                if string(selector)!=abi['selector']: raise ValueError('path probe selector ABI refusal')
                if abi['selector']=='length' and r['r13']!=selector: raise ValueError('length selector register refusal')
                if r[abi['receiver']]!=saved[abi['anchor']]['registers'][abi['receiver']]: raise ValueError('path probe receiver refusal')
'''
    assert needle in script
    return script.replace(needle, guard+needle)


def high_stages():
    """Reuse exact R9/R11 expressions; replace only their slot schedule."""
    seed = dict(stages=dict(call=dict(vm=0, capture={})))
    bundle_access_condition(seed)
    old = seed['stages']
    names = ('d_action d_node_call d_node_return d_node_nil d_predicate_call '
             'd_predicate_return d_node_false d_url_call d_url_return d_dir_call '
             'd_dir_return b_entry b_check_call b_check_return b_check_false '
             'b_url_call b_url_return b_create_call b_create_return b_create_nil '
             'a_read a_wrapper a_wrapper_token a_wrapper_tail a_wrapper_false '
             'a_entry a_token a_resource a_cf a_cf_return a_resource_result '
             'a_path_probe a_real_call a_real_result a_real_probe a_representation '
             'a_lower a_lower_result a_false a_false_resource a_false_real '
             'a_false_path a_result d_validation d_nonnull d_type_call '
             'd_type_test d_accept d_reject').split()
    stages = {}
    for name in names:
        spec = deepcopy(old[name])
        for key in ('remove', 'add', 'static_add', 'next_address', 'next_stage', 'finish'):
            spec.pop(key, None)
        spec.update(remember=True)
        stages[name] = spec
    def site(vm, capture=None, **kw):
        return dict(vm=vm, selected_only=True, remember=True,
                    capture=dict(dict(frame='rbp', stack='opaque(rsp,512)'), **(capture or {})), **kw)
    stages.update(
        registration=site(0x159082, dict(node='rsi', url='follow(rsi,[8,24],256)', flags='rcx', caller='word(rsp)'), select_thread=True),
        registration_return=site(0, dict(status=SIGNED32), finish=True),
        d_data_entry=site(0x1631cb, dict(args='[rdi,rsi,rdx,rcx,r8]', url='opaque(rdx,256)', caller='word(rsp)', frame='rsp-8')),
        d_data_return=site(0x1641af, dict(data='opaque(rax,256)')),
        d_operation=site(0x164204, dict(args='[rdi,rsi,rdx,rcx,r8,r9]', data='opaque(rcx,256)', frame='rsp-16')),
        d_operation_return=site(0x164209, dict(status=SIGNED32)),
    )
    def then(name, target):
        stages[name]['static_add'] = [target]
    def choose(name, expression):
        stages[name]['next_stage'] = expression
    then('d_data_entry', 'd_action')
    choose('d_action', "'d_node_call' if (rax & 0xffffffff) in (203,204) and saved['d_data_entry']['args'][2] else 'd_data_return'")
    then('d_node_call','d_node_return')
    stages['d_node_return']['vm'] = 0x163272
    choose('d_node_return', "'d_predicate_call' if rax else 'd_node_nil'")
    then('d_node_nil','d_data_return')
    then('d_predicate_call','d_predicate_return')
    stages['d_predicate_return']['vm'] = 0x16328f
    choose('d_predicate_return', "'d_url_call' if rax & 255 else 'd_node_false'")
    then('d_node_false','d_data_return')
    then('d_url_call','b_entry')
    then('b_entry','b_check_call')
    then('b_check_call','a_read')
    then('a_read','a_wrapper')
    choose('a_wrapper', "'a_wrapper_token' if rdx and not rcx else 'a_wrapper_tail' if rdx else 'a_wrapper_false'")
    choose('a_wrapper_token', "'a_wrapper_tail' if rax else 'a_wrapper_false'")
    then('a_wrapper_tail','a_entry')
    then('a_wrapper_false','b_check_return')
    choose('a_entry', "'a_token' if rdx and not rcx else 'a_resource' if rdx else 'a_false'")
    choose('a_token', "'a_resource' if rax else 'a_false'")
    stages['a_resource'].update(next_address='bound(slide+0x1ce3c6)', add=['a_cf'])
    stages['a_cf'].update(next_address='word(rsp)', add=['a_cf_return'])
    then('a_cf_return','a_resource_result')
    choose('a_resource_result', "'a_path_probe' if r15 & 255 else 'a_false_resource'")
    choose('a_path_probe', "'a_real_call' if rax else 'a_false_resource'")
    then('a_real_call','a_real_result')
    choose('a_real_result', "'a_real_probe' if r15 else 'a_false_real'")
    choose('a_real_probe', "'a_representation' if rax else 'a_false_path'")
    choose('a_representation', "'a_lower' if rax else 'a_false_path'")
    then('a_lower','a_lower_result')
    then('a_lower_result','a_result')
    for name in ('a_false','a_false_resource','a_false_real','a_false_path'):
        then(name,'a_result')
    then('a_result','b_check_return')
    stages['b_check_return']['vm'] = 0x12309
    choose('b_check_return', "'b_url_call' if rax & 255 else 'b_check_false'")
    then('b_check_false','d_url_return')
    then('b_url_call','b_url_return')
    stages['b_url_return']['vm'] = 0x1232b
    then('b_url_return','b_create_call')
    then('b_create_call','b_create_return')
    stages['b_create_return']['vm'] = 0x12341
    choose('b_create_return', "'d_url_return' if rax else 'b_create_nil'")
    then('b_create_nil','d_url_return')
    stages['d_url_return']['vm'] = 0x1632aa
    choose('d_url_return', "'d_dir_call' if rax else 'd_node_false'")
    then('d_dir_call','d_dir_return')
    stages['d_dir_return']['vm'] = 0x163312
    then('d_dir_return','d_data_return')
    then('d_data_return','d_operation')
    then('d_operation','d_validation')
    choose('d_validation', "'d_nonnull' if word(rbp-0xb8) else 'd_reject'")
    choose('d_nonnull', "'d_type_call' if rax else 'd_reject'")
    then('d_type_call','d_type_test')
    stages['d_type_test']['vm'] = 0x161d35
    choose('d_type_test', "'d_accept' if rax==r14 else 'd_reject'")
    then('d_accept','d_operation_return')
    then('d_reject','d_operation_return')
    stages['d_operation_return'].update(next_address="saved['registration']['caller']", add=['registration_return'])
    stages['d_operation']['condition'] = "rcx==saved['d_data_return']['data']['address']"
    for name in ('d_action','d_node_call','d_node_return','d_predicate_call','d_predicate_return','d_url_call','d_url_return','d_dir_call','d_dir_return','d_node_nil','d_node_false'):
        stages[name]['condition'] = "rbp==saved['d_data_entry']['frame']"
    stages['b_entry']['condition'] = "word(rsp)==saved['d_url_call']['registers']['rip']+6 and rdi==saved['d_url_call']['registers']['rdi']"
    for name in ('b_check_call','b_check_return','b_check_false','b_url_call','b_url_return','b_create_call','b_create_return','b_create_nil'):
        stages[name]['condition'] = "rbp==saved['b_entry']['frame']"
    stages['a_read']['condition'] = "word(rbp)==saved['b_entry']['frame']"
    for name in ('a_wrapper','a_entry','a_wrapper_tail'):
        stages[name]['condition'] = "rbp==saved['a_read']['registers']['rbp']"
    for name in ('a_wrapper_token','a_wrapper_false'):
        stages[name]['condition'] = "rbp==saved['a_wrapper']['frame']"
    for name in ('a_token','a_resource','a_resource_result','a_path_probe','a_real_call','a_real_result','a_real_probe','a_representation','a_lower','a_lower_result','a_false','a_false_resource','a_false_real','a_false_path','a_result'):
        stages[name]['condition'] = "rbp==saved['a_entry']['frame']"
    stages['a_cf']['condition'] = "rdi==saved['a_resource']['url']['address'] and rsi==saved['a_resource']['key']['address']"
    stages['a_cf_return']['condition'] = "rbp==saved['a_cf']['registers']['rbp'] and rsp==saved['a_cf']['registers']['rsp']+8"
    stages['registration'].pop('selected_only')
    stages['registration']['static_add'] = ['d_data_entry','attribute_entry','bulk_entry','linux_entry']
    stages['registration_return']['remove'] = ['attribute_entry','bulk_entry','linux_entry']
    return stages, seed['access_return_abi']


def configuration(process, maps=None, daemon=False):
    cfg = bundle_configuration(process, maps, daemon)
    stages, abi = high_stages()
    cfg.update(initial=['registration'], stages=stages, max_events=40000,
               max_attribute_bytes=8192, access_return_abi=abi)
    cfg['images']['sandbox'] = dict(image='/usr/lib/system/libsystem_sandbox.dylib',
        sha256='b9728e96f1bc11c806b589deb924568187514b94045b3813aa6ff7a6e1328dee',
        text_vm=0,fat_offset=16384)
    def lower(vm, image, capture, **kw):
        return dict(vm=vm, image=image, selected_only=True, remember=True, capture=capture, **kw)
    stages.update(
        attribute_entry=lower(0,'adapter',dict(request="attr_request('getattrlistat',r)", frame='rbp'), next_address='word(rsp)', add=['attribute_return']),
        attribute_return=lower(0,'adapter',dict(result=SIGNED32, response="attr_result(saved['attribute_entry']['request'],rax)"), static_add=['attribute_entry']),
        bulk_entry=lower(0,'adapter',dict(fd='rdi', fd_path='fd_link(rdi)', attributes='attrlist(rsi)', buffer='rdx', capacity='rcx', options='r8', frame='rbp'), next_address='word(rsp)', add=['bulk_return']),
        bulk_return=lower(0,'adapter',dict(result=SIGNED32, request="saved['bulk_entry']", buffer="bounded_buffer(saved['bulk_entry']['buffer'],saved['bulk_entry']['capacity'])"), static_add=['bulk_entry']),
        sandbox_entry=lower(0x438ec,'kernel',dict(policy='string(rdi)', request='rsi', argument='opaque(rdx,256)'), next_address='word(rsp)', add=['sandbox_return']),
        sandbox_return=lower(0,'adapter',dict(result=SIGNED32, request="saved['sandbox_entry']"), static_add=['sandbox_entry']),
        sandbox_rpc_entry=lower(0,'sandbox_backend',dict(operation='rdi', policy='string(rsi) if rsi else None', request='rdx', argument='opaque(rcx,256)', token='r8', target_pid='r9', value_out='word(rsp+8)'), next_address='word(rsp)', add=['sandbox_rpc_return']),
        sandbox_rpc_return=lower(0,'adapter',dict(result=SIGNED32, request="saved['sandbox_rpc_entry']", value="opaque(saved['sandbox_rpc_entry']['value_out'],8)"), static_add=['sandbox_rpc_entry']),
    )
    stages['a_lower']['remove'] = ['attribute_entry','bulk_entry']
    stages['a_lower']['static_add'] += ['sandbox_entry','sandbox_rpc_entry']
    stages['a_lower_result']['remove'] = ['sandbox_entry','sandbox_return','sandbox_rpc_entry','sandbox_rpc_return']
    stages['a_lower_result']['static_add'] += ['attribute_entry','bulk_entry']
    # The same lower syscall expressions and signed return interpretation used
    # by R3; FD paths join read/fstat/statx results to the original plist.
    prior = bundle_configuration(process)['stages']
    for name in ('linux_entry','linux_return'):
        stages[name] = deepcopy(prior[name])
        stages[name]['capture']['stack'] = 'opaque(rsp,128)'
    stages['linux_entry']['capture']['fd_path'] = 'fd_link(rsi) if rdi in (0,5,8,16,72,138,217,257,262,267,332) else None'
    if maps:
        from xsim.macho import MachO
        adapter = next(key for key,value in cfg['images'].items() if key.endswith('/libxsim_kernel.dylib') and value['sha256']=='ed3a13fc6cb98aef853925cb767dc79d4987251b384dbd035032ce9647954cb4')
        path = cfg['images'][adapter]['image']
        image = MachO.open(Path('/proc')/str(process['pid'])/'root'/path.lstrip('/'))
        cfg['images']['adapter'] = cfg['images'][adapter]
        stages['attribute_entry']['vm'] = image.symbols['_xsim_sys_getattrlistat']
        stages['bulk_entry']['vm'] = image.symbols['_xsim_sys_getattrlistbulk']
        backend=next(key for key in cfg['images'] if key.endswith('/libxsim_kernel_base.dylib'))
        cfg['images']['sandbox_backend']=cfg['images'][backend]
        base=MachO.open(Path('/proc')/str(process['pid'])/'root'/cfg['images'][backend]['image'].lstrip('/'))
        stages['sandbox_rpc_entry']['vm'] = base.symbols['_xsim_sandbox_rpc']
    return cfg
