"""Narrow R42 observer: authored bridge entry/return, descriptor producer only."""
import json
from pathlib import Path
import time
from tools.build_filesystem_identity import sha
from tools.observe_lsd_registration import render as base_render
from tools.observe_bootstrap_container_result import controlled_debugger
from xsim.macho import MachO

def render(config,source_root=None):
    if config.get('mixed_contract'):
        script=base_render(config,source_root)
        script=script.replace('def memory(a, n):','from tools.observe_filesystem_enumeration import directory_fd\ndef memory(a, n):')
        script=script.replace('word=word, string=string, opaque=opaque, slide=slide, attrlist=attrlist,','word=word, string=string, opaque=opaque, slide=slide, attrlist=attrlist, bounded_buffer=bounded_buffer, directory_fd=directory_fd, pid=pid,')
        needle="            if len(state['events'])>=CONFIG.get('max_events',128):"
        script=script.replace(needle,"            if self.role=='mixed_attributes' and CONFIG.get('mixed_direct') and (word(int(gdb.parse_and_eval('$rsi'))+4) & 0xffffffff != 0xd81f9e0d or not (string(int(gdb.parse_and_eval('$rdi'))) or '').rstrip('/').endswith('.bundle')): return False\n            if self.role=='mixed_cf' and string(word(int(gdb.parse_and_eval('$rsi'))+16))!='NSURLCanonicalPathKey': return False\n            if self.role=='mixed_linux' and int(gdb.parse_and_eval('$rdi')) not in (257,332,89): return False\n"+needle)
        patch="""            if self.role=='mixed_public_return' and CONFIG.get('mixed_direct') and r['rax'] & 0x80000000:
                spec=dict(spec,finish=True,static_add=[])
            if self.role=='mixed_cf':
                saved.pop('mixed_adapter_return',None)
                saved['mixed_selected']=False
            if self.role=='mixed_path_return':
                saved['mixed_selected']=bool(r['rax'] & 255) and (string(saved['mixed_path']['buffer']) or '').endswith('.bundle')
                if not saved['mixed_selected']: spec=dict(spec,static_add=[])
            if self.role=='mixed_cf_return' and not (saved.get('mixed_selected') and 'mixed_adapter_return' in saved):
                spec=dict(spec,finish=False,static_add=['mixed_cf'])
"""
        script=script.replace("            if spec.get('select_thread'): selected_thread=tid",patch+"            if spec.get('select_thread'): selected_thread=tid")
    elif config.get('directory_contract'):
        script=base_render(config,source_root)
        script=script.replace('def memory(a, n):','from tools.observe_filesystem_enumeration import directory_fd\ndef memory(a, n):')
        script=script.replace('word=word, string=string, opaque=opaque, slide=slide, attrlist=attrlist,','word=word, string=string, opaque=opaque, slide=slide, attrlist=attrlist, bounded_buffer=bounded_buffer, pid=pid, directory_fd=directory_fd,')
        needle="            if spec.get('remember'): saved[self.role]=dict(values,registers=r,thread=tid)"
        script=script.replace(needle,"            if self.role in ('directory_call_path','directory_call_url'):\n                saved['directory_request']=dict(values,registers=r,thread=tid)\n            if self.role in ('public_bulk','public_dirents'):\n                saved['enumeration_request']=dict(values,registers=r,thread=tid)\n"+needle)
        patch="""            if self.role=='directory_return' and r['rax']:
                spec=dict(spec,finish=False,static_add=['directory_call_path','directory_call_url'])
            if self.role=='enumeration_return' and 'bulk_adapter' not in CONFIG['stages'] and not (r['rax'] & 0x80000000):
                spec=dict(spec,static_add=['public_bulk','public_dirents','directory_open'])
"""
        if config.get('fullpath_repair'):
            patch=patch.replace("if self.role=='directory_return' and r['rax']:","if self.role=='directory_return' and r['rax'] and not CONFIG.get('fullpath_repair'):")
            needle="            if len(state['events'])>=CONFIG.get('max_events',128):"
            script=script.replace(needle,"            if self.role=='packed_linux' and int(gdb.parse_and_eval('$rdi')) not in (257,332): return False\n"+needle)
            if config.get('guest_device'):
                patch+="            if self.role=='packed_linux_return' and saved['packed_linux']['number']==332: spec=dict(spec,static_add=[])\n"
            if config.get('root_consumption'):
                script=script.replace(needle,"            if self.role=='root_linux' and int(gdb.parse_and_eval('$rdi')) not in (257,332,138,16,196): return False\n"+needle)
                patch+="            if self.role=='directory_enum_open_return': spec=dict(spec,static_add=['entry_open','public_bulk','public_dirents'] if r['rax'] else ['root_enum_errno_read'])\n"
        if config.get('nonempty_bulk'):
            patch+="            if self.role=='bulk_read_result': spec=dict(spec,static_add=['bulk_entry_parser','public_bulk','bulk_call_binding'] if evaluate(spec['capture']['status'],r)==1 else [])\n"
        if config.get('unprojected_catalog'):
            patch+="""            if self.role=='preparation_attributes' and string(r['rdi']) in (CONFIG['excluded_database_path'],'/Volumes/SystemRoot'+CONFIG['excluded_database_path']):
                spec=dict(spec,finish=False,remove=list(CONFIG['stages']),add=[],next_address='0',static_add=['directory_call_path','directory_call_url','catalog_query_call','catalog_entry'])
            if self.role=='catalog_query_return':
                spec=dict(spec,static_add=['catalog_query_nil'] if r['rax']==0 else ['directory_call_path','directory_call_url','catalog_query_call','catalog_entry'])
"""
            # gdb reports registers signed; read the 64-bit address a register
            # holds so an unreadable one is recorded unavailable, not raised.
            # The shared reader stays byte-identical for pinned capsules.
            reader="    return bytes(gdb.selected_inferior().read_memory(a, n))"
            if script.count(reader)!=1:raise ValueError('catalog memory reader changed')
            script=script.replace(reader,"    return bytes(gdb.selected_inferior().read_memory(a & 0xffffffffffffffff, n))")
        script=script.replace("            if spec.get('select_thread'): selected_thread=tid",patch+"            if spec.get('select_thread'): selected_thread=tid")
    elif config.get('preboot_contract'):
        from tools.observe_bootstrap_volume_attributes import render as property_render
        script=property_render(config,source_root)
        script=script.replace('def memory(a, n):','from tools.observe_filesystem_enumeration import preboot_diagnosis\ndef memory(a, n):')
        script=script.replace('word=word, string=string, opaque=opaque, slide=slide, attrlist=attrlist,','word=word, string=string, opaque=opaque, slide=slide, attrlist=attrlist, preboot_diagnosis=preboot_diagnosis, CONFIG=CONFIG,')
        needle="            if len(state['events'])>=CONFIG.get('max_events',128):"
        script=script.replace(needle,"            if self.role=='resource_entry' and (string(word(int(gdb.parse_and_eval('$rcx'))+16))!='NSURLFileResourceIdentifierKey' or word(int(gdb.parse_and_eval('$rsp')))-slide!=CONFIG['preboot_caller']): return False\n            if self.role=='file_open' and int(gdb.parse_and_eval('$rdi'))!=257: return False\n"+needle)
        patch="""            if self.role=='resource_entry': saved.pop('preparation_path_return',None)
            if self.role=='preparation_path_return' and (not (r['rax'] & 0xff) or string(saved['preparation_path']['buffer'])!='/private/preboot'): spec=dict(spec,static_add=[])
            if self.role=='resource_return' and saved.get('preparation_path_return',{}).get('path')!='/private/preboot': spec=dict(spec,finish=False,static_add=['resource_entry'])
"""
        script=script.replace("            if spec.get('select_thread'): selected_thread=tid",patch+"            if spec.get('select_thread'): selected_thread=tid")
    elif config.get('identity_consumption'):
        from tools.observe_bootstrap_volume_attributes import render as property_render
        script=property_render(config,source_root)
        patch="""            if self.role=='resource_entry': saved.pop('url_entry',None)
            if self.role=='url_entry' and string(word(r['rsi']+16))!='_NSURLVolumeIDKey' and saved.get('preparation_table_return',{}).get('url_request',{}).get('url',{}).get('address')==r['rdi']: spec=dict(spec,static_add=['url_return'])
            if self.role=='resource_return':
                volume=saved.get('url_entry',{}).get('key_name')=='_NSURLVolumeIDKey'
                spec=dict(spec,finish=volume or not (r['rax'] & 0xff),static_add=[] if volume or not (r['rax'] & 0xff) else ['resource_entry','returned'])
            if self.role=='enum_return': spec=dict(spec,static_add=['enum_entry'] if not saved['enum_entry']['buffer'] and not (r['rax'] & 0x80000000) else [])
"""
        script=script.replace("            if spec.get('select_thread'): selected_thread=tid",patch+"            if spec.get('select_thread'): selected_thread=tid")
    else:
        script=base_render(config,source_root)
    script=script.replace("            if len(state['events'])>=CONFIG.get('max_events',128):", "            if self.role=='bulk_linux' and int(gdb.parse_and_eval('$rdi')) not in ((217,257,332) if CONFIG.get('nonempty_bulk') else (217,)): return False\n            if len(state['events'])>=CONFIG.get('max_events',128):")
    script=script.replace("    state['events'].append(row)", """    if kind in ('count_linux','count_linux_result','identity_entry','identity_result','fs_entry','fs_result'):
        tail=saved.setdefault('lower_tail',[])
        tail.append(row)
        del tail[:-8]
        if kind in ('count_linux_result','identity_result','fs_result') and values.get('result',0)<0:
            if 'first_lower_failure' not in saved:
                saved['first_lower_failure']=row
        else:
            return
    state['events'].append(row)""")
    script=script.replace("if spec.get('finish'): state['outcome']='following-operation'","if spec.get('finish') or (role=='enum_return' and saved.get(role,{}).get('signed_result',0)<0): state['outcome']='following-operation'")
    if config.get('pending_mach'):
        script=pending_mach_render(script)
    if config.get('migration_contract'):
        snapshot="dict(backtrace=gdb.execute('thread apply all bt 32',to_string=True),registers=gdb.execute('info registers',to_string=True),maps=pathlib.Path('/proc/%d/maps'%pid).read_text(),stack=opaque(int(gdb.parse_and_eval('$rsp')),512))"
        script=script.replace("    resume='continue'", "    state['migration_initial']="+snapshot+"\n    resume='continue'",1)
        script=script.replace("        state['detach']=gdb.execute('detach',to_string=True)", "        state['migration_terminal']="+snapshot+"\n        state['detach']=gdb.execute('detach',to_string=True)",1)
    return script.replace("emit('fault_delivery',signal=last_signal)",
        "emit('fault_delivery',signal=last_signal,registers=gdb.execute('info registers',to_string=True),backtrace=gdb.execute('bt 32',to_string=True),maps=pathlib.Path('/proc/%d/maps'%pid).read_text(),instruction=opaque(int(gdb.parse_and_eval('$pc')),64),stack=opaque(int(gdb.parse_and_eval('$rsp')),512))")

def fault_stages(exception,personality):
    # The retained fault is original libunwind's personality call, not a
    # filesystem operation. Stop before that instruction on the comparison.
    return dict(exception=dict(vm=exception,image='objc',capture=dict(object='opaque(rdi,128)',name='opaque(word(rdi+8),256)',reason='opaque(word(rdi+16),512)',caller='word(rsp)',stack='opaque(rsp,512)')),
        personality=dict(vm=personality,image='unwind',capture=dict(target='rax',target_bytes='opaque(rax,32)',cursor='opaque(r14,512)',personality_slot='opaque(rbp-0x58,8)',stack='opaque(rsp,512)'),finish=True))

