#!/usr/bin/env python3
"""Passive identity collection and qualified hardware sites in original SimulatorHID."""
import argparse
import signal
import hashlib
import json
import os
from pathlib import Path
import subprocess
import time

SITES={'decode':0x5e3c,'service':0x9b91,'dispatch':0x814d}

UI_IMAGES={
    'SpringBoard':('/RuntimeRoot/System/Library/CoreServices/SpringBoard.app/SpringBoard','e16fd0529d4bc80fe5a8180e8274a6704167cfe241583f6495f0aef5b612aadb'),
    'backboardd':('/RuntimeRoot/usr/libexec/backboardd','f4e3c56c8368e2903fcb032197252e238a0670c716aadc50911b4bd4b0c5a64f'),
    'parent':('/RuntimeRoot/sbin/launchd_sim','8ec3fd5577d59c4b44a0b18c3b60790ea5834ec99a8751254eb94f8e4b7a34c3')}
LSD_IMAGE=('/RuntimeRoot/usr/libexec/lsd','c80519c237800dbb3e5c06a19f2c8dcd354cff96799ff1166ebf149d95eb66a1')
CATALOGUE_XPC_SHA='e039e79b5d2ab833472a0c0b091117b83c8ce30104e83dc2e3d17dbbe4d3a313'


def catalogue_watch(deadline,expected,fixture=None):
    """One real mapdb lookup entry and its actual saved caller, two HW sites."""
    import gdb,struct,sys
    from observer_mapped_image import checked_image_site
    sys.path.insert(0,str(Path(__file__).resolve().parents[1]));from xsim.macho import MachO
    pid=gdb.selected_inferior().pid
    if process_lifetime(pid)!=expected:raise ValueError('catalogue lookup lifetime differs')
    maps=Path('/proc',str(pid),'maps').read_text();read=lambda a,n:bytes(gdb.selected_inferior().read_memory(a,n))
    if fixture:
        suffix,digest=validate_synthetic_image(dict(path=fixture['path'],sha256=fixture['sha256'],size=Path(fixture['path']).stat().st_size))
        entry,caller=fixture['entry'],fixture['caller'];prefix=bytes.fromhex(fixture['prefix'])
    else:
        suffix='/RuntimeRoot/usr/lib/system/libxpc.dylib';digest=CATALOGUE_XPC_SHA
        row=next(l.split(maxsplit=5) for l in maps.splitlines() if l.endswith(suffix) and 'r-x' in l)
        data=(Path('/proc',str(pid),'root')/row[5].lstrip('/')).read_bytes()
        if hashlib.sha256(data).hexdigest()!=digest:raise ValueError('catalogue libxpc image differs')
        image=MachO(data);offset=int(row[2],16)-data.find(image.data);segment=next(s for s in image.segments if s.file_offset<=offset<s.file_offset+s.file_size)
        slide=int(row[0].split('-')[0],16)-(segment.address+offset-segment.file_offset)
        entry,caller=slide+0x3862,slide+0xbdd1;prefix=bytes.fromhex('554889e54157415641554154534883ec78')
    def prove(address):return checked_image_site(pid,Path('/proc',str(pid),'maps').read_text(),suffix,address,digest,read)
    if bounded_read(read,maps,entry,len(prefix))!=prefix:raise ValueError('catalogue entry layout differs')
    call=bounded_read(read,maps,caller-5,5)
    if call[0]!=0xe8 or caller+int.from_bytes(call[1:],'little',signed=True)!=entry:raise ValueError('catalogue caller site differs')
    proofs={name:prove(address) for name,address in [('entry',entry),('caller',caller)]}
    regs=lambda:{k:int(gdb.parse_and_eval('$'+k))&0xffffffffffffffff for k in SNAPSHOT_REGISTERS+('rbx','r12','r13','r14','r15')}
    def emit(kind,row):row['unix_time']=time.time();gdb.write(kind+' '+json.dumps(row)+'\n');gdb.flush()
    hooks=[];hits=[];invocation=None
    class Hook(gdb.Breakpoint):
        def __init__(self,phase,address):
            self.phase=phase;super().__init__('*'+hex(address),type=gdb.BP_HARDWARE_BREAKPOINT,internal=True)
        def stop(self):
            if self.phase=='entry':
                try:
                    name_pointer=int(gdb.parse_and_eval('$r8'))
                    if stable_pathname(name_pointer,read,Path('/proc',str(pid),'maps').read_text()).get('raw_hex')!=(b'com.apple.lsd.mapdb\0').hex():return False
                except (ValueError,RuntimeError,gdb.MemoryError):return False
            if self.phase=='caller' and invocation is not None and list(gdb.selected_thread().ptid)!=invocation['thread']:return False
            hits.append(self.phase);return True
    try:
        hooks=[Hook('entry',entry)];emit('SELECTED_ARMED',dict(catalogue=True,lifetime=expected,proofs=proofs,maximum=2,deadline=deadline,monotonic=time.monotonic()))
        action='continue'
        while gdb.selected_inferior().pid and time.monotonic()<deadline:
            hits.clear();gdb.execute(action);action='continue'
            if hits:
                if len(hits)!=1:raise ValueError('catalogue ambiguous hardware hit')
                now=regs();thread=list(gdb.selected_thread().ptid)
                if process_lifetime(pid)!=expected:raise ValueError('catalogue selected birth changed')
                if hits[0]=='entry':
                    sp=now['rsp'];current=Path('/proc',str(pid),'maps').read_text();saved=int.from_bytes(bounded_read(read,current,sp,8),'little')
                    if saved!=caller or now['rip']!=entry:raise ValueError('catalogue selected caller differs')
                    name_pointer=now['r8'];name=stable_pathname(name_pointer,read,current)
                    if name.get('raw_hex')!=(b'com.apple.lsd.mapdb\0').hex():raise ValueError('catalogue selected service differs')
                    output=int.from_bytes(bounded_read(read,current,sp+16,8),'little');before=bounded_read(read,current,output,4).hex()
                    tid=thread[1];status=Path('/proc',str(pid),'task',str(tid),'status').read_text();nspid=next(l.split()[1:] for l in status.splitlines() if l.startswith('NSpid:'))
                    invocation=dict(registers=now,thread=thread,thread_nspid=nspid,lifetime=expected,name=name,output=output,output_before=before,saved_return=saved,
                        callee_saved={k:now[k] for k in ('rbx','rbp','r12','r13','r14','r15')},proofs=proofs,monotonic=time.monotonic(),fixture=bool(fixture))
                    emit('CATALOGUE_ENTRY',invocation);hooks[0].delete();hooks=[Hook('caller',caller)];continue
                if invocation is None or thread!=invocation['thread'] or now['rip']!=caller or now['rsp']!=invocation['registers']['rsp']+8:raise ValueError('catalogue invocation/caller mismatch')
                if any(now[k]!=v for k,v in invocation['callee_saved'].items()):raise ValueError('catalogue callee-saved restoration differs')
                if any(prove(address)!=proofs[name] for name,address in [('entry',entry),('caller',caller)]):raise ValueError('catalogue live image changed')
                output=bounded_read(read,Path('/proc',str(pid),'maps').read_text(),invocation['output'],4)
                event=dict(invocation=invocation,registers=now,output_after=output.hex(),port=int.from_bytes(output,'little'),raw_int_status=now['rax']&0xffffffff,monotonic=time.monotonic(),scope='actual same-invocation libxpc lookup saved caller; raw C int status, not a guessed Mach/Linux errno or application completion')
                emit('CATALOGUE_RETURN',event);emit('RAW_SAMPLE_COMPLETE',dict(attach_coverage=True,catalogue=True,selected_return=True));return
            signo=int(gdb.parse_and_eval('$_siginfo.si_signo'));code=int(gdb.parse_and_eval('$_siginfo.si_code'));emit('CATALOGUE_SIGNAL',dict(signo=signo,code=code,monotonic=time.monotonic()))
            if signo in (11,7,6,4):raise ValueError('catalogue attached fault')
            if signo==19:
                emit('CATALOGUE_PENDING',dict(invocation=invocation,monotonic=time.monotonic(),scope='selected lookup/caller still unhit; no application or backend cause'))
                emit('RAW_SAMPLE_COMPLETE',dict(attach_coverage=True,catalogue=True,selected_return=False));return
            if signo==5:
                if code>0:raise ValueError('catalogue unowned hardware trap')
                action='signal SIGTRAP'
        raise TimeoutError('catalogue lookup deadline')
    finally:
        for hook in hooks:
            if hook.is_valid():hook.delete()


def ui_receive_context(regs,read,maps,prove,hook,stub,parent,*,fixture=False):
    """One pinned receive-hook / explicit-mach-msg stack layout, never a walk."""
    import struct
    if regs['orig_rax']!=47 or regs['rip']!=stub+9:raise ValueError('UI receive syscall site differs')
    if bounded_read(read,maps,stub,10)!=bytes.fromhex('8b4424084989ca0f05c3'):raise ValueError('UI receive stub layout differs')
    prefix=bytes.fromhex('554889e54881ec50010000897df4488975e848c745e00000000048637df4488b75e831c04189c14c89ca4c89c94d89c8c704242f000000')
    if bounded_read(read,maps,hook,len(prefix))!=prefix:raise ValueError('UI receive hook layout differs')
    if bounded_read(read,maps,parent,11)!=bytes.fromhex('554889e54881ec80010000'):raise ValueError('UI receive parent layout differs')
    def call(returned,target):
        raw=bounded_read(read,maps,returned-5,5)
        if raw[0]!=0xe8 or returned+int.from_bytes(raw[1:],'little',signed=True)!=target:raise ValueError('UI receive caller relation differs')
    sp=regs['rsp'];hook_return=int.from_bytes(bounded_read(read,maps,sp,8),'little')
    if hook_return!=hook+60:raise ValueError('UI receive hook site differs')
    call(hook_return,stub)
    # Offsets follow the exact sub rsp,0x150 and sub rsp,0x180 prologues.
    # No current RBP value or arbitrary saved-frame traversal is assumed.
    hook_frame=sp+0x158;parent_frame=sp+0x2e8
    saved_parent,parent_return=struct.unpack('<QQ',bounded_read(read,maps,hook_frame,16))
    if saved_parent!=parent_frame or parent_return!=parent+0x2e4:raise ValueError('UI receive saved parent layout differs')
    call(parent_return,hook)
    fd=int.from_bytes(bounded_read(read,maps,hook_frame-12,4),'little')
    message=int.from_bytes(bounded_read(read,maps,hook_frame-24,8),'little')
    if fd!=regs['rdi'] or message!=regs['rsi'] or message!=parent_frame-0x140:raise ValueError('UI receive argument slots differ')
    raw=bounded_read(read,maps,parent_frame-0x78,56)
    keys=('call_number','pid','tid','architecture','message','options','send_size','receive_size','receive_name','timeout','priority','receive_message')
    request=dict(zip(keys,struct.unpack('<IIIIQIIIIIIQ',raw)))
    if request['call_number']!=38 or request['architecture']!=2:raise ValueError('UI receive cached request differs')
    return dict(request=request,request_hex=raw.hex(),request_address=parent_frame-0x78,
        hook_frame=hook_frame,parent_frame=parent_frame,hook_return=hook_return,parent_return=parent_return,
        proofs={name:prove(address) for name,address in [('stub',stub),('hook',hook),('hook_return',hook_return),('parent',parent),('parent_return',parent_return)]},
        fixture=fixture,scope='pinned receive-hook and explicit mach_msg_overwrite cached request layout; current pending receive, no executed send/return, unwind or backend cause')


def ui_kernel_operation(expected,receive_context=False):
    """Stable current main-thread Linux call, read passively; never errno/unwind."""
    from observer_mapped_image import checked_image_site
    import struct
    pid=expected['pid'];root=Path('/proc',str(pid));path=root/'syscall'
    if process_lifetime(pid)!=expected:raise ValueError('UI operation lifetime changed')
    before=path.read_text();result=dict(raw=before,wchan=(root/'wchan').read_text(),monotonic=time.monotonic(),scope='current kernel syscall state; no entry time, completed return or backend cause')
    words=before.split()
    if len(words)==9 and int(words[0],0)>=0:
        values=[int(w,0) for w in words];number=values[0];regs=dict(zip(('orig_rax','rdi','rsi','rdx','r10','r8','r9','rsp','rip'),values));maps=(root/'maps').read_text()
        result.update(registers=regs,linux_call={0:'read',1:'write',7:'poll',17:'pread64',35:'nanosleep',47:'recvmsg',202:'futex',257:'openat',271:'ppoll',281:'epoll_pwait'}.get(number,'unclassified'))
        with (root/'mem').open('rb',buffering=0) as mem:
            def read(a,n):mem.seek(a);return mem.read(n)
            row=next(l.split(maxsplit=5) for l in maps.splitlines() if int(l.split('-')[0],16)<=regs['rip']<int(l.split('-')[1].split()[0],16))
            if len(row)==6 and row[5].startswith('/'):
                image=root/'root'/row[5].lstrip('/');data=image.read_bytes();digest=hashlib.sha256(data).hexdigest()
                result['pc_proof']=checked_image_site(pid,maps,row[5],regs['rip'],digest,read)
                # Only the already qualified authored syscall-stub ABI permits
                # a direct saved continuation; no general frame walk is added.
                if digest in ('d4d4ccae837448409615f226290497e8d3ce98f3e64591df07fea67afe1e7f5f','98906c79be0171ba5c5f10ed5462ec9083edc0c75898cd311e0d5fb364cc1d69'):
                    stub=regs['rip']-9
                    if bounded_read(read,maps,stub,10)==bytes.fromhex('8b4424084989ca0f05c3'):
                        caller=int.from_bytes(bounded_read(read,maps,regs['rsp'],8),'little');code=bounded_read(read,maps,caller-5,5)
                        if code[0]==0xe8 and caller+int.from_bytes(code[1:],'little',signed=True)==stub:
                            result['direct_saved_continuation']=dict(address=caller,proof=checked_image_site(pid,maps,row[5],caller,digest,read),scope='pinned direct syscall-stub saved continuation, not observed return or executed unwind')
                            import sys
                            sys.path.insert(0,str(Path(__file__).resolve().parents[1]));from xsim.macho import MachO
                            macho=MachO(data);offset=int(row[2],16)-data.find(macho.data);segment=next(s for s in macho.segments if s.file_offset<=offset<s.file_offset+s.file_size)
                            slide=int(row[0].split('-')[0],16)-(segment.address+offset-segment.file_offset);vm=caller-slide;address,symbol=max((v,k) for k,v in macho.symbols.items() if v<=vm)
                            result['direct_saved_continuation'].update(preferred_vm=vm,selected_api_symbol=symbol,symbol_vm=address)
                            if receive_context and digest=='98906c79be0171ba5c5f10ed5462ec9083edc0c75898cd311e0d5fb364cc1d69' and symbol=='_dserver_rpc_hooks_receive_message':
                                try:result['receive_context']=ui_receive_context(regs,read,maps,lambda a:checked_image_site(pid,maps,row[5],a,digest,read),slide+0x6a8a0,slide+macho.symbols['_linux_syscall'],slide+0x79030)
                                except ValueError as ex:result['receive_context_refused']=str(ex)
                if number==47:result['request']=recvmsg_metadata(regs,read,maps,pid)
                if number in (0,1,17,47,257):
                    result['descriptor']=descriptor_object(pid,regs['rdi'],expected)
                    result['descriptor']['argument_fd']=result['descriptor'].pop('raw_return')
                if number==257:result['pathname']=stable_pathname(regs['rsi'],read,maps)
                if number==202:result['futex_word']=bounded_read(read,maps,regs['rdi'],4).hex()
        result['stable']=path.read_text()==before and process_lifetime(pid)==expected
    else:result['stable']=path.read_text()==before and process_lifetime(pid)==expected
    return result


def ui_probe(request):
    """Only this owner's two UI originals and fresh child launcher, no attach."""
    baseline=request['baseline'];known=request.get('known',{});found={};terminal={};images=dict(UI_IMAGES)
    images.update({k:(v['path'],v['sha256']) for k,v in request.get('host_pins',{}).items()})
    if request.get('include_lsd'):images['lsd']=LSD_IMAGE
    if request.get('fixture_image'):
        image=request['fixture_image'];suffix,digest=validate_synthetic_image(image);role=request.get('fixture_role','SpringBoard')
        if role not in ('SpringBoard','lsd'):raise ValueError('UI fixture role differs')
        images={role:(suffix,digest)}
    for p in Path('/proc').iterdir():
        if not p.name.isdecimal():continue
        try:
            stat=(p/'stat').read_text().rsplit(')',1)[1].split()
            if stat[0]=='Z' or int(stat[19])<baseline['birth_floor'] or os.readlink(p/'ns/pid')!=baseline['namespace']:continue
            argv=(p/'cmdline').read_bytes().replace(b'\0',b' ').decode(errors='replace').strip()
            if not argv:continue
            label=next((k for k,(suffix,_) in images.items() if (argv.split()[:2]==['xpcproxy_sim','com.apple.'+k] or argv.split()[0].endswith(suffix.split('/RuntimeRoot')[-1]) or (k=='parent' and argv.startswith('launchd_sim ')))),None)
            if label is None:continue
            if label=='parent' and request.get('parent_configuration') and argv.split()!=['launchd_sim',request['parent_configuration']]:raise ValueError('UI launcher configuration identity differs')
            lifetime=process_lifetime(int(p.name));maps=(p/'maps').read_text();suffix,digest=images[label];proof=None
            if any(l.endswith(suffix) and 'r-x' in l.split()[1] for l in maps.splitlines()):proof=present_image(lifetime,suffix,digest)
            tasks=passive_input_tasks(lifetime)
            row=dict(lifetime=lifetime,image=proof,tasks=tasks,stat=(p/'stat').read_text(),status=(p/'status').read_text(),fixture=bool(request.get('fixture_image')))
            row['log_routes']=[]
            for fd in (p/'fd').iterdir():
                try:
                    s=fd.stat()
                    for name,log in request.get('logs',{}).items():
                        if (s.st_dev,s.st_ino)==(log['device'],log['inode']):row['log_routes'].append(dict(name=name,fd=fd.name,inode=s.st_ino,device=s.st_dev))
                except OSError:pass
            if label in found:raise ValueError('multiple current UI lifetimes: '+label)
            if label in known:
                previous=known[label]
                if any(lifetime[k]!=previous[k] for k in ('pid','birth','namespace','nspid')):raise ValueError('UI original lifetime replaced: '+label)
                if lifetime['argv']!=previous['argv'] and not bytes.fromhex(previous['argv']).startswith(b'xpcproxy_sim\0'):raise ValueError('UI original argv changed after execution: '+label)
            if label=='SpringBoard' and proof and request.get('include_lsd') and not request.get('catalogue_lookup_done'):
                if any(l.endswith('/RuntimeRoot/usr/lib/system/libxpc.dylib') and 'r-x' in l for l in maps.splitlines()):row['catalogue_xpc']=present_image(lifetime,'/RuntimeRoot/usr/lib/system/libxpc.dylib',CATALOGUE_XPC_SHA)
            if label=='SpringBoard' and proof and not request.get('catalogue_mode'):
                try:row['operation']=ui_kernel_operation(lifetime,request.get('receive_context',False))
                except Exception as ex:row['operation']=dict(unavailable=repr(ex),monotonic=time.monotonic())
            if label=='sfb' and proof:
                net=(p/'net/unix').read_text();row['connected']=[];row['network_namespace']=os.readlink(p/'ns/net')
                for fd in (p/'fd').iterdir():
                    try:target=os.readlink(fd)
                    except OSError:continue
                    if target.startswith('socket:['):
                        inode=target[8:-1]
                        if any(len(l.split())>=7 and l.split()[6]==inode and l.split()[4:6]==['0001','03'] for l in net.splitlines()[1:]):row['connected'].append(dict(fd=fd.name,inode=inode))
            found[label]=row
        except (FileNotFoundError,ProcessLookupError):continue
        except PermissionError:
            if any(row['pid']==int(p.name) for row in known.values()):raise
            continue
        except RuntimeError as ex:
            if str(ex)=='process is zombie':continue
            raise
    for label,lifetime in known.items():
        if label in found:continue
        p=Path('/proc',str(lifetime['pid']));raw=(p/'stat').read_text() if (p/'stat').exists() else None
        item=dict(lifetime=lifetime,stat=raw,status=(p/'status').read_text() if (p/'status').exists() else None)
        if raw:
            parts=raw.rsplit(')',1)[1].split()
            if parts[19]!=lifetime['birth']:raise ValueError('UI PID reused at terminal sample')
            if parts[0]=='Z' and len(parts)>49:
                status=int(parts[49]);item.update(kernel_wait_status=status,exit_status=os.WEXITSTATUS(status) if status and os.WIFEXITED(status) else None,signal=os.WTERMSIG(status) if status and os.WIFSIGNALED(status) else None)
                if not status:item['wait_status_scope']='zero proc stat exit_code may be access-redacted; normal exit0 requires actual parent wait evidence'
        terminal[label]=item
    logs={}
    for name,row in request.get('logs',{}).items():
        path=Path(row['path'])
        with path.open('rb') as stream:
            st=os.fstat(stream.fileno())
            if (st.st_dev,st.st_ino)!=(row['device'],row['inode']) or st.st_size<row['offset']:raise ValueError('UI fresh log changed: '+name)
            if hashlib.sha256(stream.read(row['offset'])).hexdigest()!=row['prefix_sha256']:raise ValueError('UI log prefix rewritten: '+name)
            raw=stream.read(1048577)
            if len(raw)>1048576:raise ValueError('UI log suffix exceeds bound: '+name)
        logs[name]=dict(raw_hex=raw.hex(),sha256=hashlib.sha256(raw).hexdigest(),size=st.st_size)
    return dict(monotonic=time.monotonic(),originals=found,terminal=terminal,logs=logs,debugger_attached=False,input_generated=False)


def ui_retire_parent(expected,baseline,fixture_image=None,terminate=False):
    """Freeze only the fresh child launcher during retirement, preventing replay."""
    if expected['pid'] in (6816,6831) or int(expected['birth'])<baseline['birth_floor'] or expected['namespace']!=baseline['namespace']:raise ValueError('UI retirement target is not fresh owned child')
    suffix,digest=validate_synthetic_image(fixture_image) if fixture_image else UI_IMAGES['parent']
    proof=present_image(expected,suffix,digest);fd=os.pidfd_open(expected['pid'])
    try:
        if process_lifetime(expected['pid'])!=expected:raise ValueError('UI parent retirement birth changed')
        selected=signal.SIGKILL if terminate else signal.SIGSTOP
        signal.pidfd_send_signal(fd,selected)
        return dict(lifetime=expected,image=proof,signal='SIGKILL' if terminate else 'SIGSTOP',scope='retirement only; original job bytes unchanged')
    finally:os.close(fd)


def catalogue_daemon_progress(context,evidence,*,fixture=False):
    """Keep the one selected lsd lifetime visible during the existing lookup watch."""
    request=context['request'];expected=request['known']['lsd'];parent=context['parent'];baseline=request['baseline'];parent_baseline=context['parent_baseline']
    if set(request['known'])!={'lsd'} or baseline['namespace']!=expected['namespace'] or int(baseline['birth_floor'])!=int(expected['birth']):raise ValueError('catalogue daemon selection differs')
    if int(parent['birth'])>=int(expected['birth']) or parent['namespace']!=expected['namespace']:raise ValueError('catalogue daemon parent selection differs')
    if parent_baseline['namespace']!=parent['namespace'] or int(parent_baseline['birth_floor'])>int(parent['birth']):raise ValueError('catalogue daemon parent baseline differs')
    if fixture:
        if request.get('fixture_role')!='lsd' or not context.get('parent_fixture_image'):raise ValueError('catalogue daemon fixture role differs')
        validate_synthetic_image(request['fixture_image']);validate_synthetic_image(context['parent_fixture_image'])
    else:
        if request.get('fixture_image') or context.get('parent_fixture_image'):raise ValueError('catalogue daemon synthetic selection refused')
        if not request.get('include_lsd') or not request.get('catalogue_mode'):raise ValueError('catalogue daemon mode differs')
    result=ui_probe(request)
    row=result['originals'].get('lsd');terminal=result['terminal'].get('lsd');state=dict(original=row,terminal=None,parent_held=False,monotonic=result['monotonic'])
    if row and row['image'] is None:raise ValueError('catalogue daemon canonical image absent after selection')
    if terminal and (terminal['stat'] is None or terminal['stat'].rsplit(')',1)[1].split()[0]=='Z'):
        state['terminal']=terminal
        state['parent_hold']=ui_retire_parent(parent,parent_baseline,context.get('parent_fixture_image'))
        state['parent_held']=True
    elif not row:state['nonterminal_nonselection']=terminal
    index=len(list(evidence.glob('catalogue-daemon-*.json')))
    (evidence/('catalogue-daemon-'+str(index)+'.json')).write_text(json.dumps(dict(state=state,probe=result),indent=2)+'\n')
    return state


