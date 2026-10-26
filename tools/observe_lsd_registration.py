"""Render a read-only, bounded hardware observer for original registration calls.

All addresses and capture expressions belong to the qualified controller. No
inferior calls, software breakpoints or writes to the observed process occur.
"""
import json
from pathlib import Path


def render(config, source_root=None):
    return HEADER + '\npython\nCONFIG = ' + repr(config) + '\nSOURCE_ROOT = ' + repr(str(source_root or Path(__file__).resolve().parents[1])) + '\n' + BODY + '\nend\n'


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
if CONFIG.get('helper_directory'):
    sys.path.insert(0, CONFIG['helper_directory'])
    from mapped_image import checked_image_site
else:
    from tools.observer_mapped_image import checked_image_site
state = dict(events=[], validations=[], traps=[], error=None, outcome='incomplete')
sites = {}
retired_sites = []
connected = False
pending_change = None
selected_thread = None
selected_scope = None
saved = {}
last_signal = None
started = time.monotonic()
def memory(a, n):
    return bytes(gdb.selected_inferior().read_memory(a, n))
def word(a):
    return int.from_bytes(memory(a, 8), 'little')
def string(a):
    if not a: return None
    data = bytearray()
    for i in range(2048):
        c = memory(a+i, 1)
        if c == b'\0': return data.decode(errors='replace')
        data.extend(c)
    raise ValueError('unterminated bounded string')
def opaque(a, n=128):
    if not a: return dict(address=0)
    try: return dict(address=a, bytes=memory(a,n).hex())
    except gdb.error as error: return dict(address=a, unavailable=str(error))
def attrlist(address):
    if not address: return dict(address=0, unavailable='null attribute pointer')
    try:
        raw=memory(address,24)
        count,reserved,*words=struct.unpack('<HH5I',raw)
        return dict(address=address,bytes=raw.hex(),count=count,reserved=reserved,
                    **dict(zip(('common','volume','directory','file','fork'),words)))
    except gdb.error as error: return dict(address=address, unavailable=str(error))
def bounded_buffer(address,capacity):
    if capacity<0: raise ValueError('negative buffer capacity')
    length=min(capacity,CONFIG.get('max_attribute_bytes',65536))
    value=opaque(address,length) if length else dict(address=address,bytes='')
    return dict(value,capacity=capacity,captured_length=length,capped=length<capacity)
def attr_request(kind,r):
    at=kind=='getattrlistat'
    directory=r['rdi'] & 0xffffffff if at else None
    if directory is not None and directory & 0x80000000: directory-=0x100000000
    path=r['rsi'] if at else r['rdi']
    attributes=r['rdx'] if at else r['rsi']
    buffer=r['rcx'] if at else r['rdx']
    capacity=r['r8'] if at else r['rcx']
    options=r['r9'] if at else r['r8']
    def link(path):
        try: return dict(path=str(path.readlink()))
        except OSError as error: return dict(unavailable=str(error))
    return dict(operation=kind,scope=selected_scope,path_address=path,path=string(path),dirfd=directory,
                cwd=link(pathlib.Path('/proc/%d/cwd'%pid)),
                dirfd_link=link(pathlib.Path('/proc/%d/fd/%d'%(pid,directory)))
                    if directory is not None and directory>=0 else None,
                attributes=attrlist(attributes),buffer_address=buffer,capacity=capacity,
                options=options,buffer_before=bounded_buffer(buffer,capacity),
                return_address=word(r['rsp']),entry_rsp=r['rsp'],
                request_event_index=len(state['events']))
def attr_result(request,value):
    after=bounded_buffer(request['buffer_address'],request['capacity'])
    raw=value & 0xffffffffffffffff
    signed=raw-0x10000000000000000 if raw & 0x8000000000000000 else raw
    return dict(request=request,raw_result_signed64=signed,buffer_after=after,
                buffer_unchanged=after.get('bytes')==request['buffer_before'].get('bytes')
                    if 'bytes' in after and 'bytes' in request['buffer_before'] else None,
                returned_bytes_scope='captured buffer after return, including on error')
def emit(kind, **values):
    row = dict(kind=kind, unix_time=time.time(), monotonic_ns=time.monotonic_ns(), **values)
    state['events'].append(row)
    print('XSIM_REGISTRATION_EVENT '+json.dumps(row), flush=True)
def evaluate(expression, registers):
    return eval(expression, {'__builtins__':{}}, dict(registers, r=registers, saved=saved,
                word=word, string=string, opaque=opaque, slide=slide, attrlist=attrlist,
                attr_request=attr_request, attr_result=attr_result))
def add(name, address=None):
    spec = CONFIG['stages'][name]
    maps = pathlib.Path('/proc/%d/maps'%pid).read_text()
    if address is None:
        image=CONFIG['images'][spec['image']] if 'image' in spec else CONFIG
        row=next(line.split(maxsplit=5) for line in maps.splitlines()
                 if 'r-x' in line and line.endswith(image['image']))
        image_slide=int(row[0].split('-')[0],16)-(image['text_vm']+int(row[2],16)-image['fat_offset'])
        address=image_slide+spec['vm']
        validation=checked_image_site(pid,maps,image['image'],address,image['sha256'],memory)
    else:
        validation=None; errors=[]
        for image in [CONFIG,*CONFIG.get('images',{}).values()]:
            try:
                validation=checked_image_site(pid,maps,image['image'],address,image['sha256'],memory)
                break
            except (ValueError,OSError) as error: errors.append(str(error))
        if validation is None: raise ValueError('return site has no authenticated declared image: '+repr(errors))
    state['validations'].append(dict(validation,role=name))
    if name in sites: raise ValueError('duplicate hardware role')
    if len(sites)>=4: raise ValueError('more than four hardware sites')
    sites[name] = Site(name,address)
