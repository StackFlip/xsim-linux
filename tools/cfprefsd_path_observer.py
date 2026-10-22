"""GDB-only, read-only observer for one original CFPDSource path request.

Configuration comes from XSIM_CFPREFS_CONFIG in the debugger environment.
Hardware sites never replace target instructions. Linux syscall catchpoints
are enabled only inside the selected request. No inferior function is called.
"""
import hashlib
import json
import os
from pathlib import Path
import struct
import sys
import time

import gdb

sys.path.insert(0, '/workspace')
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tools.observer_mapped_image import checked_image_site

CONFIG = json.loads(os.environ['XSIM_CFPREFS_CONFIG'])
state = dict(outcome='setup', events=[], signals=[], validations=[], config=CONFIG,
             started_unix_time=time.time(), syscalls=[], ignored_hits=0)
sites = {}
pending = {}
selected = None
last_stop = None
inferior = gdb.selected_inferior()


def emit(kind, value):
    print('XSIM_CFPREFS_' + kind + ' ' + json.dumps(value), flush=True)


def memory(address, size):
    return bytes(inferior.read_memory(address, size))


def word(address):
    return struct.unpack('<Q', memory(address, 8))[0]


def string(address, maximum=4096):
    if not address:
        return None
    raw = bytearray()
    for i in range(maximum):
        char = memory(address + i, 1)
        if char == b'\0':
            return raw.decode(errors='replace')
        raw.extend(char)
    raise ValueError('unterminated path')


def reg(name):
    return int(gdb.parse_and_eval('$' + name))


def signed(value, bits=64):
    value &= (1 << bits) - 1
    return value - (1 << bits) if value & (1 << (bits - 1)) else value


def identity(pid):
    p = Path('/proc') / str(pid)
    raw = (p / 'stat').read_text()
    return dict(pid=pid, starttime=raw[raw.rindex(')') + 2:].split()[19],
                status=(p / 'status').read_text(),
                command=(p / 'cmdline').read_bytes().decode(errors='replace'),
                maps=(p / 'maps').read_text())


def frame_chain():
    result, frame = [], reg('rbp')
    for _ in range(10):
        try:
            previous, caller = struct.unpack('<QQ', memory(frame, 16))
            result.append(dict(frame=frame, caller=caller))
            if previous <= frame or previous - frame > 1 << 20:
                break
            frame = previous
        except gdb.error:
            break
    return result


def arm(name):
    address = slide + CONFIG['sites'][name]
    validation = checked_image_site(inferior.pid, identity(inferior.pid)['maps'],
        CONFIG['image'], address, CONFIG['sha256'], memory, CONFIG.get('aliases', []))
    state['validations'].append(dict(name=name, **validation))
    bp = gdb.Breakpoint('*0x%x' % address, type=gdb.BP_HARDWARE_BREAKPOINT, internal=True)
    sites[bp.number] = (name, bp)
    return bp


def remove(name):
    for number, (label, bp) in list(sites.items()):
        if label == name:
            bp.delete()
            del sites[number]


def snapshot(name):
    row = dict(name=name, unix_time=time.time(), thread=list(gdb.selected_thread().ptid),
               pc=reg('pc'), registers={k:reg(k) for k in
                   ('rax','rbx','rcx','rdx','rsi','rdi','rbp','rsp','r12','r13','r14','r15')})
    if name == 'path_ready':
        row.update(path=string(reg('rbp') - CONFIG.get('path_frame_offset', 0x440)),
                   path_generated=bool(reg('rax') & 255), source=reg('rbx'),
                   frame_chain=frame_chain())
    elif name in ('directory_return', 'file_return', 'fcntl_return'):
        row.update(result=signed(reg('rax'),32), source=reg('rbx'),
                   supplied_path=selected['path'],
                   directory_path=string(reg('rbp') - CONFIG.get('directory_frame_offset',0xc60)),
                   basename=string(reg('rbp') - CONFIG.get('basename_frame_offset',0x850)))
        if name == 'directory_return':
            row['fd_target'] = fd_target(row['result'])
        elif name == 'fcntl_return':
            row['resolved_buffer'] = string(reg('rbp') - CONFIG.get('resolved_frame_offset',0x1070))
    elif name == 'darwin_error':
        row.update(errno_pointer=reg('rax'), errno=struct.unpack('<i',memory(reg('rax'),4))[0],
                   timing='Original __error return after directory-close cleanup; not an immediate syscall errno read')
    elif name == 'accept_result':
        source = reg(CONFIG.get('accept_source_register','r14'))
        actual = word(source + 0x38)
        row.update(source=source, same_source=source == selected['source'], actual_path_pointer=actual,
                   actual_path=string(actual), cache_return=reg('rax'), frame_chain=frame_chain())
    state['events'].append(row)
    emit('EVENT', row)
    return row


def fd_target(fd):
    try:
        return os.readlink('/proc/%d/fd/%d' % (inferior.pid,fd))
    except OSError as error:
        return dict(error=str(error))


PATH_ARGS = {2:('open','rdi'),257:('openat','rsi'),4:('stat','rdi'),6:('lstat','rdi'),
             262:('newfstatat','rsi'),89:('readlink','rdi'),267:('readlinkat','rsi')}