def ui_frame_origin(text,qt_text,report,originals,host):
    """Existing SFB audit/payload -> Qt receipt/paint join, for a real source."""
    import re
    if report.get('diagnostic') or not host.get('image'):raise ValueError('UI frame is diagnostic or host unauthenticated')
    rows=[]
    for line in text.splitlines():
        if not line.startswith('SFB frame provenance: '):continue
        fields=dict(re.findall(r'(\w+)=([^ ]+)',line))
        if fields.get('payload_sha256')!=report.get('payload_sha256') or fields.get('transport_sequence')!=str(report.get('sequence')):continue
        if fields.get('host_pid')!=host['lifetime']['nspid'][-1] or fields.get('transfer_result')!='0' or fields.get('audit_available')!='1' or int(fields.get('audit_generation','0'))<=0:raise ValueError('UI frame host/transport/audit mismatch')
        source=next((dict(label=name,**row) for name,row in originals.items() if name in ('SpringBoard','backboardd') and row.get('image') and row['lifetime']['nspid'][-1]==fields.get('audit_pid')),None)
        if source is None:raise ValueError('UI frame source is not authenticated current original')
        marker='sequence='+str(report['sequence'])+' rgba_sha256='+report['rgba_sha256']
        if not any(l.startswith('Qt paint observation: '+marker) and 'painter_end=1 stale=0 diagnostic=0' in l for l in qt_text.splitlines()):continue
        if not any(l.startswith('Qt frame provenance: sequence='+str(report['sequence'])+' payload_sha256='+report['payload_sha256']+' rgba_sha256='+report['rgba_sha256']) for l in qt_text.splitlines()):continue
        genuine=not source.get('fixture',False) and not host.get('fixture',False)
        if genuine and source['image']['sha256']!=UI_IMAGES[source['label']][1]:raise ValueError('UI frame source Apple image pin differs')
        rows.append(dict(frame=fields,source=source,host=host,qt_report=report,genuine_apple_output=genuine,scope='source-authenticated Apple frame transport and Qt paint; content/application completion not inferred' if genuine else 'authored native transport fixture; no Apple output'))
    if len(rows)>1:raise ValueError('UI frame origin ambiguous')
    return rows[0] if rows else None

def census(image_suffix="/RuntimeRoot/"):
    rows=[]
    for p in Path('/proc').iterdir():
        if not p.name.isdecimal(): continue
        try:
            fields=(p/'stat').read_text().rsplit(')',1)[1].split(); maps=(p/'maps').read_text()
            if fields[0]=='Z' or image_suffix not in maps:continue
            rows.append(dict(pid=int(p.name),birth=fields[19],argv=(p/'cmdline').read_bytes().decode().replace('\0',' '),maps=maps,status=(p/'status').read_text(),namespace=os.readlink(p/'ns/pid')))
        except (FileNotFoundError,ProcessLookupError):pass
    return rows

def identity(pid,birth):
    p=Path('/proc')/str(pid)
    assert (p/'stat').read_text().rsplit(')',1)[1].split()[19]==birth
    row=next(r for r in census() if r['pid']==pid)
    assert row['argv'].strip().endswith('/usr/libexec/backboardd')
    return row

def passive_identity(row):
    """Authenticate mapped backboardd bytes and lifetime without attaching."""
    from observer_mapped_image import checked_image_site
    row=identity(row['pid'],row['birth']);p=Path('/proc')/str(row['pid'])
    line=next(x for x in row['maps'].splitlines() if x.endswith('/RuntimeRoot/usr/libexec/backboardd') and 'r-x' in x)
    address=int(line.split('-')[0],16)
    image=p/'root'/line.split(maxsplit=5)[5].lstrip('/')
    digest=hashlib.sha256(image.read_bytes()).hexdigest()
    with (p/'mem').open('rb',buffering=0) as mem:
        def read(a,n):mem.seek(a);return mem.read(n)
        row['original_backboardd_proof']=checked_image_site(row['pid'],row['maps'],'/RuntimeRoot/usr/libexec/backboardd',address,digest,read)
    assert identity(row['pid'],row['birth'])['namespace']==row['namespace']
    return row

def initialization_join(text, candidate):
    armed=False
    for line in text.splitlines():
        if line.startswith('SELECTION_ARMED '):
            row=json.loads(line.split(' ',1)[1])
            armed=(row['pid']==candidate['pid'] and row['birth']==candidate['birth'] and row['namespace']==candidate['namespace'])
        if armed and line.startswith('SELECTION_BOUNDARY '):
            row=json.loads(line.split(' ',1)[1])
            if row['pid']==candidate['pid'] and row['name']=='backboardd_main' and row['proof']['sha256']=='f4e3c56c8368e2903fcb032197252e238a0670c716aadc50911b4bd4b0c5a64f':return row
    return None

def startup_suffix(path, before, candidates, strict=False, authenticate=None):
    """Fresh suffix only; Darwin PID must join this authenticated Linux lifetime."""
    import re
    if not path.exists():return dict(matched=[],suffix='',sha256=None)
    with path.open('rb') as stream:
        stat=os.fstat(stream.fileno());offset=before[1] if stat.st_ino==before[0] else 0
        if stat.st_size<offset:raise RuntimeError('startup log truncated')
        stream.seek(offset);raw=stream.read()
        if path.stat().st_ino!=stat.st_ino:raise RuntimeError('startup log rotated during read')
    text=raw.decode(errors='replace');matched=[];proofs=[]
    for row in candidates:
        ids=next((l.split()[1:] for l in row['status'].splitlines() if l.startswith('NSpid:')),[])
        if ids and re.search(r'backboardd\['+re.escape(ids[-1])+r'(?::|\])[^\n]*startup complete',text):
            authenticated=(authenticate or passive_identity)(row)
            if strict:
                for key in ('pid','birth','namespace'):
                    if authenticated[key]!=row[key]:raise RuntimeError('startup lifetime/NSpid mismatch: '+key)
                actual_ids=next((l.split()[1:] for l in authenticated['status'].splitlines() if l.startswith('NSpid:')),[])
                if actual_ids!=ids:raise RuntimeError('startup lifetime/NSpid mismatch')
                if not any('/RuntimeRoot/usr/libexec/backboardd' in line and 'r-x' in line for line in row['maps'].splitlines()):raise RuntimeError('startup mapping missing')
            proofs.append(authenticated)
            if authenticated['original_backboardd_proof']['sha256']!='f4e3c56c8368e2903fcb032197252e238a0670c716aadc50911b4bd4b0c5a64f':
                raise RuntimeError('unexpected original backboardd image')
            matched.append(row['pid'])
    return dict(inode=stat.st_ino,offset=offset,size=stat.st_size,suffix=text,sha256=hashlib.sha256(raw).hexdigest(),matched=matched,proofs=proofs)

BACKBOARDD_SHA='f4e3c56c8368e2903fcb032197252e238a0670c716aadc50911b4bd4b0c5a64f'

class MarkerCursor:
    """An open prelaunch cursor; never accepts a replacement or rewritten prefix."""
    def __init__(self,path,attempt):
        self.path=Path(path);self.attempt=attempt
        self.stream=self.path.open('rb',buffering=0);self.stat=os.fstat(self.stream.fileno())
        self.prefix=self.stream.read();self.offset=len(self.prefix)
    def suffix(self,attempt):
        if attempt!=self.attempt:raise RuntimeError('wrong attempt')
        stat=self.path.stat();fdstat=os.fstat(self.stream.fileno())
        if (stat.st_dev,stat.st_ino)!=(self.stat.st_dev,self.stat.st_ino):raise RuntimeError('marker log rotated')
        if fdstat.st_size<self.offset:raise RuntimeError('marker log truncated')
        self.stream.seek(0)
        if self.stream.read(self.offset)!=self.prefix:raise RuntimeError('marker log prefix rewritten')
        raw=self.stream.read(1048577)
        if len(raw)>1048576:raise RuntimeError('marker suffix exceeds bound')
        if self.path.stat().st_ino!=stat.st_ino:raise RuntimeError('marker log rotated during read')
        return dict(attempt=attempt,device=stat.st_dev,inode=stat.st_ino,offset=self.offset,
                    raw_hex=raw.hex(),sha256=hashlib.sha256(raw).hexdigest())
    def close(self):self.stream.close()

def process_lifetime(pid):
    p=Path('/proc')/str(pid)
    stat=(p/'stat').read_text().rsplit(')',1)[1].split()
    if stat[0]=='Z':raise RuntimeError('process is zombie')
    status=(p/'status').read_text()
    return dict(pid=pid,birth=stat[19],namespace=os.readlink(p/'ns/pid'),
                nspid=next(l.split()[1:] for l in status.splitlines() if l.startswith('NSpid:')),
                argv=(p/'cmdline').read_bytes().hex())

def present_image(expected,suffix,digest):
    from observer_mapped_image import checked_image_site
    pid=expected['pid'];p=Path('/proc')/str(pid)
    if process_lifetime(pid)!=expected:raise RuntimeError('process lifetime mismatch')
    maps=(p/'maps').read_text()
    line=next(l for l in maps.splitlines() if l.endswith(suffix) and 'x' in l.split()[1])
    address=int(line.split('-')[0],16)
    with (p/'mem').open('rb',buffering=0) as mem:
        def read(a,n):mem.seek(a);return mem.read(n)
        proof=checked_image_site(pid,maps,suffix,address,digest,read)
    if process_lifetime(pid)!=expected:raise RuntimeError('process lifetime changed during image authentication')
    return proof

def descriptor_routes(pid,cursor):
    rows=[]
    for fd in (Path('/proc')/str(pid)/'fd').iterdir():
        try:
            stat=fd.stat()
            rows.append(dict(fd=int(fd.name),target=os.readlink(fd),device=stat.st_dev,inode=stat.st_ino,
                             matches_log=(stat.st_dev,stat.st_ino)==(cursor.stat.st_dev,cursor.stat.st_ino),
                             fdinfo=(fd.parent.parent/'fdinfo'/fd.name).read_text()))
        except OSError as ex:rows.append(dict(fd=int(fd.name),error=str(ex)))
    return rows

def marker_gate(cursor,attempt,expected,suffix,digest):
    import re
    receipt=cursor.suffix(attempt)
    raw=bytes.fromhex(receipt['raw_hex'])
    pattern=rb'backboardd\['+expected['nspid'][-1].encode()+rb'(?::|\])[^\n]*StartWindowServer: main display info:'
    if not re.search(pattern,raw):return None
    proof=present_image(expected,suffix,digest)
    descriptors=descriptor_routes(expected['pid'],cursor)
    if not any(r.get('matches_log') for r in descriptors):raise RuntimeError('marker descriptor route absent')
    receipt.update(lifetime=expected,image=proof,descriptors=descriptors,
                   attribution_limit='Descriptor routing does not prove historical writer or logging-frame execution.')
    present_image(expected,suffix,digest)
    return receipt

def observe_service_startup(cursor, expected, deadline, reserve=1.0, capture=None):
    """Continue one detached birth; observe the existing diagnostic, no attach."""
    import re
    pid=expected['pid'];started=time.monotonic()
    if process_lifetime(pid)!=expected:raise RuntimeError('startup birth changed')
    tasks=[(t/'status').read_text() for t in Path('/proc',str(pid),'task').iterdir()]
    if not tasks or any(next(l.split()[1] for l in s.splitlines() if l.startswith('TracerPid:'))!='0' for s in tasks):
        raise RuntimeError('startup target still traced')
    routes=descriptor_routes(pid,cursor)
    token=os.pidfd_open(pid)
    try:
        if process_lifetime(pid)!=expected:raise RuntimeError('startup birth changed before resume')
        signal.pidfd_send_signal(token,signal.SIGCONT)
    finally:os.close(token)
    resumed=time.monotonic();polls=0
    pattern=rb'backboardd\['+expected['nspid'][-1].encode()+rb'(?::|\])[^\n]*startup complete'
    display_pattern=rb'backboardd\['+expected['nspid'][-1].encode()+rb'(?::|\])[^\n]*StartWindowServer: main display info:'
    operation=None;display_matched=False
    while True:
        if process_lifetime(pid)!=expected:raise RuntimeError('startup birth changed while observing')
        receipt=cursor.suffix(cursor.attempt);polls+=1
        matched=bool(re.search(pattern,bytes.fromhex(receipt['raw_hex'])))
        display_matched=bool(re.search(display_pattern,bytes.fromhex(receipt['raw_hex'])))
        if capture is not None and (display_matched or time.monotonic()>=deadline-reserve-20):
            operation=capture(display_matched,receipt)
            break
        if matched or time.monotonic()>=deadline-reserve:break
        time.sleep(min(.1,max(0,deadline-reserve-time.monotonic())))
    proof=None
    if matched:
        row=identity(pid,expected['birth'])
        proof=startup_suffix(cursor.path,(cursor.stat.st_ino,cursor.offset),[row],strict=True)
        if proof['matched']!=[pid]:raise RuntimeError('startup diagnostic authentication changed')
    final_routes=descriptor_routes(pid,cursor)
    if process_lifetime(pid)!=expected:raise RuntimeError('startup birth changed at completion')
    return dict(started=started,resumed=resumed,finished=time.monotonic(),deadline=deadline,reserve=reserve,
                lifetime=expected,polls=polls,matched=matched,raw=receipt,proof=proof,
                display_matched=display_matched,current_operation=operation,
                descriptors_before=routes,descriptors_after=final_routes,
                marker='backboardd[current NSpid] line containing startup complete',
                attribution_limit='Fresh diagnostic on configured log; descriptor routing does not prove historical writer or logging-frame execution.')


def consumer_input_selection(maps, log, nspid, suffix='/SimulatorHID.framework/SimulatorHID'):
    """Selection only. A mapped image or host registration never proves startup."""
    import re
    mappings=[line for line in maps.splitlines() if line.endswith(suffix) and 'x' in line.split()[1]]
    registrations=[]
    for line in log.splitlines():
        if not line.startswith('Indigo registration provenance: '):continue
        fields=dict(re.findall(r'(\w+)=([^ ]+)',line))
        if fields.get('audit_available')=='1' and fields.get('audit_pid')==str(nspid):
            registrations.append(fields)
    missing=[]
    if len(mappings)!=1:missing.append('genuine SimulatorHID executable mapping absent or ambiguous')
    if not registrations:missing.append('fresh Indigo registration for this original process absent')
    return dict(mappings=mappings,registrations=registrations,missing=missing,
                input_authorized=False,scope='selection evidence; endpoint ownership and authenticated consumer arming still required before input')



HID_SHA='0647ca27056a253aef4fe0e11b12b346199e064d5513f86944a20111b20e7713'
BRIDGE_SHA='c14b8593ad69819cd6573144ce6d6909259f2f6a3766e2e34256d111d58e65c0'
BRIDGE_PATH='/mnt/DATA/xsim-linux-cache/display-host-bridge-installable-v3/bridge/indigo-input-bridge'


def authenticate_input_endpoint(expected,request,fresh):
    """Join the installed bridge's registered send right to this live original.

    The bridge's provenance describes its current received send right, not a
    startup milestone. Its connected socket and exact installed image are checked.
    """
    import re,stat
    if process_lifetime(expected['pid'])!=expected:raise RuntimeError('endpoint original lifetime changed')
    image=request.get('synthetic_image')
    if image:
        bridge_path,bridge_sha=validate_synthetic_image(image)
    else:bridge_path,bridge_sha=BRIDGE_PATH,BRIDGE_SHA
    lines=[l for l in fresh.splitlines() if l.startswith('Indigo registration provenance: ')]
    if len(lines)!=1:raise RuntimeError('endpoint registration not unique')
    fields=dict(re.findall(r'(\w+)=([^ ]+)',lines[0]))
    if fields.get('audit_available')!='1' or fields.get('audit_pid')!=expected['nspid'][-1]:
        raise RuntimeError('endpoint audit identity mismatch')
    port=int(fields['destination_port']);generation=int(fields['audit_generation'])
    if not 0<port<0xffffffff or generation<=0:raise RuntimeError('endpoint invalid port/generation')
    if f'Qt input socket connected after actual Indigo guest send-right registration: {port}' not in fresh.splitlines():
        raise RuntimeError('endpoint send right/socket connection not confirmed')
    candidates=[]
    hint=request.get('bridge_lifetime')
    paths=[Path('/proc',str(hint['pid']))] if hint else Path('/proc').iterdir()
    for p in paths:
        if not p.name.isdecimal():continue
        try:
            command=(p/'cmdline').read_bytes()
            if bridge_path.encode() not in command:continue
            life=process_lifetime(int(p.name))
            if hint and life!=hint:raise RuntimeError('endpoint pinned bridge lifetime changed')
            args=bytes.fromhex(life['argv']).split(b'\0')
            if (life['namespace']==expected['namespace'] and life['nspid'][-1]==fields['host_pid']
                and any(a.decode(errors='replace').endswith(bridge_path) for a in args)
                and any(a.endswith(request['input_socket'].encode()) for a in args)):candidates.append(life)
        except (OSError,RuntimeError,StopIteration):continue
    if len(candidates)!=1:raise RuntimeError('endpoint live bridge identity not unique')
    bridge=candidates[0];proof=present_image(bridge,bridge_path,bridge_sha)
    socket_path=Path(request['input_socket'])
    if not stat.S_ISSOCK(socket_path.stat().st_mode):raise RuntimeError('endpoint socket absent')
    net=(Path('/proc')/str(bridge['pid'])/'net/unix').read_text()
    connected=[]
    for fd in (Path('/proc')/str(bridge['pid'])/'fd').iterdir():
        try:target=os.readlink(fd)
        except OSError:continue
        if target.startswith('socket:['):
            inode=target[8:-1]
            for line in net.splitlines()[1:]:
                parts=line.split()
                if len(parts)>=7 and parts[6]==inode and parts[4]=='0001' and parts[5]=='03':
                    connected.append(dict(fd=fd.name,inode=inode,row=line))
    if not connected:raise RuntimeError('endpoint bridge has no connected Unix stream')
    if process_lifetime(expected['pid'])!=expected or process_lifetime(bridge['pid'])!=bridge:
        raise RuntimeError('endpoint birth changed during authentication')
    return dict(original=expected,bridge=bridge,bridge_image=proof,network_namespace=os.readlink(Path('/proc',str(bridge['pid']),'ns/net')),port=port,generation=generation,
                registration=fields,input_socket=str(socket_path),connected=connected,
                transport_scope='registered bridge send right plus current connected input stream; dispatch must be observed separately')


def dispatch_packet(read,maps,data,endpoint,fixture=None):
    """Join this service's actual bytes to this click's two transport receipts."""
    import re,struct
    transport=endpoint['input_transport'];before=transport['before'];path=Path(transport['log'])
    with path.open('rb') as stream:
        st=os.fstat(stream.fileno())
        if (st.st_dev,st.st_ino)!=(before['device'],before['inode']) or st.st_size<before['offset']:raise ValueError('dispatch transport changed')
        stream.seek(before['offset']);text=stream.read().decode(errors='replace')
    payload=bounded_read(read,maps,data if fixture else data-8,48 if fixture else 328)
    digest=hashlib.sha256(payload).hexdigest()
    for line in text.splitlines(keepends=True):
        if not line.endswith('\n'):continue
        fields=dict(re.findall(r'(\w+)=([^ ]+)',line.strip()))
        if fixture:
            if not line.startswith('NATIVE_SOURCE ') or fields.get('packet_hex')!=payload.hex():continue
            sequence=struct.unpack_from('<Q',payload,16)[0];state=struct.unpack_from('<I',payload,44)[0]
            if struct.unpack_from('<I',payload,12)[0]!=1:continue
        else:
            if not line.startswith('Indigo input provenance: ') or fields.get('payload_sha256')!=digest:continue
            required=dict(host_pid=endpoint['registration']['host_pid'],destination_port=str(endpoint['port']),registration_audit_pid=endpoint['registration']['audit_pid'],registration_audit_generation=str(endpoint['generation']),send_result='0',cleanup_release='0',type='1',payload_bytes='328',message_bytes='352')
            if any(fields.get(k)!=v for k,v in required.items()):raise ValueError('dispatch payload endpoint mismatch')
            if payload[:8]!=bytes.fromhex('a000000002000000') or struct.unpack_from('<I',payload,8)[0]!=11:raise ValueError('dispatch touch layout mismatch')
            sequence=int(fields['input_sequence']);state=1 if struct.unpack_from('<I',payload,76)[0] else 2
            if fields['state']!=str(state) or int(fields['timestamp'])!=struct.unpack_from('<Q',payload,12)[0]:raise ValueError('dispatch touch state/timestamp mismatch')
        if (sequence,state) not in ((1,1),(2,2)):raise ValueError('dispatch click sequence/state mismatch')
        return dict(sequence=sequence,state=state,data=data,payload_sha256=digest,payload_hex=payload.hex(),transport=fields)
    return None


def dispatch_entry_profile(pid,read,maps,base,regs,extra,packet,fixture=None):
    """Only this pinned method entry and callback ABI; no frame unwinding."""
    from observer_mapped_image import checked_image_site
    suffix=fixture['path'] if fixture else '/SimulatorHID.framework/SimulatorHID';digest=fixture['sha256'] if fixture else HID_SHA
    caller=int.from_bytes(bounded_read(read,maps,regs['rsp'],8),'little')
    expected_caller=fixture['dispatch_caller'] if fixture else base+0x5c34
    if caller!=expected_caller:raise ValueError('dispatch saved caller outside selected callback')
    proof=checked_image_site(pid,maps,suffix,caller,digest,read)
    if fixture:
        call=bounded_read(read,maps,caller-5,5)
        if call[0]!=0xe8 or caller+int.from_bytes(call[1:],'little',signed=True)!=fixture['consumer_sites']['dispatch']:raise ValueError('dispatch fixture call relation changed')
        if regs['rsp']!=regs['rbp']-24 or extra['r13']!=regs['rdx'] or extra['r14']!=regs['rdi'] or packet['data']!=regs['rdx']:raise ValueError('dispatch fixture event/caller mismatch')
    else:
        for address,size,sha in ((base+0x814d,68,'56f8592218ab876f9633455ec15ffb1a4fdbf611f82bea130e08db228b269b83'),(base+0x5883,20,'5f9fdf9f9ce7610ff7063079d6ef3a574357a512e4d3bcec313ab477bbb823e3'),(base+0x5bf6,96,'c2731d0a99ab97fe2b98842912e570d64092bb147d8d35d1eb46f502f4c9f76d')):
            checked_image_site(pid,maps,suffix,address,digest,read)
            if hashlib.sha256(bounded_read(read,maps,address,size)).hexdigest()!=sha:raise ValueError('dispatch method/callback layout changed')
        for address,expected_bytes in ((base+0xe84c,bytes.fromhex('dc6300002c300000f998ffff')),(base+0x1187c,b'v24@0:8^{__IOHIDEvent=}16\0')):
            checked_image_site(pid,maps,suffix,address,digest,read)
            if bounded_read(read,maps,address,len(expected_bytes))!=expected_bytes:raise ValueError('dispatch void method metadata changed')
        if regs['rsp']!=regs['rbp']-0x1878 or extra['r13']!=regs['rdx'] or extra['r14']!=regs['rdi']:raise ValueError('dispatch selected receiver/event/frame mismatch')
        if int.from_bytes(bounded_read(read,maps,regs['rbp']-0x1850,8),'little')!=packet['data']:raise ValueError('dispatch callback packet changed')
        selector=b'dispatchEvent:\0'
        if bounded_read(read,maps,regs['rsi'],len(selector))!=selector:raise ValueError('dispatch selector mismatch')
    return dict(caller=caller,caller_proof=proof,entry_sp=regs['rsp'],receiver=regs['rdi'],event=regs['rdx'],event_bytes=bounded_read(read,maps,regs['rdx'],48 if fixture else 128).hex(),callee_saved={k:(regs if k=='rbp' else extra)[k] for k in ('rbx','rbp','r12','r13','r14','r15')},packet=packet,return_abi='void',result_status=None)


