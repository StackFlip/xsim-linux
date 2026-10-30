"""Narrow R42 observer: authored bridge entry/return, descriptor producer only."""
import json
from pathlib import Path
import time
from tools.build_filesystem_identity import sha
from tools.observe_lsd_registration import render as base_render
from tools.observe_bootstrap_container_result import controlled_debugger
from xsim.macho import MachO

def render(config,source_root=None):
    if config.get('preboot_contract'):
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

def capture(directory,candidate,qualification):
    from tools import run_filesystem_identity_kernel as r
    receipt=json.loads(Path(qualification).read_text())
    if not receipt['successful'] or sha(Path(__file__)) not in receipt['inputs']['observers'].values():raise ValueError('unqualified enumeration observer')
    for name,digest in receipt['inputs'].get('dependencies',{}).items():
        if sha(Path(__file__).with_name(Path(name).name))!=digest:raise ValueError('qualified property dependency changed')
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
            config=dict(image=main,sha256=pins['lsd'],text_vm=0x100000000,fat_offset=16384,pid=p['pid'],start_ticks=p['start'],images=images,initial=['enum_entry'],max_events=128,stages=preboot_stages(candidate))
            objc=proc/'root'/images['objc']['image'].lstrip('/')
            config['stages'].update(fault_stages(MachO.open(objc).symbols['_objc_exception_throw'],0x6c8f))
            config.update(preboot_contract=True,preboot_caller=0xe686,initial=['resource_entry','exception','personality'],owned_prefix=str(r.RUN_PREFIX or directory/'prefix'),owned_runtime_root=str(directory/'runtime/root/Library/Developer/CoreSimulator/Profiles/Runtimes/iOS 26.5.simruntime/Contents/Resources/RuntimeRoot'),preboot_server=json.loads((directory/'server-identity.json').read_text())['process'])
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
