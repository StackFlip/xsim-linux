"""Observe real stat dispatches during the selected URL's path/attribute fill."""
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from tools import observe_bootstrap_volume_attributes as volume
base_configure=volume.configure
STAT_NUMBERS=(188,189,190,279,280,281,338,339,340,341,342,343,469,470)


def render(config,source_root=None):
    script=volume.render(config,source_root)
    needle="            if len(state['events'])>=CONFIG.get('max_events',128):"
    insert="            if self.role=='stat_dispatch' and int(gdb.parse_and_eval('$rax')) not in "+repr(STAT_NUMBERS)+": return False\n"
    assert needle in script
    script=script.replace(needle,insert+needle)
    script=script.replace("            if spec.get('select_thread'): selected_thread=tid","            if self.role=='enum_bound' and memory(r['rip'],2)==b'\\xff\\x25': spec=dict(spec,next_address='bound(rip)',add=['enum_bound'])\n            if spec.get('select_thread'): selected_thread=tid")
    script=script.replace('def memory(a, n):',"def bound(a):\n    raw=memory(a,6)\n    if raw[:2]!=b'\\xff\\x25': raise ValueError('expected RIP-relative import stub')\n    return word(a+6+int.from_bytes(raw[2:6],'little',signed=True))\ndef memory(a, n):")
    if config.get('covered_mounts'):
        target="            if spec.get('select_thread'): selected_thread=tid"
        patch="""            if self.role=='count_entry' and 'count_result' in saved: spec=dict(spec,static_add=[])
            if self.role=='count_result' and not (r['rax'] & 0x8000000000000000): spec=dict(spec,next_address="saved['enum_stub']['caller']",add=['enum_return'])
            if self.role=='enum_return' and r['rax'] & 0x80000000: spec=dict(spec,static_add=[],finish=True)
"""
        script=script.replace(target,patch+target)
    if config.get('file_resource'):
        script=script.replace(needle,"            if self.role=='resource_entry' and (string(word(int(gdb.parse_and_eval('$rcx'))+16))!='NSURLFileResourceIdentifierKey' or word(int(gdb.parse_and_eval('$rsp')))-slide!=CONFIG['file_resource_caller_vm']): return False\n"+needle)
        target="            if spec.get('select_thread'): selected_thread=tid"
        script=script.replace(needle,"            if self.role=='file_open' and int(gdb.parse_and_eval('$rdi'))!=257: return False\n"+needle)
        patch="""            if self.role=='resource_entry':
                saved.pop('preparation_path_return',None)
                saved.pop('file_errno_written',None)
            if self.role=='resource_return' and saved.get('preparation_path_return',{}).get('path')!=CONFIG.get('file_resource_target_path'): spec=dict(spec,static_add=['call','resource_entry'])
            if self.role=='file_adapter_return' and not (r['rax'] & 0x80000000): spec=dict(spec,add=[])
            if self.role=='file_error_decision' and word(r['rbp']-0x50): spec=dict(spec,static_add=['file_make_error'])
"""
        script=script.replace(target,patch+target)
    if config.get('registration_origin'):
        script=script.replace(needle,"            if self.role=='resource_entry' and (string(word(int(gdb.parse_and_eval('$rcx'))+16))!='NSURLFileResourceIdentifierKey' or word(int(gdb.parse_and_eval('$rsp')))-slide!=CONFIG['registration_resource_caller_vm']): return False\n"+needle)
        patch="""            if self.role=='resource_entry': saved.pop('reg_path_return',None)
            if self.role=='resource_return' and saved.get('reg_path_return',{}).get('path')!='/private/preboot': spec=dict(spec,static_add=['resource_entry','reg_convert','reg_direct'])
            if self.role=='reg_convert':
                saved.pop('reg_domain_return',None)
                saved.pop('reg_code_return',None)
            if self.role=='reg_compare_return':
                raw=memory(r['rip'],4)
                if raw[:2]==b'\\x84\\xc0' and raw[2] in (0x74,0x75):
                    taken=bool(r['rax'] & 255)==(raw[2]==0x75)
                    destination=r['rip']+4+(int.from_bytes(raw[3:4],'little',signed=True) if taken else 0)
                    spec=dict(spec,next_address=str(destination),add=['reg_compare_taken'],static_add=[])
            if self.role=='reg_convert_return':
                if r['rax'] & 0xffffffff != 0xffffd5bf:
                    spec=dict(spec,add=[],static_add=['resource_entry','reg_convert','reg_direct'])
                elif r['rip']-slide in CONFIG['registration_status_callers']:
                    spec=dict(spec,next_address='rip+3',add=['reg_status_written'],static_add=['reg_cleanup','reg_direct'])
                else: spec=dict(spec,static_add=['reg_find_return','reg_cleanup','reg_direct'])
            if self.role=='reg_find_return' and r['rax'] & 0xffffffff != 0xffffd5bf:
                spec=dict(spec,remove=['reg_cleanup','reg_direct'],add=[],static_add=['resource_entry','reg_convert','reg_direct'])
"""
        script=script.replace("            if spec.get('select_thread'): selected_thread=tid",patch+"            if spec.get('select_thread'): selected_thread=tid")
    if config.get('registration_producer'):
        patch="""            frame=int(gdb.parse_and_eval('$rbp'))
            if self.role=='p_call' and frame!=saved['call']['callee_frame']: return False
            if self.role=='p_entry' and (word(int(gdb.parse_and_eval('$rsp')))!=saved['p_call']['return_address'] or frame!=saved['p_call']['registers']['rbp']): return False
            if self.role=='p_return' and frame!=saved['p_call']['registers']['rbp']: return False
            if self.role in ('p_directory_call','p_failure','p_test','p_create') and frame!=saved['p_entry']['frame']: return False
            if self.role=='p_dispatch_call' and frame!=saved['p_directory_call']['frame']: return False
            if self.role in ('p_server_call','p_client_call') and frame!=saved['p_dispatch_call']['frame']: return False
            if self.role in ('p_server_operation','p_server_operation_return') and frame!=saved['p_server_call']['frame']: return False
            if self.role in ('p_directory_return','p_created','p_store','p_stored') and frame!=saved['p_entry']['frame']: return False
            if self.role=='p_dispatch_return' and frame!=saved['p_directory_call']['frame']: return False
            if self.role=='p_operation_return' and frame!=saved['p_dispatch_call']['frame']: return False
            if self.role=='p_create' and str(word(int(gdb.parse_and_eval('$rsp')))-slide) not in CONFIG['producer_stores']: return False
            if self.role=='p_consume' and frame!=saved['p_call']['registers']['rbp']: return False
"""
        script=script.replace(needle,patch+needle)
        patch="""            if self.role=='p_store':
                if r['rax']!=saved['p_entry']['error_out'] or r['rbx']!=saved['p_created']['object']['address']: raise ValueError('creator/output slot identity refusal')
            if self.role=='p_consume':
                if 'p_stored' not in saved or r['rdi']!=saved['p_stored']['object'] or word(saved['p_entry']['error_out'])!=saved['p_stored']['object']: raise ValueError('unrelated NSError refused as producer join')
"""
        script=script.replace("            if spec.get('select_thread'): selected_thread=tid",patch+"            if spec.get('select_thread'): selected_thread=tid")
    if config.get('registration_data'):
        watch="""    if spec.get('watch'):
        if address!=saved['d_bundle_call']['error_out']: raise ValueError('registration error watch address refusal')
        validation=watched_writer(int(gdb.parse_and_eval('$pc')))
    elif address is None:"""
        script=script.replace('    if address is None:',watch)
        script=script.replace("        super().__init__('*%#x'%address,gdb.BP_HARDWARE_BREAKPOINT,internal=True)","        if CONFIG['stages'][name].get('watch'):\n            super().__init__('*(unsigned long long *) %#x'%address,gdb.BP_WATCHPOINT,wp_class=gdb.WP_WRITE,internal=True)\n        else:\n            super().__init__('*%#x'%address,gdb.BP_HARDWARE_BREAKPOINT,internal=True)")
        helper="""def watched_writer(pc):
    maps=pathlib.Path('/proc/%d/maps'%pid).read_text()
    for declared in [CONFIG,*CONFIG.get('images',{}).values()]:
        try: return checked_image_site(pid,maps,declared['image'],pc,declared['sha256'],memory)
        except (ValueError,OSError): pass
    raise ValueError('registration error writer lacks authenticated image')
def follow(address,offsets,n):
    try:
        for offset in offsets: address=word(address+offset)
        return opaque(address,n)
    except gdb.error as error: return dict(address=address,unavailable=str(error))
"""
        script=script.replace('def add(name, address=None):',helper+'def add(name, address=None):')
        script=script.replace('bound=bound,','bound=bound, watched_writer=watched_writer,') if 'bound=bound,' in script else script
        patch="""            frame=int(gdb.parse_and_eval('$rbp'))
            if self.role=='d_bundle_call' and frame!=saved['call']['callee_frame']: return False
            if self.role=='d_error_write' and not word(saved['d_bundle_call']['error_out']): return False
            if self.role=='d_data_call' and word(word(word(frame)))!=saved['d_bundle_call']['frame']: return False
            if self.role=='d_data_entry' and (word(int(gdb.parse_and_eval('$rsp')))!=saved['d_data_call']['return_address'] or frame!=saved['d_data_call']['registers']['rbp']): return False
            if self.role.startswith('d_node_') or self.role in ('d_action','d_other_action','d_input_nil','d_predicate_call','d_predicate_return','d_url_call','d_url_return','d_dir_call','d_dir_return'):
                if frame!=saved['d_data_entry']['frame']: return False
            if self.role=='d_data_return' and frame!=saved['d_data_call']['registers']['rbp']: return False
            if self.role in ('d_operation','d_operation_return') and frame!=saved['d_data_call']['registers']['rbp']: return False
            if self.role in ('d_validation','d_reject','d_nonnull','d_type_call','d_type_test','d_accept','d_early_reject') and word(frame)!=saved['d_operation']['frame']: return False
            if self.role=='b_entry' and (word(int(gdb.parse_and_eval('$rsp')))!=saved['d_url_call']['registers']['rip']+6 or int(gdb.parse_and_eval('$rdi'))!=saved['d_url_call']['registers']['rdi']): return False
            if self.role.startswith('b_') and self.role!='b_entry' and frame!=saved['b_entry']['frame']: return False
"""
        script=script.replace(needle,patch+needle)
        patch="""            if self.role=='d_operation' and r['rcx']!=saved['d_data_return']['data']['address']: raise ValueError('registration data argument transfer refusal')
            if self.role=='b_create_call' and r['rsi']!=saved['b_url_return']['registers']['rax']: raise ValueError('bundle URL argument transfer refusal')
"""
        script=script.replace("            if spec.get('select_thread'): selected_thread=tid",patch+"            if spec.get('select_thread'): selected_thread=tid")
        script=script.replace('attrlist=attrlist,','attrlist=attrlist, watched_writer=watched_writer, follow=follow,',1)
    if config.get('bundle_access_condition'):
        patch="""            frame=int(gdb.parse_and_eval('$rbp'))
            if self.role=='a_read' and word(frame)!=saved['b_entry']['frame']: return False
            if self.role in ('a_wrapper','a_entry') and (frame!=saved['a_read']['registers']['rbp'] or word(int(gdb.parse_and_eval('$rsp')))!=saved['a_read']['registers']['rip']+CONFIG.get('access_read_call_size',3)): return False
            if self.role=='a_wrapper_tail' and frame!=saved['a_read']['registers']['rbp']: return False
            if self.role.startswith('a_') and self.role not in ('a_read','a_wrapper','a_entry','a_cf','a_cf_return','a_wrapper_tail'):
                anchor='a_entry' if self.role not in ('a_wrapper_token','a_wrapper_tail','a_wrapper_false') else 'a_wrapper'
                if frame!=saved[anchor]['frame']: return False
            if self.role=='a_cf' and (int(gdb.parse_and_eval('$rdi'))!=saved['a_resource']['url']['address'] or int(gdb.parse_and_eval('$rsi'))!=saved['a_resource']['key']['address']): return False
            if self.role=='a_cf_return' and (frame!=saved['a_cf']['registers']['rbp'] or int(gdb.parse_and_eval('$rsp'))!=saved['a_cf']['registers']['rsp']+8): return False
"""
        script=script.replace(needle,patch+needle)
        # Classify each probe's return from its authenticated selector before
        # any capture reads memory; refuse rather than guess on a mismatch.
        patch="""            if self.role in CONFIG.get('access_return_abi',{}):
                abi=CONFIG['access_return_abi'][self.role]
                try:
                    selector=word(slide+abi['selref']);name=string(selector)
                except (gdb.error,ValueError) as error: raise ValueError('path probe return ABI refusal: unreadable selector '+repr(error))
                if name!=abi['selector']: raise ValueError('path probe return ABI refusal: selector '+repr(name))
                if abi['selector']=='length' and r['r13']!=selector: raise ValueError('path probe return ABI refusal: r13 is not the length selector')
                if r[abi['receiver']]!=saved[abi['anchor']]['registers'][abi['receiver']]: raise ValueError('path probe receiver identity refusal')
"""
        script=script.replace("            if spec.get('select_thread'): selected_thread=tid",patch+"            if spec.get('select_thread'): selected_thread=tid")
    if config.get('canonical_receiving'):
        patch="""            frame=int(gdb.parse_and_eval('$rbp'))
            if self.role=='e_cf':
                if string(word(int(gdb.parse_and_eval('$rsi'))+16))!='NSURLCanonicalPathKey': return False
                u=int(gdb.parse_and_eval('$rdi'))
                if CONFIG.get('early_fixture_url'):
                    if u!=CONFIG['early_fixture_url']: return False
                elif memory(word(u+24)+17,len(CONFIG['canonical_target_url']))!=CONFIG['canonical_target_url'].encode(): return False
            if self.role=='e_cf_return' and (frame!=saved['e_cf']['registers']['rbp'] or int(gdb.parse_and_eval('$rsp'))!=saved['e_cf']['registers']['rsp']+8): return False
            if self.role=='e_adapter_return' and (frame!=saved['e_adapter']['registers']['rbp'] or int(gdb.parse_and_eval('$rsp'))!=saved['e_adapter']['registers']['rsp']+8): return False
            if self.role=='e_modern' and frame!=saved['e_adapter']['registers']['rsp']-8: return False
            if self.role.startswith('e_guard') and frame!=saved['e_modern']['frame']: return False
            if self.role=='c_path' and int(gdb.parse_and_eval('$rdi'))!=saved['a_resource']['url']['address']: return False
            if self.role=='c_creator' and int(gdb.parse_and_eval('$rdi'))!=saved['a_resource']['url']['address']: return False
            if self.role in ('c_attributes','c_attributes_return','c_parse') and frame!=saved['c_path']['registers']['rbp']: return False
            if self.role=='c_adapter' and string(int(gdb.parse_and_eval('$rsi')))!=saved['c_path_return']['path']: return False
            if self.role=='c_adapter_return' and (frame!=saved['c_adapter']['registers']['rbp'] or int(gdb.parse_and_eval('$rsp'))!=saved['c_adapter']['registers']['rsp']+8): return False
            if self.role=='c_modern' and frame!=saved['c_adapter']['registers']['rsp']-8: return False
            if self.role.startswith('c_guard') and frame!=saved['c_modern']['frame']: return False
            if self.role=='c_creator_return' and (frame!=saved['c_creator']['registers']['rbp'] or int(gdb.parse_and_eval('$rsp'))!=saved['c_creator']['registers']['rsp']+8): return False
"""
        script=script.replace(needle,patch+needle)
    return script.replace('word=word, string=string, opaque=opaque, slide=slide, attrlist=attrlist,','word=word, string=string, opaque=opaque, slide=slide, attrlist=attrlist, bound=bound,')