def consumer_watch(deadline,expected,endpoint,fixture=None):
    """The legacy decode/service/dispatch hardware sites with authenticated hits."""
    import gdb
    from observer_mapped_image import checked_image_site
    pid=gdb.selected_inferior().pid;read=gdb.selected_inferior().read_memory
    def emit(kind,row):gdb.write(kind+' '+json.dumps(row)+'\n');gdb.flush()
    def maps():return Path('/proc',str(pid),'maps').read_text()
    if pid!=expected['pid'] or process_lifetime(pid)!=expected or endpoint['original']!=expected:
        raise ValueError('consumer lifetime mismatch')
    if process_lifetime(endpoint['bridge']['pid'])!=endpoint['bridge']:raise ValueError('consumer bridge birth changed')
    suffix=fixture['path'] if fixture else '/SimulatorHID.framework/SimulatorHID'
    digest=fixture['sha256'] if fixture else HID_SHA
    rows=[l for l in maps().splitlines() if l.endswith(suffix) and 'x' in l.split()[1]]
    if len(rows)!=1:raise ValueError('consumer executable mapping not unique')
    base=int(rows[0].split('-')[0],16)
    sites=fixture['consumer_sites'] if fixture else {k:base+v for k,v in SITES.items()}
    if set(sites)!=set(SITES) or len(set(sites.values()))!=3:raise ValueError('consumer sites invalid')
    def proof(pc):return checked_image_site(pid,maps(),suffix,pc,digest,read)
    proofs={k:proof(v) for k,v in sites.items()};hits=[];hooks=[];counts={k:0 for k in sites}
    completion=endpoint.get('dispatch_completion',False);selected={};active=None;return_hook=None;completed=[]
    class Site(gdb.Breakpoint):
        def __init__(self,label,address):
            self.label=label;super().__init__('*'+hex(address),type=gdb.BP_HARDWARE_BREAKPOINT,internal=True)
        def stop(self):hits.append(self.label);return True
    try:
        for label,address in sites.items():hooks.append(Site(label,address))
        emit('SELECTED_ARMED',dict(consumer=True,lifetime=expected,endpoint=endpoint,proofs=proofs,sites=sites,monotonic=time.monotonic(),maximum=4,active=3,dispatch_completion=completion))
        action='continue'
        while time.monotonic()<deadline:
            gdb.execute(action);action='continue'
            if process_lifetime(pid)!=expected:raise ValueError('consumer live birth changed')
            regs,errors=sample_registers(gdb.parse_and_eval)
            if hits:
                label=hits.pop(0)
                if errors or regs['rip']!=sites[label] or proof(regs['rip'])!=proofs[label]:raise ValueError('consumer site proof changed')
                thread=list(gdb.selected_thread().ptid)
                if label=='caller':
                    if not active or thread!=active['thread'] or regs['rsp']!=active['entry_sp']+8:raise ValueError('dispatch caller hit does not match selected invocation')
                    extra={k:int(gdb.parse_and_eval('$'+k)) for k in ('rbx','r12','r13','r14','r15')}
                    if any((regs if k=='rbp' else extra)[k]!=v for k,v in active['callee_saved'].items()):raise ValueError('dispatch return callee-saved registers changed')
                    if proof(regs['rip'])!=active['caller_proof']:raise ValueError('dispatch return caller image changed')
                    if int.from_bytes(bounded_read(read,maps(),active['entry_sp'],8),'little')!=active['caller']:raise ValueError('dispatch saved return changed')
                    row=dict(active,lifetime=expected,monotonic=time.monotonic(),registers=regs,event_bytes_after=bounded_read(read,maps(),active['event'],48 if fixture else 128).hex(),scope='actual same-invocation caller continuation after void method and its tail call; no downstream handling inferred')
                    emit('DISPATCH_RETURN',row);completed.append(row);selected.pop(thread[1],None);active=None;return_hook.delete();return_hook=None
                    continue
                counts[label]+=1
                arguments={}
                for name in ('rdi','rsi'):
                    try:arguments[name]=bounded_read(read,maps(),regs[name],128).hex()
                    except Exception as ex:arguments[name]=dict(unreadable=str(ex))
                emit('HID_SITE',dict(site=label,lifetime=expected,proof=proofs[label],registers=regs,arguments=arguments,thread=thread,monotonic=time.monotonic(),counts=counts.copy()))
                if completion and label=='service':
                    packet=dispatch_packet(read,maps(),regs['rdx'],endpoint,fixture)
                    if packet:selected[thread[1]]=packet;emit('DISPATCH_PACKET',dict(packet,lifetime=expected,thread=thread,monotonic=time.monotonic()))
                    else:selected.pop(thread[1],None);emit('DISPATCH_REJECTED',dict(edge='service bytes do not match this balanced transport',thread=thread))
                if completion and label=='dispatch':
                    packet=selected.get(thread[1])
                    if packet is None:emit('DISPATCH_REJECTED',dict(edge='dispatch has no selected transport packet',thread=thread));continue
                    if active:raise ValueError('overlapping selected dispatch exceeds one caller-site bound')
                    if packet['state']!=len(completed)+1:raise ValueError('dispatch down/up order changed')
                    extra={k:int(gdb.parse_and_eval('$'+k)) for k in ('rbx','r12','r13','r14','r15')}
                    active=dispatch_entry_profile(pid,read,maps(),base,regs,extra,packet,fixture);active.update(thread=thread,lifetime=expected,monotonic=time.monotonic())
                    sites['caller']=active['caller'];proofs['caller']=active['caller_proof'];return_hook=Site('caller',active['caller']);hooks.append(return_hook)
                    emit('DISPATCH_CALL',active)
                continue
            signo=int(gdb.parse_and_eval('$_siginfo.si_signo'));code=int(gdb.parse_and_eval('$_siginfo.si_code'))
            emit('SELECTED_SIGNAL',dict(signo=signo,code=code,monotonic=time.monotonic()))
            if signo in (11,7):raise ValueError('consumer attached fault')
            if signo==19:
                emit('RAW_SAMPLE_COMPLETE',dict(attach_coverage=True,consumer=True,counts=counts,dispatch=counts['dispatch']>0));return
            if signo==5 and code>0:raise ValueError('consumer unowned hardware trap')
            if signo==5:action='signal SIGTRAP'
        raise TimeoutError('consumer deadline')
    finally:
        for hook in hooks:
            if hook.is_valid():hook.delete()


def passive_input_tasks(expected):
    """Read-only all-task tracer census; no stop, resume or debugger attachment."""
    if process_lifetime(expected['pid'])!=expected:raise RuntimeError('passive input lifetime changed')
    tasks=[]
    for task in (Path('/proc')/str(expected['pid'])/'task').iterdir():
        status=(task/'status').read_text()
        tracer=next(l.split()[1] for l in status.splitlines() if l.startswith('TracerPid:'))
        if tracer!='0':raise RuntimeError('passive input task is traced')
        tasks.append(dict(tid=int(task.name),tracer=tracer))
    if not tasks or process_lifetime(expected['pid'])!=expected:raise RuntimeError('passive input census birth changed')
    return tasks


def completed_whole_input(evidence,consumer,expected,fixture=None):
    """Existing event, transport receipt and authenticated consumer hit, one click."""
    import re
    control=consumer.get('input_complete')
    if not control or not Path(control).exists():return None
    try:event=json.loads(Path(control).read_text())
    except json.JSONDecodeError:return None
    if not event.get('balanced') or any(event.get(k)!=1 for k in ('move','down','up')):return None
    if event['geometry']['viewer']!=consumer['qt_peer']['viewer']:raise ValueError('whole input completion viewer mismatch')
    raw=Path(evidence)/'raw.stdout'
    hits=[json.loads(l.split(' ',1)[1]) for l in raw.read_text(errors='replace').splitlines(keepends=True) if l.endswith('\n') and l.startswith('HID_SITE ')]
    digest=fixture['sha256'] if fixture else HID_SHA
    dispatch=[h for h in hits if h.get('site')=='dispatch' and h.get('lifetime')==expected and h.get('proof',{}).get('sha256')==digest]
    if not dispatch:return None
    returns=[]
    if consumer.get('dispatch_completion'):
        returns=[json.loads(l.split(' ',1)[1]) for l in raw.read_text(errors='replace').splitlines(keepends=True) if l.endswith('\n') and l.startswith('DISPATCH_RETURN ')]
        if len(returns)!=2 or [(r['packet']['sequence'],r['packet']['state']) for r in returns]!=[(1,1),(2,2)]:return None
        if any(r['lifetime']!=expected or r['return_abi']!='void' or r['result_status'] is not None for r in returns):raise ValueError('dispatch completion lifetime/ABI mismatch')
    transport=consumer['input_transport'];log=Path(transport['log']);before=transport['before'];st=log.stat()
    if (st.st_dev,st.st_ino)!=(before['device'],before['inode']) or st.st_size<before['offset']:raise ValueError('whole input transport log changed')
    with log.open('rb') as stream:stream.seek(before['offset']);text=stream.read().decode(errors='replace')
    delivered=[]
    for line in text.splitlines():
        if fixture and line.startswith('NATIVE_PACKET '):
            fields=dict(re.findall(r'(\w+)=([^ ]+)',line))
            if fields.get('type')=='1' and fields.get('state')=='2':delivered.append(line)
        elif not fixture and line.startswith('Indigo input provenance: '):
            fields=dict(re.findall(r'(\w+)=([^ ]+)',line))
            if (fields.get('host_pid')==consumer['registration']['host_pid'] and fields.get('destination_port')==str(consumer['port']) and
                fields.get('type')=='1' and fields.get('state')=='2' and fields.get('send_result')=='0'):delivered.append(line)
    if not delivered:return None
    return dict(event=event,dispatch=dispatch[0],dispatch_returns=returns,up_transport=delivered[-1],monotonic=time.monotonic(),
                scope='balanced click, real up transport and actual selected down/up caller continuations; void method has no status and downstream handling is unmeasured' if consumer.get('dispatch_completion') else 'balanced owned Qt click, real up transport receipt and authenticated dispatch hit; no dispatch return inferred')

def measure_input_readiness(path,deadline):
    """Observe readiness after main, or passively without any startup intervention.

    Uses the existing absolute window, with no receive sample or startup-log gate.
    This refusal path never feeds an unidentified endpoint.
    """
    request=json.loads(Path(path).read_text());expected=request['lifetime']
    directory=Path(request['evidence']).parent
    passive=request.get('passive_startup',False);main=None;selection_proof=None
    if not passive:
        raw=(Path(request['evidence'])/'raw.stdout').read_text()
        hits=[json.loads(l.split(' ',1)[1]) for l in raw.splitlines() if l.startswith('ORIGINAL_ENTRY_HIT ')]
        if len(hits)!=1 or hits[0]['lifetime']!=expected:raise RuntimeError('authenticated same-process main absent')
        main=hits[0]
    if process_lifetime(expected['pid'])!=expected:raise RuntimeError('input original birth changed')
    image=request.get('synthetic_image')
    suffix,digest=validate_synthetic_image(image) if image else ('/RuntimeRoot/usr/libexec/backboardd',BACKBOARDD_SHA)
    if passive:
        selection_proof=startup_census_gate(request['startup_context'],request['attempt'],expected,suffix,digest)
        passive_input_tasks(expected)
    present_image(expected,suffix,digest)
    token=None if passive else os.pidfd_open(expected['pid']);started=time.monotonic();samples=[]
    log=Path(request['input_log']);before=request['input_log_before']
    try:
        if not passive:signal.pidfd_send_signal(token,signal.SIGCONT)
        while time.monotonic()<deadline-request['reserve']:
            try:
                if process_lifetime(expected['pid'])!=expected:raise RuntimeError('input original lifetime changed')
            except (OSError,RuntimeError) as ex:
                if not request.get('whole_startup'):raise
                snapshot={}
                for name in ('stat','status','cmdline'):
                    try:snapshot[name]=(Path('/proc',str(expected['pid']))/name).read_bytes().hex()
                    except OSError as err:snapshot[name]=dict(unavailable=str(err))
                result=dict(ready=False,outcome='original process exited or identity guard refused',error=str(ex),lifetime=expected,current_proc=snapshot,finished=time.monotonic(),deadline=deadline,pointer_generated=False,consumer_hit=False)
                (directory/'startup-terminal.json').write_text(json.dumps(result));return result
            stat=log.stat()
            if (stat.st_dev,stat.st_ino)!=(before['device'],before['inode']) or stat.st_size<before['offset']:
                raise RuntimeError('input log rotated or truncated')
            with log.open('rb') as stream:stream.seek(before['offset']);fresh=stream.read()
            maps=Path('/proc',str(expected['pid']),'maps').read_text()
            selection=consumer_input_selection(maps,fresh.decode(errors='replace'),expected['nspid'][-1],suffix if image else '/SimulatorHID.framework/SimulatorHID')
            sample=dict(monotonic=time.monotonic(),selection=selection)
            if passive:sample['untraced_tasks']=passive_input_tasks(expected)
            samples.append(sample)
            (directory/'input-readiness-maps.txt').write_text(maps)
            (directory/'input-readiness-log.raw').write_bytes(fresh)
            with (directory/'input-readiness-samples.jsonl').open('a') as out:out.write(json.dumps(sample)+'\n')
            checkpoint=request.get('old_checkpoint')
            if checkpoint is not None and time.monotonic()>=checkpoint and not (directory/'old-240-checkpoint.json').exists():
                (directory/'old-240-checkpoint.json').write_text(json.dumps(dict(planned=checkpoint,observed=time.monotonic(),lifetime=expected,sample=sample,deadline=deadline,continued_same_original=True)))
            if request.get('current_operation'):
                return dict(ready=False,operation_capture_requested=True,lifetime=expected,passive_selection=selection_proof,started=started,finished=time.monotonic(),final=sample,deadline=deadline)
            if not selection['missing']:
                endpoint=authenticate_input_endpoint(expected,request,fresh.decode(errors='replace'))
                return dict(ready=True,endpoint=endpoint,lifetime=expected,main=main,passive_selection=selection_proof,started=started,finished=time.monotonic(),sample_count=len(samples),final=sample,deadline=deadline)
            time.sleep(min(1,max(0,deadline-request['reserve']-time.monotonic())))
        if not samples:raise TimeoutError('no input readiness sample within absolute deadline')
        present_image(expected,suffix,digest)
        return dict(ready=False,started=started,finished=time.monotonic(),deadline=deadline,lifetime=expected,
                    main=main,passive_selection=selection_proof,sample_count=len(samples),final=samples[-1],pointer_generated=False,
                    consumer_hit=False,acceptance=[False]*4,
                    result='input withheld because actual input prerequisites are missing; no pending-wait failure inferred')
    finally:
        if token is not None:os.close(token)

def service_startup_request(path, deadline):
    request=json.loads(Path(path).read_text())
    cursor=MarkerCursor(request['log'],request['attempt'])
    try:
        cursor.offset=request['offset'];cursor.prefix=bytes.fromhex(request['prefix_hex'])
        if (cursor.stat.st_dev,cursor.stat.st_ino)!=(request['device'],request['inode']):
            raise RuntimeError('startup log replaced')
        def capture(display_matched,raw):
            # Same durable PC-first path and supervising Python parent; no new window.
            result=post_marker_snapshot(cursor,request['attempt'],request['lifetime'],
                '/RuntimeRoot/usr/libexec/backboardd',BACKBOARDD_SHA,
                deadline=min(deadline,time.monotonic()+20),clock=request['clock'],
                evidence=str(Path(request['evidence']).parent/'current-operation'),
                reserve=request['reserve'],startup_context=request['startup_context'])
            return dict(display_matched=display_matched,trigger='fresh-main-display' if display_matched else 'deadline-observation-gap',sample=result,
                        scope='sampled current operation; no call-return or failed backend established')
        return observe_service_startup(cursor,request['lifetime'],deadline,request['reserve'],capture=capture)
    finally:cursor.close()


def startup_census_gate(context,attempt,expected,suffix,digest):
    """Distinct registered current-attempt census authority, never a marker waiver."""
    from observe_display_hid_parent import registration_guard
    if 'registration_launch' in context:
        # Early mapping authority is launch/reservation, not registration success.
        launch=context['registration_launch']
        reservation=Path(launch['reservation'])
        if reservation.parent.name!=attempt or hashlib.sha256(reservation.read_bytes()).hexdigest()!=launch['reservation_sha256']:
            raise RuntimeError('startup launch reservation mismatch')
        if launch['command'].count('register-parent')!=1:
            raise RuntimeError('startup registration launch command mismatch')
        gate=dict(completed_monotonic=launch['monotonic'],phase='registration-in-flight',launch=launch)
    else:gate=registration_guard(context['registration_gate'],attempt)
    baseline=context['baseline']
    if baseline['attempt']!=attempt or baseline['originals'] or baseline['prefix']!=context['prefix']:
        raise RuntimeError('startup baseline/attempt mismatch')
    if context['prefix']!='/mnt/DATA/xsim-linux-cache/display-hid-aux-r1-prefix':
        raise RuntimeError('startup wrong owned prefix')
    if baseline.get('observer_namespace',baseline['namespace'])!=os.readlink('/proc/self/ns/pid') or expected['namespace']!=baseline['namespace']:
        raise RuntimeError('startup wrong owned namespace')
    host=baseline['owner_host']
    if process_lifetime(host['pid'])!=host or host['namespace']!=baseline['namespace']:
        raise RuntimeError('startup retained owner host mismatch')
    if not suffix.startswith('/mnt/DATA/') and (host['pid']!=6831 or host['birth']!='3894019'):
        raise RuntimeError('startup wrong retained original host')
    if not baseline['monotonic']<=gate['completed_monotonic']<=context['census_monotonic']<=time.monotonic():
        raise RuntimeError('startup pre-registration or stale census')
    if int(expected['birth'])<=baseline['birth_floor']:
        raise RuntimeError('startup stale process birth')
    if process_lifetime(expected['pid'])!=expected:
        raise RuntimeError('startup census lifetime changed')
    argv=bytes.fromhex(expected['argv']).rstrip(b'\0 ').split(b'\0')
    permitted=b'/Volumes/SystemRoot/mnt/DATA/xsim-linux-cache/display-hid-aux-r1-overlay/usr/libexec/backboardd'
    if context.get('catalogue_original'):
        if (suffix,digest)!=UI_IMAGES['SpringBoard']:raise RuntimeError('catalogue original image identity differs')
        permitted=b'/Volumes/SystemRoot/mnt/DATA/xsim-linux-cache/display-hid-aux-r1-overlay/System/Library/CoreServices/SpringBoard.app/SpringBoard'
        job=context['catalogue_job']
        if job['path']!='/mnt/DATA/xsim-linux-cache/display-hid-aux-r1/configuration/jobs/com.apple.lsd.plist' or hashlib.sha256(Path(job['path']).read_bytes()).hexdigest()!=job['sha256']:raise RuntimeError('catalogue staged job identity differs')
        if job['source_sha256']!='5fdb86a88d0b65fa614a9ea8521810bdae86581fb2eaa0305796fd8376d30205':raise RuntimeError('catalogue original job source differs')
    if not argv or (not suffix.startswith('/mnt/DATA/') and argv[-1]!=permitted):
        raise RuntimeError('startup wrong command')
    if suffix.startswith('/mnt/DATA/') and argv[0]!=suffix.encode():
        raise RuntimeError('startup wrong synthetic command')
    proof=present_image(expected,suffix,digest)
    return dict(mode='startup-census',attempt=attempt,registration=gate,context=context,
                lifetime=expected,image=proof,authenticated_monotonic=time.monotonic(),
                attribution_limit='Current image mapping proves neither Apple PC execution nor main/startup or historical log writer.')

def clock_identity():
    return dict(boot=Path('/proc/sys/kernel/random/boot_id').read_text().strip(),
                time_namespace=os.readlink('/proc/self/ns/time'),
                offsets=Path('/proc/self/timens_offsets').read_text().split())


SNAPSHOT_REGISTERS = ('rip','rsp','rbp','rax','orig_rax','rdi','rsi','rdx','r10','r8','r9','rcx','r11','eflags')

def sample_registers(evaluate):
    values={};errors={}
    for name in SNAPSHOT_REGISTERS:
        try:values[name]=int(evaluate('$'+name))
        except Exception as ex:values[name]=None;errors[name]=str(ex)
    return values,errors

def bounded_read(read,maps,address,size):
    if not isinstance(address,int) or address<=0 or size<0 or size>4096 or address+size>2**64:
        raise ValueError('invalid bounded extent')
    if not any('r' in row.split()[1] and int(row.split('-')[0],16)<=address and
               address+size<=int(row.split('-')[1].split()[0],16) for row in maps.splitlines()):
        raise ValueError('extent outside readable mapping')
    data=bytes(read(address,size))
    if len(data)!=size:raise ValueError('short bounded read')
    return data

def recvmsg_metadata(regs,read,maps,pid):
    import struct
    if regs.get('orig_rax')!=47:return dict(decoded=False,reason='actual orig_rax is not recvmsg (47)')
    result=dict(decoded=True,scope='point-in-time header capacity, not received data or credentials')
    try:
        fd=regs['rdi'] & 0xffffffff;fd=fd-2**32 if fd>=2**31 else fd
        flags=regs['rdx'] & 0xffffffff;flags=flags-2**32 if flags>=2**31 else flags
        result.update(fd=fd,flags=flags,msghdr_address=regs['rsi'])
        header=bounded_read(read,maps,regs['rsi'],56)
        name,namelen,iov,count,control,capacity,msgflags=struct.unpack('<QI4xQQQQi4x',header)
        result.update(name=name,namelen=namelen,iov=iov,iovlen=count,control=control,control_capacity=capacity,msg_flags=msgflags)
        if count>16:raise ValueError('iov count exceeds 16')
        cells=bounded_read(read,maps,iov,count*16) if count else b''
        result['iovecs']=[dict(base=a,length=b) for a,b in struct.iter_unpack('<QQ',cells)]
        # No payload or ancillary contents: entry capacity supplies no received cmsg.
        if capacity and control:result['control_extent_readable']=any('r' in r.split()[1] and int(r.split('-')[0],16)<=control and control+min(capacity,16)<=int(r.split('-')[1].split()[0],16) for r in maps.splitlines())
    except Exception as ex:result['metadata_error']=str(ex)
    if 'fd' in result:
        root=Path('/proc')/str(pid)
        try:
            result['fd_identity']=os.readlink(root/'fd'/str(result['fd']))
            with (root/'fdinfo'/str(result['fd'])).open() as stream:result['fdinfo']=stream.read(4097)
            if len(result['fdinfo'])>4096:raise ValueError('fdinfo exceeds bound')
        except Exception as ex:result['fd_error']=str(ex)
    return result


def validate_dyld_candidate(raw,module,data):
    """Authenticate captured code/stack consistency, never claim an unwind."""
    import struct
    from xsim.macho import MachO
    pinned='d4d4ccae837448409615f226290497e8d3ce98f3e64591df07fea67afe1e7f5f'
    if module['sha256']!=pinned or hashlib.sha256(data).hexdigest()!=pinned:
        raise ValueError('host dyld pin mismatch')
    image=MachO(data);offset=module['file_offset']
    segment=next(s for s in image.segments if s.file_offset<=offset<s.file_offset+s.file_size)
    vm=segment.address+offset-segment.file_offset;slide=raw['registers']['rip']-vm
    if vm!=image.symbols['_linux_syscall']+9:raise ValueError('not linux_syscall+9')
    if bytes.fromhex(raw['rip_bytes'])!=data[offset:offset+32]:raise ValueError('stale PC bytes')
    stack=bytes.fromhex(raw['rsp_bytes']);caller=struct.unpack_from('<Q',stack)[0]
    if caller!=raw['stack_candidate']['address']:raise ValueError('stale stack candidate')
    callvm=caller-slide;calloff=image.file_offset(callvm-5)
    code=bytes.fromhex(raw['stack_candidate']['call_bytes'])
    if code!=data[calloff:calloff+21]:raise ValueError('candidate code mismatch')
    if code[0]!=0xe8 or callvm+struct.unpack_from('<i',code,1)[0]!=image.symbols['_linux_syscall']:
        raise ValueError('candidate is not direct call to linux_syscall')
    rbp=raw['registers']['rbp'];rsp=raw['registers']['rsp']
    return dict(preferred_vm=vm,slide=slide,return_vm=callvm,call_file_offset=calloff,
                caller_symbol=max((v,k) for k,v in image.symbols.items() if v<=callvm)[1],
                stack_number_low32=struct.unpack_from('<I',stack,8)[0],frame_delta=rbp-rsp,
                frame_bytes=raw.get('rbp_bytes'),
                scope='authenticated current code and stack-consistent candidate; current caller/unwind unproved')


