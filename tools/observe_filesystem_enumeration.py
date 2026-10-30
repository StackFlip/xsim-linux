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
            config=dict(image=main,sha256=pins['lsd'],text_vm=0x100000000,fat_offset=16384,pid=p['pid'],start_ticks=p['start'],images=images,initial=['enum_entry'],max_events=128,stages=stages(MachO.open(candidate/'libsystem_sim_kernel.dylib').symbols['_getfsstat'],MachO.open(candidate/'libxsim_kernel_sim.dylib').symbols['_xsim_identity_getfsstat']))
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