def configure(original,prepared):
    config=base_configure(original,prepared);s=config['stages'];config['max_events']=1024
    if '--canonical-receiving' in sys.argv:return canonical_receiving(config,prepared,mixed='--mixed-fullpath' in sys.argv)
    if '--bundle-access-condition' in sys.argv:return bundle_access_condition(config)
    if '--registration-data' in sys.argv:return registration_data(config)
    if '--registration-producer' in sys.argv:return registration_producer(config)
    if '--registration-origin' in sys.argv:return registration_origin(config)
    if '--file-resource' in sys.argv:return file_resource(config,prepared)
    def stage(vm,capture,**kw):
        return dict(vm=vm,image='provider',selected_only=True,capture=dict(instructions='opaque(rip,32)',**capture),**kw)
    s['url_entry']['static_add']=['preparation_path','stat_dispatch']
    # Free the consumer/return sites throughout the observed fill window.
    s['url_entry']['remove']=[]
    s['url_entry'].pop('next_stage',None)
    s['preparation_attributes']['static_add']+=['lower_adapter']
    s['lower_adapter']['remove']=['stat_dispatch','resource_return']
    s['stat_dispatch']=stage(0x5002c,dict(number='rax',args='[rdi,rsi,rdx,rcx,r8,r9]',
        path='string(rsi) if rax in (469,470) else string(rdi) if rax not in (189,281,339,343) else None',buffer='rdx if rax in (469,470) else rsi',
        caller='word(rsp)',outer_caller='word(rsp+8)',caller_bytes='opaque(word(rsp)-10,32)',
        outer_bytes='opaque(word(rsp+8)-16,32)',producer='word(rip+0x49ff4+rax*8)'),remember=True,
        next_address='word(rip+0x49ff4+rax*8)',add=['stat_private'])
    s['stat_private']=dict(vm=0,selected_only=True,remember=True,capture=dict(args='[rdi,rsi,rdx,rcx,r8,r9]',instructions='opaque(rip,64)',caller='word(rsp)'),next_address='word(rsp)',add=['stat_private_return'],static_add=['stat_linux'])
    s['stat_linux']=stage(0,dict(number='rdi',args='[rsi,rdx,rcx,r8,r9,word(rsp+8)]'),remember=True,next_address='word(rsp)',add=['stat_linux_return'])
    from xsim.macho import MachO
    s['stat_linux']['vm']=MachO.open(Path(prepared)/'provider/libsystem_kernel.dylib').symbols['___linux_syscall']
    s['stat_linux_return']=dict(vm=0,selected_only=True,capture=dict(result='rax',entry="saved['stat_linux']"),static_add=['stat_linux'])
    s['stat_private_return']=dict(vm=0,selected_only=True,capture=dict(result='rax',entry="saved['stat_dispatch']"),remove=['stat_linux','stat_linux_return'],next_address="saved['stat_dispatch']['caller']",add=['stat_public_return'])
    s['stat_public_return']=dict(vm=0,selected_only=True,capture=dict(result='rax',entry="saved['stat_dispatch']",buffer="opaque(saved['stat_dispatch']['buffer'],256) if (rax & 0xffffffff)==0 else opaque(0)",device="word(saved['stat_dispatch']['buffer']) & 0xffffffff if (rax & 0xffffffff)==0 else None"),static_add=['stat_dispatch'])
    roles=['stat_dispatch','stat_private','stat_private_return','stat_public_return','stat_linux','stat_linux_return']
    s['preparation_attributes_return'].setdefault('remove',[]).extend(roles+['resource_return','lower_adapter','lower_raw','lower_linux','lower_linux_return','lower_cerror','lower_errno_global','lower_errno_tls','lower_errno_done'])
    s['preparation_attributes_return']['static_add']+=['volume_producer']
    s['preparation_attributes_return'].update(next_address="saved['resource_entry']['caller']",add=['resource_return'])
    s['url_return'].setdefault('remove',[]).extend(roles)
    s['resource_return'].setdefault('remove',[]).extend(roles+['preparation_path','preparation_path_return'])
    if '--table-producer' in sys.argv: table_producer(config)
    if '--count-error' in sys.argv: count_error(config)
    if '--covered-mounts' in sys.argv: covered_mounts(config)
    return config