HOST_DYLD_SHA='d4d4ccae837448409615f226290497e8d3ce98f3e64591df07fea67afe1e7f5f'
HOST_RECEIVE_SITES={'call':0x105087,'entry':0xea749,'return':0x10508c}

HOST_BRANCH_SITES={'branch':0x105095,'fallthrough':0x10509b,'target':0x1050a8}
HOST_CONSUMER_SITES=dict(length_branch=0x1050ad,length_short=0x1057b6,length_ok=0x1050b3,consumer=0x1050c6,consumed=0x1050cc,unequal=0x1057b1,equal=0x1050d2,epilogue=0x1057be,ret=0x1057ca)


HOST_RPC_SITES=dict(rpc_id=0x10f5af,rpc_length=0x10f65b,rpc_output=0x10f717,rpc_result=0x10f72b,rpc_epilogue=0x10f731,rpc_ret=0x10f75f)

class ReceiveCaller:
    """One task_self RPC frame derived from the executed receive hook return."""
    def __init__(self,regs,thread,lifetime,sites,read):
        import struct
        self.rbp=regs['rbp'];self.rsp=regs['rsp'];self.thread=thread;self.life=lifetime;self.sites=sites
        if self.rsp!=self.rbp-0x150:raise ValueError('RPC frame ABI mismatch')
        self.frame=bytes(read(self.rbp,16));self.parent,self.pc=struct.unpack('<QQ',self.frame)
        self.output=struct.unpack('<Q',bytes(read(self.rbp-0x30,8)))[0]
        sites['rpc_caller']=self.pc;self.last='saved_caller';self.result=None
    def hit(self,phase,regs,thread,lifetime,read):
        if lifetime!=self.life or thread!=self.thread:raise ValueError('RPC lifetime/thread mismatch')
        if regs['rip']!=self.sites[phase]:raise ValueError('RPC site mismatch')
        if bytes(read(self.rbp,16))!=self.frame:raise ValueError('RPC saved frame changed')
        restored=phase in ('rpc_ret','rpc_caller')
        if regs['rbp']!=(self.parent if restored else self.rbp) or regs['rsp']!=(self.rbp+(16 if phase=='rpc_caller' else 8) if restored else self.rsp):
            raise ValueError('RPC frame mismatch')
        required=dict(rpc_id='saved_caller',rpc_length='rpc_id',rpc_output='rpc_length',rpc_result='rpc_output',rpc_ret='rpc_epilogue',rpc_caller='rpc_ret')
        if phase in required and self.last!=required[phase]:raise ValueError('RPC order mismatch')
        row=dict(phase=phase,registers=regs,thread=thread,lifetime=lifetime,saved_frame_hex=self.frame.hex(),
                 saved_caller=self.pc,output_address=self.output,monotonic=time.monotonic())
        if not restored:
            row['reply_hex']=bytes(read(self.rbp-0x70,12)).hex()
            row['receive_result_hex']=bytes(read(self.rbp-0x118,8)).hex()
            row['status_cell_hex']=bytes(read(self.rbp-0x24,4)).hex()
        if phase in ('rpc_result','rpc_epilogue','rpc_ret','rpc_caller') and self.output:
            row['output_hex']=bytes(read(self.output,4)).hex()
        if phase=='rpc_ret':self.result=regs['rax']
        if phase=='rpc_caller' and regs['rax']!=self.result:raise ValueError('RPC caller result changed')
        self.last=phase
        return row

def selected_header(regs,read,maps):
    """Linux x86_64 msghdr/iovec ABI; raw bytes, four iovecs maximum."""
    import struct
    row=dict(address=regs.get('rsi'),abi='linux-x86_64-msghdr56-iovec16',iovecs=[])
    try:
        raw=bounded_read(read,maps,row['address'],56);row['raw_hex']=raw.hex()
        name,namelen,iov,count,control,capacity,flags=struct.unpack('<QI4xQQQQi4x',raw)
        row.update(iov=iov,count=count,name=name,namelen=namelen,control=control,control_capacity=capacity,flags=flags)
        if count>4:raise ValueError('iov count exceeds four')
        cells=bounded_read(read,maps,iov,count*16) if count else b''
        row['iov_raw_hex']=cells.hex()
        row['iovecs']=[dict(base=a,capacity=b) for a,b in struct.iter_unpack('<QQ',cells)]
    except Exception as ex:row['unavailable']=str(ex)
    return row

def selected_reply(entry,post,returned,read,maps):
    row=dict(returned=returned,limit=32,chunks=[],scope='bounded raw returned extent; no reply format or semantic decode')
    if returned<0:row['status']='raw-negative';return row
    if entry is None or 'unavailable' in entry or 'unavailable' in post:
        row['status']='metadata-unavailable';return row
    if any(entry.get(k)!=post.get(k) for k in ('address','iov','count')) or entry['iovecs']!=post['iovecs']:
        row['status']='changed-pointers-counts-or-capacities';return row
    capacity=sum(v['capacity'] for v in entry['iovecs'])
    row['capacity']=capacity
    if returned>capacity:row['status']='returned-exceeds-capacity';return row
    left=min(returned,32)
    try:
        for vector in entry['iovecs']:
            n=min(left,vector['capacity'])
            if n:row['chunks'].append(dict(address=vector['base'],size=n,raw_hex=bounded_read(read,maps,vector['base'],n).hex()))
            left-=n
            if not left:break
        row.update(status='bounded' if returned>=32 else 'short',retained=min(returned,32),truncated=returned>32)
    except Exception as ex:row.update(status='unavailable',error=str(ex))
    return row


def selected_operand(regs,entry,post,returned,read,maps):
    """Join saved msghdr to first iovec, then four-byte compare operand only."""
    import struct
    row=dict(width=4,limit=4,scope='raw cmpl operand; no protocol enum decode')
    try:
        raw=bounded_read(read,maps,regs['rbp']-24,8)
        message=struct.unpack('<Q',raw)[0];row.update(saved_message_hex=raw.hex(),message=message)
        if not entry or not post or 'unavailable' in entry or 'unavailable' in post:raise ValueError('metadata unavailable')
        if message!=entry['address'] or message!=post['address']:raise ValueError('saved message pointer mismatch')
        now=selected_header(dict(rsi=message),read,maps);row['current_msghdr']=now
        if 'unavailable' in now:raise ValueError('current metadata unavailable')
        if any(entry[k]!=post[k] or post[k]!=now[k] for k in ('address','iov','count','iovecs')):raise ValueError('changed pointers counts capacities')
        if not entry['iovecs']:raise ValueError('no iovec')
        base=entry['iovecs'][0]['base'];row['address']=base
        if regs['rax']!=base:raise ValueError('actual RAX does not match first iovec base')
        if returned is None or returned<4 or any(h['iovecs'][0]['capacity']<4 for h in (entry,post,now)):raise ValueError('operand outside returned extent or capacities')
        if returned>sum(v['capacity'] for v in entry['iovecs']):raise ValueError('returned exceeds capacity')
        row.update(raw_hex=bounded_read(read,maps,base,4).hex(),status='matched')
    except Exception as ex:row.update(status='boundary',reason=str(ex))
    return row


def attach_continuation(regs,read,maps,prove,sites,stub):
    """Bounded cells and authenticated direct continuation; never CALL ownership."""
    import struct
    result=dict(entry_observed=False,duration='unknown',observed_call=False,
                relation='unavailable',cells={})
    def cell(name,address,size):
        item=dict(address=address,size=size);result['cells'][name]=item
        try:
            raw=bounded_read(read,maps,address,size)
            if bounded_read(read,maps,address,size)!=raw:raise ValueError('changed cell')
            item['raw_hex']=raw.hex()
            item['mapping']=next(r for r in maps.splitlines() if 'r' in r.split()[1] and
                int(r.split('-')[0],16)<=address and address+size<=int(r.split('-')[1].split()[0],16))
            return raw
        except Exception as ex:item['unavailable']=str(ex)
    stack=cell('rsp',regs.get('rsp'),8)
    frame=cell('rbp',regs.get('rbp'),16)
    if frame:
        result['saved_rbp'],result['saved_pc']=struct.unpack('<QQ',frame)
        try:result['saved_pc_proof']=prove(result['saved_pc'])
        except Exception as ex:result['saved_pc_unavailable']=str(ex)
    try:
        pc=regs['rip'];result['pc_bytes']=bounded_read(read,maps,pc,16).hex()
        result['pc_mapping']=next(r for r in maps.splitlines() if int(r.split('-')[0],16)<=pc<int(r.split('-')[1].split()[0],16))
        result['pc_proof']=prove(pc)
        if pc!=stub+9:raise ValueError('PC is not authenticated syscall-stub ret')
        if not stack:raise ValueError('stack continuation unavailable')
        continuation=struct.unpack('<Q',stack)[0];result['continuation']=continuation
        result['continuation_proof']=prove(continuation-5)
        code=bounded_read(read,maps,continuation-5,21)
        result['continuation_bytes']=code.hex()
        if code[0]!=0xe8 or continuation+struct.unpack_from('<i',code,1)[0]!=stub:
            raise ValueError('continuation is not direct CALL to pinned stub')
        if bounded_read(read,maps,regs['rsp'],8)!=stack:raise ValueError('changed continuation cell')
        result.update(relation='selected' if continuation==sites['return'] else 'unrelated',
                      scope='authenticated direct continuation at stub ret; entry, completion and CALL ownership unknown')
    except Exception as ex:result['unavailable']=str(ex)
    return result



HOST_OPENAT_SITES=dict(continuation=0xf3d28,stored=0xf3d2e,branch=0xf3d35,negative=0xf3d3b,positive=0xf3d4c,epilogue=0xf3d7f,ret=0xf3d8e,caller=0xf3a88,wrapper_ret=0xf3a8d)

def stable_pathname(address,read,maps,cap=256):
    """Raw NUL extent only, no decoding or path resolution assumption."""
    row=dict(address=address,cap=cap,status='unavailable')
    try:
        raw=b''
        for i in range(cap):
            value=bounded_read(read,maps,address+i,1);raw+=value
            if value==b'\0':break
        row['raw_hex']=raw.hex()
        if bounded_read(read,maps,address,len(raw))!=raw:raise ValueError('pathname changed')
        row['status']='nul-terminated' if raw.endswith(b'\0') else 'truncated'
    except Exception as ex:row['error']=str(ex)
    return row

def descriptor_object(pid,number,expected):
    row=dict(raw_return=number,namespace='same target /proc fd table',status='unavailable')
    if number<0:row['status']='raw-negative';return row
    try:
        if number>0x7fffffff:raise ValueError('return outside descriptor bounds')
        if process_lifetime(pid)!=expected:raise ValueError('descriptor birth changed')
        path=Path('/proc',str(pid),'fd',str(number))
        def sample():
            st=path.stat()
            return dict(link=os.readlink(path),device=st.st_dev,inode=st.st_ino,mode=st.st_mode,rdev=st.st_rdev,
                        fdinfo=Path('/proc',str(pid),'fdinfo',str(number)).read_text())
        first=sample()
        if sample()!=first:raise ValueError('descriptor object changed')
        if process_lifetime(pid)!=expected:raise ValueError('descriptor birth changed')
        row.update(status='stable',object=first,lifetime=expected)
    except Exception as ex:row['error']=str(ex)
    return row

def openat_coverage(deadline,expected,regs,thread,attach,sites,prove,read,emit):
    """Separate hardware continuation route. No historical CALL/entry ownership."""
    import gdb,struct
    pid=gdb.selected_inferior().pid;hooks=[];hits=[]
    maps=lambda:Path('/proc',str(pid),'maps').read_text()
    def stable(a,n):
        first=bounded_read(read,maps(),a,n)
        if bounded_read(read,maps(),a,n)!=first:raise ValueError('openat changed cells')
        return first
    frame=stable(regs['rbp'],16);saved_rbp,saved_pc=struct.unpack('<QQ',frame)
    if attach.get('continuation')!=sites['continuation'] or attach.get('relation')=='unavailable':
        emit('OPENAT_REFUSAL',dict(reason='actual attach is not openat continuation',attach=attach))
        raise ValueError('actual attach is not openat continuation; no forced R33 frame')
    if saved_pc!=sites['caller'] or regs['rsp']+8!=regs['rbp']-0x1050:
        raise ValueError('openat saved caller/frame mismatch')
    if regs['rsi']!=regs['rbp']-0x1010:raise ValueError('openat pathname operand mismatch')
    proofs={k:prove(v) for k,v in sites.items()}
    expected_code={'continuation':'8985ccefffff','stored':'83bdccefffff00','branch':'0f8d11000000',
        'negative':'8bbdccefffff','positive':'486385ccefffff','epilogue':'488b85b8efffff4881c4501000005dc3',
        'ret':'c3','caller':'4883c4105dc3','wrapper_ret':'c3'}
    for k,hexcode in expected_code.items():
        if stable(sites[k],len(bytes.fromhex(hexcode))).hex()!=hexcode:raise ValueError('openat ABI mismatch '+k)
    path=stable_pathname(regs['rsi'],read,maps());emit('OPENAT_PATHNAME',path)
    if path['status']!='nul-terminated':raise ValueError('openat pathname '+path['status'])
    class Site(gdb.Breakpoint):
        def __init__(self,k):
            super().__init__('*'+hex(sites[k]),type=gdb.BP_HARDWARE_BREAKPOINT,internal=True);self.phase=k
        def stop(self):hits.append(self.phase);return True
    def arm(keys):
        for h in hooks:
            if h.is_valid():h.delete()
        hooks.clear()
        if len(keys)>4:raise ValueError('openat hardware budget')
        hooks.extend(Site(k) for k in keys)
        emit('OPENAT_ARMED',dict(sites=keys,thread=thread,monotonic=time.monotonic(),deadline=deadline))
    phase='continuation';raw_return=None;ret_rax=None;outer=None;outer_cells=None;return_slot=None
    try:
        arm([phase]);action='continue'
        while time.monotonic()<deadline:
            hits.clear();gdb.execute(action);action='continue'
            if not hits:
                signo=int(gdb.parse_and_eval('$_siginfo.si_signo'));code=int(gdb.parse_and_eval('$_siginfo.si_code'))
                emit('OPENAT_SIGNAL',dict(signo=signo,code=code))
                if signo==5 and code>0:raise ValueError('openat unowned hardware trap')
                if signo in (11,7):raise ValueError('openat attached fault')
                if signo==5:action='signal SIGTRAP'
                continue
            now,errors=sample_registers(gdb.parse_and_eval);phase=hits[0]
            if len(hits)!=1 or errors:raise ValueError('openat ambiguous hit/register error')
            if process_lifetime(pid)!=expected or list(gdb.selected_thread().ptid)!=thread:raise ValueError('openat birth/ptid mismatch')
            if stable(regs['rbp'],16)!=frame:raise ValueError('openat frame cells changed')
            for k in proofs:
                if prove(sites[k])!=proofs[k]:raise ValueError('openat mapped image changed '+k)
            if outer_cells is not None and stable(saved_rbp,16)!=outer_cells:raise ValueError('wrapper saved cells changed')
            rbp=regs['rbp'];rsp=rbp-0x1050
            if phase=='ret':rbp=saved_rbp;rsp=regs['rbp']+8
            if phase=='caller':rbp=saved_rbp;rsp=regs['rbp']+16
            if phase=='wrapper_ret':rbp=outer[0];rsp=saved_rbp+8
            if phase=='outer':rbp=outer[0];rsp=saved_rbp+16
            if now['rip']!=sites[phase] or now['rbp']!=rbp or now['rsp']!=rsp:raise ValueError('openat actual frame restoration mismatch')
            event=dict(phase=phase,registers=now,thread=thread,lifetime=expected,proof=proofs[phase],frame_hex=frame.hex(),monotonic=time.monotonic(),entry_observed=False,duration='unknown')
            if phase=='continuation':
                raw_return=now['rax'];event['descriptor']=descriptor_object(pid,raw_return,expected)
                if stable_pathname(regs['rsi'],read,maps())!=path:raise ValueError('openat pathname changed after continuation')
                next_sites=['stored']
            elif phase=='stored':
                value=stable(regs['rbp']-0x1034,4);event['stored_hex']=value.hex()
                if int.from_bytes(value,'little')!=raw_return&0xffffffff:raise ValueError('openat executed store mismatch')
                next_sites=['branch']
            elif phase=='branch':next_sites=['negative','positive']
            elif phase in ('negative','positive'):
                event['actual_successor']=phase;next_sites=['epilogue']
            elif phase=='epilogue':
                return_slot=stable(regs['rbp']-0x1048,8);event['return_slot_hex']=return_slot.hex();next_sites=['ret']
            elif phase=='ret':
                if struct.unpack('<Q',stable(now['rsp'],8))[0]!=saved_pc:raise ValueError('openat ret cell mismatch')
                if now['rax']&0xffffffffffffffff!=int.from_bytes(return_slot,'little'):raise ValueError('epilogue reload mismatch')
                ret_rax=now['rax'];next_sites=['caller']
            elif phase=='caller':
                if now['rax']!=ret_rax:raise ValueError('openat caller RAX mismatch')
                outer_cells=stable(saved_rbp,16);outer=struct.unpack('<QQ',outer_cells)
                event['wrapper_saved_cells_hex']=outer_cells.hex()
                sites['outer']=outer[1];proofs['outer']=prove(outer[1]);event['outer_proof']=proofs['outer']
                next_sites=['wrapper_ret']
            elif phase=='wrapper_ret':
                if struct.unpack('<Q',stable(now['rsp'],8))[0]!=outer[1] or now['rax']!=ret_rax:raise ValueError('wrapper ret mismatch')
                next_sites=['outer']
            else:
                if now['rax']!=ret_rax:raise ValueError('outer RAX mismatch')
                event['boundary']='actual outer caller reached; outer object operands unmeasured'
                emit('OPENAT_HIT',event)
                emit('RAW_SAMPLE_COMPLETE',dict(attach_coverage=True,selected_return=False,entry_observed=False,openat_outer_caller=True,outer_object=False))
                return
            emit('OPENAT_HIT',event);arm(next_sites)
        raise ValueError('openat phase deadline '+phase)
    finally:
        for h in hooks:
            if h.is_valid():h.delete()


class SelectedCall:
    """Only an observed call can establish entry ownership; attachment cannot."""
    def __init__(self,lifetime,sites):
        self.lifetime=lifetime;self.sites=sites;self.call=None;self.entry=None;self.last=None;self.frame=None;self.ret_rax=None
    def hit(self,phase,regs,thread,lifetime,read):
        import struct
        if lifetime!=self.lifetime:raise ValueError('selected birth/lifetime changed')
        if any(regs.get(k) is None for k in SNAPSHOT_REGISTERS):raise ValueError('selected register unavailable')
        if regs['rip']!=self.sites[phase]:raise ValueError('selected slide/site mismatch')
        stack={}
        if phase=='call':
            if self.call is not None:raise ValueError('selected call order')
            self.frame=bytes(read(regs['rbp'],16))
            if len(self.frame)!=16:raise ValueError('selected saved frame short')
            self.saved_rbp,self.saved_pc=struct.unpack('<QQ',self.frame)
            self.sites['saved_caller']=self.saved_pc
            self.call=dict(registers=regs,thread=thread)
        else:
            if self.call is None:raise ValueError('selected entry unobserved')
            c=self.call['registers']
            if thread!=self.call['thread']:raise ValueError('selected thread mismatch')
            if bytes(read(c['rbp'],16))!=self.frame:raise ValueError('selected saved frame changed')
            restored=phase in ('ret','saved_caller')
            expected_rbp=self.saved_rbp if restored else c['rbp']
            expected_rsp=c['rbp']+(16 if phase=='saved_caller' else 8) if restored else c['rsp']-(8 if phase=='entry' else 0)
            if regs['rbp']!=expected_rbp or regs['rsp']!=expected_rsp:
                raise ValueError('selected frame ownership mismatch')
            if phase=='entry':
                if self.entry is not None:raise ValueError('selected entry order')
                cell=bytes(read(regs['rsp'],8));decoded=struct.unpack('<Q',cell)[0]
                stack=dict(entry_sp=regs['rsp'],entry_sp_hex=cell.hex(),decoded_return=decoded)
                if decoded!=self.sites['return']:
                    raise ValueError('selected caller stack mismatch')
                self.entry=regs
            elif self.entry is None:raise ValueError('selected return before entry')
            if phase=='return' and self.last!='entry':raise ValueError('selected return order')
            if phase=='branch' and self.last!='return':raise ValueError('selected branch order')
            if phase in ('target','fallthrough') and self.last!='branch':raise ValueError('selected successor order')
        required={'length_branch':'target','length_short':'length_branch','length_ok':'length_branch','consumer':'length_ok','consumed':'consumer','unequal':'consumed','equal':'consumed','ret':'epilogue','saved_caller':'ret'}
        if phase in required and self.last!=required[phase]:raise ValueError('selected consumer order')
        if phase=='epilogue' and self.last not in ('unequal','equal','fallthrough','length_short'):raise ValueError('selected epilogue order')
        if phase=='ret':self.ret_rax=regs['rax']
        if phase=='saved_caller' and regs['rax']!=self.ret_rax:raise ValueError('selected return RAX changed')
        self.last=phase
        return dict(saved_frame_hex=self.frame.hex(),saved_caller=self.saved_pc,saved_rbp=self.saved_rbp,**stack,phase=phase,registers=regs,thread=thread,lifetime=lifetime,
                    monotonic=time.monotonic(),scope='observed hardware site; interval includes debugger stops')

def resolve_original_entry(data,mapping_start,mapping_offset):
    import struct,sys
    sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
    from xsim.macho import MachO
    image=MachO(data)
    slice_offset=data.find(image.data)
    if slice_offset<0 or data.find(image.data,slice_offset+1)>=0:raise ValueError('unique original slice required')
    commands=[(o,n) for k,o,n in image.commands if k==0x80000028]
    if len(commands)!=1 or commands[0][1]!=24:raise ValueError('unique LC_MAIN required for this original')
    offset=struct.unpack_from('<Q',image.data,commands[0][0]+8)[0]
    segment=next(v for v in image.segments if v.file_offset<=offset<v.file_offset+v.file_size)
    vm=segment.address+offset-segment.file_offset
    mapped_offset=mapping_offset-slice_offset
    segment=next(v for v in image.segments if v.file_offset<=mapped_offset<v.file_offset+v.file_size)
    slide=mapping_start-(segment.address+mapped_offset-segment.file_offset)
    return dict(command='LC_MAIN',command_hex=image.data[commands[0][0]:commands[0][0]+24].hex(),entryoff=offset,slice_offset=slice_offset,whole_file_offset=slice_offset+offset,vmaddr=vm,slide=slide,address=slide+vm)