def syscall_stop():
    thread = tuple(gdb.selected_thread().ptid)
    number = reg('orig_rax')
    key = (thread,number)
    if key in pending:
        entry = pending.pop(key)
        value = signed(reg('rax'))
        row = dict(entry=entry, return_unix_time=time.time(), result=value,
                   linux_errno=-value if -4095 <= value < 0 else None)
        if number in (2,257) and value >= 0:
            row['fd_target'] = fd_target(value)
        if number in (89,267) and value > 0:
            row['resolved_path_bytes'] = memory(entry['buffer'],min(value,4096)).hex()
        state['syscalls'].append(row)
        emit('SYSCALL', row)
    elif thread == selected['thread']:
        row = dict(number=number, name=PATH_ARGS.get(number,('fcntl',None))[0],
                   thread=list(thread), unix_time=time.time(), entry_rax=signed(reg('rax')),
                   registers={k:reg(k) for k in ('rdi','rsi','rdx','r10','r8','r9')})
        if number in PATH_ARGS:
            row['path'] = string(reg(PATH_ARGS[number][1]))
        if number in (257,262,267):
            row.update(dirfd=signed(reg('rdi'),32), dirfd_target=fd_target(signed(reg('rdi'),32)))
        if number in (89,267):
            row['buffer'] = reg('rsi' if number == 89 else 'rdx')
        if number in (2,257):
            row['flags'] = reg('rsi' if number == 2 else 'rdx')
        if number == 72:
            row.update(fd=signed(reg('rdi'),32), command=reg('rsi'))
        pending[key] = row


def stopped(event):
    global last_stop
    last_stop = event


gdb.events.stop.connect(stopped)
try:
    for command in ('set pagination off','set confirm off','set print thread-events off',
                    'handle SIG34 SIG35 SIGCHLD SIGUSR1 SIGUSR2 SIGPIPE SIGALRM SIGWINCH nostop noprint pass',
                    'handle SIGTRAP stop print nopass',
                    'handle SIGSEGV SIGBUS SIGILL SIGABRT stop print pass',
                    'handle SIGINT stop print nopass'):
        gdb.execute(command,to_string=True)
    state['identity'] = identity(inferior.pid)
    assert state['identity']['starttime'] == CONFIG['starttime'], 'target identity changed'
    rows = [l.split(maxsplit=5) for l in state['identity']['maps'].splitlines()]
    row = next(r for r in rows if len(r)==6 and r[5].endswith(CONFIG['image']) and 'x' in r[1])
    slide = int(row[0].split('-')[0],16) - (int(row[2],16) - CONFIG['fat_offset']) - CONFIG['text_vm']
    state['slide'] = slide
    arm('path_ready')
    state['outcome'] = 'armed'
    emit('ARMED',dict(pid=inferior.pid,slide=slide))
    resume = 'continue'
    while inferior.pid:
        last_stop = None
        gdb.execute(resume)
        resume = 'continue'
        if not inferior.pid:
            state['outcome'] = 'target-exited'
            break
        signal_name = getattr(last_stop,'stop_signal',None)
        if signal_name is None and not isinstance(last_stop,gdb.BreakpointEvent):
            try:
                if int(gdb.parse_and_eval('$_siginfo.si_signo')) == 5:
                    signal_name = 'SIGTRAP'
            except gdb.error:
                pass
        if signal_name:
            state['signals'].append(dict(signal=signal_name,pc=reg('pc')))
            if signal_name == 'SIGTRAP':
                dispositions = {l.split(':')[0]:int(l.split()[1],16) for l in
                    Path('/proc/%d/status'%inferior.pid).read_text().splitlines()
                    if l.startswith(('SigCgt:','SigIgn:'))}
                if (dispositions['SigCgt']|dispositions['SigIgn']) & (1<<4):
                    resume = 'signal SIGTRAP'
                    continue
            state['outcome'] = 'bounded-interrupt' if signal_name=='SIGINT' else 'fault-observed'
            state['detach_signal'] = None if signal_name=='SIGINT' else signal_name
            break
        handled = False
        for bp in getattr(last_stop,'breakpoints',[]):
            if bp.number not in sites:
                if selected:
                    syscall_stop()
                handled = True
                continue
            name,_ = sites[bp.number]
            if name == 'path_ready':
                path = string(reg('rbp')-CONFIG.get('path_frame_offset',0x440))
                if not path.endswith(CONFIG['path_suffix']):
                    state['ignored_hits'] += 1
                    continue
                row = snapshot(name)
                selected = dict(path=path,source=row['source'],thread=tuple(row['thread']),frame=reg('rbp'))
                remove('path_ready')
                for label in ('directory_return','file_return','darwin_error','accept_result'):
                    arm(label)
                state['catchpoint_setup'] = gdb.execute('catch syscall open openat stat lstat newfstatat readlink readlinkat fcntl',to_string=True)
            elif not selected or tuple(gdb.selected_thread().ptid)!=selected['thread']:
                state['ignored_hits'] += 1
            else:
                row = snapshot(name)
                if name=='directory_return' and row['result']>=0:
                    remove(name)
                    arm('fcntl_return')
                if name=='accept_result':
                    for _,item in list(sites.values()):
                        item.delete()
                    sites.clear()
                    gdb.execute('delete breakpoints',to_string=True)
                    if CONFIG.get('detach_after_result',True):
                        state['outcome'] = 'request-observed'
                        break
            handled = True
        if state['outcome']=='request-observed':
            break
except (Exception,KeyboardInterrupt) as error:
    state.update(outcome='observer-error',error=repr(error))
finally:
    if inferior.pid:
        try:
            if state.get('detach_signal'):
                gdb.execute('handle '+state['detach_signal']+' stop print pass',to_string=True)
            state['detach'] = gdb.execute('detach',to_string=True)
        except gdb.error as error:
            state['detach_error'] = str(error)
    gdb.events.stop.disconnect(stopped)
    state['finished_unix_time'] = time.time()
    emit('RESULT',state)
