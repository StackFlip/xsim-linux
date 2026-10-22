"""Observe the original migration completion setter without calling the inferior.

Only hardware breakpoints are used. Configuration names verified image sites;
the same bytes run against the isolated signal/fault fixture before attachment.
"""
import hashlib
import json
import os
from pathlib import Path
import struct
import sys
import time

import gdb

sys.path[:0] = ['/workspace', str(Path(__file__).resolve().parents[1])]
from tools.observer_mapped_image import checked_image_site

CONFIG = json.loads(os.environ['XSIM_MIGRATION_CONFIG'])
inferior = gdb.selected_inferior()
state = dict(outcome='setup', events=[], signals=[], validations=[], config=CONFIG,
             started_unix_time=time.time(), ignored_hits=0)
sites = {}
slides = {}
selected_thread = None
pending = {}
last_stop = None


def emit(kind, value):
    print('XSIM_MIGRATION_' + kind + ' ' + json.dumps(value), flush=True)


def memory(address, size):
    return bytes(inferior.read_memory(address, size))


def word(address):
    return struct.unpack('<Q', memory(address, 8))[0]


def reg(name):
    return int(gdb.parse_and_eval('$' + name))


def identity():
    p = Path('/proc') / str(inferior.pid)
    raw = (p / 'stat').read_text()
    return dict(pid=inferior.pid, starttime=raw[raw.rindex(')') + 2:].split()[19],
                command=(p / 'cmdline').read_bytes().decode(errors='replace'),
                status=(p / 'status').read_text(), maps=(p / 'maps').read_text())


def blob(address, size=96):
    try:
        return dict(pointer=address, bytes=memory(address, size).hex())
    except (gdb.error, OverflowError) as error:
        return dict(pointer=address, error=str(error))


def cstring(address, maximum=1024):
    if not address:
        return None
    raw = bytearray()
    for i in range(maximum):
        char = memory(address + i, 1)
        if char == b'\0':
            return raw.decode(errors='replace')
        raw.extend(char)
    return raw.decode(errors='replace')


def constant_string(address):
    """Save raw bytes; decode only the checked constant CFString layout."""
    result = blob(address, 32)
    try:
        _, flags, chars, length = struct.unpack('<QQQQ', memory(address, 32))
        if flags & 0xffff == 0x7c8 and length <= 1024:
            result.update(constant_ascii=memory(chars, length).decode('ascii'),
                          characters_pointer=chars, length=length)
    except (gdb.error, UnicodeError, OverflowError):
        pass
    return result


def frames():
    result, address = [], reg('rbp')
    for _ in range(12):
        try:
            previous, caller = struct.unpack('<QQ', memory(address, 16))
            result.append(dict(frame=address, caller=caller))
            if previous <= address or previous - address > 1 << 20:
                break
            address = previous
        except gdb.error:
            break
    return result


def remove(name):
    for number, (label, bp) in list(sites.items()):
        if label == name:
            bp.delete()
            del sites[number]


def arm(name):
    image_name, vm = CONFIG['sites'][name]
    image = CONFIG['images'][image_name]
    maps = identity()['maps']
    if image_name not in slides:
        rows = [line.split(maxsplit=5) for line in maps.splitlines()]
        row = next(r for r in rows if len(r) == 6 and r[5].endswith(image['suffix']) and 'x' in r[1])
        slides[image_name] = (int(row[0].split('-')[0], 16) -
            (int(row[2], 16) - image['fat_offset']) - image['text_vm'])
    address = slides[image_name] + vm
    validation = checked_image_site(inferior.pid, maps, image['suffix'], address,
        image['sha256'], memory, image.get('aliases', []))
    state['validations'].append(dict(name=name, vm=vm, image=image_name, **validation))
    assert len(sites) < 4, 'hardware breakpoint budget exceeded'
    bp = gdb.Breakpoint('*0x%x' % address, type=gdb.BP_HARDWARE_BREAKPOINT, internal=True)
    sites[bp.number] = name, bp


def snapshot(name):
    row = dict(name=name, unix_time=time.time(), thread=list(gdb.selected_thread().ptid),
               pc=reg('pc'), registers={k: reg(k) for k in
               ('rax', 'rbx', 'rcx', 'rdx', 'rsi', 'rdi', 'rbp', 'rsp', 'r8', 'r9', 'r12', 'r13', 'r14', 'r15')},
               frame_chain=frames())
    if name == 'completion_entry':
        row.update(success_argument=reg('rdx') & 255, build_argument=blob(reg('rcx')))
    elif name == 'set_call':
        row.update(key=constant_string(reg('rdi')), value=blob(reg('rsi')),
                   domain=constant_string(reg('rdx')), user=constant_string(reg('rcx')),
                   host=constant_string(reg('r8')))
    elif name == 'send_call':
        row.update(connection=reg('rdi'), request=blob(reg('rsi'), 256))
        pending[tuple(row['thread'])] = dict(frame=reg('rbp'), request=reg('rsi'),
                                           connection=reg('rdi'), event_index=len(state['events']))
    elif name == 'send_reply':
        entry = pending.pop(tuple(row['thread']), None)
        row.update(reply=blob(reg('rax'), 256), request_join=entry,
                   same_frame=bool(entry and entry['frame'] == reg('rbp')))
    elif name == 'error_type':
        row.update(original_error_type=reg('rax'), reply_pointer=reg('r14'),
                   key='CFPreferencesErrorType')
    elif name == 'error_description':
        row.update(original_description_pointer=reg('rax'),
                   original_description=cstring(reg('rax')), key='CFPreferencesErrorDescription')
    elif name == 'sync_call':
        row.update(domain=constant_string(reg('rdi')), user=constant_string(reg('rsi')),
                   host=constant_string(reg('rdx')))
    elif name == 'source_flags':
        row['source'] = blob(reg('rdi'), 256)
        row['flags'] = {}
        image = CONFIG['images']['cf']
        for label, vm in CONFIG.get('source_flag_ivars', {}).items():
            offset = word(slides['cf'] + vm)
            row['flags'][label] = dict(offset=offset, value=memory(reg('rdi') + offset, 1)[0])
    elif name == 'sync_return':
        row['original_synchronize_boolean'] = reg('rax') & 255
    state['events'].append(row)
    emit('EVENT', row)
    return row