def original_entry_watch(deadline,expected,fixture=None):
    """Authenticated main, then one enclosing window-server invocation and caller."""
    import gdb,struct,sys
    sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
    from xsim.macho import MachO
    from observer_mapped_image import checked_image_site
    pid=gdb.selected_inferior().pid
    read=gdb.selected_inferior().read_memory
    def emit(kind,row):gdb.write(kind+' '+json.dumps(row)+'\n');gdb.flush()
    def maps():return Path('/proc',str(pid),'maps').read_text()
    if process_lifetime(pid)!=expected:raise ValueError('entry birth mismatch')
    suffix=fixture['path'] if fixture else '/RuntimeRoot/usr/libexec/backboardd'
    digest=fixture['sha256'] if fixture else BACKBOARDD_SHA
    rows=[l.split(maxsplit=5) for l in maps().splitlines() if l.endswith(suffix) and 'x' in l.split()[1]]
    if len(rows)!=1:raise ValueError('entry executable mapping not unique')
    row=rows[0];data=Path('/proc',str(pid),'root',row[5].lstrip('/')).read_bytes()
    if hashlib.sha256(data).hexdigest()!=digest:raise ValueError('entry image hash mismatch')
    if fixture:
        address=fixture['sites']['call'];resolution=dict(command='authored ELF site',address=address)
    else:
        resolution=resolve_original_entry(data,int(row[0].split('-')[0],16),int(row[2],16))
        address=resolution['address']
    def proof():return checked_image_site(pid,maps(),suffix,address,digest,read)
    initial=proof();hit=[];operation=None;hooks=[];phase="main";stopped_thread=None
    follow=bool(fixture and fixture.get("operation"))
    sites=(fixture.get("operation_sites") if fixture else dict(entry=resolution["slide"]+0x1000255f3,marker=resolution["slide"]+0x100025d96))
    def site(pc):return checked_image_site(pid,maps(),suffix,pc,digest,read)
    class Entry(gdb.Breakpoint):
        def stop(self):hit.append(True);return True
    hook=Entry('*'+hex(address),type=gdb.BP_HARDWARE_BREAKPOINT,internal=True);hooks.append(hook)
    try:
        emit('SELECTED_ARMED',dict(route='original-entry',resolution=resolution,proof=initial,lifetime=expected,thread=list(gdb.selected_thread().ptid),monotonic=time.monotonic(),active=1,maximum=4,coverage='after this arming only; earlier execution and universal new-thread coverage unknown'))
        action='continue'
        while time.monotonic()<deadline:
            gdb.execute(action);action='continue'
            if not gdb.selected_inferior().pid:raise ValueError('entry process exited')
            if process_lifetime(pid)!=expected:raise ValueError('entry live birth changed')
            regs,errors=sample_registers(gdb.parse_and_eval)
            event=dict(registers=regs,errors=errors,lifetime=expected,thread=list(gdb.selected_thread().ptid),monotonic=time.monotonic())
            if hit:
                hit.clear()
                if operation and regs['rip']==operation['saved_caller']:
                    if errors or event['thread']!=operation['thread'] or regs['rsp']!=operation['registers']['rsp']+8 or site(regs['rip'])!=operation['caller_proof']:raise ValueError('initialization return identity changed')
                    emit('INITIALIZATION_RETURN',dict(event,operation=operation,proof=site(regs['rip']),result_scope='raw RAX; no status ABI inferred'))
                    emit('RAW_SAMPLE_COMPLETE',dict(attach_coverage=True,original_entry=True,initialization_return=True));return
                if errors or regs['rip']!=address or proof()!=initial:raise ValueError('entry hit proof changed')
                if phase=='main':
                    emit('ORIGINAL_ENTRY_HIT',dict(event,proof=proof(),resolution=resolution))
                    if not follow:
                        emit('RAW_SAMPLE_COMPLETE',dict(attach_coverage=True,original_entry=True));return
                    phase='operation-entry';address=sites['entry']
                elif phase=='operation-entry':
                    operation=dict(event,saved_caller=int.from_bytes(read(regs['rsp'],8),'little'),entry_proof=proof(),marker=False)
                    operation['caller_proof']=site(operation['saved_caller'])
                    emit('INITIALIZATION_CALL',operation)
                    phase='marker';address=sites['marker']
                    # Saved caller is armed before resuming the operation.
                    caller_hook=Entry('*'+hex(operation['saved_caller']),type=gdb.BP_HARDWARE_BREAKPOINT,internal=True);hooks.append(caller_hook)
                elif phase=='marker':
                    if event['thread']!=operation['thread']:raise ValueError('initialization marker thread mismatch')
                    operation['marker']=True
                    emit('INITIALIZATION_DISPLAY_CONTINUATION',dict(event,proof=proof()))
                    phase='return';address=operation['saved_caller']
                else:raise ValueError('unexpected initialization phase')
                hook.delete()
                if phase=='return':hook=caller_hook
                else:
                    hook=Entry('*'+hex(address),type=gdb.BP_HARDWARE_BREAKPOINT,internal=True);hooks.append(hook)
                initial=proof()
                continue
            # The saved return may precede the optional diagnostic path.
            signo=int(gdb.parse_and_eval('$_siginfo.si_signo'));code=int(gdb.parse_and_eval('$_siginfo.si_code'))
            emit('SELECTED_SIGNAL',dict(signo=signo,code=code))
            if signo in (19,11,7):
                stopped_thread=gdb.selected_thread()
                if operation:
                    for thread in gdb.selected_inferior().threads():
                        if list(thread.ptid)==operation['thread']:thread.switch();break
                    regs,errors=sample_registers(gdb.parse_and_eval)
                    event.update(registers=regs,errors=errors,thread=list(gdb.selected_thread().ptid))
                    frames=[];fp=regs['rbp']
                    for unused in range(8):
                        try:
                            raw=bytes(read(fp,16));frames.append(dict(rbp=fp,hex=raw.hex()));nxt=int.from_bytes(raw[:8],'little')
                            if nxt<=fp:break
                            fp=nxt
                        except Exception:break
                    emit('INITIALIZATION_PENDING',dict(operation=operation,registers=regs,frames=frames,thread=list(gdb.selected_thread().ptid),monotonic=time.monotonic(),maps=maps(),scope='same invocation has no observed caller return; raw current frame chain, no backend failure inference'))
                current=maps();line=next(l for l in current.splitlines() if int(l.split('-')[0],16)<=regs['rip']<int(l.split('-')[1].split()[0],16))
                path=line.split(maxsplit=5)[5]
                sha=hashlib.sha256(Path('/proc',str(pid),'root',path.lstrip('/')).read_bytes()).hexdigest()
                site=checked_image_site(pid,current,path,regs['rip'],sha,read)
                emit('ORIGINAL_LOADER_STOP',dict(event,signo=signo,proof=site,scope='current PC only; no completed operation or pre-arming absence claim'))
                stopped_thread.switch()
                if signo in (11,7):raise ValueError('entry attached fault')
                emit('RAW_SAMPLE_COMPLETE',dict(attach_coverage=True,original_entry=False))
                return
            if signo==5 and code>0:raise ValueError('entry unowned hardware trap')
            if signo==5:action='signal SIGTRAP'
        raise TimeoutError('entry deadline')
    finally:
        if stopped_thread is not None and stopped_thread.is_valid():stopped_thread.switch()
        for owned in hooks:
            if owned.is_valid():owned.delete()


def selected_syscall(deadline,expected,fixture=None):
    """Three hardware sites, ordinary traps delivered; raw attachment stays unknown."""
    if fixture is None or fixture.get('entry_only'):return original_entry_watch(deadline,expected,fixture)
    import gdb,struct,sys
    sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
    from xsim.macho import MachO  # Also required by the real fixture route.
    from observer_mapped_image import checked_image_site
    pid=gdb.selected_inferior().pid
    def emit(kind,row):gdb.write(kind+' '+json.dumps(row)+'\n');gdb.flush()
    maps=Path('/proc',str(pid),'maps').read_text()
    regs,errors=sample_registers(gdb.parse_and_eval)
    attach_thread=list(gdb.selected_thread().ptid)
    attach_monotonic=time.monotonic()
    emit('SELECTED_ATTACH_UNKNOWN',dict(registers=regs,errors=errors,lifetime=process_lifetime(pid),thread=attach_thread,monotonic=attach_monotonic,
         entry_observed=False,current_call='unknown',duration='unknown'))
    if process_lifetime(pid)!=expected:raise ValueError('selected attach lifetime mismatch')
    if fixture and fixture.get('openat'):
        read=gdb.selected_inferior().read_memory
        from observer_mapped_image import checked_image_site
        prove=lambda a:checked_image_site(pid,Path('/proc',str(pid),'maps').read_text(),fixture['path'],a,fixture['sha256'],read)
        attach=attach_continuation(regs,read,maps,prove,{'return':0},fixture['stub'])
        emit('SELECTED_ATTACH_CONTINUATION',attach)
        return openat_coverage(deadline,expected,regs,attach_thread,attach,dict(fixture['sites']),prove,read,emit)
    suffix=fixture['path'] if fixture else '/dyld';digest=fixture['sha256'] if fixture else HOST_DYLD_SHA
    rows=[r.split(maxsplit=5) for r in maps.splitlines() if len(r.split(maxsplit=5))==6 and r.split(maxsplit=5)[5].endswith(suffix) and 'x' in r.split()[1]]
    if not fixture:
        rows=[r for r in rows if int(r[2],16)<=HOST_RECEIVE_SITES['call']<int(r[2],16)+int(r[0].split('-')[1],16)-int(r[0].split('-')[0],16)]
    if len(rows)!=1:raise ValueError('selected module mapping not unique')
    row=rows[0];data=Path('/proc',str(pid),'root',row[5].lstrip('/')).read_bytes()
    if hashlib.sha256(data).hexdigest()!=digest:raise ValueError('selected module pin mismatch')
    if fixture:
        if fixture['slide']!=0:raise ValueError('selected fixture slide mismatch')
        sites=fixture['sites'];slide=fixture['slide']
    else:
        image=MachO(data);offset=int(row[2],16)
        segment=next(s for s in image.segments if s.file_offset<=offset<s.file_offset+s.file_size)
        slide=int(row[0].split('-')[0],16)-(segment.address+offset-segment.file_offset)
        sites={k:slide+v for k,v in {**HOST_RECEIVE_SITES,**HOST_BRANCH_SITES,**HOST_CONSUMER_SITES}.items()}
        if image.file_offset(HOST_RECEIVE_SITES['call'])!=0x105087:raise ValueError('selected segment mismatch')
    read=gdb.selected_inferior().read_memory
    def proof(phase):
        current=Path('/proc',str(pid),'maps').read_text()
        result=checked_image_site(pid,current,suffix,sites[phase],digest,read)
        if result['mapping']!=' '.join(row):raise ValueError('selected module mapping changed')
        return result
    proofs={k:proof(k) for k in sites}
    call=bytes(read(sites['call'],5));stub=sites['call']+5+struct.unpack_from('<i',call,1)[0]
    if call[0]!=0xe8 or stub+7!=sites['entry'] or sites['return']!=sites['call']+5:
        raise ValueError('selected caller ABI mismatch')
    if bytes(read(stub,10))!=bytes.fromhex('8b4424084989ca0f05c3'):
        raise ValueError('selected stub ABI mismatch')
    abi=dict(call_address=sites['call'],call_hex=call.hex(),stub_address=stub,stub_hex=bytes(read(stub,10)).hex())
    displacement=0xe0
    boundary=bytes(read(sites['return'],15))
    if boundary[:9]!=bytes([0x48,0x89,0x45,displacement,0x48,0x83,0x7d,displacement,0]):
        raise ValueError('selected store/compare ABI mismatch')
    jump=bytes(read(sites['branch'],6))
    if jump[:2]!=bytes.fromhex('0f8d') or sites['branch']!=sites['return']+9 or sites['fallthrough']!=sites['branch']+6 or sites['target']!=sites['branch']+6+struct.unpack_from('<i',jump,2)[0]:
        raise ValueError('selected branch ABI mismatch')
    abi.update(boundary_hex=boundary.hex(),branch_hex=jump.hex())
    length=bytes(read(sites['target'],11))
    if length[:7]!=bytes.fromhex('48837de0080f82') or sites['length_branch']!=sites['target']+5 or sites['length_ok']!=sites['target']+11 or sites['length_short']!=sites['length_branch']+6+struct.unpack_from('<i',length,7)[0]:raise ValueError('selected length ABI mismatch')
    chain=bytes(read(sites['length_ok'],25))
    if chain!=bytes.fromhex('488b45e8488b4010488b00488945d8488b45d8813811ca2c050f85')[:25]:raise ValueError('selected consumer ABI mismatch')
    if sites['consumer']!=sites['length_ok']+19 or sites['consumed']!=sites['consumer']+6:raise ValueError('selected consumer site mismatch')
    jne=bytes(read(sites['consumed'],6))
    if jne[:2]!=bytes.fromhex('0f85') or sites['equal']!=sites['consumed']+6 or sites['unequal']!=sites['consumed']+6+struct.unpack_from('<i',jne,2)[0]:raise ValueError('selected jne ABI mismatch')
    if not fixture and jne!=bytes.fromhex('0f85df060000'):raise ValueError('selected pinned jne mismatch')
    epilogue=bytes(read(sites['epilogue'],sites['ret']-sites['epilogue']+1))
    expected_epilogue=bytes.fromhex('488b45f84881c4500100005dc3') if not fixture else bytes.fromhex('488b45e0c9c3')
    if epilogue!=expected_epilogue:raise ValueError('selected epilogue ABI mismatch')
    abi.update(length_hex=length.hex(),consumer_chain_hex=chain.hex(),jne_hex=jne.hex(),epilogue_hex=epilogue.hex())
    attach_regs=regs
    def prove_address(address):
        current=Path('/proc',str(pid),'maps').read_text()
        return checked_image_site(pid,current,suffix,address,digest,read)
    attach=attach_continuation(attach_regs,read,maps,prove_address,sites,stub)
    attach.update(thread=attach_thread,lifetime=process_lifetime(pid),monotonic=attach_monotonic,
                  threads=[dict(ptid=list(t.ptid),number=t.global_num) for t in gdb.selected_inferior().threads()])
    if attach['lifetime']!=expected:raise ValueError('attach sample lifetime changed')
    emit('SELECTED_ATTACH_CONTINUATION',attach)
    state=SelectedCall(expected,sites);hits=[];hooks=[];entry_header=None;post_header=None;returned=None;completed=False;caller_proof=None;rpc=None;rpc_proofs={}
    def staging():
        enabled=[h.phase for h in hooks if h.is_valid() and h.enabled]
        if len(enabled)>4:raise ValueError('hardware slot budget exceeded')
        emit('SELECTED_STAGING',dict(enabled=enabled,monotonic=time.monotonic(),
             thread_restrictions=[dict(phase=h.phase,thread=h.thread) for h in hooks if h.is_valid() and h.enabled],
             threads=[dict(ptid=list(t.ptid),number=t.global_num) for t in gdb.selected_inferior().threads()],
             scope='GDB unrestricted hardware breakpoints; new-thread installation is GDB behavior, not historical coverage'))
    class Hook(gdb.Breakpoint):
        def __init__(self,phase):
            super().__init__('*'+hex(sites[phase]),type=gdb.BP_HARDWARE_BREAKPOINT,internal=True)
            self.phase=phase
        def stop(self):hits.append(self.phase);return True
    try:
        if fixture and fixture.get('coverage_only'):
            # A separate attach-return seam cannot establish SelectedCall ownership.
            if attach['relation'] not in ('selected','unrelated'):
                raise ValueError('attach continuation unavailable; no guessed receive frame or CALL-only wait')
            sites['attach_continuation']=attach['continuation']
            seam_proof=proof('attach_continuation')
            hooks=[Hook('attach_continuation')]
            emit('SELECTED_ARMED',dict(monotonic=time.monotonic(),sites=sites,proofs=proofs,abi=abi,
                 coverage_only=True,seam_proof=seam_proof,deadline=deadline))
            staging();action='continue'
            while gdb.selected_inferior().pid and time.monotonic()<deadline:
                hits.clear();gdb.execute(action);action='continue'
                if hits:
                    now,err=sample_registers(gdb.parse_and_eval)
                    if list(gdb.selected_thread().ptid)!=attach_thread:raise ValueError('attach seam thread mismatch')
                    if process_lifetime(pid)!=expected or now['rsp']!=attach_regs['rsp']+8 or now['rbp']!=attach_regs['rbp']:
                        raise ValueError('attach seam lifetime/frame mismatch')
                    if proof('attach_continuation')!=seam_proof:raise ValueError('attach seam mapping changed')
                    if bounded_read(read,maps,now['rbp'],16).hex()!=attach['cells']['rbp'].get('raw_hex'):
                        raise ValueError('attach seam saved cells changed')
                    emit('ATTACH_CONTINUATION_HIT',dict(registers=now,errors=err,thread=attach_thread,
                         lifetime=expected,proof=seam_proof,monotonic=time.monotonic(),observed_call=False))
                    emit('RAW_SAMPLE_COMPLETE',dict(attach_coverage=True,selected_return=False,entry_observed=False,monotonic=time.monotonic()))
                    return
                signo=int(gdb.parse_and_eval('$_siginfo.si_signo'));code=int(gdb.parse_and_eval('$_siginfo.si_code'))
                emit('SELECTED_SIGNAL',dict(signo=signo,code=code))
                if signo==5 and code>0:raise ValueError('unowned hardware trap')
                if signo==5:action='signal SIGTRAP'
            raise ValueError('attach continuation boundary not observed')
        hooks=[Hook(k) for k in HOST_RECEIVE_SITES]
        by_phase={hook.phase:hook for hook in hooks}
        by_phase['entry'].enabled=False;by_phase['return'].enabled=False
        emit('SELECTED_ARMED',dict(monotonic=time.monotonic(),attach_thread=attach_thread,sites=sites,slide=slide,proofs=proofs,abi=abi,deadline=deadline))
        staging()
        action='continue';rejects=0
        while gdb.selected_inferior().pid and time.monotonic()<deadline:
            hits.clear();gdb.execute(action);action='continue'
            if not gdb.selected_inferior().pid:break
            if hits:
                if len(hits)!=1:raise ValueError('selected ambiguous hardware hit')
                phase=hits[0];proof(phase)
                regs,errors=sample_registers(gdb.parse_and_eval)
                if phase.startswith('rpc_'):
                    if proof(phase)!=rpc_proofs[phase] or proof('saved_caller')!=caller_proof or proof('rpc_caller')!=rpc_proofs['rpc_caller']:
                        raise ValueError('RPC mapped backing changed')
                    event=rpc.hit(phase,regs,list(gdb.selected_thread().ptid),process_lifetime(pid),read)
                    if phase=='rpc_id':
                        if event['reply_hex']!=rpc_reply_hex:raise ValueError('RPC reply bytes changed')
                    event.update(proof=proof(phase),saved_caller_proof=caller_proof,operation_caller_proof=rpc_proofs['rpc_caller'])
                    emit('SELECTED_'+phase.upper(),event)
                    for hook in hooks:
                        if hook.is_valid():hook.delete()
                    if phase=='rpc_caller':completed=True;break
                    next_phase=dict(rpc_id='rpc_length',rpc_length='rpc_output',rpc_output='rpc_result',
                                    rpc_result='rpc_epilogue',rpc_epilogue='rpc_ret',rpc_ret='rpc_caller')[phase]
                    hooks=[Hook(next_phase),Hook('call')]
                    if next_phase not in ('rpc_epilogue','rpc_ret','rpc_caller'):hooks.append(Hook('rpc_epilogue'))
                    staging();continue
                try:event=state.hit(phase,regs,list(gdb.selected_thread().ptid),process_lifetime(pid),read)
                except ValueError as ex:
                    emit('SELECTED_REJECT',dict(phase=phase,reason=str(ex),registers=regs))
                    # In-flight attach has no entry; keep waiting for a future CALL.
                    rejects+=1
                    if state.call is None and rejects<16:continue
                    raise
                event['proof']=proof(phase)
                if phase=='call':caller_proof=proof('saved_caller')
                if proof('saved_caller')!=caller_proof:raise ValueError('selected saved caller module changed')
                event['saved_caller_proof']=caller_proof
                if phase=='entry':
                    event['msghdr']=selected_header(regs,read,Path('/proc',str(pid),'maps').read_text()) if regs['rax']==47 else dict(unavailable='actual entry RAX is not recvmsg47')
                    entry_header=event['msghdr']
                if phase=='return':
                    current=Path('/proc',str(pid),'maps').read_text()
                    event['msghdr']=selected_header(dict(rsi=state.entry['rsi']),read,current)
                    event['reply']=selected_reply(entry_header,event['msghdr'],regs['rax'],read,current)
                    post_header=event['msghdr'];returned=regs['rax']
                if phase in ('target','length_branch','length_ok','length_short','consumer','consumed'):
                    current=Path('/proc',str(pid),'maps').read_text()
                    event['stack_context']=dict(result_address=regs['rbp']-32,result_hex=bounded_read(read,current,regs['rbp']-32,8).hex(),saved_message_address=regs['rbp']-24,saved_message_hex=bounded_read(read,current,regs['rbp']-24,8).hex())
                if phase in ('consumer','consumed'):
                    event['operand']=selected_operand(regs,entry_header,post_header,returned,read,current)
                    if phase=='consumer' and event['operand'].get('status')!='matched':
                        emit('SELECTED_CONSUMER_BOUNDARY',event);completed=True;break
                emit('SELECTED_'+phase.upper(),event)
                if phase=='call':
                    by_phase['call'].enabled=False;by_phase['entry'].enabled=True;by_phase['return'].enabled=True
                elif phase=='entry':by_phase['entry'].enabled=False
                if phase=='return':
                    for hook in hooks:
                        if hook.is_valid():hook.delete()
                    hooks=[Hook(k) for k in ('branch','fallthrough','target')]
                elif phase=='branch':
                    for hook in hooks:
                        if hook.phase=='branch':hook.delete()
                elif phase=='target':
                    for hook in hooks:
                        if hook.is_valid():hook.delete()
                    hooks=[Hook(k) for k in ('length_branch','length_short','length_ok')]
                elif phase=='length_branch':
                    for hook in hooks:
                        if hook.phase=='length_branch':hook.delete()
                elif phase=='length_ok':
                    for hook in hooks:
                        if hook.is_valid():hook.delete()
                    hooks=[Hook('consumer')]
                elif phase=='consumer':
                    for hook in hooks:
                        if hook.is_valid():hook.delete()
                    hooks=[Hook('consumed')]
                elif phase=='consumed':
                    for hook in hooks:
                        if hook.is_valid():hook.delete()
                    hooks=[Hook(k) for k in ('unequal','equal','call')]
                elif phase in ('unequal','equal','fallthrough','length_short'):
                    for hook in hooks:
                        if hook.is_valid():hook.delete()
                    hooks=[Hook(k) for k in ('epilogue','saved_caller','call')]
                elif phase=='epilogue':
                    for hook in hooks:
                        if hook.phase=='epilogue':hook.delete()
                    hooks.append(Hook('ret'))
                elif phase=='ret':
                    for hook in hooks:
                        if hook.phase=='ret':hook.delete()
                elif phase=='saved_caller':
                    if fixture and not fixture.get('rpc'):
                        completed=True;break
                    rpc_sites=fixture['rpc'] if fixture else {k:slide+v for k,v in HOST_RPC_SITES.items()}
                    expected_caller=fixture['rpc_start'] if fixture else slide+0x10f46c
                    if regs['rip']!=expected_caller:raise ValueError('different receive caller operation')
                    sites.update(rpc_sites)
                    rpc=ReceiveCaller(regs,list(gdb.selected_thread().ptid),process_lifetime(pid),sites,read)
                    if returned!=12 or not entry_header or entry_header.get('unavailable'):
                        raise ValueError('RPC selected reply extent unavailable')
                    if not fixture and entry_header['iovecs'][0]['base']!=rpc.rbp-0x70:
                        raise ValueError('RPC reply storage mismatch')
                    rpc_reply_hex=bytes(read(entry_header['iovecs'][0]['base'],12)).hex()
                    rpc_proofs={k:proof(k) for k in [*rpc_sites,'rpc_caller']}
                    if not fixture:
                        for k in rpc_sites:
                            off=image.file_offset(sites[k]-slide)
                            if bytes(read(sites[k],16))!=data[off:off+16]:raise ValueError('RPC pinned live ABI mismatch')
                    emit('SELECTED_RPC_ARMED',dict(sites=rpc_sites,frame_hex=rpc.frame.hex(),caller=rpc.pc,proofs=rpc_proofs))
                    for hook in hooks:
                        if hook.is_valid():hook.delete()
                    hooks=[Hook('rpc_id'),Hook('rpc_epilogue'),Hook('call')]
                staging()
            else:
                signo=int(gdb.parse_and_eval('$_siginfo.si_signo'))
                code=int(gdb.parse_and_eval('$_siginfo.si_code'))
                emit('SELECTED_SIGNAL',dict(signo=signo,code=code))
                if signo==5 and code>0:raise ValueError('unowned hardware trap')
                if signo==5:action='signal SIGTRAP'
                # Ordinary traps are explicitly delivered; owned hardware traps are consumed.
        emit('RAW_SAMPLE_COMPLETE',dict(selected_return=completed,branch_successor=state.last if completed else None,
             entry_observed=state.entry is not None,monotonic=time.monotonic()))
    finally:
        for hook in hooks:
            if hook.is_valid():hook.delete()