def table_producer(config):
    # getmntinfo_r_np creates fresh local storage on each call. Follow its
    # getfsstat stub into the actual bound target; never call the inferior.
    import hashlib
    from xsim.macho import MachO
    path=Path('/mnt/DATA/xsim-linux-cache/host-runtime-mount/root/Library/Developer/CoreSimulator/Profiles/Runtimes/iOS 26.5.simruntime/Contents/Resources/RuntimeRoot/usr/lib/system/libsystem_c.dylib')
    if not path.exists(): path=Path('/ios-mount-root/root/Library/Developer/CoreSimulator/Profiles/Runtimes/iOS 26.5.simruntime/Contents/Resources/RuntimeRoot/usr/lib/system/libsystem_c.dylib')
    sim=path.with_name('libsystem_sim_kernel.dylib')
    config['images']['sim_kernel']['sha256']=hashlib.sha256(sim.read_bytes()).hexdigest()
    m=MachO.open(path)
    config['images']['enum_libc']=dict(image='/usr/lib/system/libsystem_c.dylib',sha256=hashlib.sha256(path.read_bytes()).hexdigest(),text_vm=0,fat_offset=16384)
    from tools.receive_bootstrap_volume_attributes import PREPARED,DESCRIPTOR_HANDOFF
    if '--binding-repair' in sys.argv:
        authored=DESCRIPTOR_HANDOFF/'libsystem_sim_kernel.dylib'
        config['images']['sim_kernel'].update(image=str(PREPARED/'overlay/usr/lib/system/libsystem_sim_kernel.dylib'),sha256=hashlib.sha256(authored.read_bytes()).hexdigest(),fat_offset=0,text_vm=0)
    config['images']['host_adapter']['sha256']=hashlib.sha256((DESCRIPTOR_HANDOFF/'libxsim_kernel.dylib').read_bytes()).hexdigest()
    for key,name,suffix in [('enum_base_host','libxsim_kernel_base.dylib','/usr/lib/system/libxsim_kernel_base.dylib'),('enum_base_sim','libxsim_kernel_base_sim.dylib',str(PREPARED/'overlay/usr/lib/system/libxsim_kernel_base.dylib'))]:
        config['images'][key]=dict(image=suffix,sha256=hashlib.sha256((DESCRIPTOR_HANDOFF/name).read_bytes()).hexdigest(),text_vm=0,fat_offset=0)
    s=config['stages']
    s['preparation_table']['remove']=['resource_return']
    s['preparation_table']['capture'].update(binding='bound(rip+0x80fa)',stub='opaque(rip+0x80fa,6)')
    s['preparation_table'].update(next_address='bound(rip+0x80fa)',add=['enum_entry'])
    s['enum_entry']=dict(vm=m.symbols['_getmntinfo_r_np'],image='enum_libc',selected_only=True,remember=True,capture=dict(slot='rdi',flags='rsi',caller='word(rsp)',instructions='opaque(rip,40)'),static_add=['enum_stub'])
    s['enum_stub']=dict(vm=0x7cedc,image='enum_libc',selected_only=True,remember=True,capture=dict(buffer='rdi',capacity='rsi',flags='rdx',caller='word(rsp)',stub='opaque(rip,6)',binding='bound(rip)'),next_address='bound(rip)',add=['enum_bound'])
    s['enum_bound']=dict(vm=0,selected_only=True,remember=True,capture=dict(args='[rdi,rsi,rdx]',caller='word(rsp)',instructions='opaque(rip,96)'),next_address='word(rsp)',add=['enum_return'])
    s['enum_return']=dict(vm=0,selected_only=True,capture=dict(result='rax & 0xffffffff',entry="saved['enum_stub']",executed="saved['enum_bound']",table="opaque(saved['enum_stub']['buffer'],(rax & 0xffffffff)*2168) if saved['enum_stub']['buffer'] and 0 < rax < 1024 and rax*2168 <= saved['enum_stub']['capacity'] else opaque(0)"),static_add=['enum_stub'])
    s['preparation_table_return']['remove']=['enum_entry','enum_stub','enum_bound','enum_return']
    s['preparation_table_return']['static_add']+=['resource_return']


def count_error(config):
    """One count's real producer, scoped Linux calls, and executed errno store.

    Pins belong to the R42 frozen Simulator adapter and bridge, not host roles.
    The two consumer return sites remain armed; one lower call replaces its
    entry site with its return site so the active hardware budget stays four.
    """
    s=config['stages']
    from tools.receive_bootstrap_volume_attributes import DESCRIPTOR_HANDOFF,PREPARED
    import hashlib
    adapter=DESCRIPTOR_HANDOFF/'libxsim_kernel_sim.dylib'
    config['images']['count_adapter']=dict(image=str(PREPARED/'overlay/usr/lib/system/libxsim_kernel.dylib'),sha256=hashlib.sha256(adapter.read_bytes()).hexdigest(),text_vm=0,fat_offset=0)
    from xsim.macho import MachO
    m=MachO.open(adapter)
    def site(vm,image,capture,**kw):
        return dict(vm=vm,image=image,selected_only=True,capture=dict(instructions='opaque(rip,32)',**capture),**kw)
    # Retire getmntinfo entry: the actual stub already saves the public caller.
    s['enum_bound'].update(next_address='bound(rip+0x42)',add=['count_entry'])
    s['count_entry']=dict(vm=0,selected_only=True,remember=True,remove=['volume_producer'],capture=dict(args='[rdi,rsi,rdx,rcx,r8,r9]',caller='word(rsp)',instructions='opaque(rip,64)'),next_address='word(rsp)',add=['count_result'],static_add=['count_linux'])
    # The adapter's own Linux import is observed only during this one producer.
    s['count_linux']=site(0x7dbe,'count_adapter',dict(number='rdi',args='[rsi,rdx,rcx,r8,r9,word(rsp+8)]',caller='word(rsp)',path='string(rdx) if rdi in (257,332) else None',row="opaque(rbp-0x20a8,8) if word(rsp)==saved['count_entry']['registers']['rip']+0x1db else opaque(0)",mount_path="string(rbp-0x20a0) if word(rsp)==saved['count_entry']['registers']['rip']+0x1db else None"),remember=True,next_address='word(rsp)',add=['count_linux_result'])
    s['count_linux_result']=dict(vm=0,selected_only=True,capture=dict(result='(rax & 0xffffffff)-0x100000000 if rax & 0x80000000 else rax & 0xffffffff',entry="saved['count_linux']",statx="opaque(saved['count_linux']['args'][4],256) if saved['count_linux']['number']==332 else opaque(0)",row="opaque(r14,8) if saved['count_linux']['caller']==saved['count_entry']['registers']['rip']+0xa0f else opaque(0)",mount_path="string(r14+8) if saved['count_linux']['caller']==saved['count_entry']['registers']['rip']+0xa0f else None"),static_add=['count_linux'])
    s['count_result']=dict(vm=0,selected_only=True,remember=True,capture=dict(signed_result='(rax & 0xffffffffffffffff)-0x10000000000000000 if rax & 0x8000000000000000 else rax',entry="saved['count_entry']",instructions='opaque(rip,32)'),remove=['count_linux','count_linux_result'],next_address='rip+15',add=['count_errno_store'])
    s['count_errno_store']=dict(vm=0,selected_only=True,remember=True,capture=dict(pointer='rax',value='rbx & 0xffffffff',before='opaque(rax,4)',instructions='opaque(rip,16)'),next_address='rip+2',add=['count_errno_written'])
    s['count_errno_written']=dict(vm=0,selected_only=True,capture=dict(pointer="saved['count_errno_store']['pointer']",after="opaque(saved['count_errno_store']['pointer'],4)",instructions='opaque(rip,16)'),next_address="saved['enum_stub']['caller']",add=['enum_return'])
    # First count only. No fill/constructor-chain recapture is needed.
    s['enum_return']['static_add']=[]
    s['enum_return']['finish']=True
    s['enum_return']['capture']['signed_result']='(rax & 0xffffffff)-0x100000000 if rax & 0x80000000 else rax & 0xffffffff'


