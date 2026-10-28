"""Finite aux trampoline transport observer; all reads belong to the debugger."""
import hashlib
import json
from pathlib import Path
import struct
import time
from tools.observe_lsd_registration import render as base_render
from tools.observe_bootstrap_container_result import controlled_debugger


def packet(read,address,capacity):
    if not address or capacity<24:return None
    raw=read(address,min(capacity,65536))
    bits,size,remote,local,voucher,mid=struct.unpack_from('<IIIIIi',raw)
    ool=[]
    if bits & 0x80000000 and len(raw)>=28:
        count=struct.unpack_from('<I',raw,24)[0];offset=28
        for _ in range(min(count,16)):
            if offset+12>len(raw):break
            kind=raw[offset+11]
            if kind==0:offset+=12;continue
            if kind!=1 or offset+16>len(raw):break
            pointer=struct.unpack_from('<Q',raw,offset)[0];length=struct.unpack_from('<I',raw,offset+12)[0]
            if 0<length<=65536:
                body=read(pointer,length);ool.append(dict(address=pointer,size=length,hex=body.hex(),sha256=hashlib.sha256(body).hexdigest()))
            offset+=16
    return dict(ool=ool,address=address,capacity=capacity,bits=bits,size=size,remote=remote,
                local=local,voucher=voucher,id=mid,hex=raw.hex(),
                sha256=hashlib.sha256(raw).hexdigest())


def render(config,source_root=None):
    script=base_render(config,source_root)
    script=script.replace('def memory(a, n):','from tools.observe_native_trampoline import packet\ndef memory(a, n):')
    script=script.replace('word=word, string=string, opaque=opaque, slide=slide, attrlist=attrlist,',
        "word=word, string=string, opaque=opaque, slide=slide, attrlist=attrlist, packet=lambda a,n:packet(memory,a,n), len_events=lambda:len(state['events']),")
    return script.replace("emit('fault_delivery',signal=last_signal)","emit('fault_delivery',signal=last_signal,backtrace=gdb.execute('bt 24',to_string=True))")


def configure(main,kernel):
    from xsim.macho import MachO
    def image(path):
        raw=path.read_bytes();m=MachO(raw);text=next(s for s in m.segments if s.name=='__TEXT')
        return dict(image=str(path),sha256=hashlib.sha256(raw).hexdigest(),text_vm=text.address,
                    fat_offset=raw.find(m.data[:32])),m
    config,m=image(main);k,km=image(kernel)
    config.update(images=dict(kernel=k),initial=['transport','handler','operation'],max_events=2000)
    config['stages']=capture_stages(km.symbols['_mach_msg_overwrite_trap'])
    return config


def capture_stages(transport_vm):
    return dict(
        transport=dict(vm=transport_vm,image='kernel',remember=True,
            capture=dict(generation='len_events()',options='rsi',send_size='rdx',receive_size='rcx',receive_port='r8',
                entry="packet(rdi,rdx) if rsi & 1 else None",receive_address='word(rsp+16) or rdi'),
            next_address='word(rsp)',add=['transport_return']),
        transport_return=dict(vm=0,capture=dict(result='rax',
            request="saved['transport']",response="packet(saved['transport']['receive_address'],saved['transport']['receive_size']) if rax==0 and saved['transport']['options'] & 2 else None"),static_add=['transport']),
        handler=dict(vm=0x1000015aa,remember=True,select_thread=True,
            capture=dict(incoming='packet(rdi,(word(rdi)>>32)&0xffffffff)',output='rsi'),
            static_add=['handler_return','handler_reject']),
        handler_return=dict(vm=0x1000015fe,remove=['handler_reject'],selected_only=True,capture=dict(
            entry="saved['handler']",reply="packet(saved['handler']['output'],48)",result='rax'),static_add=['handler']),
        handler_reject=dict(vm=0x10000161a,selected_only=True,remove=['handler_return'],capture=dict(entry="saved['handler']",reply="packet(saved['handler']['output'],48)"),static_add=['handler']),
        operation=dict(vm=0x1000006c2,once=False,capture=dict(caller='word(rsp)',args='opaque(rsp,64)',arg1='rdi',arg2='rsi',arg3='rdx')))