VERIFIER_FUNCTION_SHA='948f52023a0558795ad4f6275c4ad4bb7f93a0e6937aabd8dee9091e96a3f8e7'
VERIFIER_PAYLOAD_SHA='8a939f0884f2c8b8429e1cff8ac48813761f6f86e82c0d708c152bb6da8e01ff'
VERIFIER_OFFSETS=dict(entry=0x330,ready=0x350,epilogue=0x89d,ret=0x8b1,end=0x9c0,callback=0xbb0,hash=0x61e)


def verifier_frame_base(pc,rsp,base):
    """Only the byte-pinned optimized verifier's fixed SP layout; never RBP."""
    off=pc-base
    if 0x350<=off<=0x89d or 0x8b8<=off<0x9b9:return rsp
    restored={0x8a4:0x258,0x8a7:0x258,0x8a8:0x260,0x8a9:0x268,0x8ab:0x270,0x8ad:0x278,0x8af:0x280,0x8b1:0x288}
    if off in restored:return rsp-restored[off]
    return None


def verifier_watch(deadline,expected,fixture=None,absence=None):
    """One byte-pinned verify_directory invocation, its input and real return."""
    import gdb,struct,sys,stat
    sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
    from xsim.macho import MachO
    from observer_mapped_image import checked_image_site
    pid=gdb.selected_inferior().pid;read=gdb.selected_inferior().read_memory
    def emit(kind,row):gdb.write(kind+' '+json.dumps(row)+'\n');gdb.flush()
    def maps():return Path('/proc',str(pid),'maps').read_text()
    def regs():
        values,errors=sample_registers(gdb.parse_and_eval)
        for name in ('rbx','r12','r13','r14','r15'):
            try:values[name]=int(gdb.parse_and_eval('$'+name))
            except Exception as ex:errors[name]=str(ex)
        if errors:raise ValueError('verifier registers unavailable: '+repr(errors))
        return values
    if process_lifetime(pid)!=expected:raise ValueError('verifier lifetime mismatch')
    if absence:
        log=Path(absence['log']);before=absence['before'];st=log.stat()
        if (st.st_dev,st.st_ino)!=(before['device'],before['inode']) or st.st_size<before['offset']:raise ValueError('verifier readiness log changed')
        with log.open('rb') as stream:stream.seek(before['offset']);fresh=stream.read()
        selection=consumer_input_selection(maps(),fresh.decode(errors='replace'),expected['nspid'][-1])
        emit('CAPTURE_READINESS',dict(selection=selection,lifetime=expected,monotonic=time.monotonic()))
        if selection['mappings'] or selection['registrations']:raise ValueError('verifier readiness absence changed')
    elif fixture is None:raise ValueError('verifier original readiness proof missing')
    if fixture:
        if fixture.get('frame_allocation',0x258)!=0x258:raise ValueError('verifier wrong fixed layout')
        payload=Path(fixture['payload']);data=payload.read_bytes();digest=hashlib.sha256(data).hexdigest()
        if digest!=VERIFIER_PAYLOAD_SHA:raise ValueError('verifier payload pin mismatch')
        suffix=str(payload);rows=[l for l in maps().splitlines() if l.endswith(suffix) and 'x' in l.split()[1]]
        if len(rows)!=1:raise ValueError('verifier fixture mapping not unique')
        base=int(rows[0].split('-')[0],16)
        if fixture.get('entry_offset',0x330)!=0x330:raise ValueError('verifier wrong entry site')
        callback=fixture['callback'];callback_suffix=fixture['path'];callback_sha=fixture['sha256']
    else:
        suffix='/dyld';rows=[l for l in maps().splitlines() if l.endswith(suffix) and 'x' in l.split()[1] and int(l.split()[2],16)==0x285000]
        if len(rows)!=1:raise ValueError('verifier __XSIM mapping not unique')
        row=rows[0].split(maxsplit=5);suffix=row[5];data=Path('/proc',str(pid),'root',suffix.lstrip('/')).read_bytes()
        digest=hashlib.sha256(data).hexdigest()
        if digest!=HOST_DYLD_SHA:raise ValueError('verifier host dyld pin mismatch')
        image=MachO(data);segment=next(v for v in image.segments if v.name=='__XSIM')
        if (segment.address,segment.file_offset)!=(0x2cc000,0x285000):raise ValueError('verifier segment layout mismatch')
        base=int(row[0].split('-')[0],16)
        callback=base+VERIFIER_OFFSETS['callback'];callback_suffix=suffix;callback_sha=digest
    sites={k:base+v for k,v in VERIFIER_OFFSETS.items()}
    def prove(pc):return checked_image_site(pid,maps(),suffix,pc,digest,read)
    def stable(address,n):
        raw=bounded_read(read,maps(),address,n)
        if bounded_read(read,maps(),address,n)!=raw:raise ValueError('verifier changed memory cell')
        return raw
    if hashlib.sha256(stable(sites['entry'],0x690)).hexdigest()!=VERIFIER_FUNCTION_SHA:raise ValueError('verifier live optimized function mismatch')
    prologue=bytes.fromhex('415741564155415455534881ec5802000048897c241048897424184889542420')
    if stable(sites['entry'],len(prologue))!=prologue:raise ValueError('verifier live prologue mismatch')
    if stable(sites['epilogue'],21)!=bytes.fromhex('4881c4580200004889d05b5d415c415d415e415fc3'):raise ValueError('verifier epilogue mismatch')
    callback_proof=checked_image_site(pid,maps(),callback_suffix,callback,callback_sha,read)
    initial_proofs={k:prove(sites[k]) for k in ('entry','ready','epilogue','ret')}
    main=next(t for t in gdb.selected_inferior().threads() if t.ptid[1]==pid);main.switch()
    invocation=None;entry_event=None;hits=[];hooks=[];ret_result=None
    def input_object(body):
        read_at,context,sig=struct.unpack('<QQQ',stable(body+0x10,24))
        if read_at!=callback or context>0x7fffffff:raise ValueError('verifier callback/context ABI mismatch')
        signature=stable(sig,24);file_start,blob_start,blob_size=struct.unpack('<qQQ',signature)
        if file_start<0 or not 0<blob_size<=64<<20:raise ValueError('verifier signature request bounds')
        descriptor=descriptor_object(pid,context,expected)
        if descriptor['status']!='stable' or not stat.S_ISREG(descriptor['object']['mode']):raise ValueError('verifier regular input descriptor unavailable')
        fd=Path('/proc',str(pid),'fd',str(context));st=fd.stat()
        return dict(read_at=read_at,callback_proof=callback_proof,context=context,signature_pointer=sig,
            signature_hex=signature.hex(),signature=dict(file_start=file_start,blob_start=blob_start,blob_size=blob_size),
            descriptor=descriptor,metadata=dict(size=st.st_size,mtime_ns=st.st_mtime_ns,ctime_ns=st.st_ctime_ns),
            scope='stable live descriptor and fixed-ABI signature request; no input-file rehash')
    def progress(inv,now):
        body=inv['body_sp'];raw=stable(body+0x28,0x30);sha=stable(body+0xe0,0x30)
        try:pc_proof=prove(now['rip'])
        except Exception as ex:pc_proof=dict(unavailable=str(ex),scope='current PC outside pinned verifier image')
        return dict(pc_proof=pc_proof,monotonic=time.monotonic(),pc=now['rip'],pc_offset=now['rip']-base,registers=now,
            locals_hex=raw.hex(),sha_hex=sha.hex(),slot=int.from_bytes(raw[:8],'little'),limit=int.from_bytes(raw[8:16],'little'),
            slots=int.from_bytes(raw[16:20],'little'),page_exponent=int.from_bytes(raw[20:24],'little'),
            sha_bytes=int.from_bytes(sha[32:40],'little'),sha_used=int.from_bytes(sha[40:44],'little'),
            interpretation='initialized hash-loop cells' if 0x580<=now['rip']-base<0x892 else 'raw fixed-layout cells; initialization/phase not inferred')
    def establish(now,entry_observed):
        body=verifier_frame_base(now['rip'],now['rsp'],base)
        if body is None:raise ValueError('verifier PC outside fixed-stack body coverage')
        saved=stable(body+0x258,56);saved_values=struct.unpack('<7Q',saved);caller=saved_values[-1]
        call=stable(caller-5,5)
        if call[0]!=0xe8 or caller+struct.unpack_from('<i',call,1)[0]!=sites['entry']:raise ValueError('verifier saved caller is not a direct call to exact entry')
        caller_proof=prove(caller);caller_call_proof=prove(caller-5)
        inp=input_object(body);covered_pointer=int.from_bytes(stable(body+0x290,8),'little');stable(covered_pointer,8)
        inv=dict(initial_pc_proof=prove(now['rip']),lifetime=expected,thread=list(gdb.selected_thread().ptid),body_sp=body,entry_sp=body+0x288,caller=caller,
            saved_registers=dict(zip(('rbx','rbp','r12','r13','r14','r15'),saved_values[:6])),saved_hex=saved.hex(),
            caller_proof=caller_proof,caller_call_proof=caller_call_proof,call_hex=call.hex(),input=inp,
            covered_pointer=covered_pointer,entry_observed=entry_observed,started=time.monotonic())
        if entry_event and (entry_event['registers']['rsp']!=inv['entry_sp'] or any(entry_event['registers'][k]!=v for k,v in inv['saved_registers'].items())):raise ValueError('verifier entry-to-body saved register mismatch')
        if entry_event and (entry_event['registers']['rdi']!=inp['read_at'] or entry_event['registers']['rsi']!=inp['context'] or entry_event['registers']['rdx']!=inp['signature_pointer']):raise ValueError('verifier entry arguments do not match saved input')
        inv['initial_progress']=progress(inv,now);return inv
    def adopt_return(inv,now):
        if now['rip']!=sites['ret']:return None
        if now['rsp']!=inv['entry_sp'] or any(now[k]!=v for k,v in inv['saved_registers'].items()):raise ValueError('verifier adopted ret restoration mismatch')
        emit('VERIFIER_RET',dict(registers=now,lifetime=expected,thread=inv['thread'],proof=prove(now['rip']),invocation=inv,
            covered_hex=stable(inv['covered_pointer'],8).hex(),monotonic=time.monotonic(),adopted_ret=True))
        return now['rax']
    class Site(gdb.Breakpoint):
        def __init__(self,key):self.key=key;super().__init__('*'+hex(sites[key]),type=gdb.BP_HARDWARE_BREAKPOINT,internal=True)
        def stop(self):
            if invocation is None and list(gdb.selected_thread().ptid)!=list(main.ptid):return False
            if invocation and list(gdb.selected_thread().ptid)!=invocation['thread']:return False
            hits.append(self.key);return True
    def arm(keys):
        for hook in hooks:
            if hook.is_valid():hook.delete()
        hooks.clear()
        if len(keys)>4:raise ValueError('verifier hardware budget exceeded')
        hooks.extend(Site(k) for k in keys)
    try:
        now=regs();body=verifier_frame_base(now['rip'],now['rsp'],base)
        if body is not None:
            invocation=establish(now,False);sites['caller']=invocation['caller'];ret_result=adopt_return(invocation,now);arm(['caller'] if ret_result is not None else ['ret','caller'])
            emit('VERIFIER_CALL',invocation)
        elif fixture and fixture.get('adopt_hash'):
            arm(['hash'])
        elif fixture and fixture.get('adopt_ret'):
            arm(['ret'])
        else:arm(['entry','ready','epilogue'])
        emit('SELECTED_ARMED',dict(verifier=True,lifetime=expected,sites=sites,proofs=initial_proofs,monotonic=time.monotonic(),deadline=deadline,active=len(hooks),maximum=4))
        action='continue'
        while time.monotonic()<deadline:
            hits.clear();gdb.execute(action);action='continue'
            if process_lifetime(pid)!=expected:raise ValueError('verifier live birth changed')
            now=regs()
            if hits:
                if len(hits)!=1:raise ValueError('verifier ambiguous hardware hit')
                key=hits[0]
                if now['rip']!=sites[key]:raise ValueError('verifier site mismatch')
                if key=='entry':
                    entry_event=dict(registers=now,thread=list(gdb.selected_thread().ptid),proof=prove(now['rip']),monotonic=time.monotonic())
                    emit('VERIFIER_ENTRY',entry_event);continue
                if invocation is None:
                    invocation=establish(now,entry_event is not None);sites['caller']=invocation['caller'];ret_result=adopt_return(invocation,now);arm(['caller'] if ret_result is not None else ['ret','caller']);emit('VERIFIER_CALL',invocation);continue
                inv=invocation
                if list(gdb.selected_thread().ptid)!=inv['thread']:raise ValueError('verifier invocation thread changed')
                if stable(inv['body_sp']+0x258,56).hex()!=inv['saved_hex']:raise ValueError('verifier saved return/register bytes changed')
                if prove(inv['caller'])!=inv['caller_proof']:raise ValueError('verifier caller backing changed')
                want_sp=inv['entry_sp']+(8 if key=='caller' else 0)
                if now['rsp']!=want_sp or any(now[k]!=v for k,v in inv['saved_registers'].items()):raise ValueError('verifier actual register/SP restoration mismatch')
                current_input=input_object(inv['body_sp'])
                if current_input!=inv['input']:raise ValueError('verifier input object/request changed')
                event=dict(registers=now,lifetime=expected,thread=inv['thread'],proof=prove(now['rip']),invocation=inv,
                    covered_hex=stable(inv['covered_pointer'],8).hex(),monotonic=time.monotonic())
                if key=='ret':
                    ret_result=now['rax'];emit('VERIFIER_RET',event);arm(['caller']);continue
                if key!='caller' or ret_result is None or now['rax']!=ret_result:raise ValueError('verifier caller before matched ret/result')
                emit('VERIFIER_RETURN',event)
                emit('RAW_SAMPLE_COMPLETE',dict(attach_coverage=True,verifier=True,returned=True,raw_result=ret_result));return
            signo=int(gdb.parse_and_eval('$_siginfo.si_signo'));code=int(gdb.parse_and_eval('$_siginfo.si_code'))
            emit('SELECTED_SIGNAL',dict(signo=signo,code=code))
            if signo in (11,7):raise ValueError('verifier attached fault')
            if signo==19:
                if invocation:
                    inv=invocation
                    next(t for t in gdb.selected_inferior().threads() if list(t.ptid)==inv['thread']).switch();now=regs()
                    if stable(inv['body_sp']+0x258,56).hex()!=inv['saved_hex']:raise ValueError('pending verifier saved return changed')
                    current_input=input_object(inv['body_sp'])
                    if current_input!=inv['input']:raise ValueError('pending verifier input object changed')
                    event=dict(invocation=inv,progress=progress(inv,now),current_input=current_input,monotonic=time.monotonic(),
                        scope='same verifier return remains armed/unhit; raw current PC/progress, no stall or backend cause inferred')
                    emit('VERIFIER_PENDING',event)
                else:emit('VERIFIER_NOT_ENTERED',dict(registers=now,monotonic=time.monotonic(),scope='no current verifier invocation authenticated'))
                emit('RAW_SAMPLE_COMPLETE',dict(attach_coverage=True,verifier=True,returned=False,pending=invocation is not None));return
            if signo==5 and code>0:raise ValueError('verifier unowned hardware trap')
            if signo==5:action='signal SIGTRAP'
        raise TimeoutError('verifier deadline')
    finally:
        for hook in hooks:
            if hook.is_valid():hook.delete()

def startup_current_operation(deadline,expected,fixture=None,absence=None):
    """One current syscall and its authenticated direct/saved continuations."""
    import gdb,struct,sys
    sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
    from xsim.macho import MachO
    from observer_mapped_image import checked_image_site
    pid=gdb.selected_inferior().pid;read=gdb.selected_inferior().read_memory
    def emit(kind,row):gdb.write(kind+' '+json.dumps(row)+'\n');gdb.flush()
    def maps():return Path('/proc',str(pid),'maps').read_text()
    readiness=None
    if absence is not None:
        log=Path(absence['log']);before=absence['before'];st=log.stat()
        if (st.st_dev,st.st_ino)!=(before['device'],before['inode']) or st.st_size<before['offset']:raise ValueError('operation readiness log changed')
        with log.open('rb') as stream:stream.seek(before['offset']);fresh=stream.read()
        readiness=consumer_input_selection(maps(),fresh.decode(errors='replace'),expected['nspid'][-1])
        emit('CAPTURE_READINESS',dict(selection=readiness,lifetime=expected,monotonic=time.monotonic()))
        if readiness['mappings'] or readiness['registrations']:raise ValueError('operation absence condition changed before capture')
    elif fixture is None:raise ValueError('original operation requires current readiness proof')
    snapshot_pcs(deadline)
    main=next(t for t in gdb.selected_inferior().threads() if t.ptid[1]==pid);main.switch()
    if process_lifetime(pid)!=expected:raise ValueError('current-operation birth mismatch')
    regs,errors=sample_registers(gdb.parse_and_eval)
    if errors:raise ValueError('current-operation registers unavailable')
    thread=list(main.ptid);current=maps()
    line=next(l for l in current.splitlines() if int(l.split('-')[0],16)<=regs['rip']<int(l.split('-')[1].split()[0],16))
    row=line.split(maxsplit=5);path=row[5];data=Path('/proc',str(pid),'root',path.lstrip('/')).read_bytes();digest=hashlib.sha256(data).hexdigest()
    prove=lambda a:checked_image_site(pid,maps(),path,a,digest,read)
    pc_proof=prove(regs['rip'])
    number=regs['orig_rax'];names={0:'read',1:'write',7:'poll',17:'pread64',19:'readv',20:'writev',35:'nanosleep',44:'sendto',45:'recvfrom',46:'sendmsg',47:'recvmsg',202:'futex',257:'openat',271:'ppoll',281:'epoll_pwait'}
    operation=dict(registers=regs,lifetime=expected,thread=thread,monotonic=time.monotonic(),pc_proof=pc_proof,
        linux_call=dict(number=number,name=names.get(number,'unclassified'),arguments={k:regs[k] for k in ('rdi','rsi','rdx','r10','r8','r9')}),
        recvmsg=recvmsg_metadata(regs,read,current,pid),readiness=readiness,entry_observed=False,
        scope='actual stopped Linux register state; raw RAX restart state is not a completed return or errno')
    if number in (0,1,17,19,20,47,257):operation['descriptor']=descriptor_object(pid,regs['rdi'],expected)
    if number==257:operation['pathname']=stable_pathname(regs['rsi'],read,current)
    hooks=[];hits=[];phase='continuation';attach=None;frame=None;outer=None;proofs={};sites={}
    try:
        if fixture:
            if digest!=fixture['sha256'] or path!=fixture['path']:raise ValueError('current fixture image mismatch')
            stub=fixture['stub'];callee=fixture['callee'];symbol='authored invoke'
        else:
            if digest not in (HOST_DYLD_SHA,'98906c79be0171ba5c5f10ed5462ec9083edc0c75898cd311e0d5fb364cc1d69'):
                raise ValueError('current module is outside pinned syscall-stub coverage')
            image=MachO(data);slice_offset=data.find(image.data)
            if slice_offset<0:raise ValueError('current Mach-O slice absent')
            offset=int(row[2],16)-slice_offset
            seg=next(v for v in image.segments if v.file_offset<=offset<v.file_offset+v.file_size)
            slide=int(row[0].split('-')[0],16)-(seg.address+offset-seg.file_offset)
            stub=slide+image.symbols['_linux_syscall'];callee=None;symbol=None
        if bytes(read(stub,10))!=bytes.fromhex('8b4424084989ca0f05c3'):raise ValueError('current syscall stub ABI differs')
        attach=attach_continuation(regs,read,current,prove,{'return':0},stub)
        operation['continuation']=attach
        if attach['relation']=='unavailable':raise ValueError('current direct continuation unavailable')
        sites['continuation']=attach['continuation'];proofs['continuation']=prove(sites['continuation'])
        if not fixture:
            vm=sites['continuation']-slide
            address,symbol=max((v,k) for k,v in image.symbols.items() if v<=vm)
            callee=slide+address
        operation['selected_caller']=dict(symbol=symbol,address=callee,proof=prove(callee),
            scope='pinned symbol containing authenticated saved continuation; not an executed unwind')
        frame=bounded_read(read,current,regs['rbp'],16);saved_rbp,saved_pc=struct.unpack('<QQ',frame)
        code=bounded_read(read,current,saved_pc-5,5)
        if code[0]==0xe8 and saved_pc+struct.unpack_from('<i',code,1)[0]==callee:
            outer=dict(address=saved_pc,rbp=saved_rbp,rsp=regs['rbp']+16,call_hex=code.hex(),frame_hex=frame.hex())
            sites['caller']=saved_pc;proofs['caller']=prove(saved_pc)
        else:operation['outer_unavailable']='saved frame does not have a direct CALL to selected caller symbol'
    except Exception as ex:
        operation['coverage_refusal']=str(ex)
    emit('CURRENT_OPERATION',operation)
    if 'continuation' not in sites:
        emit('RAW_SAMPLE_COMPLETE',dict(attach_coverage=True,current_operation=True,continuation_observed=False));return
    class Site(gdb.Breakpoint):
        def __init__(self,key):self.key=key;super().__init__('*'+hex(sites[key]),type=gdb.BP_HARDWARE_BREAKPOINT,internal=True)
        def stop(self):hits.append(self.key);return True
    try:
        hooks.append(Site('continuation'))
        emit('SELECTED_ARMED',dict(current_operation=True,lifetime=expected,thread=thread,operation=operation,sites=sites,proofs=proofs,maximum=4,active=1,monotonic=time.monotonic(),deadline=deadline))
        action='continue'
        while time.monotonic()<deadline:
            hits.clear();gdb.execute(action);action='continue'
            if process_lifetime(pid)!=expected:raise ValueError('current-operation live birth changed')
            now,err=sample_registers(gdb.parse_and_eval)
            if hits:
                if hits!=[phase] or list(gdb.selected_thread().ptid)!=thread or err:raise ValueError('current continuation thread/phase mismatch')
                want_rsp=regs['rsp']+8 if phase=='continuation' else outer['rsp']
                want_rbp=regs['rbp'] if phase=='continuation' else outer['rbp']
                if now['rip']!=sites[phase] or now['rsp']!=want_rsp or now['rbp']!=want_rbp:raise ValueError('current continuation frame restoration mismatch')
                if bounded_read(read,maps(),regs['rbp'],16)!=frame or prove(sites[phase])!=proofs[phase]:raise ValueError('current saved frame/site changed')
                emit('CURRENT_'+phase.upper()+'_HIT',dict(registers=now,lifetime=expected,thread=thread,proof=proofs[phase],monotonic=time.monotonic(),operation=operation,scope='executed matched continuation; entry/duration before attachment unknown'))
                if phase=='caller' or outer is None:
                    emit('RAW_SAMPLE_COMPLETE',dict(attach_coverage=True,current_operation=True,continuation_observed=True,caller_observed=phase=='caller'));return
                hooks[0].delete();phase='caller';hooks[:]=[Site(phase)];continue
            signo=int(gdb.parse_and_eval('$_siginfo.si_signo'));code=int(gdb.parse_and_eval('$_siginfo.si_code'))
            emit('SELECTED_SIGNAL',dict(signo=signo,code=code))
            if signo in (11,7):raise ValueError('current-operation attached fault')
            if signo==19:
                current_proof=None
                try:current_proof=prove(now['rip'])
                except Exception as ex:current_proof=dict(unavailable=str(ex))
                same=(now['rsp']==regs['rsp'] and now['rbp']==regs['rbp'] and now['rip']==regs['rip'] and now['orig_rax']==number)
                emit('CURRENT_PENDING',dict(operation=operation,phase=phase,registers=now,thread=list(gdb.selected_thread().ptid),proof=current_proof,same_initial_syscall_frame=same,monotonic=time.monotonic(),scope='selected continuation unhit at bound; backend cause and earlier duration unproved'))
                emit('RAW_SAMPLE_COMPLETE',dict(attach_coverage=True,current_operation=True,continuation_observed=phase=='caller',pending=True));return
            if signo==5 and code>0:raise ValueError('current-operation unowned hardware trap')
            if signo==5:action='signal SIGTRAP'
        raise TimeoutError('current-operation deadline')
    finally:
        for hook in hooks:
            if hook.is_valid():hook.delete()