def covered_mounts(config):
    """R44's byte-verified sites; retain full table/CSI chain after success."""
    count_error(config)
    config['covered_mounts']=True
    s=config['stages']
    s['count_linux']['vm']=0x80ae
    # R44 adds a visibility statx in the count loop before fs_fd's statx.
    s['count_linux']['capture']['row']="opaque(rbp-0x21c8,8) if word(rsp)==saved['count_entry']['registers']['rip']+0x1f0 else opaque(0)"
    s['count_linux']['capture']['mount_path']="string(rbp-0x21c0) if word(rsp)==saved['count_entry']['registers']['rip']+0x1f0 else None"
    s['count_linux_result']['capture']['row']="opaque(rbp-0x21c8,8) if saved['count_linux']['caller']==saved['count_entry']['registers']['rip']+0x2b1 else opaque(r14,8) if saved['count_linux']['caller']==saved['count_entry']['registers']['rip']+0xcff else opaque(0)"
    s['count_linux_result']['capture']['mount_path']="string(rbp-0x21c0) if saved['count_linux']['caller']==saved['count_entry']['registers']['rip']+0x2b1 else string(r14+8) if saved['count_linux']['caller']==saved['count_entry']['registers']['rip']+0xcff else None"
    # The mount getattrlist path returns directly from the authored adapter;
    # retire its lower scope here before unrelated process traffic can hit it.
    s['preparation_mount_attributes_return'].setdefault('remove',[]).extend(['lower_adapter','lower_raw','lower_linux','lower_linux_return','lower_cerror','lower_errno_global','lower_errno_tls','lower_errno_done'])
    s['enum_return'].pop('finish',None)
    s['enum_return']['static_add']=['enum_stub','volume_producer']


def file_resource(config,prepared):
    """One exact FSNode property invocation, its real producer and caller gate."""
    from copy import deepcopy
    from xsim.macho import MachO
    old=config['stages']
    s={k:deepcopy(old[k]) for k in ('call','resource_entry','resource_return','returned','preparation_path','preparation_path_return','preparation_attributes','preparation_attributes_return','preparation_parse')}
    config.update(stages=s,initial=['call'],file_resource=True,file_resource_caller_vm=0xe686,file_resource_target_path='/private/preboot')
    def site(vm,image,capture,**kw):
        return dict(vm=vm,image=image,selected_only=True,capture=dict(instructions='opaque(rip,32)',**capture),**kw)
    config['initial']=['call','resource_entry']
    s['call']['static_add']=[]
    s['call']['once']=False
    s['call']['remember']=True
    s['resource_entry']['remove']=['call']
    s['resource_entry']['static_add']=['file_cf_call']
    s['resource_entry']['capture']['outer_call']="saved['call']"
    s['file_cf_call']=site(0xf857,None,dict(url='opaque(rdi,256)',key='opaque(rsi)',key_text='string(word(rsi+16))',value_out='rdx',error_out='rcx',local_value='opaque(rbp-0x58,8)',local_error='opaque(rbp-0x60,8)',binding='bound(slide+0x1ce3c6)',stub='opaque(slide+0x1ce3c6,6)'),remember=True,next_address='bound(slide+0x1ce3c6)',add=['file_cf_backend'],static_add=['file_cf_return'])
    s['file_cf_call'].pop('image')
    s['file_cf_backend']=dict(vm=0,selected_only=True,capture=dict(url='opaque(rdi)',key_text='string(word(rsi+16))',value_out='rdx',error_out='rcx',caller='word(rsp)',instructions='opaque(rip,64)'),static_add=['file_creator','preparation_path'])
    s['file_cf_return']=site(0xf85c,None,dict(result_bool='rax & 0xff',entry="saved['file_cf_call']",value="opaque(word(saved['file_cf_call']['value_out']))",error="opaque(word(saved['file_cf_call']['error_out'])) if saved['file_cf_call']['error_out'] else opaque(0)",local_value='opaque(rbp-0x58,8)',local_error='opaque(rbp-0x60,8)'),remember=True,static_add=['file_value_check','file_false','file_cf_failed_decision'])
    s['file_cf_return'].pop('image')
    s['file_creator']=site(0x1875e,'csi',dict(url='opaque(rdi,256)',attributes='opaque(rsi,256)',flags='word(rsi)',input_word_80='word(rsi+0x80)',output='rdx',before='opaque(rdx,8)',caller='word(rsp)'),remember=True,next_address='word(rsp)',add=['file_creator_return'])
    s['file_creator_return']=dict(vm=0,selected_only=True,capture=dict(result_bool='rax & 0xff',entry="saved['file_creator']",value="opaque(word(saved['file_creator']['output']))",output_bytes="opaque(saved['file_creator']['output'],8)"))
    s['preparation_path']['remove']=[]
    s['preparation_path_return']['remember']=True
    s['preparation_attributes']['remove']=['file_creator','file_creator_return']
    s['preparation_attributes']['static_add']=['preparation_attributes_return','file_adapter']
    vm=MachO.open(Path(prepared)/'provider/libxsim_kernel_sim.dylib').symbols['_xsim_sys_getattrlistat']
    s['file_adapter']=site(vm,'adapter',dict(request="attr_request('getattrlistat',r)",caller='word(rsp)'),remember=True,remove=['preparation_attributes_return'],next_address='word(rsp)',add=['file_adapter_return'],static_add=['file_open'])
    linux_vm=MachO.open(Path(prepared)/'provider/libsystem_kernel.dylib').symbols['___linux_syscall']
    s['file_open']=site(linux_vm,'provider',dict(number='rdi',args='[rsi,rdx,rcx,r8,r9,word(rsp+8)]',path='string(rdx)',caller='word(rsp)'),remember=True,next_address='word(rsp)',add=['file_open_return'])
    s['file_open_return']=dict(vm=0,selected_only=True,capture=dict(signed_result='(rax & 0xffffffff)-0x100000000 if rax & 0x80000000 else rax & 0xffffffff',entry="saved['file_open']"),static_add=['file_open'])
    s['file_adapter_return']=dict(vm=0,selected_only=True,capture=dict(signed_result='(rax & 0xffffffff)-0x100000000 if rax & 0x80000000 else rax & 0xffffffff',response="attr_result(saved['file_adapter']['request'],rax)"),remove=['file_open','file_open_return'],next_address='rip+15',add=['file_errno_store'],static_add=['preparation_attributes_return'])
    s['file_errno_store']=dict(vm=0,selected_only=True,remember=True,capture=dict(pointer='rax',value='rbx & 0xffffffff',before='opaque(rax,4)',instructions='opaque(rip,16)'),next_address='rip+2',add=['file_errno_written'])
    s['file_errno_written']=dict(vm=0,selected_only=True,remember=True,capture=dict(pointer="saved['file_errno_store']['pointer']",after="opaque(saved['file_errno_store']['pointer'],4)"))
    lower=['file_adapter','file_adapter_return','file_open','file_open_return','file_errno_store','file_errno_written']
    s['preparation_attributes_return']['capture'].update(public_signed32='(rax & 0xffffffff)-0x100000000 if rax & 0x80000000 else rax & 0xffffffff',errno_store="saved['file_errno_written'] if 'file_errno_written' in saved else None")
    s['preparation_attributes_return']['remove']=lower
    s['preparation_attributes_return']['static_add']=['preparation_parse','file_creator']
    s['preparation_attributes_return'].pop('next_address',None)
    s['preparation_attributes_return'].pop('add',None)
    s['preparation_parse']['static_add']=[]
    s['file_value_check']=site(0xf8eb,None,dict(value='opaque(word(rbp-0x58))',option='r15 & 0xff',error_out='word(rbp-0x50)'),remove=['file_error_copy','file_cf_failed_decision'],static_add=['file_error_decision']);s['file_value_check'].pop('image')
    s['file_error_decision']=site(0xf901,None,dict(error_out='word(rbp-0x50)',value='opaque(word(rbp-0x58))'));s['file_error_decision'].pop('image')
    s['file_false']=site(0xf992,None,dict(value='opaque(word(rbp-0x58))',error_out='word(rbp-0x50)',option='r15 & 0xff'),remove=['file_value_check','file_error_decision','file_error_copy','file_cf_failed_decision','file_make_error','file_made_error']);s['file_false'].pop('image')
    s['file_cf_failed_decision']=site(0xf892,None,dict(branch_bool='rbx & 0xff',error_out='word(rbp-0x50)',local_error='opaque(word(rbp-0x60))'));s['file_cf_failed_decision'].pop('image')
    s['file_error_copy']=site(0xf979,None,dict(error='opaque(r14)',error_out='word(rbp-0x50)'));s['file_error_copy'].pop('image')
    s['file_make_error']=site(0xf933,None,dict(domain='opaque(rdi)',code='rsi',user_info='opaque(rdx)',function='string(rcx)',source='string(r8)',line='r9'),next_address='rip+5',add=['file_made_error']);s['file_make_error'].pop('image')
    s['file_made_error']=dict(vm=0,selected_only=True,capture=dict(error='opaque(rax)'))
    focused=[k for k in s if k not in ('call','resource_entry','resource_return','returned')]
    s['file_cf_return']['remove']=lower+['file_cf_backend','file_creator','file_creator_return','preparation_path','preparation_path_return','preparation_attributes','preparation_attributes_return','preparation_parse']
    s['resource_return']['remove']=focused
    s['resource_return']['static_add']=['returned']
    s['resource_return'].pop('next_stage',None)
    s['returned']['remove']=['resource_entry','resource_return',*focused]
    return config