def stages(entry,producer):
    return dict(enum_entry=dict(vm=entry,image='bridge',select_thread=True,remember=True,capture=dict(buffer='rdi',capacity='rsi',flags='rdx',caller='word(rsp)'),next_address='word(rsp)',add=['enum_return'],static_add=['producer']),
      producer=dict(vm=producer,image='adapter',selected_only=True,capture=dict(buffer='rdi',capacity='rsi',flags='rdx',abi='rcx')),
      enum_return=dict(vm=0,selected_only=True,capture=dict(result='rax & 0xffffffff',entry="saved['enum_entry']",table="opaque(saved['enum_entry']['buffer'],rax*2168) if 0 < rax < 1024 and saved['enum_entry']['buffer'] and rax*2168 <= saved['enum_entry']['capacity'] else opaque(0)"),remove=['producer'],static_add=['enum_entry']))

def first_lower_stages(entry,producer,linux,identity,fs):
    """One executed count; lower sites replace themselves with return sites."""
    signed32='(rax & 0xffffffff)-0x100000000 if rax & 0x80000000 else rax & 0xffffffff'
    signed64='(rax & 0xffffffffffffffff)-0x10000000000000000 if rax & 0x8000000000000000 else rax'
    s=stages(entry,producer)
    s['enum_entry']['remove']=['exception','personality']
    s['producer'].update(remember=True,remove=['enum_return'],capture=dict(args='[rdi,rsi,rdx,rcx,r8,r9]',caller='word(rsp)'),next_address='word(rsp)',add=['count_result'],static_add=['count_linux','identity_entry','fs_entry'])
    s['count_linux']=dict(vm=linux,image='adapter',selected_only=True,remember=True,capture=dict(number='rdi',args='[rsi,rdx,rcx,r8,r9,word(rsp+8)]',caller='word(rsp)',path='string(rdx) if rdi in (257,332) else None',row="opaque(rbp-0x21c8,8) if word(rsp)==saved['producer']['registers']['rip']+0x1f0 else opaque(0)",mount_path="string(rbp-0x21c0) if word(rsp)==saved['producer']['registers']['rip']+0x1f0 else None"),next_address='word(rsp)',add=['count_linux_result'])
    s['count_linux_result']=dict(vm=0,selected_only=True,remember=True,capture=dict(result=signed32,entry="saved['count_linux']",statx="opaque(saved['count_linux']['args'][4],256) if saved['count_linux']['number']==332 else opaque(0)"),static_add=['count_linux'])
    s['identity_entry']=dict(vm=identity,image='adapter',selected_only=True,remember=True,capture=dict(fd='rdi',pair='rsi',caller='word(rsp)'),next_address='word(rsp)',add=['identity_result'])
    s['identity_result']=dict(vm=0,selected_only=True,remember=True,capture=dict(result=signed32,entry="saved['identity_entry']",pair="opaque(saved['identity_entry']['pair'],8)"),static_add=['identity_entry'])
    s['fs_entry']=dict(vm=fs,image='adapter',selected_only=True,remember=True,capture=dict(fd='rdi',row='opaque(rsi,8)',path='string(rsi+8)',output='rdx'),next_address='word(rsp)',add=['fs_result'])
    s['fs_result']=dict(vm=0,selected_only=True,remember=True,capture=dict(result=signed32,entry="saved['fs_entry']",packed="opaque(saved['fs_entry']['output'],2168) if not rax else opaque(0)"),static_add=['fs_entry'])
    s['count_result']=dict(vm=0,selected_only=True,remember=True,capture=dict(signed_result=signed64,entry="saved['producer']",lower_tail="saved.get('lower_tail',[])",first_lower_failure="saved.get('first_lower_failure')",instructions='opaque(rip,32)'),remove=['count_linux','count_linux_result','identity_entry','identity_result','fs_entry','fs_result'],next_stage="'errno_store' if rax & 0x8000000000000000 else 'public_result'")
    s['errno_store']=dict(vm=entry+0x22,image='bridge',selected_only=True,remember=True,capture=dict(pointer='rax',value='rbx & 0xffffffff',before='opaque(rax,4)'),next_address='rip+2',add=['errno_written'])
    s['errno_written']=dict(vm=0,selected_only=True,capture=dict(pointer="saved['errno_store']['pointer']",after="opaque(saved['errno_store']['pointer'],4)"),next_address="saved['enum_entry']['caller']",add=['enum_return'])
    # A static bridge epilogue permits the positive path without an errno call.
    s['public_result']=dict(vm=entry+0x29,image='bridge',selected_only=True,next_address="saved['enum_entry']['caller']",add=['enum_return'])
    s['enum_return']['remove']=[]
    s['enum_return']['static_add']=[]
    s['enum_return']['capture']['signed_result']=signed32
    s['enum_return']['remember']=True
    s['enum_return']['next_stage']="'fill_entry' if not (rax & 0x80000000) else None"
    s['fill_entry']=dict(vm=entry,image='bridge',selected_only=True,remember=True,capture=dict(buffer='rdi',capacity='rsi',flags='rdx'),next_address='word(rsp)',add=['fill_return'])
    s['fill_return']=dict(vm=0,selected_only=True,capture=dict(result=signed32,entry="saved['fill_entry']",table="opaque(saved['fill_entry']['buffer'],rax*2168) if 0 < rax < 1024 and saved['fill_entry']['buffer'] and rax*2168 <= saved['fill_entry']['capacity'] else opaque(0)"),finish=True)
    return s