class Site(gdb.Breakpoint):
    def __init__(self,name,address):
        super().__init__('*%#x'%address,gdb.BP_HARDWARE_BREAKPOINT,internal=True)
        self.role=name
    def stop(self):
        global selected_thread, selected_scope, pending_change
        try:
            spec=CONFIG['stages'][self.role]
            tid=list(gdb.selected_thread().ptid)
            if spec.get('selected_only') and tid!=selected_thread: return False
            if len(state['events'])>=CONFIG.get('max_events',128):
                state['outcome']='event-bound'; return True
            r={n:int(gdb.parse_and_eval('$'+n)) for n in ('rax','rbx','rcx','rdx','rsi','rdi','r8','r9','r12','r13','r14','r15','rbp','rsp','rip')}
            if spec.get('select_thread'): selected_thread=tid
            if spec.get('scope'):
                selected_scope=dict(role=self.role,event_index=len(state['events']),thread=tid,
                                    rbp=r['rbp'],rsp=r['rsp'],pc=r['rip'])
            values={name:evaluate(expr,r) for name,expr in spec.get('capture',{}).items()}
            if spec.get('remember'): saved[self.role]=dict(values,registers=r,thread=tid)
            emit(self.role,registers=r,thread=tid,**values)
            dynamic=evaluate(spec['next_address'],r) if 'next_address' in spec else None
            next_stage=evaluate(spec['next_stage'],r) if 'next_stage' in spec else None
            pending_change=(self.role,spec,dynamic,next_stage)
            return True
        except Exception as error:
            state.update(error=repr(error),outcome='observer-error'); return True
def stopped(event):
    global last_signal
    last_signal=getattr(event,'stop_signal',None)
    if last_signal is None and not isinstance(event,gdb.BreakpointEvent):
        try:
            if int(gdb.parse_and_eval('$_siginfo.si_signo'))==5: last_signal='SIGTRAP'
        except gdb.error: pass
try:
    pid=gdb.selected_inferior().pid
    raw=pathlib.Path('/proc/%d/stat'%pid).read_text(); start=raw[raw.rindex(')')+2:].split()[19]
    if CONFIG.get('pid',pid)!=pid or str(CONFIG.get('start_ticks',start))!=start: raise ValueError('PID/start mismatch')
    maps=pathlib.Path('/proc/%d/maps'%pid).read_text()
    row=next(line.split(maxsplit=5) for line in maps.splitlines() if 'r-x' in line and line.endswith(CONFIG['image']))
    slide=int(row[0].split('-')[0],16)-(CONFIG['text_vm']+int(row[2],16)-CONFIG['fat_offset'])
    if CONFIG.get('main_image'):
        main=CONFIG['main_image']; row=next(line.split(maxsplit=5) for line in maps.splitlines() if 'r-x' in line and line.endswith(main['suffix']))
        state['main_authentication']=checked_image_site(pid,maps,main['suffix'],int(row[0].split('-')[0],16),main['sha256'],memory)
    for name in CONFIG['initial']: add(name)
    state.update(pid=pid,start_ticks=start,outcome='observing')
    gdb.events.stop.connect(stopped)
    connected = True
    print('XSIM_REGISTRATION_ARMED '+json.dumps(dict(pid=pid,start_ticks=start,initial=CONFIG['initial'])),flush=True)
    if CONFIG.get('release_path'): pathlib.Path(CONFIG['release_path']).touch()
    resume='continue'
    while gdb.selected_inferior().pid and state['outcome']=='observing':
        last_signal=None
        command,resume=resume,'continue'; gdb.execute(command)
        if pending_change is not None:
            role,spec,dynamic,next_stage=pending_change; pending_change=None
            for name in spec.get('remove',[])+([role] if spec.get('once',True) else []):
                if name in sites:
                    old=sites.pop(name); retired_sites.append(old); old.delete()
            for name in spec.get('add',[]): add(name,dynamic)
            for name in spec.get('static_add',[]): add(name)
            if next_stage is not None: add(next_stage)
            if spec.get('finish'): state['outcome']='following-operation'
            continue
        if last_signal=='SIGTRAP':
            state['traps'].append(dict(pc=int(gdb.parse_and_eval('$pc')),thread=list(gdb.selected_thread().ptid)))
            resume='signal SIGTRAP'
        elif last_signal in ('SIGSEGV','SIGBUS','SIGILL','SIGABRT'):
            emit('fault_delivery',signal=last_signal); state['outcome']='fault'
        elif last_signal=='SIGINT': state['outcome']='bounded'
    if state['outcome']=='observing': state['outcome']='exited'
except KeyboardInterrupt:
    state['outcome']='bounded'
except Exception as error:
    state.update(error=repr(error),outcome='observer-error')
finally:
    for site in list(sites.values()):
        if site.is_valid(): site.delete()
    if gdb.selected_inferior().pid:
        if last_signal in ('SIGTRAP','SIGSEGV','SIGBUS','SIGILL','SIGABRT'):
            gdb.execute('handle '+last_signal+' stop print pass',to_string=True)
        state['detach']=gdb.execute('detach',to_string=True)
    if connected: gdb.events.stop.disconnect(stopped)
    state['elapsed_seconds']=time.monotonic()-started
    print('XSIM_REGISTRATION_RESULT '+json.dumps(state),flush=True)
'''