def registration_origin(config):
    """The selected comparison, actual status producer and outer r15/EAX path."""
    from copy import deepcopy
    old=config['stages'];s={k:deepcopy(old[k]) for k in ('call','returned','resource_entry','resource_return')}
    config.update(stages=s,initial=['call'],registration_origin=True,registration_resource_caller_vm=0xe686,registration_status_callers=[0x15922d,0x1593c0])
    signed='(rax & 0xffffffff)-0x100000000 if rax & 0x80000000 else rax & 0xffffffff'
    r15signed='(r15 & 0xffffffff)-0x100000000 if r15 & 0x80000000 else r15 & 0xffffffff'
    def site(vm,capture,**kw):
        return dict(vm=vm,selected_only=True,capture=dict(instructions='opaque(rip,64)',**capture),**kw)
    s['call'].update(remember=True,static_add=['returned','resource_entry','reg_convert','reg_direct'])
    s['call']['capture']['callee_frame']='rsp-16'
    s['resource_entry'].update(remember=True,remove=['reg_convert','reg_direct'],static_add=['reg_path'])
    s['resource_entry']['capture']['outer_call']="saved['call']"
    s['reg_path']=site(0x19f51,dict(buffer='rdx',capacity='rcx',url='opaque(rdi,256)'),image='csi',remember=True,static_add=['reg_path_return'])
    s['reg_path_return']=site(0x19f56,dict(path="string(saved['reg_path']['buffer']) if rax & 255 else None",result_bool='rax & 255'),image='csi',remember=True)
    s['resource_return'].update(remember=True,remove=['reg_path','reg_path_return'],static_add=['reg_compare_false','reg_convert','reg_direct'])
    s['resource_return'].pop('next_stage',None)
    s['resource_return']['capture']['path']="saved['reg_path_return']['path'] if 'reg_path_return' in saved else None"
    s['reg_compare_false']=site(0xe6b3,dict(value='opaque(word(rbp-0x38))',property_result="saved['resource_return']",return_address='word(rbp+8)'),remember=True,static_add=['reg_compare_finish'])
    s['reg_compare_finish']=site(0xe6ea,dict(result_before_move='r13 & 255'),next_address="saved['reg_compare_false']['return_address']",add=['reg_compare_return'])
    s['reg_compare_return']=dict(vm=0,selected_only=True,remember=True,capture=dict(result_bool='rax & 255',instructions='opaque(rip,64)'),static_add=['reg_cleanup'])
    s['reg_compare_taken']=dict(vm=0,selected_only=True,capture=dict(instructions='opaque(rip,64)',comparison="saved['reg_compare_return']"),static_add=['reg_cleanup'])
    s['reg_convert']=site(0xfde5d,dict(error='opaque(rdi,256)',caller='word(rsp)',caller_vm='word(rsp)-slide',caller_frame='rbp'),remember=True,next_address='word(rsp)',add=['reg_convert_return'],static_add=['reg_domain_return','reg_code_return'])
    s['reg_domain_return']=site(0xfde9e,dict(domain='opaque(rax,256)'),remember=True)
    s['reg_code_return']=site(0xfdeba,dict(code='rax'),remember=True)
    s['reg_convert_return']=dict(vm=0,selected_only=True,remember=True,capture=dict(status=signed,entry="saved['reg_convert']",domain="saved['reg_domain_return'] if 'reg_domain_return' in saved else None",code="saved['reg_code_return'] if 'reg_code_return' in saved else None",instructions='opaque(rip,64)'))
    s['reg_status_written']=dict(vm=0,selected_only=True,capture=dict(status=r15signed,conversion="saved['reg_convert_return']",instructions='opaque(rip,32)'))
    s['reg_find_return']=site(0x159172,dict(status=signed,unit='opaque(rbp-0x58,4)',data='opaque(rbp-0x68,8)'),next_address='rip+3',add=['reg_find_written'])
    s['reg_find_written']=dict(vm=0,selected_only=True,capture=dict(status=r15signed,instructions='opaque(rip,32)'))
    s['reg_direct']=site(0x159a1f,dict(context='opaque(word(rbp-0x70),128)',database='opaque(word(word(rbp-0x70)))',status_before=r15signed),remember=True,static_add=['reg_direct_written'])
    s['reg_direct_written']=site(0x159a25,dict(status=r15signed,origin="saved['reg_direct']"),static_add=['reg_cleanup'])
    s['reg_cleanup']=site(0x159a2d,dict(status=r15signed,frame_matches="rbp==saved['call']['callee_frame']",error_local='opaque(word(rbp-0x78))'),remember=True,static_add=['reg_final_move'])
    s['reg_final_move']=site(0x159a6f,dict(status=r15signed),static_add=['reg_final_written'])
    s['reg_final_written']=site(0x159a72,dict(status=signed))
    focus=[k for k in s if k not in ('call','returned')]
    s['reg_convert']['remove']=[k for k in focus if k!='reg_convert']
    s['reg_convert_return']['remove']=['reg_domain_return','reg_code_return']
    s['reg_direct']['remove']=[k for k in focus if k!='reg_direct']
    s['reg_cleanup']['remove']=[k for k in focus if k!='reg_cleanup']
    s['returned']['remove']=focus
    return config


def registration_producer(config):
    """One registration callee's helper failure, creator, slot and consumer."""
    from copy import deepcopy
    registration_origin(config)
    old=config['stages'];tail=('call','returned','reg_cleanup','reg_final_move','reg_final_written')
    s={k:deepcopy(old[k]) for k in tail}
    config.pop('registration_origin')
    config.update(stages=s,registration_producer=True,producer_stores={str(0x15af2f):0x15af46,str(0x15acb6):0x15acdb})
    signed='(rax & 0xffffffff)-0x100000000 if rax & 0x80000000 else rax & 0xffffffff'
    def site(vm,capture=None,**kw):return dict(vm=vm,selected_only=True,capture=dict(instructions='opaque(rip,64)',**(capture or {})),**kw)
    abi=dict(args='[rdi,rsi,rdx,rcx,r8,r9]',stack_args='opaque(rsp,32)',frame='rsp-16')
    s['call']['static_add']=['p_call']
    s['p_call']=site(0x15939d,dict(**abi,error_out='word(rsp+24)',before='opaque(word(rsp+24),8)',return_address='rip+5'),remember=True,static_add=['p_entry','p_return'])
    s['p_entry']=site(0x15abe4,dict(args='[rdi,rsi,rdx,rcx,r8,r9]',stack_args='opaque(rsp+8,32)',error_out='word(rsp+32)',before='opaque(word(rsp+32),8)',frame='rsp-8',caller='word(rsp)'),remember=True,static_add=['p_create','p_directory_call'])
    s['p_directory_call']=site(0x15aef4,abi,remember=True,static_add=['p_directory_return','p_dispatch_call'])
    s['p_dispatch_call']=site(0x158cda,abi,remember=True,remove=['p_create','p_directory_return'],static_add=['p_dispatch_return','p_server_call','p_client_call'])
    s['p_server_call']=site(0x15b330,abi,remember=True,remove=['p_client_call','p_dispatch_return'],next_address='rip+5',add=['p_operation_return'],static_add=['p_server_operation'])
    s['p_client_call']=site(0x15b2d1,abi,remember=True,remove=['p_server_call','p_dispatch_return'],next_address='rip+5',add=['p_operation_return'])
    s['p_server_operation']=site(0x164204,dict(**abi,context='opaque(rdi,128)',registration_info='opaque(rsi,512)',data='opaque(rcx,256)'),remember=True,next_address='rip+5',add=['p_server_operation_return'])
    s['p_server_operation_return']=dict(vm=0,selected_only=True,capture=dict(status=signed,entry="saved['p_server_operation']"))
    s['p_operation_return']=dict(vm=0,selected_only=True,capture=dict(status=signed),remove=['p_server_operation','p_server_operation_return'],static_add=['p_dispatch_return'])
    s['p_dispatch_return']=site(0x158cdf,dict(status=signed),static_add=['p_directory_return'])
    s['p_directory_return']=site(0x15aef9,dict(status=signed),static_add=['p_test'])
    s['p_test']=site(0x15af03,dict(status='(rbx & 0xffffffff)-0x100000000 if rbx & 0x80000000 else rbx & 0xffffffff'),static_add=['p_failure','p_success'])
    s['p_failure']=site(0x15af07,dict(status='(rbx & 0xffffffff)-0x100000000 if rbx & 0x80000000 else rbx & 0xffffffff'),remove=['p_success'],static_add=['p_create'])
    s['p_success']=site(0x15af4d,dict(result_bool='rbx & 255'),remove=['p_failure','p_create'])
    s['p_create']=site(0xff447,dict(domain='opaque(rdi,128)',domain_characters='opaque(word(rdi+16),64)',code='rsi',user_info='opaque(rdx)',function='string(rcx)',source='string(r8)',line='r9',caller='word(rsp)',caller_vm='word(rsp)-slide',store_vm='0x15af46 if word(rsp)-slide==0x15af2f else 0x15acdb',slot_before="opaque(saved['p_entry']['error_out'],8)"),remember=True,next_address='word(rsp)',add=['p_created'])
    s['p_created']=dict(vm=0,selected_only=True,remember=True,capture=dict(object='opaque(rax,256)',creator="saved['p_create']"),next_address="slide+saved['p_create']['store_vm']",add=['p_store'])
    s['p_store']=dict(vm=0,selected_only=True,remember=True,capture=dict(slot='rax',object='rbx',before='opaque(rax,8)',instructions='opaque(rip,16)'),next_address='rip+3',add=['p_stored'])
    s['p_stored']=dict(vm=0,selected_only=True,remember=True,capture=dict(slot="saved['p_store']['slot']",object="word(saved['p_store']['slot'])",after="opaque(saved['p_store']['slot'],8)"))
    s['p_return']=site(0x1593a2,dict(result_bool='rax & 255',slot="saved['p_entry']['error_out']",object="opaque(word(saved['p_entry']['error_out']),256)",slot_bytes="opaque(saved['p_entry']['error_out'],8)",entry="saved['p_entry']"),remember=True,static_add=['p_consume','reg_cleanup','returned'])
    s['p_consume']=site(0x1593bb,dict(error='opaque(rdi,256)',slot="saved['p_entry']['error_out']",slot_object="word(saved['p_entry']['error_out'])",same_object="rdi==saved['p_stored']['object']",caller_frame='rbp'),remember=True,next_address='rip+5',add=['p_converted'])
    s['p_converted']=dict(vm=0,selected_only=True,capture=dict(status=signed,consumed="saved['p_consume']"),next_address='rip+3',add=['p_status_written'])
    s['p_status_written']=dict(vm=0,selected_only=True,capture=dict(status='(r15 & 0xffffffff)-0x100000000 if r15 & 0x80000000 else r15 & 0xffffffff'))
    focus=[k for k in s if k not in ('call','returned')]
    s['p_return']['remove']=[k for k in focus if k!='p_return']
    s['reg_cleanup']['remove']=[k for k in focus if k!='reg_cleanup']
    s['returned']['remove']=focus
    return config