def snapshot_pcs(deadline, hold=False):
    """GDB entry. Raw data only; no names, unwind, parse or backing-file hash."""
    import gdb
    def emit(kind, value):
        gdb.write(kind+' '+json.dumps(value)+'\n');gdb.flush()
    emit('ATTACHED_READY',dict(pid=gdb.selected_inferior().pid,monotonic=time.monotonic()))
    maps=(Path('/proc')/str(gdb.selected_inferior().pid)/'maps').read_text()
    emit('RAW_MAPS',dict(maps=maps,monotonic=time.monotonic()))
    for thread in gdb.selected_inferior().threads():
        if time.monotonic()>=deadline:raise TimeoutError('raw sample deadline')
        thread.switch();registers,errors=sample_registers(gdb.parse_and_eval)
        row=dict(ptid=thread.ptid,registers=registers,register_errors=errors,monotonic=time.monotonic(),
                 image_proof='unknown; raw PC selects no API or full stack')
        for name,size in (('rip',32),('rsp',128),('rbp',32)):
            address=registers[name]
            if address is None:continue
            row[name+'_mapping']=next((l for l in maps.splitlines() if int(l.split('-')[0],16)<=address<int(l.split('-')[1].split()[0],16)),None)
            try:row[name+'_bytes']=bounded_read(gdb.selected_inferior().read_memory,maps,address,size).hex()
            except Exception as ex:row[name+'_error']=str(ex)
        row['recvmsg']=recvmsg_metadata(registers,gdb.selected_inferior().read_memory,maps,gdb.selected_inferior().pid)
        try:
            import struct
            caller=struct.unpack('<Q',bytes.fromhex(row['rsp_bytes'])[:8])[0]
            row['stack_candidate']=dict(address=caller,call_bytes=bounded_read(gdb.selected_inferior().read_memory,maps,caller-5,21).hex(),
                scope='current stack cell and code bytes; no authenticated unwind or executed caller')
        except Exception as ex:row['stack_candidate_error']=str(ex)
        frames=[];fp=registers.get('rbp')
        for unused in range(8):
            if time.monotonic()>=deadline:raise TimeoutError('raw caller sample deadline')
            try:
                import struct
                raw=bounded_read(gdb.selected_inferior().read_memory,maps,fp,16)
                nxt,pc=struct.unpack('<QQ',raw)
                frames.append(dict(rbp=fp,raw_hex=raw.hex(),return_candidate=pc))
                if nxt<=fp:break
                fp=nxt
            except Exception as ex:
                row['frame_error']=str(ex);break
        row['raw_frames']=frames
        row['caller_scope']='bounded raw frame cells; no executed call or return established'
        emit('RAW_PC',row)
    emit('RAW_SAMPLE_COMPLETE',dict(monotonic=time.monotonic()))
    # Synthetic timeout qualification only: entered after attached-ready and raw flush.
    if hold:
        while time.monotonic()<deadline+1:time.sleep(.01)


def post_marker_snapshot(cursor,attempt,expected,suffix,digest,timeout=20,*,
                         deadline=None,clock=None,evidence=None,reserve=1.0,hold=False,
                         on_stream=None,startup_context=None,selected=False,selected_fixture=None,consumer=None,current_operation=False,absence=None,verifier=False,catalogue=False):
    """One absolute deadline includes authentication, GDB and live verification.

    Files, rather than pipes, retain bytes even if a postcheck raises. Optional
    immutable offline frame proof is omitted; original-image authentication stays.
    reserve is a qualification input, not an assertion of measured readiness.
    """
    import math
    started=time.monotonic()
    if deadline is None:deadline=started+timeout  # host fixture API only
    if evidence is None:raise ValueError('durable evidence directory required')
    evidence=Path(evidence);evidence.mkdir(parents=True,exist_ok=False)
    receipt=dict(started=started,deadline=deadline,reserve=reserve,phases=[],success=False)
    def persist():
        # Publish complete visible records without durability-only latency in
        # the live deadline (repository policy 44acdea). Raw streams stay open
        # and unbuffered; this makes no power-loss durability guarantee.
        pending=evidence/'result.pending'
        with pending.open('w') as out:
            json.dump(receipt,out);out.flush()
        pending.replace(evidence/'result.json')
    def phase(name):
        row=dict(phase=name,monotonic=time.monotonic());receipt['phases'].append(row)
        with (evidence/'phases.jsonl').open('a') as out:
            out.write(json.dumps(row)+'\n');out.flush()
        persist()
    def remaining(reserved=0):
        left=deadline-time.monotonic()-reserved
        if left<=0:raise TimeoutError('shared deadline exhausted')
        return left
    token=None;proc=None;catalogue_monitor=None;catalogue_sample_at=0.
    try:
        phase('gate-start')
        if not math.isfinite(deadline) or not math.isfinite(reserve) or reserve<=0:raise ValueError('invalid deadline/reserve')
        if clock is not None:
            local_clock=clock_identity()
            if any(clock.get(k)!=local_clock[k] for k in ('boot','offsets')):raise RuntimeError('shared clock mismatch')
            receipt['clock']=dict(controller=clock,observer=local_clock)
        remaining(reserve)
        gate=(startup_census_gate(startup_context,attempt,expected,suffix,digest) if startup_context is not None
              else marker_gate(cursor,attempt,expected,suffix,digest))
        if gate is None:raise RuntimeError('fresh same-PID marker absent')
        receipt['gate']=gate;phase('gate-complete');remaining(reserve)
        if catalogue and startup_context and startup_context.get('catalogue_monitor'):
            catalogue_monitor=startup_context['catalogue_monitor']
            receipt['catalogue_daemon']=catalogue_daemon_progress(catalogue_monitor,evidence,fixture=selected_fixture is not None);persist()
            if receipt['catalogue_daemon']['terminal']:raise RuntimeError('catalogue daemon stopped before lookup arm')
            catalogue_sample_at=time.monotonic()+.2
        token=os.pidfd_open(expected['pid'])
        present_image(expected,suffix,digest);remaining(reserve)
        if startup_context is not None:startup_census_gate(startup_context,attempt,expected,suffix,digest)
        sample_deadline=(deadline if selected else min(deadline,started+timeout))-reserve
        command=['gdb','-q','-nx','-batch','-ex','set pagination off',
                 '-ex','set auto-load off','-ex','set debuginfod enabled off',
                 '-ex','set auto-solib-add off',
                 '-ex','handle SIG35 nostop noprint pass','-ex',('handle SIGTRAP stop print nopass' if selected else 'handle SIGTRAP nostop noprint pass'),
                 '-ex','attach '+str(expected['pid']),
                 '-ex',"python import sys;sys.path.insert(0,"+repr(str(Path(__file__).resolve().parent))+");import observe_display_backboardd_hid as h;"+("h.catalogue_watch("+repr(sample_deadline)+","+repr(expected)+",fixture="+repr(selected_fixture)+")" if catalogue else "h.verifier_watch("+repr(sample_deadline)+","+repr(expected)+",fixture="+repr(selected_fixture)+",absence="+repr(absence)+")" if verifier else "h.startup_current_operation("+repr(sample_deadline)+","+repr(expected)+",fixture="+repr(selected_fixture)+",absence="+repr(absence)+")" if current_operation else "h.consumer_watch("+repr(sample_deadline)+","+repr(expected)+","+repr(consumer)+",fixture="+repr(selected_fixture)+")" if consumer is not None else "h.selected_syscall("+repr(sample_deadline)+","+repr(expected)+",fixture="+repr(selected_fixture)+")" if selected else "h.snapshot_pcs("+repr(sample_deadline)+",hold="+repr(hold)+")"),'-ex','detach']
        receipt['command']=command;phase('dispatch');remaining(reserve)
        with (evidence/'raw.stdout').open('wb',buffering=0) as out,(evidence/'raw.stderr').open('wb',buffering=0) as err:
            remaining(reserve)
            proc=subprocess.Popen(command,stdout=out,stderr=err)
            receipt['debugger']=process_lifetime(proc.pid)
            receipt['timed_out']=False
            entry_armed=None;entry_stopped=False
            while proc.poll() is None:
                if selected and (selected_fixture is None or selected_fixture.get('deadline_stop')):
                    raw=(evidence/'raw.stdout').read_text(errors='replace')
                    if 'SELECTED_ARMED ' in raw and entry_armed is None:entry_armed=time.monotonic()
                    # Leave the existing reserve for stop/proof/detach before the
                    # debugger deadline; the outer reserve remains unchanged.
                    stop_at=sample_deadline-reserve
                    if entry_armed is not None and not entry_stopped and time.monotonic()>=stop_at:
                        if process_lifetime(expected['pid'])!=expected:raise RuntimeError('entry stop birth changed')
                        signal.pidfd_send_signal(token,signal.SIGSTOP)
                        receipt['bounded_entry_stop']=dict(monotonic=time.monotonic(),armed=entry_armed,scheduled=stop_at,sample_deadline=sample_deadline,reserve=reserve,lifetime=expected)
                        entry_stopped=True;persist()
                if consumer is not None and consumer.get('input_complete') and not entry_stopped:
                    completion=completed_whole_input(evidence,consumer,expected,selected_fixture)
                    if completion is not None:
                        if process_lifetime(expected['pid'])!=expected:raise RuntimeError('whole input stop birth changed')
                        signal.pidfd_send_signal(token,signal.SIGSTOP);entry_stopped=True
                        receipt['completed_input_stop']=completion;persist()
                if on_stream is not None:on_stream(evidence,proc)
                if catalogue_monitor and not entry_stopped and time.monotonic()>=catalogue_sample_at and time.monotonic()<sample_deadline-2*reserve:
                    receipt['catalogue_daemon']=catalogue_daemon_progress(catalogue_monitor,evidence,fixture=selected_fixture is not None);catalogue_sample_at=time.monotonic()+.2;persist()
                    if receipt['catalogue_daemon']['terminal']:
                        if process_lifetime(expected['pid'])!=expected:raise RuntimeError('catalogue daemon stop target birth changed')
                        signal.pidfd_send_signal(token,signal.SIGSTOP);entry_stopped=True
                        receipt['catalogue_daemon_terminal_stop']=dict(monotonic=time.monotonic(),scope='actual selected daemon terminal ends lookup watch; same UI lifetime continues after live detach');persist()
                if time.monotonic()>=sample_deadline:
                    receipt['timed_out']=True;proc.kill();break
                time.sleep(min(.005,max(.0001,sample_deadline-time.monotonic())))
            proc.wait(timeout=remaining())
        receipt.update(exit_code=124 if receipt['timed_out'] else proc.returncode,
                       stdout=(evidence/'raw.stdout').read_text(errors='replace'),
                       stderr=(evidence/'raw.stderr').read_text(errors='replace'))
        phase('debugger-exited')  # visible captured bytes BEFORE any postcheck
        remaining()
        if process_lifetime(expected['pid'])!=expected:raise RuntimeError('live birth changed before task census')
        tasks=[]
        for task in (Path('/proc')/str(expected['pid'])/'task').iterdir():
            remaining()
            status=(task/'status').read_text();tracer=next(l.split()[1] for l in status.splitlines() if l.startswith('TracerPid:'))
            tasks.append(dict(tid=int(task.name),tracer=tracer))
            receipt['untraced_tasks']=tasks;persist()
            if tracer!='0':raise RuntimeError('snapshot task remains traced')
        if not tasks:raise RuntimeError('empty live task census')
        if process_lifetime(expected['pid'])!=expected:raise RuntimeError('live birth changed after task census')
        receipt['after']=present_image(expected,suffix,digest)
        if startup_context is None:cursor.suffix(attempt)
        remaining();phase('live-detach-verified')
        if selected and not any(json.loads(l.split(' ',1)[1]).get('selected_return') or json.loads(l.split(' ',1)[1]).get('attach_coverage') for l in receipt['stdout'].splitlines() if l.startswith('RAW_SAMPLE_COMPLETE ')):raise RuntimeError('snapshot incomplete selected successor')
        if receipt['exit_code'] or 'RAW_SAMPLE_COMPLETE ' not in receipt['stdout'] or 'detached' not in receipt['stdout'].lower():raise RuntimeError('snapshot incomplete')
        if startup_context is not None:
            # File attribution only AFTER verified live detach, retaining the actual PC image.
            modules={}
            for line in receipt['stdout'].splitlines():
                if not line.startswith('RAW_PC '):continue
                raw=json.loads(line.split(' ',1)[1]);mapping=raw.get('rip_mapping')
                if not mapping:continue
                fields=mapping.split(maxsplit=5)
                if len(fields)<6 or not fields[5].startswith('/'):continue
                path=fields[5]
                if path in modules:continue
                remaining()
                file=Path('/proc')/str(expected['pid'])/'root'/path.lstrip('/')
                with file.open('rb') as stream:module_sha=hashlib.file_digest(stream,'sha256').hexdigest()
                from observer_mapped_image import checked_image_site
                with (Path('/proc')/str(expected['pid'])/'mem').open('rb',buffering=0) as mem:
                    def read(address,size):mem.seek(address);return mem.read(size)
                    modules[path]=checked_image_site(expected['pid'],mapping,path,raw['registers']['rip'],module_sha,read)
                modules[path]['authenticated_monotonic']=time.monotonic()
                remaining()
            receipt['post_detach_pc_modules']=modules
            candidates=[]
            for line in receipt['stdout'].splitlines():
                if not line.startswith('RAW_PC '):continue
                raw=json.loads(line.split(' ',1)[1]);mapping=raw.get('rip_mapping')
                if not mapping:continue
                path=mapping.split(maxsplit=5)[-1];module=modules.get(path)
                if module and module['sha256']=='d4d4ccae837448409615f226290497e8d3ce98f3e64591df07fea67afe1e7f5f':
                    try:
                        data=(Path('/proc')/str(expected['pid'])/'root'/path.lstrip('/')).read_bytes()
                        candidates.append(validate_dyld_candidate(raw,module,data))
                    except Exception as ex:candidates.append(dict(error=str(ex)))
            receipt['caller_candidates']=candidates
        receipt['success']=True;persist();return receipt
    except Exception as ex:
        receipt['error']=str(ex);phase('failure')
        raise RuntimeError('snapshot failed: '+json.dumps(receipt)) from ex
    finally:
        if proc is not None and proc.poll() is None:
            proc.kill()  # emergency cleanup is recorded, never called live detach
            receipt['emergency_kill']=True;persist()
        if token is not None:os.close(token)


def arm(sites):
    """Runs in GDB. Hardware breakpoints preserve Apple text bytes."""
    import gdb
    class Site(gdb.Breakpoint):
        def __init__(self,name,address):
            self.label=name
            super().__init__('*'+hex(address),type=gdb.BP_HARDWARE_BREAKPOINT,internal=False)
        def stop(self):
            gdb.write('HID_SITE '+self.label+'\n')
            gdb.execute('info registers rip rdi rsi rdx rcx rax')
            gdb.execute('bt 12')
            return False
    for name,address in sites.items():Site(name,address)
    gdb.write('HID_OBSERVER_ARMED\n')

def gdb_command(pid,sites):
    module=Path(__file__).resolve()
    return ['gdb','-q','-nx','-batch','-p',str(pid),'-ex','set pagination off','-ex','handle SIG35 nostop noprint pass','-ex','handle SIGTRAP nostop noprint pass','-ex',"python import sys;sys.path.insert(0,"+repr(str(module.parent))+");import observe_display_backboardd_hid as h;h.arm("+repr(sites)+")",'-ex','continue','-ex','thread apply all bt 10','-ex','detach']

def attach(pid,birth):
    from observer_mapped_image import checked_image_site
    row=identity(pid,birth);p=Path('/proc')/str(pid)
    line=next(x for x in row['maps'].splitlines() if '/SimulatorHID.framework/SimulatorHID' in x and 'r-x' in x)
    base=int(line.split('-')[0],16)
    canonical=Path(line.split(maxsplit=5)[5]); digest=hashlib.sha256(canonical.read_bytes()).hexdigest()
    sites={n:base+v for n,v in SITES.items()}
    with (p/'mem').open('rb',buffering=0) as mem:
        def read(address,count):mem.seek(address);return mem.read(count)
        row['proof']={n:checked_image_site(pid,row['maps'],'/SimulatorHID.framework/SimulatorHID',v,digest,read) for n,v in sites.items()}
    with (p/'mem').open('rb',buffering=0) as mem:
        def read(address,count):mem.seek(address);return mem.read(count)
        line=next(x for x in row['maps'].splitlines() if x.endswith('/RuntimeRoot/usr/libexec/backboardd') and 'r-x' in x)
        address=int(line.split('-')[0],16);canonical=Path(line.split(maxsplit=5)[5]);digest=hashlib.sha256(canonical.read_bytes()).hexdigest()
        row['original_backboardd_proof']=checked_image_site(pid,row['maps'],'/RuntimeRoot/usr/libexec/backboardd',address,digest,read)
    assert identity(pid,birth)['namespace']==row['namespace']
    print(json.dumps(row),flush=True)
    return subprocess.call(gdb_command(pid,sites))

def initialization_command(pid, entry, loader=None, selected_header=False):
    from observe_display_hid_registrar import gdb_command as command
    command=[arg.replace('r.selection_trace()', 'r.selection_trace('+repr([(entry,'backboardd_main')])+(', loader='+repr(loader) if loader is not None else '')+')') for arg in command(pid,True)]
    if selected_header:
        command=[arg.replace('r.selection_trace(', 'import observe_display_backboardd_hid as h;import functools;h.arm_loader=functools.partial(h.arm_loader,selected_header=True);r.selection_trace(') for arg in command]
    return command


def initialize(pid,birth,selected_header=False):
    import signal
    from observe_display_hid_parent import main_address
    token=os.pidfd_open(pid)
    try:
        row=identity(pid,birth)
        signal.pidfd_send_signal(token,signal.SIGSTOP)
        end=time.monotonic()+3
        while Path(f'/proc/{pid}/stat').read_text().rsplit(')',1)[1].split()[0] not in ('T','t'):
            if time.monotonic()>end:raise TimeoutError('backboardd stop')
            time.sleep(.001)
        row=passive_identity(row)
        line=next(x for x in row['maps'].splitlines() if x.endswith('/RuntimeRoot/usr/libexec/backboardd') and 'r-x' in x)
        image=Path(f'/proc/{pid}/root')/line.split(maxsplit=5)[5].lstrip('/')
        entry=main_address(image,int(line.split('-')[0],16))
        print('INITIALIZATION_IDENTITY '+json.dumps(dict(identity=row,entry=entry)),flush=True)
        maps=row['maps']
        line=next(x.split(maxsplit=5) for x in maps.splitlines() if 'x' in x.split()[1] and x.endswith('/usr/lib/dyld'))
        dyld=Path(f'/proc/{pid}/root')/line[5].lstrip('/')
        assert hashlib.sha256(dyld.read_bytes()).hexdigest()=='d4d4ccae837448409615f226290497e8d3ce98f3e64591df07fea67afe1e7f5f'
        address=int(line[0].split('-')[0],16)+960329-int(line[2],16)
        return subprocess.call(initialization_command(pid,entry,address,selected_header))
    finally:
        try:signal.pidfd_send_signal(token,signal.SIGCONT)
        except ProcessLookupError:pass
        os.close(token)


SELECTED_SUFFIX='/RuntimeRoot/usr/lib/dyld_sim'
SELECTED_SHA='45e2b52ae13d2b86ed8e8076d7339dd3dc2bf64f61d1ab35d150d043a9775e9b'
SELECTED_HOST_SHA='d4d4ccae837448409615f226290497e8d3ce98f3e64591df07fea67afe1e7f5f'
SELECTED_SITES=(960329,1048709,1048714)
SELECTED_STUB=bytes.fromhex('8b4424084989ca')
SELECTED_SAMPLE='fade0c020000144b0002040000000000000000ab00000058000000020000009d0009c3b02002000c000000000000000000000000000000000000000000000000'