def stopped(event):
    global last_stop
    last_stop = event


gdb.events.stop.connect(stopped)
try:
    for command in ('set pagination off', 'set confirm off', 'set print thread-events off',
                    'handle SIG34 SIG35 SIGCHLD SIGUSR1 SIGUSR2 SIGPIPE SIGALRM SIGWINCH nostop noprint pass',
                    'handle SIGTRAP stop print nopass',
                    'handle SIGSEGV SIGBUS SIGILL SIGABRT stop print pass',
                    'handle SIGINT stop print nopass'):
        gdb.execute(command, to_string=True)
    state['identity'] = identity()
    state['fault_signal_settings'] = gdb.execute('info signals SIGSEGV', to_string=True)
    assert state['identity']['starttime'] == CONFIG['starttime'], 'target identity changed'
    for name in ('completion_entry', 'set_call'):
        arm(name)
    state['outcome'] = 'armed'
    emit('ARMED', dict(pid=inferior.pid, slides=slides))
    resume = 'continue'
    while inferior.pid:
        last_stop = None
        gdb.execute(resume)
        resume = 'continue'
        if not inferior.pid:
            state['outcome'] = 'target-exited'
            break
        signal_name = getattr(last_stop, 'stop_signal', None)
        if signal_name is None and not isinstance(last_stop, gdb.BreakpointEvent):
            try:
                if int(gdb.parse_and_eval('$_siginfo.si_signo')) == 5:
                    signal_name = 'SIGTRAP'
            except gdb.error:
                pass
        if signal_name:
            state['signals'].append(dict(signal=signal_name, pc=reg('pc')))
            if signal_name == 'SIGTRAP':
                dispositions = {l.split(':')[0]: int(l.split()[1], 16) for l in
                    Path('/proc/%d/status' % inferior.pid).read_text().splitlines()
                    if l.startswith(('SigCgt:', 'SigIgn:'))}
                if (dispositions['SigCgt'] | dispositions['SigIgn']) & (1 << 4):
                    resume = 'signal SIGTRAP'
                    continue
            state['outcome'] = 'bounded-interrupt' if signal_name == 'SIGINT' else 'fault-observed'
            state['detach_signal'] = None if signal_name == 'SIGINT' else signal_name
            break
        for bp in getattr(last_stop, 'breakpoints', []):
            if bp.number not in sites:
                continue
            name = sites[bp.number][0]
            if selected_thread is not None and tuple(gdb.selected_thread().ptid) != selected_thread:
                state['ignored_hits'] += 1
                continue
            row = snapshot(name)
            if name == 'completion_entry':
                remove(name)
            elif name == 'set_call':
                selected_thread = tuple(row['thread'])
                remove('completion_entry')
                remove(name)
                for label in ('set_return', 'send_call', 'send_reply', 'error_type'):
                    arm(label)
            elif name == 'error_type' and row['original_error_type']:
                remove(name)
                arm('error_description')
            elif name == 'error_description':
                remove(name)
                arm('error_type')
            elif name == 'set_return':
                for label in ('set_return', 'error_type', 'error_description'):
                    remove(label)
                arm('sync_call')
                arm('sync_return')
            elif name == 'sync_call':
                remove(name)
                arm('source_flags')
            elif name == 'source_flags':
                remove(name)
            elif name == 'sync_return':
                for _, item in list(sites.values()):
                    item.delete()
                sites.clear()
                gdb.execute('delete breakpoints', to_string=True)
                state['outcome'] = 'completion-observed'
                state['completion_fault_signal_settings'] = gdb.execute('info signals SIGSEGV', to_string=True)
                break
        if state['outcome'] == 'completion-observed':
            break
except (Exception, KeyboardInterrupt) as error:
    state.update(outcome='observer-error', error=repr(error))
finally:
    if inferior.pid:
        try:
            if state.get('detach_signal'):
                gdb.execute('handle ' + state['detach_signal'] + ' stop print pass', to_string=True)
            state['detach'] = gdb.execute('detach', to_string=True)
        except gdb.error as error:
            state['detach_error'] = str(error)
    gdb.events.stop.disconnect(stopped)
    state['slides'] = slides
    state['finished_unix_time'] = time.time()
    emit('RESULT', state)