def capture(controller,stop,ready):
    r=controller;out=r.OUT/'trampoline';out.mkdir();seen=set();children=[]
    import threading
    def trace(p,main,kernel):
        try:
            auth=__import__('tools.observe_native_launchctl_request',fromlist=['capture']).capture(p['pid'])
            if auth['birth']!=p['start'] or auth['argv'].strip()!='launchd_sim_trampoline_tank':raise ValueError('tank identity changed before attach')
            (out/'identity.json').write_text(json.dumps(auth))
            config=configure(main,r.FROZEN/'provider/libsystem_kernel.dylib');config['images']['kernel']['image']=str(kernel);config.update(pid=p['pid'],start_ticks=p['start'],release_path=str(out/'armed'))
            (out/'config.json').write_text(json.dumps(config));script=out/'observer.gdb';script.write_text(render(config,r.ROOT))
            debugger=r.DATA/'bootstrap-sqlite-lock-20261024-r36/observer-development/host-gdb/gdb'
            assert r.sha(debugger)=='fe31575e5f07065869db9d9b1e1b49892370a18dd8771d019443aa2fd59d2074'
            record=controlled_debugger([str(debugger),'-q','-nx','-batch','-p',str(p['pid']),'-ex','thread apply all bt 24','-ex','info registers','-x',str(script)],out/'stop',180,out/'stdout',out/'stderr')
            (out/'receipt.json').write_text(json.dumps(record))
        except BaseException as error:(out/'error.json').write_text(json.dumps(repr(error)))
    def server_trace(p):
        try:
            from tools.observe_native_port_join import configure as server_config,render as server_render,SERVER_SHA
            image=Path('/usr/bin/darlingserver')
            if r.sha(image)!=SERVER_SHA:raise ValueError('installed server pin mismatch')
            config=server_config(image);config.update(pid=p['pid'],start_ticks=p['start'],release_path=str(out/'server-armed'))
            script=out/'server.gdb';script.write_text(server_render(config,r.ROOT))
            debugger=r.DATA/'bootstrap-sqlite-lock-20261024-r36/observer-development/host-gdb/gdb'
            record=controlled_debugger([str(debugger),'-q','-nx','-batch',str(image),'-p',str(p['pid']),'-x',str(script)],out/'stop',180,out/'server.stdout',out/'server.stderr')
            (out/'server-receipt.json').write_text(json.dumps(record))
        except BaseException as error:(out/'server-error.json').write_text(json.dumps(repr(error)))
    server_seen=False
    ready.set()
    try:
        while not stop.is_set():
            for p in r.processes():
                if p['comm']=='darlingserver' and not server_seen:
                    server_seen=True;worker=threading.Thread(target=server_trace,args=(p,));worker.start();children.append(worker)
                if p['comm']!='mldr' or p['argv'].strip()!='launchd_sim_trampoline_tank' or seen:continue
                try:
                    maps=Path('/proc',str(p['pid']),'maps').read_text()
                    rows=[line.split(maxsplit=5)[-1] for line in maps.splitlines() if 'r-x' in line and line.endswith('/RuntimeRoot/sbin/launchd_sim_trampoline')]
                    if not rows:continue
                    kernel=r.PREFIX/'usr/lib/system/libsystem_kernel.dylib'
                    seen.add(p['pid']);worker=threading.Thread(target=trace,args=(p,Path(rows[0]),kernel));worker.start();children.append(worker)
                except FileNotFoundError:continue
            stop.wait(.05)
    finally:
        (out/'stop').touch()
        for child in children:child.join(25)
        if any(child.is_alive() for child in children):raise RuntimeError('trampoline observer cleanup failed')