def registration_data(config):
    """Selected data creation, earlier error-slot writes and real validation."""
    from copy import deepcopy
    call=deepcopy(config['stages']['call']);s={'call':call}
    config.update(stages=s,initial=['call'],registration_data=True)
    def site(vm,capture=None,**kw):return dict(vm=vm,selected_only=True,capture=dict(instructions='opaque(rip,64)',**(capture or {})),**kw)
    signed='(rax & 0xffffffff)-0x100000000 if rax & 0x80000000 else rax & 0xffffffff'
    status='(r15 & 0xffffffff)-0x100000000 if r15 & 0x80000000 else r15 & 0xffffffff'
    call.update(remember=True,static_add=['d_bundle_call']);call['capture']['callee_frame']='rsp-16'
    s['d_bundle_call']=site(0x15939d,dict(error_out='word(rsp+24)',before='opaque(word(rsp+24),8)',frame='rsp-16'),remember=True,next_address='word(rsp+24)',add=['d_error_write'],static_add=['d_data_call'])
    s['d_error_write']=dict(vm=0,watch=True,once=False,selected_only=True,remember=True,capture=dict(slot="saved['d_bundle_call']['error_out']",object="opaque(word(saved['d_bundle_call']['error_out']),256)",after="opaque(saved['d_bundle_call']['error_out'],8)",writer_bytes='opaque(rip-16,32)',writer_image='watched_writer(rip)',caller='word(rbp+8)',frame_bytes='opaque(rbp,16)',outer_frame_bytes='follow(rbp,[0],16)',domain_object="follow(saved['d_bundle_call']['error_out'],[0,24],32)",domain_chars="follow(saved['d_bundle_call']['error_out'],[0,24,16],64)"))
    s['d_data_call']=site(0x1641aa,dict(args='[rdi,rsi,rdx,rcx,r8]',registration_info='opaque(rsi,512)',url='opaque(rdx,256)',array_out='opaque(r8,8)',error_object="opaque(word(saved['d_bundle_call']['error_out']),256)",return_address='rip+5'),remember=True,static_add=['d_data_entry','d_data_return'])
    s['d_data_entry']=site(0x1631cb,dict(args='[rdi,rsi,rdx,rcx,r8]',caller='word(rsp)',frame='rsp-8'),remember=True,static_add=['d_action'])
    s['d_action']=site(0x16322a,dict(action='rax & 0xffffffff'),next_stage="'d_other_action' if (rax & 0xffffffff) not in (203,204) else 'd_node_call' if saved['d_data_entry']['args'][2] else 'd_input_nil'")
    s['d_other_action']=site(0x1634de,dict(action='rax & 0xffffffff'))
    s['d_input_nil']=site(0x1635d7,dict(url='r13'))
    objc=dict(args='[rdi,rsi,rdx,rcx,r8,r9]',selector='string(rsi)',receiver='opaque(rdi,256)')
    s['d_node_call']=site(0x16326c,dict(**objc,url='opaque(rdx,256)',flags='rcx',error_out='r8'),remember=True,next_address='rip+6',add=['d_node_return'])
    s['d_node_return']=dict(vm=0,selected_only=True,capture=dict(object='opaque(rax,256)'),next_stage="'d_predicate_call' if rax else 'd_node_nil'")
    s['d_node_nil']=site(0x163630,dict(node='rax'))
    s['d_predicate_call']=site(0x163289,objc,remember=True,next_address='rip+6',add=['d_predicate_return'])
    s['d_predicate_return']=dict(vm=0,selected_only=True,capture=dict(result_bool='rax & 255'),next_stage="'d_url_call' if rax & 255 else 'd_node_false'")
    s['d_node_false']=site(0x16362b,dict(receiver='opaque(word(rbp-0x78),256)'))
    s['d_url_call']=site(0x1632a4,objc,remember=True,next_address='rip+6',add=['d_url_return'],static_add=['b_entry'])
    # Inside the helper actually selected at d_url_call (-[FSNode copyCFBundleWithError:] in this image).
    s['b_entry']=site(0x122e9,dict(args='[rdi,rsi,rdx]',selector='string(rsi)',error_out='rdx',caller='word(rsp)',frame='rsp-8'),remember=True,static_add=['b_check_call'])
    s['b_check_call']=site(0x12303,objc,next_address='rip+6',add=['b_check_return'])
    s['b_check_return']=dict(vm=0,selected_only=True,capture=dict(result_bool='rax & 255'),next_stage="'b_url_call' if rax & 255 else 'b_check_false'")
    s['b_check_false']=site(0x12392,dict(error_out='rbx'))
    s['b_url_call']=site(0x12325,objc,next_address='rip+6',add=['b_url_return'])
    s['b_url_return']=dict(vm=0,selected_only=True,remember=True,capture=dict(url='opaque(rax,256)',url_string='follow(rax,[24],256)'),static_add=['b_create_call'])
    s['b_create_call']=site(0x1233c,dict(args='[rdi,rsi]',allocator='rdi',url='opaque(rsi,256)'),next_address='rip+5',add=['b_create_return'])
    s['b_create_return']=dict(vm=0,selected_only=True,capture=dict(bundle='opaque(rax,256)'),next_stage="'b_create_nil' if not rax else None")
    s['b_create_nil']=site(0x123c3,dict(error_out='rbx',bundle='r14'))
    s['d_url_return']=dict(vm=0,selected_only=True,capture=dict(url='opaque(rax,256)'),next_stage="'d_dir_call' if rax else 'd_node_false'",remove=[k for k in s if k.startswith('b_')])
    s['d_dir_call']=site(0x16330d,dict(args='[rdi,rsi,rdx,rcx,r8,r9]',stack_argument='word(rsp)'),remember=True,next_address='rip+5',add=['d_dir_return'])
    s['d_dir_return']=dict(vm=0,selected_only=True,capture=dict(data='opaque(rax,256)'))
    s['d_data_return']=site(0x1641af,dict(data='opaque(rax,256)',error_out="saved['d_bundle_call']['error_out']",error_object="opaque(word(saved['d_bundle_call']['error_out']),256)",last_write="saved['d_error_write'] if 'd_error_write' in saved else None"),remember=True,static_add=['d_operation'])
    s['d_operation']=site(0x164204,dict(args='[rdi,rsi,rdx,rcx,r8,r9]',stack_args='opaque(rsp,24)',data='opaque(rcx,256)',frame='rsp-16'),remember=True,static_add=['d_operation_return','d_validation','d_early_reject'])
    s['d_validation']=site(0x161d0a,dict(data='opaque(word(rbp-0xb8),256)',store_return='rax',store_receiver='opaque(r14,128)',context='r13'),remember=True,remove=['d_early_reject'],static_add=['d_reject','d_nonnull'])
    s['d_early_reject']=site(0x161c3a,dict(context='r13',info='rbx',data='opaque(word(rbp-0xb8),256)',argument2='opaque(word(rbp-0xc0),256)',status=status),remove=['d_validation'])
    s['d_nonnull']=site(0x161d18,dict(store_return='rax'),next_stage="'d_type_call' if rax else None")
    s['d_type_call']=site(0x161d30,dict(data='opaque(rdi,256)'),next_address='rip+5',add=['d_type_test'])
    s['d_type_test']=site(0x161d35,dict(actual_type='rax',expected_type='r14'),static_add=['d_accept'])
    s['d_accept']=site(0x161d3e,dict(actual_type='rax',expected_type='r14'),remove=['d_reject'])
    s['d_reject']=site(0x161c45,dict(data='opaque(word(rbp-0xb8),256)',status=status),remove=['d_nonnull','d_type_call','d_type_test','d_accept'])
    s['d_operation_return']=site(0x164209,dict(status=signed,entry="saved['d_operation']"),finish=True)
    s['d_data_return']['remove']=[k for k in s if k not in ('call','d_bundle_call','d_data_return','d_operation','d_operation_return','d_validation','d_early_reject','d_nonnull','d_type_call','d_type_test','d_accept','d_reject')]
    s['d_operation_return']['remove']=[k for k in s if k!='d_operation_return']
    return config


