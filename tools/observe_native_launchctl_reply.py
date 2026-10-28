"""Auxiliary original transport entry/return observer with current lifetimes."""
import hashlib
import json
from pathlib import Path
import threading
import time
from tools.observe_lsd_registration import render as base_render
from tools.observe_native_trampoline import packet
from tools.observe_native_launchctl_request import capture as passive_capture
from tools.observe_bootstrap_container_result import controlled_debugger


def configure(kernel):
    from xsim.macho import MachO
    raw=kernel.read_bytes();m=MachO(raw)
    text=next(s for s in m.segments if s.name=='__TEXT')
    vm=m.symbols['_dserver_rpc_mach_msg_overwrite']
    end=min(v for v in m.symbols.values() if v>vm)
    code=m.data[m.file_offset(vm):m.file_offset(vm)+end-vm]
    ret=code.rfind(b'\xc3')
    if ret<0:raise ValueError('transport RPC return missing')
    public={}
    for role,symbol in [('public_msg','_mach_msg'),('public_overwrite','_mach_msg_overwrite')]:
        start=m.symbols[symbol]
        end=min(v for v in m.symbols.values() if v>start)
        code=m.data[m.file_offset(start):m.file_offset(start)+end-start]
        offset=code.rfind(b'\xc3')
        if offset<0:raise ValueError('public return missing')
        public[role]=dict(vm=start+offset,once=False,capture=dict(transport='public_return(r)'))
    return dict(image=str(kernel),sha256=hashlib.sha256(raw).hexdigest(),text_vm=text.address,
        fat_offset=raw.find(m.data[:32]),initial=['entry','return',*public],max_events=12000,
        stages={'entry':dict(vm=vm,once=False,capture=dict(transport='enter(r)')),
                'return':dict(vm=vm+ret,once=False,capture=dict(transport='leave(r)')),**public})



HELPERS=r'''
pending_transport={}
last_transport={}
def public_return(r):
    return dict(raw_result=r['rax'],caller=word(r['rsp']),
        last_trap_return=last_transport.get(transport_key()),
        backtrace=gdb.execute('bt 24',to_string=True))
def transport_key():
    ptid=tuple(gdb.selected_thread().ptid)
    def birth(path):
        raw=pathlib.Path(path).read_text()
        return raw[raw.rindex(')')+2:].split()[19]
    return ptid+(birth('/proc/%d/stat'%ptid[0]),birth('/proc/%d/task/%d/stat'%(ptid[0],ptid[1])))
def enter(r):
    entry=dict(options=r['rsi'],send_size=r['rdx'],receive_size=r['rcx'],
        receive_port=r['r8'],receive_address=word(r['rsp']+16) or r['rdi'],
        caller=word(r['rsp']),caller_code=opaque(word(r['rsp']),32),entry_rsp=r['rsp'],thread=list(transport_key()),
        packet=packet(memory,r['rdi'],r['rdx']) if r['rsi'] & 1 else None,
        monotonic_ns=time.monotonic_ns(),origin='executed entry')
    pending_transport[transport_key()]=entry
    return dict(entry,backtrace=gdb.execute('bt 24',to_string=True))
def leave(r):
    entry=pending_transport.pop(transport_key(),None)
    result=dict(entry=entry,raw_result=r['rax'],caller=word(r['rsp']),
        response=packet(memory,entry['receive_address'],entry['receive_size'])
            if entry and r['rax']==0 and entry['options'] & 2 else None,
        backtrace=gdb.execute('bt 24',to_string=True))
    last_transport[transport_key()]=result
    return result
'''


def render(config,source_root=None):
    script=base_render(config,source_root)
    script=script.replace('def memory(a, n):',
        'from tools.observe_native_trampoline import packet\n'+HELPERS+'\ndef memory(a, n):')
    script=script.replace('word=word, string=string, opaque=opaque, slide=slide, attrlist=attrlist,',
                          'word=word, string=string, opaque=opaque, slide=slide, attrlist=attrlist, enter=enter, leave=leave, public_return=public_return,')
    return script