def pinned_lower_stages(candidate):
    adapter=candidate/'libxsim_kernel_sim.dylib';bridge=candidate/'libsystem_sim_kernel.dylib'
    if sha(adapter)!='02c00d0cb9ba1692fec2d0994341490bedc2460d4a5bb99bb7ba2ce0238acfef':raise ValueError('unqualified adapter sites')
    m=MachO.open(adapter);b=MachO.open(bridge)
    for p,vm,code in [(adapter,0x80ae,'ff25'),(adapter,0x6bab,'e8fe140000'),(adapter,0x7749,'e8d2e7ffff'),(bridge,0x7d2,'8918')]:
        if p.read_bytes()[vm:vm+len(code)//2]!=bytes.fromhex(code):raise ValueError('pinned opcode changed')
    return first_lower_stages(b.symbols['_getfsstat'],m.symbols['_xsim_identity_getfsstat'],0x80ae,m.symbols['_xsim_filesystem_identity'],m.symbols['_fs_fd'])

def consumption_stages(bridge):
    """One URL's property chain derived from the qualified CSI stages."""
    from copy import deepcopy
    from tools.observe_bootstrap_container_result import volume_preparation_config
    original=json.loads(Path('/mnt/DATA/xsim-linux-cache/bootstrap-container-manager-startup-20261027-r1/capture/registration-config.json').read_text())
    old=volume_preparation_config(original)['stages']
    names=['call','returned','resource_entry','resource_return','url_entry','url_return','preparation_path','preparation_path_return','preparation_attributes','preparation_attributes_return','preparation_parse','preparation_prepare','preparation_prepare_return','preparation_table','preparation_table_return','preparation_table_decision','preparation_mount_attributes','preparation_mount_attributes_return','preparation_mount','preparation_mount_return','preparation_mount_written','volume_producer','volume_producer_return']
    s={n:deepcopy(old[n]) for n in names}
    for n,v in s.items():
        for k in ['add','static_add','remove','next_stage','next_address','finish']:v.pop(k,None)
        if n in ['call','returned','resource_entry','resource_return','url_entry','url_return']:v['image']='cs'
    s['call'].update(remove=['exception','personality'],static_add=['resource_entry','returned'])
    s['returned'].update(finish=True,remove=['resource_entry'])
    s['resource_entry'].update(next_address='word(rsp)',add=['resource_return'],static_add=['url_entry'],remove=['returned'])
    s['resource_entry']['capture']['key_name']='string(word(rcx+16))'
    s['resource_return'].update(remember=True,remove=[n for n in s if n not in ['resource_return','call','returned','resource_entry']])
    s['url_entry']['capture']['key_name']='string(word(rsi+16))'
    s['url_entry'].update(static_add=['url_return','preparation_path','volume_producer'])
    s['url_return'].update(remove=[n for n in s if n not in ['url_return','resource_return','call','returned','resource_entry']])
    chain=['preparation_path','preparation_path_return','preparation_attributes','preparation_attributes_return','preparation_parse','preparation_prepare']
    for a,b in zip(chain,chain[1:]):s[a]['static_add']=[b]
    s['preparation_parse']['remember']=True
    s['preparation_parse']['capture']['url_request']="saved['url_entry']"
    s['preparation_table_return']['remember']=True
    s['preparation_table_return']['capture']['url_request']="saved['url_entry']"
    s['preparation_prepare'].update(remove=['resource_return'],static_add=['preparation_prepare_return','preparation_table'])
    s['preparation_table'].update(remove=['volume_producer'],static_add=['preparation_table_return','enum_entry'])
    s['preparation_table_return']['capture']['table_address']="word(saved['preparation_table']['slot'])"
    s['preparation_table_return'].update(remove=['enum_entry','enum_return'],static_add=['preparation_table_decision'])
    s['preparation_table_decision']['static_add']=['preparation_mount_attributes']
    s['preparation_mount_attributes']['static_add']=['preparation_mount_attributes_return']
    s['preparation_prepare_return'].update(remove=['preparation_table','preparation_table_return','preparation_table_decision','preparation_mount_attributes','preparation_mount_attributes_return','enum_entry','enum_return','volume_producer'],static_add=['volume_producer'],next_address="saved['resource_entry']['caller']",add=['resource_return'],next_stage="'preparation_mount' if rax & 0xff else None")
    s['preparation_mount'].update(remove=['volume_producer'],static_add=['volume_getter','preparation_mount_return'])
    s['volume_getter']=dict(vm=0x26a4f,image='csi',selected_only=True,remember=True,capture=dict(statfs_fsid='opaque(rdi+0x30,8)',statfs_prefix='opaque(rdi,96)',selected_mount='string(rdi+0x58)'))
    s['preparation_mount_return']['capture']['field_before']='word(rbx+0x70) & 0xffffffff'
    s['preparation_mount_return']['static_add']=['preparation_mount_written']
    s['preparation_mount_written']['static_add']=['volume_producer']
    s['volume_producer'].update(remove=[n for n in s if n.startswith('preparation_')]+['volume_getter','enum_entry','enum_return'],next_address='word(rsp)',add=['volume_producer_return'],static_add=['number_call'])
    s['number_call']=dict(vm=0x19832,image='csi',selected_only=True,remember=True,capture=dict(allocator='rdi',number_type='rsi',input_pointer='rdx',input_bytes='opaque(rdx,4)'),static_add=['number_return'])
    s['number_return']=dict(vm=0x19837,image='csi',selected_only=True,capture=dict(value='rax & 0xffffffffffffffff'))
    s['volume_producer_return']['capture']['output_pointer_value']="word(saved['volume_producer']['output'])"
    s['enum_entry']=dict(vm=bridge,image='bridge',selected_only=True,remember=True,capture=dict(buffer='rdi',capacity='rsi',flags='rdx',caller='word(rsp)'),next_address='word(rsp)',add=['enum_return'])
    s['enum_return']=dict(vm=0,selected_only=True,capture=dict(result='(rax & 0xffffffff)-0x100000000 if rax & 0x80000000 else rax & 0xffffffff',entry="saved['enum_entry']",table="opaque(saved['enum_entry']['buffer'],rax*2168) if saved['enum_entry']['buffer'] and 0 < rax < 1024 and rax*2168 <= saved['enum_entry']['capacity'] else opaque(0)"))
    s['url_return']['remove']+=['volume_getter','number_call','number_return','enum_entry','enum_return']
    s['resource_return']['remove']+=['volume_getter','number_call','number_return','enum_entry','enum_return']
    return s

def preboot_components(pid,path,flags):
    """One stopped call's absolute pathname: held directories and normal symlinks.

    No host-prefix concatenation and no writes. Intermediate links are followed;
    O_PATH|O_NOFOLLOW preserves a final link. Diagnostic limits are explicit.
    """
    import os,stat,errno
    result=dict(path=path,flags=flags,method='process root fd; component O_PATH|O_NOFOLLOW; intermediate symlink expansion',components=[])
    if not path.startswith('/') or flags&0x200000==0:
        return dict(result,diagnostic_error='requires absolute O_PATH request')
    held=[];names=[];queue=path.split('/')+(['.'] if path.endswith('/') else []);links=0
    def info(fd):
        s=os.fstat(fd)
        return dict(device=s.st_dev,inode=s.st_ino,mode=s.st_mode,uid=s.st_uid,gid=s.st_gid,fdinfo=Path('/proc/self/fdinfo',str(fd)).read_text())
    try:
        held=[os.open('/proc/'+str(pid)+'/root',os.O_PATH|os.O_DIRECTORY|os.O_CLOEXEC)]
        result['root']=info(held[0])
        for step in range(128):
            if not queue:return dict(result,resolved=True,object=info(held[-1]),resolved_components=names)
            part=queue.pop(0)
            if not part or part=='.':continue
            if part=='..':
                if len(held)>1:os.close(held.pop());names.pop()
                result['components'].append(dict(component=part,resolved_components=list(names)))
                continue
            item=dict(component=part,parent_components=list(names),parent=info(held[-1]),remaining=list(queue))
            try:fd=os.open(part,os.O_PATH|os.O_NOFOLLOW|os.O_CLOEXEC,dir_fd=held[-1])
            except OSError as error:
                item['error']=dict(errno=error.errno,message=str(error));result['components'].append(item)
                try:
                    listing=os.open('.',os.O_RDONLY|os.O_DIRECTORY|os.O_CLOEXEC,dir_fd=held[-1])
                    try:
                        entries=sorted(os.listdir(listing));item['parent_entries']=entries[:64];item['parent_entry_count']=len(entries)
                    finally:os.close(listing)
                except OSError as error:item['listing_error']=dict(errno=error.errno,message=str(error))
                return dict(result,resolved=False,first_failure=item)
            try:
                item['object']=info(fd);result['components'].append(item)
                if stat.S_ISLNK(item['object']['mode']) and (any(x for x in queue) or not flags&os.O_NOFOLLOW):
                    links+=1
                    item['symlink_target']=os.readlink('',dir_fd=fd)
                    if links>40:return dict(result,resolved=False,diagnostic_error='symlink limit',first_failure=item)
                    target=item['symlink_target']
                    if target.startswith('/'):
                        while len(held)>1:os.close(held.pop())
                        names=[]
                    queue=target.split('/')+(['.'] if target.endswith('/') else [])+queue
                    continue
                if not any(x for x in queue):return dict(result,resolved=True,object=item['object'],resolved_components=names+[part])
                if not stat.S_ISDIR(item['object']['mode']):
                    item['error']=dict(errno=errno.ENOTDIR,message='intermediate component is not a directory')
                    return dict(result,resolved=False,first_failure=item)
                held.append(fd);names.append(part);fd=None
            finally:
                if fd is not None:os.close(fd)
        return dict(result,resolved=False,diagnostic_error='component limit')
    except OSError as error:return dict(result,diagnostic_error=dict(errno=error.errno,message=str(error)))
    finally:
        for fd in reversed(held):os.close(fd)


def preboot_diagnosis(pid,path,flags,settings):
    """Read only this original, its pinned server, prefix and runtime layout."""
    import os
    proc=Path('/proc')/str(pid)
    result=dict(pid=pid,stat=(proc/'stat').read_text(),status=(proc/'status').read_text(),namespace=os.readlink(proc/'ns/mnt'),root=os.readlink(proc/'root'),cwd=os.readlink(proc/'cwd'),expanded=preboot_components(pid,path,flags))
    server=settings.get('preboot_server')
    if server:
        root=Path('/proc')/str(server['pid']);raw=(root/'stat').read_text()
        if raw[raw.rindex(')')+2:].split()[19]!=str(server['start']):raise ValueError('server birth changed')
        result['server']=dict(pid=server['pid'],stat=raw,namespace=os.readlink(root/'ns/mnt'),argv=[x.decode(errors='replace') for x in (root/'cmdline').read_bytes().split(b'\0')[:-1]])
    prefix=settings.get('owned_prefix');rt=settings.get('owned_runtime_root')
    if prefix:
        result['prefix_root']=preboot_components(pid,prefix,0x280000)
        result['virtual_root']=preboot_components(pid,'/v',0x280000)
        result['virtual_preboot']=preboot_components(pid,'/v/private/preboot',flags)
    if rt:result['runtime_preboot']=preboot_components(pid,rt+'/private/preboot',flags)
    return result


def preboot_stages(candidate):
    from copy import deepcopy
    adapter=MachO.open(candidate/'libxsim_kernel_sim.dylib')
    if sha(candidate/'libxsim_kernel_sim.dylib')!='02c00d0cb9ba1692fec2d0994341490bedc2460d4a5bb99bb7ba2ce0238acfef':raise ValueError('preboot adapter changed')
    s=consumption_stages(0)
    names=['resource_entry','resource_return','url_entry','url_return','preparation_path','preparation_path_return','preparation_attributes','preparation_attributes_return']
    s={n:deepcopy(s[n]) for n in names}
    for v in s.values():
        for k in ['remove','static_add','next_stage','add','next_address','finish']:v.pop(k,None)
    s['resource_entry'].update(selected_only=False,select_thread=True,remove=['exception','personality'],next_address='word(rsp)',add=['resource_return'],static_add=['url_entry'])
    s['resource_return'].update(remove=[n for n in names if n not in ['resource_entry','resource_return']],finish=True)
    s['url_entry']['static_add']=['url_return','preparation_path']
    s['url_return'].update(vm=0xf85c,remove=['preparation_path','preparation_path_return','preparation_attributes','preparation_attributes_return'])
    s['preparation_path']['static_add']=['preparation_path_return']
    s['preparation_path_return'].update(remember=True,static_add=['preparation_attributes'])
    s['preparation_attributes']['static_add']=['preparation_attributes_return','file_adapter']
    signed='(rax & 0xffffffff)-0x100000000 if rax & 0x80000000 else rax & 0xffffffff'
    s['file_adapter']=dict(vm=adapter.symbols['_xsim_sys_getattrlistat'],image='adapter',selected_only=True,remember=True,remove=['preparation_attributes_return'],capture=dict(request="attr_request('getattrlistat',r)",args='[rdi,rsi,rdx,rcx,r8,r9]',caller='word(rsp)'),next_address='word(rsp)',add=['file_adapter_return'],static_add=['file_open'])
    s['file_open']=dict(vm=0x80ae,image='adapter',selected_only=True,remember=True,capture=dict(number='rdi',args='[rsi,rdx,rcx,r8,r9,word(rsp+8)]',path='string(rdx)',caller='word(rsp)'),next_address='word(rsp)',add=['file_open_return'])
    s['file_open_return']=dict(vm=0,selected_only=True,capture=dict(result=signed,entry="saved['file_open']",diagnosis="preboot_diagnosis(pid,saved['file_open']['path'],saved['file_open']['args'][2],CONFIG)"),static_add=['file_open'])
    s['file_adapter_return']=dict(vm=0,selected_only=True,remove=['file_open','file_open_return'],capture=dict(result=signed),static_add=['preparation_attributes_return'],next_stage="'file_errno' if rax & 0x80000000 else None")
    s['file_errno']=dict(vm=0x806a,image='adapter',selected_only=True,remember=True,capture=dict(pointer='rax',value='rbx & 0xffffffff',before='opaque(rax,4)'),next_address='rip+2',add=['file_errno_written'])
    s['file_errno_written']=dict(vm=0,selected_only=True,capture=dict(after="opaque(saved['file_errno']['pointer'],4)"))
    s['preparation_attributes_return']['capture']['public_result']=signed
    lower=['file_adapter','file_adapter_return','file_open','file_open_return','file_errno','file_errno_written']
    s['preparation_attributes_return']['remove']=lower
    s['url_return']['remove']+=lower
    s['resource_return']['remove']+=lower
    return s

def directory_fd(pid,fd):
    """Read only the selected enumeration argument's actual Linux descriptor."""
    import os
    result=dict(fd=fd)
    try:
        result['path']=os.readlink('/proc/%d/fd/%d'%(pid,fd))
        result['fdinfo']=Path('/proc/%d/fdinfo/%d'%(pid,fd)).read_text()
    except OSError as error:result['unavailable']=str(error)
    return result


def directory_stages(addresses):
    """System result -> one directory caller -> executed public/producer result."""
    signed='(rax & 0xffffffffffffffff)-0x10000000000000000 if rax & 0x8000000000000000 else rax'
    signed32='(rax & 0xffffffff)-0x100000000 if rax & 0x80000000 else rax & 0xffffffff'
    lows=['public_bulk','public_dirents','directory_open','directory_open_return','enumeration_dispatch','enumeration_producer_bulk','enumeration_producer_dirents','enumeration_producer_return','enumeration_raw','enumeration_errno','enumeration_errno_written','enumeration_return']
    s=dict(system_result=dict(vm=addresses['system'],image='mcm',remember=True,capture=dict(identifier='string(r12)',path='string(r15)',error_cell='opaque(rbp-0x30,8)'),remove=['exception','personality'],static_add=['directory_call_path','directory_call_url']))
    for kind in ['path','url']:
        s['directory_call_'+kind]=dict(vm=addresses['call_'+kind],image='foundation',select_thread=True,scope=True,remember=True,capture=dict(receiver='rdi',selector='string(rsi)',path_object='opaque(rdx,128)',args='[rdi,rsi,rdx,rcx,r8,r9]',error_out='rcx' if kind=='path' else 'r9',caller='word(rsp)'),remove=['directory_call_path','directory_call_url'],next_address='word(rsp)',add=['directory_return'],static_add=['public_bulk','public_dirents','directory_open'])
    s['directory_return']=dict(vm=0,selected_only=True,capture=dict(result='rax & 0xffffffffffffffff',error_slot="opaque(saved['directory_request']['error_out'],8)",request="saved['directory_request']",instructions='opaque(rip,32)'),remove=lows,finish=True)
    s['directory_open']=dict(vm=addresses['open'],image='libc',selected_only=True,remember=True,capture=dict(path='string(rdi)',args='[rdi,rsi,rdx,rcx,r8,r9]',caller='word(rsp)'),next_address='word(rsp)',add=['directory_open_return'])
    s['directory_open_return']=dict(vm=0,selected_only=True,capture=dict(result='rax & 0xffffffffffffffff'))
    for kind in ['bulk','dirents']:
        capture=dict(args='[rdi,rsi,rdx,rcx,r8,r9]',fd='rdi & 0xffffffff',descriptor='directory_fd(pid,rdi & 0xffffffff)',caller='word(rsp)',buffer='rdx' if kind=='bulk' else 'rsi',capacity='rcx' if kind=='bulk' else 'rdx',buffer_before='bounded_buffer(rdx,rcx)' if kind=='bulk' else 'bounded_buffer(rsi,rdx)')
        if kind=='bulk':capture.update(attributes='attrlist(rsi)',options='r8')
        s['public_'+kind]=dict(vm=addresses['public_'+kind],image='provider',selected_only=True,remember=True,capture=capture,remove=['public_bulk','public_dirents','directory_open','directory_open_return'],next_address='word(rsp)',add=['enumeration_return'],static_add=['enumeration_dispatch','enumeration_producer_'+kind])
        s['enumeration_producer_'+kind]=dict(vm=addresses['producer_'+kind],image='provider',selected_only=True,remember=True,capture=dict(args='[rdi,rsi,rdx,rcx,r8,r9]',caller='word(rsp)'),next_address='word(rsp)',add=['enumeration_producer_return'])
    s['enumeration_dispatch']=dict(vm=addresses['dispatch'],image='provider',selected_only=True,capture=dict(number='rax',args='[rdi,rsi,rdx,rcx,r8,r9]',caller='word(rsp)'))
    s['enumeration_producer_return']=dict(vm=0,selected_only=True,remember=True,capture=dict(result=signed,instructions='opaque(rip,24)'),next_stage="'enumeration_errno' if rax & 0x8000000000000000 else None",next_address="saved['enumeration_request']['registers']['rip']+10",add=['enumeration_raw'])
    s['enumeration_raw']=dict(vm=0,selected_only=True,capture=dict(result=signed,instructions='opaque(rip,24)'))
    s['enumeration_errno']=dict(vm=addresses['errno'],image='provider',selected_only=True,remember=True,capture=dict(pointer='rax',value='rcx & 0xffffffff',before='opaque(rax,4)'),next_address='rip+2',add=['enumeration_errno_written'])
    s['enumeration_errno_written']=dict(vm=0,selected_only=True,capture=dict(after="opaque(saved['enumeration_errno']['pointer'],4)"))
    s['enumeration_return']=dict(vm=0,selected_only=True,capture=dict(result=signed32,buffer_after="bounded_buffer(saved['enumeration_request']['buffer'],saved['enumeration_request']['capacity'])"),remove=['enumeration_errno','enumeration_errno_written','enumeration_raw'])
    return s


def pinned_directory_stages(candidate):
    provider=candidate/'libsystem_kernel.dylib';m=MachO.open(provider)
    if sha(provider)!='c0639e7f383a6f04caa1111d7aa5ce0b0fc66769e77c6ae1f44fe16cf73cdd61':raise ValueError('directory provider changed')
    a=dict(system=0x23a2c,call_path=0x9aadbc,call_url=0x9a8190,open=0x28b47,public_bulk=m.symbols['_getattrlistbulk'],public_dirents=m.symbols['___getdirentries64'],producer_bulk=m.symbols['_sys_getattrlistbulk'],producer_dirents=m.symbols['_sys_getdirentries64'],dispatch=0x5002c,errno=0x3d49f)
    for vm,code in [(a['producer_bulk'],'554889e548c7c0d3ffffff5dc3'),(a['public_bulk'],'b8cd010000'),(a['public_dirents'],'b858010000'),(a['errno'],'8908')]:
        o=m.file_offset(vm)
        if m.data[o:o+len(code)//2]!=bytes.fromhex(code):raise ValueError('directory opcode changed')
    return directory_stages(a)


def directory_initialization_stages(s,lower,addresses):
    """Observe the enumerator's own preparation, before entry enumeration."""
    from copy import deepcopy
    s=deepcopy(s)
    for kind in ['path','url']:s['directory_call_'+kind]['static_add']=['directory_initialize']
    s['directory_initialize']=dict(vm=addresses['initialize'],image='csi',selected_only=True,remember=True,capture=dict(enumerator='rdi',state='opaque(rdi,128)',caller='word(rsp)'),next_address='word(rsp)',add=['directory_initialize_return'],static_add=['preparation_attributes'])
    s['directory_initialize_return']=dict(vm=0,selected_only=True,capture=dict(state="opaque(saved['directory_initialize']['enumerator'],128)"))
    names=['file_adapter','file_adapter_return','file_errno','file_errno_written','preparation_attributes_return']
    for name in names:s[name]=deepcopy(lower[name])
    s['preparation_attributes']=dict(vm=addresses['request'],image='csi',selected_only=True,remember=True,capture=dict(request="attr_request('getattrlist',r)"),remove=['directory_initialize_return'],static_add=['preparation_attributes_return','file_adapter'])
    s['preparation_attributes_return'].update(vm=addresses['public_return'],remove=['file_adapter','file_adapter_return','file_errno','file_errno_written','directory_options_guard','directory_options_rejected','directory_options_allowed'],static_add=['directory_init_failed','directory_init_succeeded'])
    s['file_adapter']['static_add']=['directory_options_guard']
    s['directory_options_guard']=dict(vm=addresses['guard'],image='adapter',selected_only=True,capture=dict(options='rbx',pending_result='r14',instructions='opaque(rip,16)'),static_add=['directory_options_rejected','directory_options_allowed'])
    for name in ['rejected','allowed']:
        s['directory_options_'+name]=dict(vm=addresses[name],image='adapter',selected_only=True,capture=dict(options='rbx',pending_result='r14',instructions='opaque(rip,24)'),remove=['directory_options_allowed' if name=='rejected' else 'directory_options_rejected'])
    s['directory_init_failed']=dict(vm=addresses['failed'],image='csi',selected_only=True,capture=dict(public_result='rax & 0xffffffff'),remove=['directory_init_succeeded'],static_add=['directory_init_errno_read'])
    s['directory_init_errno_read']=dict(vm=addresses['errno_read'],image='csi',selected_only=True,remember=True,capture=dict(pointer='rax',bytes='opaque(rax,4)'),static_add=['directory_init_errno_used'])
    s['directory_init_errno_used']=dict(vm=addresses['errno_used'],image='csi',selected_only=True,capture=dict(value='rax & 0xffffffff'),next_address="saved['directory_initialize']['caller']",add=['directory_initialize_return'])
    s['directory_init_succeeded']=dict(vm=addresses['succeeded'],image='csi',selected_only=True,remove=['directory_init_failed'],capture=dict(public_result='rax & 0xffffffff'),next_address="saved['directory_initialize']['caller']",add=['directory_initialize_return'],static_add=['public_bulk','public_dirents'])
    extra=['directory_initialize','directory_initialize_return','preparation_attributes',*names,'directory_options_guard','directory_options_rejected','directory_options_allowed','directory_init_failed','directory_init_succeeded','directory_init_errno_read','directory_init_errno_used']
    s['directory_return']['remove']+=extra
    return s


def pinned_directory_initialization(candidate):
    a=dict(initialize=0x20f90,request=0x2105f,public_return=0x21064,failed=0x21068,errno_read=0x21074,errno_used=0x21076,succeeded=0x210c5,guard=0x39d6,rejected=0x3d7e,allowed=0x39e3)
    adapter=MachO.open(candidate/'libxsim_kernel_sim.dylib')
    for vm,code in [(a['guard'],'48f7c3daffffff'),(a['allowed'],'83e301')]:
        o=adapter.file_offset(vm)
        if adapter.data[o:o+len(code)//2]!=bytes.fromhex(code):raise ValueError('directory preparation guard changed')
    return directory_initialization_stages(pinned_directory_stages(candidate),preboot_stages(candidate),a)


def packed_directory_stages(s,producer,errno_site,linux_site):
    """Same native initializer, actual packed reply and its executed consumers."""
    signed='(rax & 0xffffffff)-0x100000000 if rax & 0x80000000 else rax & 0xffffffff'
    lower=dict(file_adapter=dict(vm=producer,image='adapter',selected_only=True,remember=True,remove=['preparation_attributes_return'],capture=dict(request="attr_request('getattrlistat',r)",args='[rdi,rsi,rdx,rcx,r8,r9]',caller='word(rsp)'),next_address='word(rsp)',add=['file_adapter_return'],static_add=['packed_linux']),
        file_adapter_return=dict(vm=0,selected_only=True,remove=['packed_linux','packed_linux_return'],capture=dict(result=signed,response="attr_result(saved['file_adapter']['request'],rax)"),static_add=['preparation_attributes_return'],next_stage="'file_errno' if rax & 0x80000000 else None"),
        file_errno=dict(vm=errno_site,image='adapter',selected_only=True,remember=True,capture=dict(pointer='rax',value='rbx & 0xffffffff',before='opaque(rax,4)'),next_address='rip+2',add=['file_errno_written']),
        file_errno_written=dict(vm=0,selected_only=True,capture=dict(after="opaque(saved['file_errno']['pointer'],4)")),
        preparation_attributes_return=dict(vm=0x21064,image='csi',selected_only=True,capture=dict(public_result=signed,response="attr_result(saved['preparation_attributes']['request'],rax)")))
    a=dict(initialize=0x20f90,request=0x2105f,public_return=0x21064,failed=0x21068,errno_read=0x21074,errno_used=0x21076,succeeded=0x210c5,guard=0,rejected=0,allowed=0)
    s=directory_initialization_stages(s,lower,a)
    s['file_adapter']['static_add']=['packed_linux']
    for n in ['directory_options_guard','directory_options_rejected','directory_options_allowed']:del s[n]
    s['packed_linux']=dict(vm=linux_site,image='adapter',selected_only=True,remember=True,capture=dict(number='rdi',args='[rsi,rdx,rcx,r8,r9,word(rsp+8)]',path='string(rdx)',descriptor='directory_fd(pid,rsi) if rdi==332 else None'),next_address='word(rsp)',add=['packed_linux_return'])
    s['packed_linux_return']=dict(vm=0,selected_only=True,capture=dict(result=signed,entry="saved['packed_linux']",statx="opaque(saved['packed_linux']['args'][4],256) if saved['packed_linux']['number']==332 else None"),static_add=['packed_linux'])
    s['directory_init_succeeded'].update(add=[],static_add=['directory_packet_consumer'])
    s['directory_packet_consumer']=dict(vm=0x210ee,image='csi',selected_only=True,capture=dict(device_read='r15 & 0xffffffff',type_read='rax & 0xffffffff',buffer='opaque(rbp-0x470,1084)'),static_add=['directory_path_consumer'])
    s['directory_path_consumer']=dict(vm=0x21113,image='csi',selected_only=True,capture=dict(path='string(rsi)',destination='rdi',capacity='rdx'),next_address="saved['directory_initialize']['caller']",add=['directory_initialize_return'],static_add=['public_bulk','public_dirents'])
    s['directory_return']['remove']+=['packed_linux','packed_linux_return','directory_packet_consumer','directory_path_consumer']
    for kind in ['bulk','dirents']:s['public_'+kind]['remove']+=['directory_initialize_return']
    return s


def pinned_packed_directory(candidate):
    adapter=candidate/'libxsim_kernel_sim.dylib';m=MachO.open(adapter)
    if sha(adapter)!='c224633627de3a889772de37389103b496ed00ed1dd47a5e3435e88e8d263213':raise ValueError('unqualified FULLPATH adapter')
    errno_site=m.symbols['_xsim_identity_public_getattrlist']+0x1a
    if m.data[m.file_offset(errno_site):m.file_offset(errno_site)+2]!=bytes.fromhex('8918'):raise ValueError('new errno store changed')
    # The exact import thunk is a jump through the second lazy pointer.
    if m.data[0x7f6e:0x7f70]!=bytes.fromhex('ff25'):raise ValueError('new Linux thunk changed')
    return directory_device_gate(packed_directory_stages(pinned_directory_stages(candidate),m.symbols['_xsim_sys_getattrlistat'],errno_site,0x7f6e))


def directory_device_gate(s):
    """The actual post-packet original decision, with both successors."""
    s['directory_path_consumer']['static_add']=['directory_device_decision']
    s['directory_device_decision']=dict(vm=0x21519,image='csi',selected_only=True,capture=dict(device='r14 & 0xffffffff',directory_flag='r13 & 0xff',instructions='opaque(rip,16)'),static_add=['directory_device_zero','directory_device_nonzero'])
    s['directory_device_zero']=dict(vm=0x215fe,image='csi',selected_only=True,capture=dict(device='r14 & 0xffffffff'),remove=['directory_device_nonzero'],static_add=['directory_error_call'])
    s['directory_device_nonzero']=dict(vm=0x21522,image='csi',selected_only=True,capture=dict(device='r14 & 0xffffffff'),remove=['directory_device_zero'],static_add=['public_bulk','public_dirents'])
    s['directory_error_call']=dict(vm=0x211ac,image='csi',selected_only=True,capture=dict(args='[rdi,rsi,rdx,rcx,r8,r9]',code='rdx',domain='opaque(rsi,32)',domain_text='opaque(word(rsi+16),64)'),static_add=['directory_error_stored'])
    s['directory_error_stored']=dict(vm=0x211b5,image='csi',selected_only=True,capture=dict(error='rax & 0xffffffffffffffff',slot='word(rbx+0x70)'))
    s['directory_return']['remove']+=['directory_device_decision','directory_device_zero','directory_device_nonzero','directory_error_call','directory_error_stored']
    return s


def guest_device_stages(s,identity,rpc):
    """One held-FD registry lookup through the existing checked client."""
    signed='(rax & 0xffffffff)-0x100000000 if rax & 0x80000000 else rax & 0xffffffff'
    s['file_adapter']['static_add']+=['guest_identity']
    s['guest_identity']=dict(vm=identity,image='adapter',selected_only=True,remember=True,capture=dict(fd='rdi',pair_pointer='rsi',descriptor='directory_fd(pid,rdi)',caller='word(rsp)'),next_address='word(rsp)',add=['guest_identity_return'],static_add=['guest_rpc'])
    s['guest_rpc']=dict(vm=rpc,image='adapter',selected_only=True,remember=True,capture=dict(fd='rdi',expected_epoch='rsi',epoch_out='rdx',low_out='rcx',high_out='r8',caller='word(rsp)'),next_address='word(rsp)',add=['guest_rpc_return'])
    s['guest_rpc_return']=dict(vm=0,selected_only=True,capture=dict(result=signed,epoch="word(saved['guest_rpc']['epoch_out'])",low="word(saved['guest_rpc']['low_out']) & 0xffffffff",high="word(saved['guest_rpc']['high_out']) & 0xffffffff"))
    s['guest_identity_return']=dict(vm=0,selected_only=True,capture=dict(result=signed,pair="opaque(saved['guest_identity']['pair_pointer'],8)"))
    s['file_adapter_return']['remove']+=['guest_identity','guest_identity_return','guest_rpc','guest_rpc_return']
    s['directory_return']['remove']+=['guest_identity','guest_identity_return','guest_rpc','guest_rpc_return']
    return s


def directory_root_stages(s,addresses,consume=False):
    """The measured next initializer operation: DirEnumOpen's root attributes."""
    from copy import deepcopy
    s=deepcopy(s)
    signed='(rax & 0xffffffff)-0x100000000 if rax & 0x80000000 else rax & 0xffffffff'
    names=['directory_enum_open','directory_enum_open_return','root_attributes','root_attributes_return','root_adapter','root_adapter_return','root_errno','root_errno_written','root_enum_errno_read','root_enum_error_call']
    s['directory_device_nonzero'].update(remove=['directory_device_zero','directory_initialize_return','public_bulk','public_dirents'],static_add=['directory_enum_open'])
    s['directory_enum_open']=dict(vm=addresses['open'],image='csi',selected_only=True,remember=True,capture=dict(path='string(rdi)',attributes='attrlist(rsi)',caller='word(rsp)'),next_address='word(rsp)',add=['directory_enum_open_return'],static_add=['root_attributes'])
    s['root_attributes']=dict(vm=addresses['request'],image='csi',selected_only=True,remember=True,capture=dict(request="attr_request('getattrlist',r)"),remove=['directory_enum_open_return'],next_address='rip+5',add=['root_attributes_return'],static_add=['root_adapter'])
    s['root_adapter']=deepcopy(s['file_adapter']);s['root_adapter'].update(remove=['root_attributes_return'],add=['root_adapter_return'],static_add=[])
    s['root_adapter_return']=dict(vm=0,selected_only=True,capture=dict(result=signed,response="attr_result(saved['root_adapter']['request'],rax)"),static_add=['root_attributes_return'],next_stage="'root_errno' if rax & 0x80000000 else None")
    s['root_errno']=deepcopy(s['file_errno']);s['root_errno'].update(add=['root_errno_written'])
    s['root_errno_written']=dict(vm=0,selected_only=True,capture=dict(after="opaque(saved['root_errno']['pointer'],4)"))
    s['root_attributes_return']=dict(vm=addresses['public_return'],image='csi',selected_only=True,capture=dict(public_result=signed,response="attr_result(saved['root_attributes']['request'],rax)"),remove=['root_adapter','root_adapter_return','root_errno','root_errno_written'],next_address="saved['directory_enum_open']['caller']",add=['directory_enum_open_return'])
    s['directory_enum_open_return']=dict(vm=0,selected_only=True,capture=dict(result='rax & 0xffffffffffffffff'),static_add=['root_enum_errno_read'])
    s['root_enum_errno_read']=dict(vm=addresses['errno_read'],image='csi',selected_only=True,capture=dict(pointer='rax',bytes='opaque(rax,4)'),static_add=['root_enum_error_call'])
    s['root_enum_error_call']=dict(vm=addresses['error_call'],image='csi',selected_only=True,capture=dict(code='rsi & 0xffffffff',path='string(rdx)'))
    s['directory_return']['remove']+=names
    if consume:
        s['root_adapter']['static_add']=['root_linux']
        s['root_linux']=deepcopy(s['packed_linux']);s['root_linux'].update(add=['root_linux_return'])
        s['root_linux']['capture']['path']='string(rdx) if rdi==257 else None'
        s['root_linux']['capture']['descriptor']='directory_fd(pid,rsi) if rdi in (332,138,16,196) else None'
        s['root_linux_return']=dict(vm=0,selected_only=True,capture=dict(result=signed,entry="saved['root_linux']",payload="opaque(saved['root_linux']['args'][4],256) if saved['root_linux']['number']==332 else opaque(saved['root_linux']['args'][1],120) if saved['root_linux']['number']==138 else opaque(saved['root_linux']['args'][2],8) if saved['root_linux']['number']==16 else None"),static_add=['root_linux'])
        s['root_adapter_return']['remove']=['root_linux','root_linux_return']
        s['root_attributes_return']['static_add']=['root_parser']
        s['root_parser']=dict(vm=addresses['parser'],image='csi',selected_only=True,remember=True,capture=dict(args='[rdi,rsi,rdx,rcx,r8,r9,word(rsp+8),word(rsp+16),word(rsp+24)]',packet='bounded_buffer(rdi,word(rdi) & 0xffffffff)'),remove=['directory_enum_open_return'],next_address='word(rsp)',add=['root_parser_return'])
        s['root_parser_return']=dict(vm=0,selected_only=True,capture=dict(result='rax & 0xff',error="opaque(saved['root_parser']['args'][1],4)",name="string(word(saved['root_parser']['args'][2]))",name_length="word(saved['root_parser']['args'][3])",device="word(saved['root_parser']['args'][4]) & 0xffffffff",type="word(saved['root_parser']['args'][5]) & 0xffffffff",status="[opaque(p,1) for p in saved['root_parser']['args'][6:]]"),next_address="saved['directory_enum_open']['caller']",add=['directory_enum_open_return'])
        s['directory_enum_open_return']['static_add']=[]
        s['entry_open']=dict(vm=addresses['entry_open'],image='csi',selected_only=True,remember=True,capture=dict(path='string(rdi)',flags='rsi',args='[rdi,rsi,rdx,rcx,r8,r9]'),next_address='rip+5',add=['entry_open_return'])
        s['entry_open_return']=dict(vm=0,selected_only=True,capture=dict(result=signed,descriptor='directory_fd(pid,rax & 0xffffffff) if not (rax & 0x80000000) else None'),static_add=['entry_fstat'])
        s['entry_fstat']=dict(vm=addresses['fstat'],image='csi',selected_only=True,remember=True,capture=dict(fd='rdi',buffer='rsi',descriptor='directory_fd(pid,rdi)'),next_address='rip+5',add=['entry_fstat_return'])
        s['entry_fstat_return']=dict(vm=0,selected_only=True,capture=dict(result=signed,stat="opaque(saved['entry_fstat']['buffer'],144)"))
        s['directory_return']['remove']+=['root_linux','root_linux_return','root_parser','root_parser_return','entry_open','entry_open_return','entry_fstat','entry_fstat_return']
    return s


def pinned_guest_device(candidate):
    adapter=candidate/'libxsim_kernel_sim.dylib';m=MachO.open(adapter)
    if sha(adapter)!='69847f2699c64b57ca405ed1b3eb59cde7280aa3e1301babb2d9b8938a6bf1be':raise ValueError('unqualified guest DEVID adapter')
    errno_site=m.symbols['_xsim_identity_public_getattrlist']+0x1a
    if m.data[errno_site:errno_site+2]!=bytes.fromhex('8918') or m.data[0x7e7e:0x7e80]!=bytes.fromhex('ff25'):raise ValueError('new DEVID wrapper/thunk changed')
    s=directory_device_gate(packed_directory_stages(pinned_directory_stages(candidate),m.symbols['_xsim_sys_getattrlistat'],errno_site,0x7e7e))
    s=guest_device_stages(s,m.symbols['_xsim_filesystem_identity'],m.symbols['_xsim_filesystem_identity_rpc'])
    return directory_root_stages(s,dict(open=0x250d9,request=0x25642,public_return=0x25647,errno_read=0x216a6,error_call=0x216b2))

def pinned_root_consumption(candidate):
    adapter=candidate/'libxsim_kernel_sim.dylib';m=MachO.open(adapter)
    mixed=sha(adapter)=='ed3a13fc6cb98aef853925cb767dc79d4987251b384dbd035032ce9647954cb4'
    bulk=mixed or sha(adapter)=='a7f735dbee32d5a1712570564876409f19407bdc0b3f8817a66a026f29db833e'
    if not bulk and sha(adapter)!='b147574b5a341e4159b8c59d472af617d7635a21b3c247f46f38b558c227091d':raise ValueError('unqualified root adapter')
    errno_site=m.symbols['_xsim_identity_public_getattrlist']+0x1a
    linux=0x98be if mixed else 0x98de if bulk else 0x892e
    thunk='ff2544370000' if mixed else 'ff2524370000' if bulk else 'ff25d4360000'
    if m.data[errno_site:errno_site+2]!=bytes.fromhex('8918') or m.data[linux:linux+6]!=bytes.fromhex(thunk):raise ValueError('root wrapper/thunk changed')
    s=directory_device_gate(packed_directory_stages(pinned_directory_stages(candidate),m.symbols['_xsim_sys_getattrlistat'],errno_site,linux))
    s=guest_device_stages(s,m.symbols['_xsim_filesystem_identity'],m.symbols['_xsim_filesystem_identity_rpc'])
    s=directory_root_stages(s,dict(open=0x250d9,request=0x25642,public_return=0x25647,errno_read=0x216a6,error_call=0x216b2,parser=0x256d0,entry_open=0x259a0,fstat=0x259e8),True)
    s=entry_device_stages(s,dict(binding='word(rip+0xe4e8)',returned=0x259ed,dispatch=0x5002c,legacy32=0x61880,legacy64=0x61900,mapped=m.symbols['_xsim_identity_fstat'],compare=0x25a01,match=0x25a07,mismatch=0x25b68,code=0x25b6d,store=0x25b8e))
    if bulk:
        bridge=MachO.open(candidate/'libsystem_sim_kernel.dylib')
        if sha(candidate/'libsystem_sim_kernel.dylib')!='7a2941c505969d694b8d59f9d78fda4c6f2ce35deb2a0a82f1a129d45ba18d99':raise ValueError('bulk bridge changed')
        entry=bridge.symbols['_getattrlistbulk']
        if bridge.data[entry+0x1a:entry+0x1c]!=bytes.fromhex('8918'):raise ValueError('bulk errno store changed')
        s=bulk_stages(s,dict(public=entry,producer=m.symbols['_xsim_sys_getattrlistbulk'],linux=linux,errno=entry+0x1a,positive=0x25d67,eof=0x25d98,failed=0x25d89,parser=0x256d0,read_result=0x25f00,binding_call=0x25d5e,binding="word(rip+0xe182)"))
    return s

def entry_device_stages(s,a):
    """Follow the measured fstat binding and original entry-device decision."""
    signed='(rax & 0xffffffff)-0x100000000 if rax & 0x80000000 else rax & 0xffffffff'
    s['entry_fstat']['capture']['binding_target']=a['binding']
    s['entry_fstat'].update(remove=['public_bulk','public_dirents'],next_address=a['binding'],add=['fstat_bound_entry'],static_add=['entry_fstat_return'])
    s['entry_fstat_return'].update(vm=a['returned'],image='csi',remove=['fstat_bound_entry','fstat_dispatch','legacy_fstat32','legacy_fstat64','legacy_fstat_return','mapped_fstat','mapped_fstat_return'],static_add=['entry_device_compare'])
    s['fstat_bound_entry']=dict(vm=0,selected_only=True,capture=dict(args='[rdi,rsi,rdx,rcx,r8,r9]',instructions='opaque(rip,24)',caller='word(rsp)'),static_add=['fstat_dispatch','mapped_fstat'])
    s['fstat_dispatch']=dict(vm=a['dispatch'],image='provider',selected_only=True,capture=dict(number='rax',args='[rdi,rsi,rdx,rcx,r8,r9]'),next_stage="'legacy_fstat32' if rax==189 else 'legacy_fstat64' if rax==339 else None")
    for role,key in [('legacy_fstat32','legacy32'),('legacy_fstat64','legacy64')]:
        s[role]=dict(vm=a[key],image='provider',selected_only=True,remember=True,capture=dict(fd='rdi',buffer='rsi',caller='word(rsp)'),next_address='word(rsp)',add=['legacy_fstat_return'])
    s['legacy_fstat_return']=dict(vm=0,selected_only=True,capture=dict(result=signed,stat="opaque(saved['entry_fstat']['buffer'],144)"))
    s['mapped_fstat']=dict(vm=a['mapped'],image='adapter',selected_only=True,remember=True,capture=dict(fd='rdi',buffer='rsi',abi='rdx'),next_address='word(rsp)',add=['mapped_fstat_return'])
    s['mapped_fstat_return']=dict(vm=0,selected_only=True,capture=dict(result=signed,stat="opaque(saved['mapped_fstat']['buffer'],144)"))
    s['entry_device_compare']=dict(vm=a['compare'],image='csi',selected_only=True,capture=dict(actual='rax & 0xffffffff',expected='word(rbx+0x700) & 0xffffffff',instructions='opaque(rip,16)'),static_add=['entry_device_match','entry_device_mismatch'])
    s['entry_device_match']=dict(vm=a['match'],image='csi',selected_only=True,remove=['entry_device_mismatch'],static_add=['public_bulk','public_dirents'])
    s['entry_device_mismatch']=dict(vm=a['mismatch'],image='csi',selected_only=True,capture=dict(instructions='opaque(rip,16)'),remove=['entry_device_match'],static_add=['entry_mismatch_code'])
    s['entry_mismatch_code']=dict(vm=a['code'],image='csi',selected_only=True,capture=dict(code='rax & 0xffffffff'),static_add=['entry_error_store'])
    s['entry_error_store']=dict(vm=a['store'],image='csi',selected_only=True,remember=True,capture=dict(code='rax & 0xffffffff',entry='r13'),next_address='rip+4',add=['entry_error_stored'])
    s['entry_error_stored']=dict(vm=0,selected_only=True,capture=dict(code="word(saved['entry_error_store']['entry']+0x28) & 0xffffffff"))
    s['directory_return']['remove']+=['fstat_bound_entry','fstat_dispatch','legacy_fstat32','legacy_fstat64','legacy_fstat_return','mapped_fstat','mapped_fstat_return','entry_device_compare','entry_device_match','entry_device_mismatch','entry_mismatch_code','entry_error_store','entry_error_stored']
    return s

def bulk_stages(s,a):
    """One actual canonical bulk request, getdents result and first consumer."""
    from copy import deepcopy
    s=deepcopy(s)
    signed='(rax & 0xffffffffffffffff)-0x10000000000000000 if rax & 0x8000000000000000 else rax'
    s['public_bulk'].update(vm=a['public'],image='bridge',static_add=['bulk_adapter'])
    if 'binding_call' in a:
        s['entry_device_match']['static_add']+=['bulk_call_binding']
        s['bulk_call_binding']=dict(vm=a['binding_call'],image='csi',selected_only=True,capture=dict(target=a['binding'],target_bytes='opaque('+a['binding']+',24)'),remove=['public_dirents'])
        s['directory_return']['remove']+=['bulk_call_binding']
    s['bulk_adapter']=dict(vm=a['producer'],image='adapter',selected_only=True,remember=True,capture=dict(args='[rdi,rsi,rdx,rcx,r8,r9]',descriptor='directory_fd(pid,rdi)',caller='word(rsp)'),remove=['enumeration_return'],next_address='word(rsp)',add=['enumeration_producer_return'],static_add=['bulk_linux'])
    s['bulk_linux']=dict(vm=a['linux'],image='adapter',selected_only=True,remember=True,capture=dict(number='rdi',args='[rsi,rdx,rcx,r8,r9,word(rsp+8)]',descriptor='directory_fd(pid,rsi)'),next_address='word(rsp)',add=['bulk_linux_return'])
    s['bulk_linux_return']=dict(vm=0,selected_only=True,capture=dict(result=signed,entry="saved['bulk_linux']",entries="bounded_buffer(saved['bulk_linux']['args'][1],rax) if 0 < rax <= 8192 else opaque(0)"),static_add=['bulk_linux'])
    s['enumeration_producer_return'].update(remove=['bulk_linux','bulk_linux_return'],static_add=['enumeration_return'],next_address=None,add=[])
    s['enumeration_producer_return'].update(static_add=[],next_address="saved['enumeration_request']['caller']",add=['enumeration_return'])
    s['enumeration_errno'].update(vm=a['errno'],image='bridge')
    s['enumeration_errno']['capture']['value']='rbx & 0xffffffff'
    s['enumeration_return'].update(remove=['enumeration_errno','enumeration_errno_written','enumeration_raw','bulk_linux','bulk_linux_return'],static_add=['bulk_positive','bulk_eof','bulk_failed'])
    for name,key in [('bulk_positive','positive'),('bulk_eof','eof'),('bulk_failed','failed')]:
        s[name]=dict(vm=a[key],image='csi',selected_only=True,capture=dict(result='rax & 0xffffffff',state='opaque(r15,48)'),remove=['bulk_positive','bulk_eof','bulk_failed'],static_add=['bulk_entry_parser'] if key=='positive' else ['bulk_read_result'])
    s['bulk_entry_parser']=deepcopy(s['root_parser']);s['bulk_entry_parser'].update(vm=a['parser'],remove=[],add=['bulk_entry_parser_return'])
    s['bulk_entry_parser_return']=deepcopy(s['root_parser_return']);s['bulk_entry_parser_return'].update(next_address=None,add=[],static_add=['bulk_read_result'])
    s['bulk_entry_parser_return'].pop('next_address',None)
    s['bulk_entry_parser_return']['capture']={k:v.replace("saved['root_parser']","saved['bulk_entry_parser']") for k,v in s['bulk_entry_parser_return']['capture'].items()}
    s['bulk_read_result']=dict(vm=a['read_result'],image='csi',selected_only=True,capture=dict(status='r14 & 0xffffffff',entry='opaque(rbx,80)'))
    s['directory_return']['remove']+=['bulk_adapter','bulk_linux','bulk_linux_return','bulk_positive','bulk_eof','bulk_failed','bulk_entry_parser','bulk_entry_parser_return','bulk_read_result']
    return s

def nonempty_bulk_stages(s):
    """Continue real cached rows and the next real bulk/EOF within old bounds."""
    # Avoid repeating initializer identity/lower traffic; retain actual root
    # packet, open, public stat/device decision and the bulk descriptor path.
    s['file_adapter']['static_add']=[]
    s['root_adapter']['static_add']=[]
    s['public_bulk']['remove']+=['bulk_entry_parser','bulk_read_result','bulk_call_binding']
    s['bulk_entry_parser']['remove']+=['public_bulk','bulk_call_binding']
    s['enumeration_producer_return']['capture'].update(buffer_after="bounded_buffer(saved['enumeration_request']['buffer'],saved['enumeration_request']['capacity'])",descriptor="directory_fd(pid,saved['bulk_adapter']['args'][0])")
    s['bulk_linux']['capture']['path']='string(rdx) if rdi==257 else None'
    s['bulk_linux_return']['capture'].update(entries="bounded_buffer(saved['bulk_linux']['args'][1],rax) if saved['bulk_linux']['number']==217 and 0 < rax <= 8192 else opaque(0)",statx="opaque(saved['bulk_linux']['args'][4],256) if saved['bulk_linux']['number']==332 else opaque(0)")
    return s


def catalog_stages(s,a):
    """Ordinary unprojected startup; exclude only the owned DB comparison.

    The user-container query can abort startup before any runtime directory
    request. Record its real return, taken null branch and abort call without
    assigning a lower backend cause. All sites are in the pinned CoreServices.
    """
    s=nonempty_bulk_stages(s)
    watches=['directory_call_path','directory_call_url','catalog_query_call','catalog_entry']
    s['system_result']['remove']+=['catalog_query_call']
    s['system_result']['static_add']=watches
    for k in ['path','url']:
        s['directory_call_'+k]['remove']+=['catalog_query_call','catalog_entry','catalog_return']
    s['catalog_query_call']=dict(vm=a['query'],image='cs',select_thread=True,remember=True,
        capture=dict(query='rdi',args='[rdi,rsi,rdx,rcx,r8,r9]',call_bytes='opaque(rip,8)',stub='opaque(slide+%d,6)'%a['stub'],target='word(slide+%d+6+(((word(slide+%d+2)&0xffffffff)^0x80000000)-0x80000000))'%(a['stub'],a['stub'])),
        remove=['exception','personality','system_result','catalog_return',*watches],static_add=['catalog_query_return'])
    s['catalog_query_return']=dict(vm=a['returned'],image='cs',selected_only=True,remember=True,
        capture=dict(result='rax',query="saved['catalog_query_call']",instructions='opaque(rip,16)'),static_add=[])
    s['catalog_query_nil']=dict(vm=a['nil'],image='cs',selected_only=True,
        capture=dict(result='rax',query_return="saved['catalog_query_return']",instructions='opaque(rip,24)'),static_add=['catalog_query_error','catalog_abort'])
    s['catalog_query_error']=dict(vm=a['error'],image='cs',selected_only=True,
        capture=dict(value='rax',bytes='opaque(rax,128)',instructions='opaque(rip,16)'))
    s['catalog_abort']=dict(vm=a['abort'],image='cs',selected_only=True,
        capture=dict(instructions='opaque(rip,8)',query_return="saved['catalog_query_return']"),remove=['catalog_query_error'],finish=True)
    s['catalog_entry']=dict(vm=a['catalog'],image='cs',remember=True,
        capture=dict(args='[rdi,rsi,rdx,rcx,r8,r9]',caller='word(rsp)'),next_address='word(rsp)',add=['catalog_return'])
    s['catalog_return']=dict(vm=0,selected_only=False,capture=dict(result='rax & 255',entry="saved['catalog_entry']",instructions='opaque(rip,24)'))
    return s


def mixed_stages(a,direct=False):
    """One real bundle canonical property, mixed packet and original consumers."""
    signed='(rax & 0xffffffff)-0x100000000 if rax & 0x80000000 else rax & 0xffffffff'
    s={}
    s['mixed_cf']=dict(vm=a['cf'],image='cf',select_thread=True,remember=True,capture=dict(url='opaque(rdi,128)',key='string(word(rsi+16))',value_out='rdx',error_out='rcx',caller='word(rsp)'),remove=['exception','personality'],next_address='word(rsp)',add=['mixed_cf_return'],static_add=['mixed_path'])
    s['mixed_path']=dict(vm=a['path'],image='csi',selected_only=True,remember=True,capture=dict(url='rdi',buffer='rdx',capacity='rcx'),next_address='rip+5',add=['mixed_path_return'])
    s['mixed_path_return']=dict(vm=0,selected_only=True,remember=True,capture=dict(result='rax & 255',path="string(saved['mixed_path']['buffer'])"),static_add=['mixed_attributes'])
    s['mixed_attributes']=dict(vm=a['attributes'],image='csi',selected_only=True,remember=True,capture=dict(request="attr_request('getattrlist',r)"),remove=['mixed_cf_return'],next_address='rip+5',add=['mixed_public_return'],static_add=['mixed_adapter'])
    s['mixed_adapter']=dict(vm=a['adapter'],image='adapter',selected_only=True,remember=True,capture=dict(args='[rdi,rsi,rdx,rcx,r8,r9]',request="attr_request('getattrlistat',r)",caller='word(rsp)'),remove=['mixed_public_return'],next_address='word(rsp)',add=['mixed_adapter_return'],static_add=['mixed_linux'])
    s['mixed_linux']=dict(vm=a['linux'],image='adapter',selected_only=True,remember=True,capture=dict(number='rdi',args='[rsi,rdx,rcx,r8,r9,word(rsp+8)]',path='string(rdx) if rdi==257 else None',descriptor='directory_fd(pid,rsi) if rdi==332 else None'),next_address='word(rsp)',add=['mixed_linux_return'])
    s['mixed_linux_return']=dict(vm=0,selected_only=True,capture=dict(result=signed,entry="saved['mixed_linux']",statx="opaque(saved['mixed_linux']['args'][4],256) if saved['mixed_linux']['number']==332 else opaque(0)",link="bounded_buffer(saved['mixed_linux']['args'][1],rax) if saved['mixed_linux']['number']==89 and 0 < rax < 4096 else opaque(0)"),static_add=['mixed_linux'])
    s['mixed_adapter_return']=dict(vm=0,selected_only=True,remember=True,capture=dict(result=signed,response="attr_result(saved['mixed_adapter']['request'],rax)"),remove=['mixed_linux','mixed_linux_return'],static_add=['mixed_public_return'],next_stage="'mixed_errno' if rax & 0x80000000 else None")
    s['mixed_errno']=dict(vm=a['errno'],image='adapter',selected_only=True,remember=True,capture=dict(pointer='rax',value='rbx & 0xffffffff',before='opaque(rax,4)'),next_address='rip+2',add=['mixed_errno_written'])
    s['mixed_errno_written']=dict(vm=0,selected_only=True,capture=dict(after="opaque(saved['mixed_errno']['pointer'],4)"))
    s['mixed_public_return']=dict(vm=a['public_return'],image='csi',selected_only=True,capture=dict(result=signed,response="attr_result(saved['mixed_attributes']['request'],rax)"),remove=['mixed_errno','mixed_errno_written'],next_address="saved['mixed_cf']['caller']",add=['mixed_cf_return'],static_add=['mixed_parse','mixed_creator'])
    s['mixed_parse']=dict(vm=a['parse'],image='csi',selected_only=True,remember=True,capture=dict(path='string(rsi)',attributes='attrlist(rdx)',raw='bounded_buffer(rcx,word(rcx) & 0xffffffff)',output='r9'),next_address='word(rsp)',add=['mixed_parse_return'])
    s['mixed_parse_return']=dict(vm=0,selected_only=True,capture=dict(raw_result='rax & 0xffffffffffffffff'))
    s['mixed_creator']=dict(vm=a['creator'],image='csi',selected_only=True,remember=True,capture=dict(url='rdi',attributes='opaque(rsi,256)',canonical_pointer='word(rsi+0xe8)',canonical='opaque(word(rsi+0xe8),128)',output='rdx'),remove=['mixed_parse','mixed_parse_return'],next_address='word(rsp)',add=['mixed_creator_return'])
    s['mixed_creator_return']=dict(vm=0,selected_only=True,capture=dict(result='rax & 255',value="opaque(word(saved['mixed_creator']['output']),128)"))
    s['mixed_cf_return']=dict(vm=0,selected_only=True,capture=dict(result='rax & 255',value_pointer="word(saved['mixed_cf']['value_out'])",value="opaque(word(saved['mixed_cf']['value_out']),128)",error="opaque(word(saved['mixed_cf']['error_out']),64) if saved['mixed_cf']['error_out'] else opaque(0)"),remove=[n for n in s if n!='mixed_cf_return'],finish=True)
    if direct:
        # Enter at the original CSI call itself: native callers need not use
        # CFURLCopyResourcePropertyForKey before the same real mixed request.
        s['mixed_attributes'].update(select_thread=True,selected_only=False,remove=['exception','personality'])
        s['mixed_public_return'].pop('next_address')
        s['mixed_public_return'].pop('add')
        s['mixed_creator_return'].update(finish=True,remove=['mixed_parse','mixed_parse_return','mixed_creator'])
    return s

def pinned_mixed_stages(candidate):
    p=candidate/'libxsim_kernel_sim.dylib'
    if sha(p)!='ed3a13fc6cb98aef853925cb767dc79d4987251b384dbd035032ce9647954cb4':raise ValueError('mixed adapter changed')
    m=MachO.open(p);errno=m.symbols['_xsim_identity_public_getattrlist']+0x1a
    if m.data[errno:errno+2]!=bytes.fromhex('8918') or m.data[0x98be:0x98c4]!=bytes.fromhex('ff2544370000'):raise ValueError('mixed adapter sites changed')
    return mixed_stages(dict(cf=0xf93d9,path=0x19f51,attributes=0x19fe6,adapter=m.symbols['_xsim_sys_getattrlistat'],linux=0x98be,errno=errno,public_return=0x19feb,parse=0x1c485,creator=0x19443),direct=True)

def capture(directory,candidate,qualification):
    from tools import run_filesystem_identity_kernel as r
    receipt=json.loads(Path(qualification).read_text())
    if not receipt['successful'] or sha(Path(__file__)) not in receipt['inputs']['observers'].values():raise ValueError('unqualified enumeration observer')
    for name,digest in receipt['inputs'].get('dependencies',{}).items():
        relative=Path(name).relative_to('/home/sal/dev/xsim-linux')
        if sha(Path(__file__).resolve().parents[1]/relative)!=digest:raise ValueError('qualified capture dependency changed')
    if r.MIGRATION_CATALOG:return capture_migration(directory,candidate)
    deadline=time.monotonic()+420
    from tools.run_bootstrap_lsd_user_container import census
    while time.monotonic()<deadline:
        for p in census():
            if p['comm']!='mldr':continue
            proc=Path('/proc')/str(p['pid'])
            try:maps=(proc/'maps').read_text()
            except (FileNotFoundError,ProcessLookupError):continue
            rows=[x.split(maxsplit=5) for x in maps.splitlines()]
            def mapped(suffix,digest):
                for row in rows:
                    if len(row)==6 and 'x' in row[1] and row[5].endswith(suffix):
                        path=proc/'root'/row[5].lstrip('/')
                        if sha(path)==digest:return row[5]
            pins=json.loads((directory/'original-pins.json').read_text())
            main=mapped('/RuntimeRoot/usr/libexec/lsd',pins['lsd'])
            if not main:continue
            images={}
            for role,name in [('bridge','libsystem_sim_kernel.dylib'),('adapter','libxsim_kernel.dylib')]:
                pin=candidate/(name if role=='bridge' else 'libxsim_kernel_sim.dylib')
                path=mapped('/usr/lib/system/'+name,sha(pin))
                if path:images[role]=dict(image=path,sha256=sha(pin),text_vm=0,fat_offset=0)
            if len(images)!=2:continue
            fault_images={}
            for role,name in [('objc','libobjc.A.dylib'),('unwind','system/libunwind.dylib')]:
                pin=directory/'runtime/root/Library/Developer/CoreSimulator/Profiles/Runtimes/iOS 26.5.simruntime/Contents/Resources/RuntimeRoot/usr/lib'/name
                path=mapped('/usr/lib/'+name,sha(pin))
                if path:fault_images[role]=dict(image=path,sha256=sha(pin),text_vm=0,fat_offset=16384)
            if len(fault_images)!=2:continue
            images.update(fault_images)
            property_images={}
            for role,relative,digest in [('cs','System/Library/Frameworks/CoreServices.framework/CoreServices','f5c71c6e76b7564fac5342fb7be146862975ee07694aac8bd2c32f0f3e5207be'),('csi','System/Library/PrivateFrameworks/CoreServicesInternal.framework/CoreServicesInternal','291d08eefd4157b20fc158d860876a90fd31c0e3a1f365be9cdb81e18fe3c9c2')]:
                path=mapped('/'+relative,digest)
                if path:property_images[role]=dict(image=path,sha256=digest,text_vm=0,fat_offset=16384)
            if len(property_images)!=2:continue
            images.update(property_images)
            directory_images={}
            for role,relative,digest in [('foundation','System/Library/Frameworks/Foundation.framework/Foundation',None),('mcm','usr/lib/system/libsystem_containermanager.dylib','2167eab207b1773a78f81a46b8ae9eb960eb3767a502f3dae216505eb7967260'),('libc','usr/lib/system/libsystem_c.dylib',None),('provider','usr/lib/system/libsystem_kernel.dylib',sha(candidate/'libsystem_kernel.dylib'))]:
                if digest is None:digest=sha(directory/'runtime/root/Library/Developer/CoreSimulator/Profiles/Runtimes/iOS 26.5.simruntime/Contents/Resources/RuntimeRoot'/relative)
                path=mapped('/'+relative,digest)
                if path:directory_images[role]=dict(image=path,sha256=digest,text_vm=0,fat_offset=0 if role=='provider' else 16384)
            if len(directory_images)!=4:continue
            images.update(directory_images)
            catalog=bool(r.UNPROJECTED_CATALOG)
            if catalog and (r.NONEMPTY_DIRECTORY_FIXTURE or r.RUNTIME_DIRECTORY_PROJECTION):raise ValueError('catalog capture excludes diagnostic inputs')
            nonempty=bool(r.NONEMPTY_DIRECTORY_FIXTURE or r.RUNTIME_DIRECTORY_PROJECTION or catalog)
            mixed=not nonempty and sha(candidate/'libxsim_kernel_sim.dylib')=='ed3a13fc6cb98aef853925cb767dc79d4987251b384dbd035032ce9647954cb4'
            root=nonempty or sha(candidate/'libxsim_kernel_sim.dylib') in ['b147574b5a341e4159b8c59d472af617d7635a21b3c247f46f38b558c227091d','a7f735dbee32d5a1712570564876409f19407bdc0b3f8817a66a026f29db833e']
            guest=root or sha(candidate/'libxsim_kernel_sim.dylib')=='69847f2699c64b57ca405ed1b3eb59cde7280aa3e1301babb2d9b8938a6bf1be'
            repaired=guest or sha(candidate/'libxsim_kernel_sim.dylib')=='c224633627de3a889772de37389103b496ed00ed1dd47a5e3435e88e8d263213'
            config=dict(image=main,sha256=pins['lsd'],text_vm=0x100000000,fat_offset=16384,pid=p['pid'],start_ticks=p['start'],images=images,initial=['enum_entry'],max_events=128,stages={} if mixed else pinned_root_consumption(candidate) if root else pinned_guest_device(candidate) if guest else pinned_packed_directory(candidate) if repaired else pinned_directory_initialization(candidate))
            objc=proc/'root'/images['objc']['image'].lstrip('/')
            config['stages'].update(fault_stages(MachO.open(objc).symbols['_objc_exception_throw'],0x6c8f))
            config.update(directory_contract=True,fullpath_repair=repaired,guest_device=guest,root_consumption=root,initial=['system_result','exception','personality'])
            if mixed:
                cf=mapped('/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation','ec19d9e032c9bb066183cdcc90b40b1519002f5eaf62d264685f423932ecfbc9')
                if not cf:continue
                images['cf']=dict(image=cf,sha256='ec19d9e032c9bb066183cdcc90b40b1519002f5eaf62d264685f423932ecfbc9',text_vm=0,fat_offset=16384)
                faults={n:config['stages'][n] for n in ['exception','personality']}
                config.update(stages=dict(pinned_mixed_stages(candidate),**faults),directory_contract=False,mixed_contract=True,mixed_direct=True,initial=['mixed_attributes','exception','personality'])
            if nonempty:
                config.update(stages=config['stages'] if catalog else nonempty_bulk_stages(config['stages']),nonempty_bulk=True)
            if catalog:
                cm=MachO.open(proc/'root'/images['cs']['image'].lstrip('/'))
                for vm,code in [(0xc166e,'e82fd31000'),(0xc1673,'4885c0'),(0xc1918,'4989dc'),(0xc192b,'4989c6'),(0xc19cc,'e8c3ce1000'),(0x50f37,'554889e5')]:
                    at=cm.file_offset(vm)
                    if cm.data[at:at+len(code)//2]!=bytes.fromhex(code):raise ValueError('native catalog site changed')
                config.update(stages=catalog_stages(config['stages'],dict(stub=0x1ce9a2,query=0xc166e,returned=0xc1673,nil=0xc1918,error=0xc192b,abort=0xc19cc,catalog=0x50f37)),unprojected_catalog=True,excluded_database_path=str(directory/'device/data/var/db/lsd'),initial=['system_result','catalog_query_call','exception','personality'])

            config['main_image']=dict(suffix='/RuntimeRoot/usr/libexec/lsd',sha256=pins['lsd'])
            config.update(images['cs'])
            # Return sites belong to original libc or the original shim.
            for i,row in enumerate(rows):
                if len(row)==6 and 'x' in row[1] and '/RuntimeRoot/' in row[5]:
                    path=proc/'root'/row[5].lstrip('/')
                    images['original'+str(i)]=dict(image=row[5],sha256=sha(path),text_vm=0,fat_offset=16384)
            r.durable_json(directory/'enumeration-selected.json',dict(process=p,maps=maps,config=config))
            script=directory/'enumeration.gdb';script.write_text(render(config,Path('/workspace')))
            result=controlled_debugger(['gdb','-q','-nx','-batch','-p',str(p['pid']),'-x',str(script)],directory/'enumeration-stop.json',360,directory/'enumeration.stdout',directory/'enumeration.stderr')
            r.durable_json(directory/'enumeration-observer.json',result)
            try:r.durable_json(directory/'enumeration-after.json',dict(stat=(proc/'stat').read_text(),status=(proc/'status').read_text()))
            except OSError as error:r.durable_json(directory/'enumeration-after.json',dict(error=repr(error)))
            return
        time.sleep(.1)
    r.durable_json(directory/'enumeration-unselected.json',dict(seconds=420,reason='No original lsd mapping with both candidate providers selected; enumeration unmeasured'))


def migration_stages(recovery=0xba38a5,dispatch=0xba38c7):
    return dict(
        migration_recovery=dict(vm=recovery,image='sbf',capture=dict(args='[rdi,rsi,rdx,rcx,r8,r9]',caller='word(rsp)'),remember=True),
        migration_dispatch=dict(vm=dispatch,image='sbf',capture=dict(args='[rdi,rsi,rdx,rcx,r8,r9]',caller='word(rsp)'),remember=True))


def capture_migration(directory,candidate):
    """Observe the ordinary recovery caller or its earlier fault, never invoke it."""
    from tools import run_filesystem_identity_kernel as r
    from tools.run_bootstrap_lsd_user_container import census
    deadline=time.monotonic()+420
    suffix='/System/Library/CoreServices/SpringBoard.app/SpringBoard'
    rt=directory/'runtime/root/Library/Developer/CoreSimulator/Profiles/Runtimes/iOS 26.5.simruntime/Contents/Resources/RuntimeRoot'
    sbhash=sha(rt/suffix.lstrip('/'))
    expected=dict(sbf=('System/Library/PrivateFrameworks/SpringBoard.framework/SpringBoard','388caface0971705884317126bcfe088da9be8bad013482c18a507afc9dfd32a'),
                  objc=('usr/lib/libobjc.A.dylib',sha(rt/'usr/lib/libobjc.A.dylib')),
                  unwind=('usr/lib/system/libunwind.dylib',sha(rt/'usr/lib/system/libunwind.dylib')))
    while time.monotonic()<deadline:
        for p in census():
            if p['comm']!='mldr':continue
            proc=Path('/proc')/str(p['pid'])
            try:
                maps=(proc/'maps').read_text();rows=[x.split(maxsplit=5) for x in maps.splitlines()]
                def mapped(relative,digest):
                    for row in rows:
                        if len(row)==6 and 'x' in row[1] and row[5].endswith('/'+relative):
                            if sha(proc/'root'/row[5].lstrip('/'))==digest:return row[5]
                main=mapped(suffix.lstrip('/'),sbhash)
                if not main:continue
                images={}
                for role,(relative,digest) in ({} if r.PENDING_MACH else expected).items():
                    path=mapped(relative,digest)
                    if path:images[role]=dict(image=path,sha256=digest,text_vm=0,fat_offset=16384)
                if not r.PENDING_MACH:
                    if len(images)!=len(expected):continue
                    objc=MachO.open(proc/'root'/images['objc']['image'].lstrip('/'))
                    stages=migration_stages();stages.update(fault_stages(objc.symbols['_objc_exception_throw'],0x6c8f))
                if r.PENDING_MACH:
                    digest='c0639e7f383a6f04caa1111d7aa5ce0b0fc66769e77c6ae1f44fe16cf73cdd61'
                    path=mapped('usr/lib/system/libsystem_kernel.dylib',digest)
                    if not path:continue
                    images['kernel']=dict(image=path,sha256=digest,text_vm=0,fat_offset=0)
                    stages=pending_mach_stages()
                config=dict(image=main,sha256=sbhash,text_vm=0x100000000,fat_offset=16384,pid=p['pid'],start_ticks=p['start'],images=images,stages=stages,initial=list(stages)[:4],max_events=128,migration_contract=True,pending_mach=r.PENDING_MACH)
                if r.PENDING_MACH:config['main_image']=dict(suffix=main,sha256=sbhash)
                r.durable_json(directory/'migration-selected.json',dict(process=p,maps=maps,argv_hex=(proc/'cmdline').read_bytes().hex(),environment_hex=(proc/'environ').read_bytes().hex(),config=config))
                script=directory/'migration.gdb';script.write_text(render(config,Path('/workspace')))
                result=controlled_debugger(['gdb','-q','-nx','-batch','-p',str(p['pid']),'-x',str(script)],directory/'migration-stop.json',360,directory/'migration.stdout',directory/'migration.stderr')
                r.durable_json(directory/'migration-observer.json',result)
                try:r.durable_json(directory/'migration-after.json',dict(stat=(proc/'stat').read_text(),status=(proc/'status').read_text()))
                except OSError as e:r.durable_json(directory/'migration-after.json',dict(error=repr(e)))
                return
            except (FileNotFoundError,ProcessLookupError):continue
        time.sleep(.1)
    r.durable_json(directory/'migration-unselected.json',dict(seconds=420,reason='No authenticated original SpringBoard with recovery framework mapped; dispatch and predicate unmeasured'))


def mach_header(pointer,options,send_size,read):
    """Never interpret receive storage as an outgoing Mach header."""
    import struct
    if not options & 1:return dict(absent='SEND not set')
    if send_size<24:return dict(absent='send_size below 24')
    if not pointer:return dict(absent='null message')
    try:
        raw=read(pointer,24)
        if len(raw)!=24:raise ValueError('short header read')
        bits,size,remote,local,voucher,identity=struct.unpack('<5Ii',raw)
        return dict(bytes=raw.hex(),bits=bits,size=size,remote=remote,local=local,voucher=voucher,id=identity,send_size=send_size,size_matches=size==send_size)
    except Exception as error:return dict(unavailable=str(error))


def mach_entry(kind,r,read):
    import struct
    def u32(a):return struct.unpack('<I',read(a,4))[0]
    def u64(a):return struct.unpack('<Q',read(a,8))[0]
    rpc=kind=='mach_rpc'
    pointer=r['rsi'] if rpc else r['rdi']
    options=(r['rdx'] if rpc else r['rsi']) & 0xffffffff
    size=(r['rcx'] if rpc else r['rdx']) & 0xffffffff
    return dict(msg=pointer,options=options,send_size=size,rcv_size=(r['r8'] if rpc else r['rcx']) & 0xffffffff,
        rcv_name=(r['r9'] if rpc else r['r8']) & 0xffffffff,fd=r['rdi'] & 0xffffffff if rpc else None,
        timeout=u32(r['rsp']+8) if rpc else r['r9'] & 0xffffffff,
        notify=u32(r['rsp']+(16 if rpc else 8)),
        rcv_msg=u64(r['rsp']+(24 if rpc else 16)) if rpc or kind=='mach_overwrite' else None,
        caller=u64(r['rsp']),entry_sp=r['rsp'],header=mach_header(pointer,options,size,read))


def pending_mach_stages():
    sites=dict(mach_public=0x3e1a0,mach_overwrite=0x3e2c0,mach_rpc=0x79030,mach_pre_receive=0x7930f)
    result={name:dict(vm=vm,image='kernel',once=False) for name,vm in sites.items()}
    result['mach_pre_receive'].update(once=True,remove=list(sites),static_add=['mach_public_return','mach_overwrite_return','mach_receive_result'])
    for name,vm in [('mach_public_return',0x3e2b6),('mach_overwrite_return',0x3e413),('mach_receive_result',0x79314)]:
        result[name]=dict(vm=vm,image='kernel',once=False)
    return result


def pending_mach_render(script):
    script=script.replace('def memory(a, n):',"from tools.observe_filesystem_enumeration import mach_entry\ndef memory(a, n):")
    needle="            if spec.get('select_thread'): selected_thread=tid"
    patch="""            if self.role.startswith('mach_'):
                if tid[1]!=pid:return False
                history=saved.setdefault('mach_history',[])
                provenance=dict(pid=pid,birth=start,tid=tid,ordinal=len(history),sp=r['rsp'])
                if self.role in ('mach_public','mach_overwrite','mach_rpc'):
                    value=mach_entry(self.role,r,memory)
                    value.update(provenance)
                    maps=pathlib.Path('/proc/%d/maps'%pid).read_text()
                    caller=value['caller']
                    row=next((line.split(maxsplit=5) for line in maps.splitlines() if len(line.split(maxsplit=5))==6 and int(line.split()[0].split('-')[0],16)<=caller<int(line.split()[0].split('-')[1],16) and 'x' in line.split()[1]),None)
                    if row:
                        import hashlib
                        digest=hashlib.sha256((pathlib.Path('/proc/%d/root'%pid)/row[5].lstrip('/')).read_bytes()).hexdigest()
                        value['caller_authentication']=checked_image_site(pid,maps,row[5],caller,digest,memory)
                    if self.role=='mach_rpc':
                        value['public_candidates']=[v['ordinal'] for v in history if v['kind'] in ('mach_public','mach_overwrite') and v['tid']==tid and v['entry_sp']>r['rsp'] and v['msg']==value['msg']]
                    value['kind']=self.role;history.append(value)
                elif self.role=='mach_pre_receive':
                    value=dict(provenance,fd=r['rdi'] & 0xffffffff,linux_msghdr=r['rsi'],explicit_frame=r['rbp'],frame=opaque(r['rbp']-0x40,0x68),entries=list(history))
                else:
                    value=dict(provenance,eax=r['rax'] & 0xffffffff,caller=word(r['rsp']),entries=list(history))
                    if self.role!='mach_receive_result':
                        value['matching_entries']=[v['ordinal'] for v in history if v['kind']==('mach_public' if self.role=='mach_public_return' else 'mach_overwrite') and v['entry_sp']==r['rsp'] and v['caller']==word(r['rsp'])]
                spec=dict(spec,capture={},finish=bool(value.get('matching_entries')) and not CONFIG.get('release_path'))
            else:value=None
"""
    script=script.replace(needle,patch+needle)
    script=script.replace("            if spec.get('remember'): saved[self.role]=dict(values,registers=r,thread=tid)","            if value is not None: values['mach']=value\n            if spec.get('remember'): saved[self.role]=dict(values,registers=r,thread=tid)")
    return script
