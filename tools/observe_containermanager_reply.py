"""Render a bounded, read-only four-site XPC request/endpoint observer.

Only hardware breakpoints are installed. The controller must authenticate the
current PID/start time and pass the suite-v1 qualification before attachment.
"""
import argparse
import json
from pathlib import Path

LIBXPC_SHA256 = 'e039e79b5d2ab833472a0c0b091117b83c8ce30104e83dc2e3d17dbbe4d3a313'


def client_config():
    return dict(image='/usr/lib/system/libxpc.dylib', sha256=LIBXPC_SHA256,
                text_vm=0, fat_offset=16384,
                sites=dict(serialized=0xdda2, endpoint_result=0x3963, sync_result=0xdf10,
                           system_result=['mcm',0x23a2c]),
                images=dict(mcm=dict(image='/usr/lib/system/libsystem_containermanager.dylib',
                                     sha256='2167eab207b1773a78f81a46b8ae9eb960eb3767a502f3dae216505eb7967260',
                                     text_vm=0,fat_offset=16384)),
                constants=dict(connection_invalid=0x46680, connection_interrupted=0x46628))


def render(config, source_root=None):
    root = str(source_root or Path(__file__).resolve().parents[1])
    return HEADER + '\npython\nCONFIG = ' + repr(config) + '\nSOURCE_ROOT = ' + repr(root) + '\n' + BODY + '\nend\n'


HEADER = '''set pagination off
set confirm off
set print thread-events off
handle SIG34 SIG35 SIGCHLD SIGUSR1 SIGUSR2 SIGPIPE SIGALRM SIGWINCH nostop noprint pass
handle SIGTRAP stop print nopass
handle SIGSEGV SIGBUS SIGILL SIGABRT stop print pass
handle SIGINT stop print nopass'''