def bundle_access_condition(config):
    """Follow the selected read's actual guards, never call the inferior."""
    registration_data(config);config['bundle_access_condition']=True;s=config['stages']
    def site(vm,capture=None,**kw):
        return dict(vm=vm,selected_only=True,remember=True,capture=dict(instructions='opaque(rip,32)',**(capture or {})),**kw)
    s['b_check_call'].update(remove=['d_error_write','d_url_return'],static_add=['a_read'])
    s['b_check_return'].update(next_address="saved['d_url_call']['registers']['rip']+6",add=['d_url_return'])
    s['a_read']=site(0x13633,dict(url='opaque(rdx,64)',url_string='follow(rdx,[24],256)',incoming_token='rcx',selector='string(rsi)'),static_add=['a_wrapper'])
    args=dict(url='opaque(rdx,64)',token='rcx',token_bytes='opaque(rcx,32)',operation='string(r8)',caller='word(rsp)',frame='rsp-8')
    s['a_wrapper']=site(0x1335c,args,next_stage="'a_wrapper_token' if rdx and not rcx else 'a_wrapper_tail' if rdx else 'a_wrapper_false'")
    s['a_wrapper_token']=site(0x13382,dict(own_token='rax',token_bytes='opaque(rax,32)'),next_stage="'a_wrapper_tail' if rax else 'a_wrapper_false'")
    s['a_wrapper_tail']=site(0x133ad,dict(url='opaque(rdx,64)',token='rcx',token_bytes='opaque(rcx,32)',operation='string(r8)'),static_add=['a_entry'])
    s['a_wrapper_false']=site(0x133b3,dict(url='r14',token='r15'))
    s['a_entry']=site(0x131d4,args,next_stage="'a_token' if rdx and not rcx else 'a_resource' if rdx else 'a_false'")
    s['a_token']=site(0x13201,dict(own_token='rax',token_bytes='opaque(rax,32)'),next_stage="'a_resource' if rax else 'a_false'")
    s['a_resource']=site(0x13232,dict(url='opaque(rdi,64)',selector='string(rsi)',key='opaque(rcx,32)',key_text='string(word(rcx+16))',value_out='rdx',before='opaque(rdx,8)',error_out='r8',token='r14',token_bytes='opaque(r14,32)'),next_address='bound(slide+0x1ce3c6)',add=['a_cf'],static_add=['a_resource_result'])
    s['a_cf']=dict(vm=0,selected_only=True,remember=True,capture=dict(url='rdi',key='rsi',key_text='string(word(rsi+16))',value_out='rdx',error_out='rcx',caller='word(rsp)',instructions='opaque(rip,32)'),next_address='word(rsp)',add=['a_cf_return'])
    s['a_cf_return']=dict(vm=0,selected_only=True,remember=True,capture=dict(result_bool='rax & 255',value="opaque(word(saved['a_cf']['value_out']),64)",error="opaque(word(saved['a_cf']['error_out']),64) if saved['a_cf']['error_out'] else opaque(0)"))
    s['a_resource_result']=site(0x13248,dict(result_bool='r15 & 255',value='opaque(r12,64)',slot='opaque(rbp-0x30,8)'),remove=['a_cf','a_cf_return'],next_stage="'a_path_probe' if r15 & 255 else 'a_false_resource'")
    # CoreServices f5c71c6e sends -length through selref 0x2a7cd8 (held in r13)
    # at 0x1325e and 0x1329d: rax is an NSUInteger, never a pointer. Only
    # 0x132ba's -fileSystemRepresentation (selref 0x2a7f78) returns a C string.
    config['access_return_abi']=dict(a_path_probe=dict(selref=0x2a7cd8,selector='length',receiver='r12',anchor='a_resource_result'),
        a_real_probe=dict(selref=0x2a7cd8,selector='length',receiver='r15',anchor='a_real_result'),
        a_representation=dict(selref=0x2a7f78,selector='fileSystemRepresentation',receiver='r15',anchor='a_real_result'))
    s['a_path_probe']=site(0x13264,dict(return_abi="'NSUInteger -length'",length='rax',canonical_value='opaque(r12,64)'),next_stage="'a_real_call' if rax else 'a_false_resource'")
    s['a_real_call']=site(0x13272,dict(path_object='opaque(rdi,64)',argument='rsi'),static_add=['a_real_result'])
    s['a_real_result']=site(0x1328b,dict(result='r15',object='opaque(r15,64)'),next_stage="'a_real_probe' if r15 else 'a_false_real'")
    s['a_real_probe']=site(0x132a3,dict(return_abi="'NSUInteger -length'",length='rax',real_value='opaque(r15,64)'),next_stage="'a_representation' if rax else 'a_false_path'")
    s['a_representation']=site(0x132c0,dict(return_abi="'const char * -fileSystemRepresentation'",result='rax',path='string(rax)'),next_stage="'a_lower' if rax else 'a_false_path'")
    s['a_lower']=site(0x13304,dict(operation='string(rdi)',flags='rsi',path='string(rdx)',token='opaque(rsp,32)',args='[rdi,rsi,rdx,rcx,r8,r9]'),static_add=['a_lower_result'])
    s['a_lower_result']=site(0x13309,dict(signed_result='(rax & 0xffffffff)-0x100000000 if rax & 0x80000000 else rax & 0xffffffff'),static_add=['a_result'])
    for name,vm in [('a_false',0x13310),('a_false_resource',0x13314),('a_false_real',0x1331f),('a_false_path',0x13318)]:
        s[name]=site(vm,dict(url='r15',canonical_value='r12',token='r14'),static_add=['a_result'])
    s['a_result']=site(0x1332d,dict(result_bool='rbx & 255'))
    s['d_data_return']['remove']+= [k for k in s if k.startswith('a_')]
    s['d_operation_return']['remove']+= [k for k in s if k.startswith('a_')]
    return config