def arm_loader(gdb, address, proof, emit, read, reg, post_read=False, selected_header=False):
    """Four reads at one authenticated syscall site; no syscall-wide tracing."""
    import struct
    if post_read and selected_header:raise ValueError('selected header conflicts with post-read')
    pid=gdb.selected_inferior().pid
    lifetime=(Path(f'/proc/{pid}/stat').read_text().rsplit(')',1)[1].split()[19],os.readlink(f'/proc/{pid}/ns/pid'))
    selected_armed=False;selected_done=False;selected_thread=None
    assert read(address,3)==b'\x0f\x05\xc3'
    pending={}; completed=0; hooks=[]; other={}; other_count=0; caller_count=0; post_armed=False; post_pending=None; post_done=False
    class Return(gdb.Breakpoint):
        def __init__(self,pc,entry):
            self.entry=entry
            super().__init__('*'+hex(pc),type=gdb.BP_HARDWARE_BREAKPOINT,internal=True)
        def stop(self):
            nonlocal caller_count, post_armed, selected_armed, selected_thread
            entry=self.entry
            if list(gdb.selected_thread().ptid)!=entry['thread'] or reg('rsp')!=entry['rsp']+8:
                if entry.get('selected_header'):raise RuntimeError('selected caller thread/stack mismatch')
                return False
            if entry.get('selected_header'):
                current=proof(reg('rip'))
                if current['sha256']!=SELECTED_HOST_SHA or current['file_offset']!=SELECTED_SITES[2]:raise RuntimeError('selected caller mapping mismatch')
                if (Path(f'/proc/{pid}/stat').read_text().rsplit(')',1)[1].split()[19],os.readlink(f'/proc/{pid}/ns/pid'))!=lifetime:raise RuntimeError('selected caller lifetime mismatch')
            emit('LOADER_CALLER_RETURN',entry=entry,proof=proof(reg('rip')),result=reg('rax'),rsp=reg('rsp'))
            self.enabled=False
            caller_count+=1
            if selected_header and caller_count==4:
                selected_armed=True;selected_thread=entry['thread']
                emit('LOADER_SELECTED_ARMED',thread=entry['thread'],caller_returns=caller_count,active=3,maximum=4)
            if entry.get('selected_header'):
                emit('LOADER_SELECTED_CALLER_RETURN',entry=entry,proof=proof(reg('rip')),result=reg('rax'),rsp=reg('rsp'))
            if post_read and caller_count==4:
                post_armed=True
                emit('LOADER_POST_ARMED',thread=entry['thread'],rsp=reg('rsp'),caller_returns=caller_count,limit=1)
            return False
    class Read(gdb.Breakpoint):
        def __init__(self,pc,phase):
            self.phase=phase
            super().__init__('*'+hex(pc),type=gdb.BP_HARDWARE_BREAKPOINT,internal=True)
        def stop(self):
            nonlocal completed, other_count, post_pending, post_done, selected_done
            tid=gdb.selected_thread().ptid[1]
            if self.phase=='entry':
                if post_armed and not post_done:
                    if post_pending is not None:raise RuntimeError('overlapping post-read operation')
                    pc=struct.unpack('<Q',read(reg('rsp'),8))[0]
                    post_pending=dict(thread=list(gdb.selected_thread().ptid),rsp=reg('rsp'),syscall=reg('rax'),
                        instruction=proof(address),caller=proof(pc-5),return_proof=proof(pc),
                        registers={r:reg(r) for r in ('rdi','rsi','rdx','r10','r8','r9')})
                    if post_pending['syscall'] in (0,1,3,17,18):
                        fd=reg('rdi');path=Path(f'/proc/{pid}/fd/{fd}')
                        try:
                            st=path.stat()
                            post_pending['descriptor']=dict(path=os.readlink(path),inode=st.st_ino,device=st.st_dev,
                                fdinfo=Path(f'/proc/{pid}/fdinfo/{fd}').read_text())
                        except OSError as ex:post_pending['descriptor_error']=str(ex)
                    emit('LOADER_POST_ENTRY',**post_pending)
                    return False
                selected=selected_header and selected_armed and not selected_done and reg('rax')==17 and reg('r10')==656340 and reg('rdx')==64
                if selected_header and completed>=4 and not selected:return False
                if reg('rax')!=17:
                    if other_count<4:
                        row=dict(thread=list(gdb.selected_thread().ptid),rsp=reg('rsp'),syscall=reg('rax'),instruction=proof(address),registers={r:reg(r) for r in ('rdi','rsi','rdx','r10','r8','r9')})
                        other[tid]=row;other_count+=1;emit('LOADER_OTHER_ENTRY',**row)
                    return False
                if completed>=4 and not selected:return False
                fd=reg('rdi');offset=reg('r10');proc=Path(f'/proc/{pid}')
                if selected:
                    try:target_path=os.readlink(proc/'fd'/str(fd))
                    except OSError:return False
                    if not target_path.endswith(SELECTED_SUFFIX):return False
                path=proc/'fd'/str(fd);st=path.stat()
                with path.open('rb') as f:
                    digest=hashlib.file_digest(f,'sha256').hexdigest()
                    f.seek(offset);sample=f.read(min(reg('rdx'),256))
                    assert (os.fstat(f.fileno()).st_ino,os.fstat(f.fileno()).st_dev)==(st.st_ino,st.st_dev)
                assert (path.stat().st_ino,path.stat().st_dev)==(st.st_ino,st.st_dev)
                pc=struct.unpack('<Q',read(reg('rsp'),8))[0]
                call=read(pc-5,5)
                row=dict(thread=list(gdb.selected_thread().ptid),rsp=reg('rsp'),fd=fd,offset=offset,count=reg('rdx'),buffer=reg('rsi'),
                         descriptor=dict(path=os.readlink(path),inode=st.st_ino,device=st.st_dev,sha256=digest,fdinfo=(proc/'fdinfo'/str(fd)).read_text(),sample_hex=sample.hex()),
                         instruction=proof(address),caller=proof(pc-5),return_proof=proof(pc),call_hex=call.hex(),
                         direct_target=pc+struct.unpack('<i',call[1:])[0] if call[0]==0xe8 else None,
                         birth=(proc/'stat').read_text().rsplit(')',1)[1].split()[19],namespace=os.readlink(proc/'ns/pid'))
                if selected:
                    if row['thread']!=selected_thread:raise RuntimeError('selected entry thread mismatch')
                    if (row['birth'],row['namespace'])!=lifetime:raise RuntimeError('selected lifetime mismatch')
                    if digest!=SELECTED_SHA or sample.hex()!=SELECTED_SAMPLE:raise RuntimeError('selected original descriptor mismatch')
                    for site,expected in ((row['instruction'],SELECTED_SITES[0]),(row['caller'],SELECTED_SITES[1]),(row['return_proof'],SELECTED_SITES[2])):
                        if site['sha256']!=SELECTED_HOST_SHA or site['file_offset']!=expected:raise RuntimeError('selected mapped site mismatch')
                    if call[0]!=0xe8 or row['direct_target']!=address-len(SELECTED_STUB) or read(address-len(SELECTED_STUB),len(SELECTED_STUB))!=SELECTED_STUB:raise RuntimeError('selected wrapper mismatch')
                    row['wrapper']=proof(address-len(SELECTED_STUB));row['selected_header']=True
                if pending:raise RuntimeError('overlapping bounded loader reads')
                for old in hooks[2:]:old.delete()
                del hooks[2:]
                hooks.append(Return(pc,row));pending[tid]=row
                emit('LOADER_SELECTED_ENTRY' if selected else 'LOADER_READ_ENTRY',**row)
            elif post_pending is not None:
                if list(gdb.selected_thread().ptid)!=post_pending['thread'] or reg('rsp')!=post_pending['rsp']:
                    raise RuntimeError('post-read return identity mismatch')
                emit('LOADER_POST_RETURN',entry=post_pending,result=reg('rax'),instruction=proof(address+2))
                post_pending=None;post_done=True
                hooks[0].enabled=False;hooks[1].enabled=False
            elif tid in other:
                row=other.pop(tid)
                if reg('rsp')!=row['rsp']:raise RuntimeError('shared syscall return stack mismatch')
                emit('LOADER_OTHER_RETURN',entry=row,result=reg('rax'),instruction=proof(address+2))
            elif tid in pending:
                row=pending.pop(tid)
                if list(gdb.selected_thread().ptid)!=row['thread'] or reg('rsp')!=row['rsp']:raise RuntimeError('loader return thread/stack mismatch')
                if row.get('selected_header'):
                    if (Path(f'/proc/{pid}/stat').read_text().rsplit(')',1)[1].split()[19],os.readlink(f'/proc/{pid}/ns/pid'))!=lifetime:raise RuntimeError('selected return lifetime mismatch')
                    st=Path(f'/proc/{pid}/fd/{row["fd"]}').stat()
                    if (st.st_ino,st.st_dev)!=(row['descriptor']['inode'],row['descriptor']['device']):raise RuntimeError('selected stale descriptor')
                    if reg('rax')!=64 or read(row['buffer'],64).hex()!=SELECTED_SAMPLE:raise RuntimeError('selected output mismatch')
                    site=proof(address+2)
                    if site['sha256']!=SELECTED_HOST_SHA or site['file_offset']!=SELECTED_SITES[0]+2:raise RuntimeError('selected return mapping mismatch')
                    selected_done=True
                else:completed+=1
                emit('LOADER_SELECTED_RETURN' if row.get('selected_header') else 'LOADER_READ_RETURN',entry=row,result=reg('rax'),instruction=proof(address+2),buffer_hex=read(row['buffer'],min(max(reg('rax'),0),256)).hex())
                if selected_done or (completed>=4 and not post_read and not selected_header):
                    hooks[0].enabled=False;hooks[1].enabled=False
            return False
    hooks.extend([Read(address,'entry'),Read(address+2,'return')])
    emit('LOADER_ARMED',instruction=proof(address),limit=4,post_read=post_read)
    def finish():
        emit('LOADER_FINAL',reads=completed,caller_returns=caller_count,post_armed=post_armed,
             post_done=post_done,unmatched_post=post_pending,unmatched_reads=list(pending.values()),unmatched_other=list(other.values()))
    return finish


PARENT_DYLD_SHA='d4d4ccae837448409615f226290497e8d3ce98f3e64591df07fea67afe1e7f5f'
MEDIA_SUFFIX='/RuntimeRoot/System/Library/Frameworks/MediaToolbox.framework/MediaToolbox'

def parent_read_selected(syscall,path,offset,count):
    return syscall==17 and path.endswith(MEDIA_SUFFIX) and offset==7230720 and count==256

def arm_parent_read(address,proof,emit,read,reg):
    """One selected pair; two slots, with syscall-return reused for caller."""
    import gdb
    import struct
    pid=gdb.selected_inferior().pid
    pending=None;completed=False;caller_done=False;hooks=[]
    def descriptor(fd):
        path=Path(f'/proc/{pid}/fd/{fd}');st=path.stat()
        with path.open('rb') as f:
            digest=hashlib.file_digest(f,'sha256').hexdigest()
            f.seek(7230720);sample=f.read(256)
            assert (os.fstat(f.fileno()).st_ino,os.fstat(f.fileno()).st_dev)==(st.st_ino,st.st_dev)
        assert (path.stat().st_ino,path.stat().st_dev)==(st.st_ino,st.st_dev)
        return dict(path=os.readlink(path),inode=st.st_ino,device=st.st_dev,sha256=digest,sample_hex=sample.hex())
    class Hook(gdb.Breakpoint):
        def __init__(self,pc,phase):
            self.phase=phase
            super().__init__('*'+hex(pc),type=gdb.BP_HARDWARE_BREAKPOINT,internal=True)
        def stop(self):
            nonlocal pending,completed,caller_done
            tid=list(gdb.selected_thread().ptid)
            if self.phase=='entry':
                if pending or completed:return False
                try:path=os.readlink(f'/proc/{pid}/fd/{reg("rdi")}')
                except OSError:return False
                if not parent_read_selected(reg('rax'),path,reg('r10'),reg('rdx')):return False
                rsp=reg('rsp');pc=struct.unpack('<Q',read(rsp,8))[0];call=read(pc-5,5)
                if call[0]!=0xe8:raise RuntimeError('selected caller is not direct E8')
                target=pc+struct.unpack('<i',call[1:])[0]
                if target not in (address-7,address-10):raise RuntimeError('selected direct target mismatch')
                stub=read(target,address-target)
                if stub not in (bytes.fromhex('8b4424084989ca'),bytes.fromhex('4989ca48c7c011000000')):raise RuntimeError('selected syscall wrapper mismatch')
                pending=dict(thread=tid,rsp=rsp,fd=reg('rdi'),buffer=reg('rsi'),saved_return=pc,
                    registers={r:reg(r) for r in ('rax','rdi','rsi','rdx','r10','r8','r9')},
                    descriptor=descriptor(reg('rdi')),instruction=proof(address),caller=proof(pc-5),
                    return_proof=proof(pc),call_hex=call.hex(),direct_target=target,target_proof=proof(target),stub_hex=stub.hex(),
                    birth=Path(f'/proc/{pid}/stat').read_text().rsplit(')',1)[1].split()[19],namespace=os.readlink(f'/proc/{pid}/ns/pid'))
                emit('PARENT_READ_ENTRY',**pending)
            elif pending and tid==pending['thread']:
                expected=pending['rsp']+(8 if self.phase=='caller' else 0)
                if reg('rsp')!=expected:raise RuntimeError('selected return stack mismatch')
                if self.phase=='return':
                    fresh=descriptor(pending['fd'])
                    if fresh!=pending['descriptor']:raise RuntimeError('selected descriptor changed')
                    result=reg('rax');result=result-(1<<64) if result>=1<<63 else result
                    emit('PARENT_READ_RETURN',entry=pending,result=result,descriptor=fresh,
                        buffer_hex=read(pending['buffer'],min(max(result,0),256)).hex(),instruction=proof(address+2))
                    completed=True
                    hooks[0].enabled=False;self.enabled=False
                    hooks.append(Hook(pending['saved_return'],'caller'))
                    emit('PARENT_SLOT_REUSE',active=3,maximum=4)
                else:
                    emit('PARENT_CALLER_RETURN',entry=pending,result=reg('rax'),rsp=reg('rsp'),proof=proof(reg('rip')))
                    caller_done=True;pending=None;self.enabled=False
                    emit('PARENT_READ_REMOVED',active=2,maximum=4)
            return False
    hooks.extend([Hook(address,'entry'),Hook(address+2,'return')])
    emit('PARENT_READ_ARMED',instruction=proof(address),active=4,maximum=4)
    def finish():
        emit('PARENT_READ_FINAL',completed=completed,caller_done=caller_done,pending=pending)
        for hook in hooks:
            if hook.is_valid():hook.delete()
    return finish


def watch_initialization(ready,selected_header=False):
    """Arm before parent launch; mapping polling cannot exclude an earlier main."""
    Path(ready).write_text('watching\n')
    end=time.monotonic()+410
    while time.monotonic()<end:
        for row in census():
            if row['argv'].strip().endswith('/usr/libexec/backboardd'):
                print('EARLY_DISCOVERY '+json.dumps(row),flush=True)
                return initialize(row['pid'],row['birth'],selected_header)
        time.sleep(.01)
    raise TimeoutError('early backboardd mapping watch expired')


def proxy_join(rows):
    """Only a backboardd-labelled proxy with an original mapped parent qualifies."""
    from observe_display_hid_parent import parent_mapping
    for row in rows:
        if row['argv'].split()!=['xpcproxy_sim','com.apple.backboardd']:continue
        if not any(l.endswith('/RuntimeRoot/usr/libexec/xpcproxy_sim') and 'x' in l.split()[1] for l in row['maps'].splitlines()):continue
        status=dict(l.split(':',1) for l in row['status'].splitlines() if ':' in l)
        parent=next((p for p in rows if p['pid']==int(status['PPid']) and p['namespace']==row['namespace'] and parent_mapping(p['maps'])),None)
        if parent is not None:return dict(proxy=row,parent=parent,nspid=status['NSpid'].split())
    return None


def watch_proxy(ready, post_read=False, parent_operation=False):
    import signal
    from observe_display_hid_parent import proxy_command
    Path(ready).write_text('watching\n');end=time.monotonic()+410
    while time.monotonic()<end:
        joined=proxy_join(census())
        if joined:
            if parent_operation:
                print('PROXY_FIRST_OBSERVED '+json.dumps(dict(joined,monotonic=time.monotonic())),flush=True)
                return 0
            row=joined['proxy'];pid=row['pid'];token=os.pidfd_open(pid)
            try:
                assert Path(f'/proc/{pid}/stat').read_text().rsplit(')',1)[1].split()[19]==row['birth']
                signal.pidfd_send_signal(token,signal.SIGSTOP)
                deadline=time.monotonic()+3
                while Path(f'/proc/{pid}/stat').read_text().rsplit(')',1)[1].split()[0] not in ('T','t'):
                    if time.monotonic()>deadline:raise TimeoutError('proxy stop')
                    time.sleep(.001)
                current=proxy_join(census())
                assert current and current['proxy']['pid']==pid and current['proxy']['birth']==row['birth']
                assert current['parent']['birth']==joined['parent']['birth']
                maps=current['proxy']['maps']
                line=next(l.split(maxsplit=5) for l in maps.splitlines() if l.endswith('/usr/lib/dyld') and 'x' in l.split()[1])
                image=Path(f'/proc/{pid}/root')/line[5].lstrip('/')
                assert hashlib.sha256(image.read_bytes()).hexdigest()=='d4d4ccae837448409615f226290497e8d3ce98f3e64591df07fea67afe1e7f5f'
                loader=int(line[0].split('-')[0],16)+960329-int(line[2],16)
                print('PROXY_JOIN '+json.dumps(dict(current,monotonic=time.monotonic(),pidfd=token,before_stop=joined)),flush=True)
                return subprocess.call(proxy_command(pid,loader,post_read))
            finally:
                try:signal.pidfd_send_signal(token,signal.SIGCONT)
                except ProcessLookupError:pass
                os.close(token)
        time.sleep(.01)
    raise TimeoutError('joined backboardd proxy not observed')


def validate_synthetic_image(image):
    """Explicit authored ELF only; never relax the default Apple image gate."""
    path=Path(image['path'])
    if not path.is_absolute() or not str(path).startswith('/mnt/DATA/xsim-linux-cache/display-backboardd-hid-container-deadline-20261030-r24/'):
        raise ValueError('synthetic image outside granted topic')
    stat=path.stat()
    if stat.st_mode & 0o222 or stat.st_size!=image['size']:
        raise ValueError('synthetic image mode/size mismatch')
    with path.open('rb') as stream:
        if stream.read(4)!=b'\x7fELF':raise ValueError('synthetic image is not ELF')
        stream.seek(0)
        if hashlib.file_digest(stream,'sha256').hexdigest()!=image['sha256']:
            raise ValueError('synthetic image digest mismatch')
    return str(path),image['sha256']

def execute_marker_request(path, request=None):
    if request is None:request=json.loads(path.read_text())
    cursor=None
    try:
        mode=request.get('mode','post-marker')
        if mode not in ('post-marker','startup-census','selected-hardware','catalogue'):raise ValueError('unknown snapshot mode')
        if mode=='post-marker':
            cursor=MarkerCursor(request['log'],request['attempt'])
            cursor.offset=request['offset'];cursor.prefix=bytes.fromhex(request['prefix_hex'])
            if (cursor.stat.st_dev,cursor.stat.st_ino)!=(request['device'],request['inode']):raise RuntimeError('marker log replaced before authentication')
        image=request.get('synthetic_image')
        suffix,digest=UI_IMAGES['SpringBoard'] if mode=='catalogue' else ('/RuntimeRoot/usr/libexec/backboardd',BACKBOARDD_SHA)
        if image is not None:
            suffix,digest=validate_synthetic_image(image)
            if request.get('selected_fixture') and any(request['selected_fixture'].get(k)!=image[k] for k in ('path','sha256')):
                raise ValueError('selected fixture image mismatch')
        print(json.dumps(post_marker_snapshot(cursor,request['attempt'],request['lifetime'],suffix,digest,deadline=request['deadline'],clock=request['clock'],evidence=request['evidence'],reserve=request['reserve'],hold=request.get('synthetic_hold',False) if image else False,startup_context=request['startup_context'] if mode in ('startup-census','selected-hardware','catalogue') else None,selected=mode in ('selected-hardware','catalogue'),selected_fixture=request.get('selected_fixture') if image else None,consumer=request.get('consumer_endpoint'),current_operation=request.get('current_operation',False),absence=dict(log=request['input_log'],before=request['input_log_before']) if request.get('current_operation') else None,verifier=request.get('verifier_profile',False),catalogue=mode=='catalogue')),flush=True)
    except Exception as ex:
        directory=Path(request['evidence']);directory.mkdir(parents=True,exist_ok=True)
        with (directory/'request-failure.json').open('x') as out:
            # Match successful capture publication: visible bytes, without a
            # durability-only disk flush inside the unchanged live deadline.
            json.dump(dict(error=str(ex),monotonic=time.monotonic()),out);out.flush()
        raise
    finally:
        if cursor is not None:cursor.close()

def supervise_marker_request(path, deadline):
    """Remote subreaper supervises request I/O, authentication and GDB together.

    Process-group ownership is created here, never inferred from a process name.
    Deadlines are measured supervision, not a hard real-time OS guarantee.
    Supervisor receipt I/O is still synchronous and explicitly outside the worker.
    """
    import ctypes, math, signal
    if deadline is None or not math.isfinite(deadline) or deadline<=time.monotonic():
        raise TimeoutError('remote deadline exhausted before worker')
    if ctypes.CDLL(None,use_errno=True).prctl(36,1,0,0,0):raise OSError('subreaper failed')
    readfd,writefd=os.pipe()
    ackread,ackwrite=os.pipe()
    child=os.fork()
    if child==0:
        os.close(ackwrite);os.close(readfd);os.setsid();os.write(writefd,b'1');os.close(writefd)
        os.read(ackread,1);os.close(ackread)
        try:
            request=json.loads(path.read_text())
            if request['deadline']!=deadline:raise ValueError('request deadline mismatch')
            execute_marker_request(path,request)
        except BaseException:
            import traceback
            traceback.print_exc();os._exit(1)
        os._exit(0)
    os.close(ackread);os.close(writefd)
    import select,sys
    armed=False;code=1
    receipt=dict(worker=None,deadline=deadline,attempt_path=str(path),armed=False,
                 reaped=[],cancelled=False,group_reaped=False)
    try:
        ready=select.select([readfd],[],[],max(0,deadline-time.monotonic()-.25))[0]
        armed=bool(ready and os.read(readfd,1)==b'1')
        receipt.update(armed=armed,worker=process_lifetime(child) if armed else None,
                       supervisor=process_lifetime(os.getpid()))
        print('REMOTE_OWNERSHIP '+json.dumps(receipt),file=sys.stderr,flush=True)
        if armed:os.write(ackwrite,b'1')
        while time.monotonic()<deadline-.25:
            pid,status=os.waitpid(child,os.WNOHANG)
            if pid:
                code=os.waitstatus_to_exitcode(status)
                receipt['reaped'].append(dict(pid=pid,status=status));break
            time.sleep(.005)
        else:receipt['cancelled']=True;code=124
    except BaseException as ex:
        receipt['error']=repr(ex);code=1
    finally:
        os.close(readfd);os.close(ackwrite)
        # The unreaped child pins its PID through the handshake. Once setsid
        # acknowledges, that session and adopted descendants belong to this fork.
        # No fallible lifetime/output check can skip this drain or signal a
        # replacement PID. A reaped leader is never individually signalled.
        leader_reaped=any(r['pid']==child for r in receipt['reaped'])
        while time.monotonic()<deadline:
            try:
                if armed:os.killpg(child,signal.SIGKILL)
                elif not leader_reaped:os.kill(child,signal.SIGKILL)
            except ProcessLookupError:pass
            try:pid,status=os.waitpid(-child if armed else child,os.WNOHANG)
            except ChildProcessError:
                receipt['group_reaped']=True;break
            if pid:
                receipt['reaped'].append(dict(pid=pid,status=status))
                if pid==child:leader_reaped=True
            else:time.sleep(.005)
        receipt['finished']=time.monotonic();receipt['overrun']=receipt['finished']>deadline
        if not receipt['group_reaped']:code=124
        # Atomic visible receipt, with no durability-only fsync in capture time.
        pending=path.with_suffix('.supervision.pending')
        previous=signal.getsignal(signal.SIGALRM)
        def publication_expired(*unused):raise TimeoutError('supervisor publication deadline')
        signal.signal(signal.SIGALRM,publication_expired)
        left=deadline-time.monotonic()
        if left<=0:raise TimeoutError('supervisor publication deadline')
        signal.setitimer(signal.ITIMER_REAL,left)
        try:
            receipt['publication_started']=time.monotonic()
            with pending.open('w') as out:json.dump(receipt,out);out.flush()
            pending.replace(path.with_suffix('.supervision.json'))
        finally:
            signal.setitimer(signal.ITIMER_REAL,0)
            signal.signal(signal.SIGALRM,previous)
    return code if not receipt['overrun'] and time.monotonic()<=deadline else 124


if __name__=='__main__':
    a=argparse.ArgumentParser();a.add_argument('--ui-probe',type=Path);a.add_argument('--ui-retire',type=Path);a.add_argument('--absolute-deadline',type=float);a.add_argument('--synthetic-census',type=Path);a.add_argument('--post-marker-request',type=Path);a.add_argument('--selected-header',action='store_true');a.add_argument('--parent-operation',action='store_true');a.add_argument('--post-read',action='store_true');a.add_argument('--proxy-watch',type=Path);a.add_argument('--initialization-watch',type=Path);a.add_argument('--parent-watch',action='store_true');a.add_argument('--initialization',action='store_true');a.add_argument('--passive',action='store_true');a.add_argument('--pid',type=int);a.add_argument('--birth');args=a.parse_args()
    if args.ui_probe:
        print(json.dumps(ui_probe(json.loads(args.ui_probe.read_text()))));raise SystemExit(0)
    if args.ui_retire:
        r=json.loads(args.ui_retire.read_text());print(json.dumps(ui_retire_parent(r['parent'],r['baseline'],r.get('fixture_image'),r.get('terminate',False))));raise SystemExit(0)
    if args.synthetic_census:
        suffix,_=validate_synthetic_image(json.loads(args.synthetic_census.read_text()))
        print(json.dumps(census(suffix)));raise SystemExit(0)
    if args.post_marker_request:
        raise SystemExit(supervise_marker_request(args.post_marker_request,args.absolute_deadline))
    if args.proxy_watch:raise SystemExit(watch_proxy(args.proxy_watch,args.post_read,args.parent_operation))
    if args.initialization_watch:raise SystemExit(watch_initialization(args.initialization_watch,args.selected_header))
    if args.initialization:raise SystemExit(initialize(args.pid,args.birth))
    if args.parent_watch:
        end=time.monotonic()+90
        while time.monotonic()<end:
            for row in census():
                if row['argv'].strip().split()[0].endswith('/sbin/launchd_sim') and '/RuntimeRoot/sbin/launchd_sim' in row['maps']:
                    from observer_mapped_image import checked_image_site
                    p=Path('/proc')/str(row['pid']);line=next(x for x in row['maps'].splitlines() if x.endswith('/RuntimeRoot/sbin/launchd_sim') and 'r-x' in x);address=int(line.split('-')[0],16);canonical=Path(line.split(maxsplit=5)[5]);digest=hashlib.sha256(canonical.read_bytes()).hexdigest()
                    with (p/'mem').open('rb',buffering=0) as mem:
                        def read(address,count):mem.seek(address);return mem.read(count)
                        row['original_launchd_proof']=checked_image_site(row['pid'],row['maps'],'/RuntimeRoot/sbin/launchd_sim',address,digest,read)
                    print(json.dumps(row),flush=True)
                    raise SystemExit(subprocess.call(gdb_command(row['pid'],{})))
            time.sleep(.02)
        raise SystemExit('original launchd_sim not observed')
    if args.pid and args.passive:
        print(json.dumps(passive_identity(dict(pid=args.pid,birth=args.birth))));raise SystemExit(0)
    if args.pid:raise SystemExit(attach(args.pid,args.birth))
    print(json.dumps(census()))