BODY = r'''
import gdb, json, pathlib, struct, time, sys
sys.path.insert(0, SOURCE_ROOT)
from tools.observer_mapped_image import checked_image_site
state = dict(events=[], validations=[], traps=[], error=None, outcome='incomplete')
breakpoints = []
active = {}
started = time.monotonic()
def emit(kind, **values):
    row = dict(kind=kind, monotonic_ns=time.monotonic_ns(), unix_time=time.time(), **values)
    state['events'].append(row)
    print('XSIM_CONTAINER_EVENT ' + json.dumps(row), flush=True)
def memory(address, size):
    return bytes(gdb.selected_inferior().read_memory(address, size))
def word(address):
    return int.from_bytes(memory(address,8),'little')
def string(address):
    if not address: return None
    value = bytearray()
    for i in range(256):
        c = memory(address+i,1)
        if c == b'\0': return value.decode(errors='replace')
        value.extend(c)
    raise ValueError('unterminated bounded string')
def opaque(address, size=128):
    if not address: return dict(address=0)
    try: return dict(address=address, bytes=memory(address,size).hex())
    except Exception as error: return dict(address=address, unavailable=str(error))
def header(address):
    raw = memory(address,24)
    fields = struct.unpack('<6I',raw)
    size = fields[1]
    return dict(address=address,bits=fields[0],size=size,remote=fields[2],local=fields[3],
                voucher=fields[4],id=fields[5],bytes=memory(address,size).hex()
                if 24<=size<=65536 else None)
def registers():
    return {n:int(gdb.parse_and_eval('$'+n)) for n in ('rax','rbx','rcx','rdx','rsi','rdi','r8','r9','r12','r13','r14','r15','rbp','rsp','rip')}
class Site(gdb.Breakpoint):
    def __init__(self, role, address):
        super().__init__('*%#x'%address,gdb.BP_HARDWARE_BREAKPOINT,internal=True)
        self.role = role
    def stop(self):
        try:
            if len(state['events']) >= CONFIG.get('max_events',256):
                state['outcome']='event-bound'
                return True
            r=registers();tid=list(gdb.selected_thread().ptid);role=self.role
            common=dict(thread=tid,registers=r)
            if role=='serialized':
                connection=r['r15']
                key=(tuple(tid),r['rbp'])
                active[key]=dict(connection=connection,frame=r['rbp'],request=header(r['rax']))
                emit(role,connection=connection,connection_bytes=opaque(connection,256),
                     peer_audit=memory(connection+0x68,32).hex(),request=active[key]['request'],**common)
            elif role=='sync_result':
                key=(tuple(tid),r['rbp']);request=active.pop(key,None)
                value=r['r15'];constants={k:slide+v for k,v in CONFIG.get('constants',{}).items()}
                emit(role,request=request,result=opaque(value),
                     result_constant=next((k for k,v in constants.items() if v==value),None),**common)
            elif role=='endpoint_result':
                emit(role,name=string(r['r13']),handle=r['rbx'],lookup_type=r['r12'],flags=r['r15'],
                     result_signed32=struct.unpack('<i',struct.pack('<I',r['rax']&0xffffffff))[0],
                     request=opaque(r['r14']),reply=opaque(word(r['rbp']-0x80)),**common)
            elif role=='system_result':
                emit(role,identifier=string(r['r12']),path_address=r['r15'],path=string(r['r15']),
                     frame_error_value=word(r['rbp']-0x30),**common)
            elif role=='send':
                emit(role,connection=opaque(r['rdi'],256),message=opaque(r['rsi'],256),**common)
            else: raise ValueError('unknown capture role '+role)
            return False
        except Exception as error:
            state.update(error=repr(error),outcome='observer-error')
            return True
last_signal=None
def stopped(event):
    global last_signal
    last_signal=getattr(event,'stop_signal',None)
    if last_signal is None and not isinstance(event,gdb.BreakpointEvent):
        try:
            if int(gdb.parse_and_eval('$_siginfo.si_signo'))==5:last_signal='SIGTRAP'
        except gdb.error:pass
gdb.events.stop.connect(stopped)
try:
    pid=gdb.selected_inferior().pid
    raw=pathlib.Path('/proc/%d/stat'%pid).read_text();start=raw[raw.rindex(')')+2:].split()[19]
    if CONFIG.get('pid') is not None and CONFIG['pid']!=pid: raise ValueError('PID mismatch')
    if CONFIG.get('start_ticks') is not None and str(CONFIG['start_ticks'])!=start: raise ValueError('PID start mismatch')
    maps=pathlib.Path('/proc/%d/maps'%pid).read_text()
    rows=[line.split(maxsplit=5) for line in maps.splitlines()]
    image=CONFIG['image'];row=next(row for row in rows if len(row)==6 and 'r-x' in row[1] and row[5].endswith(image))
    slide=int(row[0].split('-')[0],16)-(CONFIG['text_vm']+int(row[2],16)-CONFIG['fat_offset'])
    if not 1<=len(CONFIG['sites'])<=4: raise ValueError('requires one to four hardware sites')
    if CONFIG.get('main_image'):
        spec=CONFIG['main_image'];main=next(row for row in rows if len(row)==6 and 'r-x' in row[1] and row[5].endswith(spec['suffix']))
        state['main_authentication']=checked_image_site(pid,maps,spec['suffix'],int(main[0].split('-')[0],16),spec['sha256'],memory)
    for role,vm in CONFIG['sites'].items():
        spec=CONFIG
        site_slide=slide
        if isinstance(vm,list):
            key,vm=vm;spec=CONFIG['images'][key]
            mapped=next(row for row in rows if len(row)==6 and 'r-x' in row[1] and row[5].endswith(spec['image']))
            site_slide=int(mapped[0].split('-')[0],16)-(spec['text_vm']+int(mapped[2],16)-spec['fat_offset'])
        address=site_slide+vm
        state['validations'].append(checked_image_site(pid,maps,spec['image'],address,spec['sha256'],memory))
        breakpoints.append(Site(role,address))
    state.update(pid=pid,start_ticks=start,slide=slide,outcome='observing')
    print('XSIM_CONTAINER_ARMED '+json.dumps(dict(pid=pid,start_ticks=start,sites=CONFIG['sites'])),flush=True)
    if CONFIG.get('release_path'):
        pathlib.Path(CONFIG['release_path']).touch()
    resume='continue'
    while gdb.selected_inferior().pid and state['outcome']=='observing':
        last_signal=None
        command,resume=resume,'continue'
        gdb.execute(command)
        if last_signal=='SIGTRAP':
            state['traps'].append(dict(pc=int(gdb.parse_and_eval('$pc')),thread=list(gdb.selected_thread().ptid)))
            # A real application trap is reinjected, never swallowed.
            resume='signal SIGTRAP'
            continue
        if last_signal in ('SIGSEGV','SIGBUS','SIGILL','SIGABRT'):
            state.update(outcome='fault',signal=last_signal)
            break
        if last_signal=='SIGINT':
            state['outcome']='bounded'
            break
    if state['outcome']=='observing':state['outcome']='exited'
except KeyboardInterrupt:
    state['outcome']='bounded'
except Exception as error:
    state.update(error=repr(error),outcome='observer-error')
finally:
    for breakpoint in breakpoints:breakpoint.delete()
    if gdb.selected_inferior().pid:
        if last_signal in ('SIGTRAP','SIGSEGV','SIGBUS','SIGILL','SIGABRT'):
            gdb.execute('handle '+last_signal+' stop print pass',to_string=True)
        state['detach']=gdb.execute('detach',to_string=True)
    gdb.events.stop.disconnect(stopped)
    state['unreturned_requests']=list(active.values())
    state['elapsed_seconds']=time.monotonic()-started
    print('XSIM_CONTAINER_RESULT '+json.dumps(state),flush=True)
'''


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--config',type=Path,required=True)
    p.add_argument('--output',type=Path,required=True)
    a=p.parse_args();a.output.write_text(render(json.loads(a.config.read_text())))


if __name__=='__main__':
    main()
