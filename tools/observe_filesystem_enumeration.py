"""Narrow R42 observer: authored bridge entry/return, descriptor producer only."""
import json
from pathlib import Path
import time
from tools.build_filesystem_identity import sha
from tools.observe_lsd_registration import render as base_render
from tools.observe_bootstrap_container_result import controlled_debugger
from xsim.macho import MachO

def render(config,source_root=None):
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

def capture(directory,candidate,qualification):
    from tools import run_filesystem_identity_kernel as r
    receipt=json.loads(Path(qualification).read_text())
    if not receipt['successful'] or sha(Path(__file__)) not in receipt['inputs']['observers'].values():raise ValueError('unqualified enumeration observer')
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
            config=dict(image=main,sha256=pins['lsd'],text_vm=0x100000000,fat_offset=16384,pid=p['pid'],start_ticks=p['start'],images=images,initial=['enum_entry'],max_events=128,stages=pinned_lower_stages(candidate))
            objc=proc/'root'/images['objc']['image'].lstrip('/')
            config['stages'].update(fault_stages(MachO.open(objc).symbols['_objc_exception_throw'],0x6c8f))
            config['initial']+=['exception','personality']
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