def select_role(process,maps,parent_ids):
    if process['pid'] in parent_ids and any('r-x' in line and line.endswith('/RuntimeRoot/sbin/launchd_sim') for line in maps.splitlines()):return 'parent'
    for role,suffix in [('launchctl','/RuntimeRoot/bin/launchctl'),('notifyd','/RuntimeRoot/usr/sbin/notifyd')]:
        if any(line.endswith(suffix) for line in maps.splitlines()):return role
    return None


def capture(controller,stop,ready):
    r=controller;out=r.OUT/'reply';out.mkdir();workers=[];seen=set();armed_parent=False
    parent_ids={row['process']['pid']:row['process']['start'] for row in json.loads((r.OUT/'original-launchd-identities.json').read_text())
                if row['process']['argv'].strip()!='launchd_sim_trampoline_tank'}
    def trace(process,role,kernel):
        directory=out/(role+'-'+str(process['pid']));directory.mkdir()
        try:
            auth=passive_capture(process['pid'])
            if auth['birth']!=process['start']:raise ValueError('process lifetime changed')
            (directory/'identity.json').write_text(json.dumps(auth))
            config=configure(r.FROZEN/'provider/libsystem_kernel.dylib')
            seeds=[]
            for task in auth['tasks']:
                candidates=[f for f in task['frames'] if f['option'] & 2]
                if len(candidates)==1:
                    frame=candidates[0]
                    seeds.append(dict(thread=[process['pid'],task['tid'],0],options=frame['option'],
                        receive_size=frame['rcv_size'],receive_address=frame['rcv_msg'] or frame['msg'],
                        retained_frame=frame,origin='retained at attach; executed entry unmeasured'))
            suffix={'parent':'sbin/launchd_sim','launchctl':'bin/launchctl','notifyd':'usr/sbin/notifyd'}[role]
            config['main_image']=dict(suffix='/RuntimeRoot/'+suffix,sha256=r.sha(r.RT/suffix))
            config['seeds']=seeds
            config.update(image=str(kernel),pid=process['pid'],start_ticks=process['start'],release_path=str(directory/'armed'))
            (directory/'config.json').write_text(json.dumps(config))
            script=directory/'observer.gdb';script.write_text(render(config,r.ROOT))
            debugger=r.DATA/'bootstrap-sqlite-lock-20261024-r36/observer-development/host-gdb/gdb'
            if r.sha(debugger)!='fe31575e5f07065869db9d9b1e1b49892370a18dd8771d019443aa2fd59d2074':raise ValueError('debugger hash')
            receipt=controlled_debugger([str(debugger),'-q','-nx','-batch','-p',str(process['pid']),
                '-ex','thread apply all bt 24','-ex','info registers','-x',str(script)],out/'stop',360,directory/'stdout',directory/'stderr')
            (directory/'receipt.json').write_text(json.dumps(receipt))
        except BaseException as error:(directory/'error.json').write_text(json.dumps(repr(error)))
    try:
        while not stop.is_set():
            for p in r.processes():
                if p['comm']!='mldr' or (p['pid'],p['start']) in seen:continue
                try:maps=Path('/proc',str(p['pid']),'maps').read_text()
                except FileNotFoundError:continue
                role=select_role(p,maps,parent_ids)
                if not role:continue
                if role=='parent' and p['start']!=parent_ids[p['pid']]:continue
                rows=[l.split(maxsplit=5) for l in maps.splitlines() if 'r-x' in l and l.endswith('/usr/lib/system/libsystem_kernel.dylib')]
                if not rows:continue
                seen.add((p['pid'],p['start']))
                worker=threading.Thread(target=trace,args=(p,role,Path(rows[0][5])));worker.start();workers.append(worker)
            if not armed_parent and list(out.glob('parent-*/armed')):armed_parent=True;ready.set()
            if not ready.is_set() and any(out.glob('parent-*/error.json')):ready.set()
            stop.wait(.05)
    finally:
        (out/'stop').touch()
        for worker in workers:worker.join(25)
        if any(w.is_alive() for w in workers):raise RuntimeError('reply observer cleanup deadline')