def canonical_receiving(config,prepared,mixed=False):
    """R11: exact canonical key's fill/producer on the sealed R50 binding."""
    from xsim.macho import MachO
    import hashlib
    bundle_access_condition(config);config['canonical_receiving']=True;s=config['stages']
    adapter=Path(prepared)/'overlay/usr/lib/system/libxsim_kernel.dylib'
    m=MachO.open(adapter);k=MachO.open(Path(prepared)/'provider/libsystem_kernel.dylib')
    digest=hashlib.sha256(adapter.read_bytes()).hexdigest()
    expected='ed3a13fc6cb98aef853925cb767dc79d4987251b384dbd035032ce9647954cb4' if mixed else '69847f2699c64b57ca405ed1b3eb59cde7280aa3e1301babb2d9b8938a6bf1be'
    if digest!=expected:raise ValueError('canonical receiving adapter drift')
    config['images']['adapter'].update(image=str(adapter),sha256=digest)
    def site(vm,image,capture=None,**kw):return dict(vm=vm,image=image,selected_only=True,remember=True,capture=dict(instructions='opaque(rip,32)',**(capture or {})),**kw)
    signed='(rax & 0xffffffff)-0x100000000 if rax & 0x80000000 else rax & 0xffffffff'
    # Retire outer returns temporarily; re-arm the same saved addresses after CF.
    s['a_resource']['remove']=['b_check_return','d_data_return']
    s['a_cf']['static_add']=['c_path','c_creator']
    s['a_resource_result']['remove']+=['c_path','c_path_return','c_creator','c_creator_return']
    s['a_resource_result'].update(next_address="saved['b_check_call']['registers']['rip']+6",add=['b_check_return'],static_add=['d_data_return'])
    s['b_check_call']['remember']=True
    s['c_path']=site(0x19f51,'csi',dict(url='rdi',resolve='rsi',buffer='rdx',capacity='rcx'),remove=['c_creator'],static_add=['c_path_return'])
    s['c_path_return']=site(0x19f56,'csi',dict(result_bool='rax & 255',path="string(saved['c_path']['buffer']) if rax & 255 else None"),static_add=['c_attributes'])
    s['c_attributes']=site(0x19fe6,'csi',dict(request="attr_request('getattrlist',r)"),remove=['a_resource_result','a_cf_return'],static_add=['c_attributes_return','c_adapter'])
    s['c_adapter']=site(m.symbols['_xsim_sys_getattrlistat'],'adapter',dict(request="attr_request('getattrlistat',r)",caller='word(rsp)',frame='rsp-8',frame_bytes='opaque(rbp,16)',parent_frame='follow(rbp,[0],16)'),remove=['a_cf_return'],next_address='word(rsp)',add=['c_adapter_return'],static_add=['c_linux','c_modern'])
    s['c_linux']=site(k.symbols['___linux_syscall'],'provider',dict(number='rdi',args='[rsi,rdx,rcx,r8,r9,word(rsp+8)]',path='string(rdx) if rdi==257 else None',caller='word(rsp)'),next_address='word(rsp)',add=['c_linux_return'])
    s['c_linux_return']=dict(vm=0,selected_only=True,remember=True,capture=dict(result=signed,entry="saved['c_linux']",statx="opaque(saved['c_linux']['args'][4],256) if saved['c_linux']['number']==332 else opaque(0)"),static_add=['c_linux'])
    s['c_modern']=site(m.symbols['_attr_modern'],'adapter',dict(args='[rdi,rsi,rdx,rcx,r8]',attributes='opaque(rsp+8,24)',frame='rsp-8'),static_add=['c_guard_options'])
    # These PCs are tied to the digest above and opcode-checked below.
    checks={'c_guard_options':(0x3a0f,'48f7c3d2ffffff'),'c_guard_fullpath':(0x3c79,'f7c3f5ffff77'),'c_guard_common':(0x3cb9,'f7c3f061e021')}
    if mixed:checks={'c_guard_options':(0x3a0f,'48f7c3d2ffffff'),'c_guard_fullpath':(0x3c77,'4084f2'),'c_guard_reject':(0x4523,'48c7042400000000'),'c_guard_exit':(0x4542,'4c89f84881c498440000')}
    for name,(vm,raw) in checks.items():
        if m.data[m.file_offset(vm):m.file_offset(vm)+len(bytes.fromhex(raw))]!=bytes.fromhex(raw):raise ValueError('R50 guard opcode drift: '+name)
    s['c_guard_options']=site(0x3a0f,'adapter',dict(options='rbx'),next_stage="'c_guard_exit' if rbx & 0xffffffffffffffd2 else 'c_guard_route'")
    s['c_guard_route']=site(0x3c30,'adapter',dict(common='rbx & 0xffffffff',attrs='opaque(rbp+16,24)'),next_stage="'c_guard_fullpath' if rbx & 0x08000000 else 'c_guard_common'")
    s['c_guard_fullpath']=site(0x3c79,'adapter',dict(common='rbx & 0xffffffff',rejected_bits='rbx & 0x77fffff5'),next_stage="'c_guard_reject' if rbx & 0x77fffff5 else 'c_guard_volume'")
    s['c_guard_volume']=site(0x3c89,'adapter',dict(volume='word(rdx+8) & 0xffffffff'),next_stage="'c_guard_reject' if word(rdx+8) & 0xffffffff else 'c_guard_directory'")
    s['c_guard_directory']=site(0x3c93,'adapter',dict(directory='word(rdx+12) & 0xffffffff'),next_stage="'c_guard_reject' if word(rdx+12) & 0xffffffff else 'c_guard_combined'")
    s['c_guard_combined']=site(0x3cab,'adapter',dict(rejected_bits='rcx & 0xffffffff'),next_stage="'c_guard_reject' if rcx & 0xffffffff else None")
    s['c_guard_common']=site(0x3cb9,'adapter',dict(common='rbx & 0xffffffff',rejected_bits='rbx & 0x21e061f0'),next_stage="'c_guard_reject' if rbx & 0x21e061f0 else None")
    s['c_guard_reject']=site(0x4235,'adapter',dict(pending_signed='(r15 & 0xffffffff)-0x100000000 if r15 & 0x80000000 else r15 & 0xffffffff'))
    s['c_guard_exit']=site(0x4254,'adapter',dict(pending_signed='(r15 & 0xffffffff)-0x100000000 if r15 & 0x80000000 else r15 & 0xffffffff'))
    if mixed:
        for name in ('c_guard_route','c_guard_volume','c_guard_directory','c_guard_combined','c_guard_common'):s.pop(name)
        s['c_guard_options']['next_stage']="'c_guard_exit' if rbx & 0xffffffffffffffd2 else 'c_guard_fullpath'"
        s['c_guard_fullpath']=site(0x3c77,'adapter',dict(common='r14 & 0xffffffff',volume='rcx & 0xffffffff',fullpath_volume_rejected='(rdx & rsi & 255)!=0'),next_stage="'c_guard_reject' if rdx & rsi & 255 else None")
        s['c_guard_reject']['vm']=0x4523
        s['c_guard_exit']['vm']=0x4542
    lows=[name for name in s if name.startswith('c_guard')]+['c_modern','c_linux','c_linux_return']
    s['c_adapter_return']=dict(vm=0,selected_only=True,remember=True,capture=dict(result=signed,response="attr_result(saved['c_adapter']['request'],rax)"),remove=lows,next_stage="'c_errno' if rax & 0x80000000 else None")
    errno=m.symbols['_xsim_identity_public_getattrlist']+0x1a
    if m.data[m.file_offset(errno):m.file_offset(errno)+2]!=bytes.fromhex('8918'):raise ValueError('R50 errno ABI drift')
    s['c_errno']=site(errno,'adapter',dict(pointer='rax',before='opaque(rax,4)',value='rbx & 0xffffffff'),next_address='rip+2',add=['c_errno_written'])
    s['c_errno_written']=dict(vm=0,selected_only=True,remember=True,capture=dict(after="opaque(saved['c_errno']['pointer'],4)"))
    s['c_attributes_return']=site(0x19feb,'csi',dict(public_result=signed,response="attr_result(saved['c_attributes']['request'],rax)"),remove=lows+['c_adapter','c_adapter_return','c_errno','c_errno_written'],next_address="saved['a_cf']['caller']",add=['a_cf_return'],static_add=['a_resource_result','c_parse'])
    s['c_parse']=site(0x1c485,'csi',dict(path='string(rsi)',masks='attrlist(rdx)',raw='opaque(rcx,512)',attributes='opaque(r9,256)'),static_add=['c_creator'])
    s['c_creator']=site(0x19443,'csi',dict(url='rdi',attributes='opaque(rsi,256)',flags='word(rsi)',canonical='opaque(word(rsi+0xe8),128)',output='rdx',before='opaque(rdx,8)',caller='word(rsp)'),next_address='word(rsp)',add=['c_creator_return'])
    s['c_creator_return']=dict(vm=0,selected_only=True,remember=True,capture=dict(result_bool='rax & 255',value="opaque(word(saved['c_creator']['output']),256)"))
    s['d_operation_return'].pop('finish',None)
    s['d_operation_return'].update(next_address="saved['d_bundle_call']['registers']['rip']+5",add=['c_bundle_result'])
    s['c_bundle_result']=dict(vm=0,selected_only=True,remember=True,capture=dict(result_bool='rax & 255'),next_address="saved['call']['registers']['rip']+5",add=['c_registration_result'])
    s['c_registration_result']=dict(vm=0,selected_only=True,remember=True,capture=dict(result=signed),finish=True)
    s['d_data_return']['remove'] += [k for k in s if k.startswith('c_') and k not in ('c_bundle_result','c_registration_result')]
    s['a_resource_result']['remove'] += [k for k in s if k.startswith('c_') and k not in ('c_bundle_result','c_registration_result')]
    from copy import deepcopy
    # The first same-key/same-URL CF request can precede the bundle helper and
    # populate its cache. Observe that real request as a separate early window.
    target='/Volumes/SystemRoot/mnt/DATA/xsim-linux-cache/bootstrap-covered-mount-repair-receiving-20261030-r5/prepared/overlay/System/Library/CoreServices/MobileCoreTypes.bundle'
    config.update(canonical_target_url='file://'+target,canonical_target_path=target)
    if config['images']['corefoundation']['sha256']!='ec19d9e032c9bb066183cdcc90b40b1519002f5eaf62d264685f423932ecfbc9':raise ValueError('canonical CF image drift')
    s['d_bundle_call']['static_add'] += ['e_cf']
    s['e_cf']=site(0xf93d9,'corefoundation',dict(url='opaque(rdi,64)',key='rsi',key_text='string(word(rsi+16))',value_out='rdx',error_out='rcx',caller='word(rsp)',frame='rsp-8'),next_address='word(rsp)',add=['e_cf_return'],static_add=['e_adapter'])
    names=['c_adapter','c_adapter_return','c_linux','c_linux_return','c_modern','c_errno','c_errno_written']+[k for k in s if k.startswith('c_guard')]
    def early(value):
        if isinstance(value,str):
            for name in sorted(names,key=len,reverse=True):value=value.replace(name,'e_'+name[2:])
            return value
        if isinstance(value,list):return [early(x) for x in value]
        if isinstance(value,dict):return {k:early(v) for k,v in value.items()}
        return value
    for name in names:s['e_'+name[2:]]=early(deepcopy(s[name]))
    s['e_adapter']['remove']=['d_error_write','d_data_call']
    s['e_adapter_return']['static_add']=['e_public_return']
    s['e_public_return']=site(0x19feb,'csi',dict(public_result=signed,response="attr_result(saved['e_adapter']['request'],rax)"),remove=['e_errno','e_errno_written'])
    s['e_cf_return']=dict(vm=0,selected_only=True,remember=True,capture=dict(result_bool='rax & 255',value="opaque(word(saved['e_cf']['value_out']),256)",error="opaque(word(saved['e_cf']['error_out']),64) if saved['e_cf']['error_out'] else opaque(0)"),remove=['d_error_write','d_data_call']+[k for k in s if k.startswith('e_') and k!='e_cf_return'],next_address="saved['d_bundle_call']['error_out']",add=['d_error_write'],static_add=['d_data_call'])
    s['d_data_call']['remove']=['e_cf','e_adapter']
    s['d_data_return']['remove'] += [k for k in s if k.startswith('e_')]
    config['canonical_binding']=dict(adapter_sha256=digest,producer=m.symbols['_xsim_sys_getattrlistat'],modern=m.symbols['_attr_modern'],errno=errno,linux=k.symbols['___linux_syscall'],checks=checks)
    return config


def capture(output):
    volume.configure=configure
    volume.render=render_original_wrapper
    return volume.capture(output)

# Keep the predecessor renderer available when capture installs this module.
base_render=volume.render

def render_original_wrapper(config,source_root=None):
    original=volume.render
    try:
        volume.render=base_render
        return render(config,source_root)
    finally:volume.render=original

if __name__=='__main__':capture(sys.argv[1])
