"""GDB-only, read-only observer for original cfprefsd preference write requests.

Configuration comes from XSIM_PREFWRITE_CONFIG in the debugger environment.
Hardware sites never replace target instructions. Every site is validated once
against its mapped image's inode, SHA-256 and live bytes before the first arm.
Linux syscall catchpoints are enabled only while one selected write request is
open, and only that request's thread is recorded. No inferior function is called.

Sites (names map to [image, VM address] in the configuration):
  select                cacheFileInfoForWriting, before opening the plist by name
  create_join           after the open-or-create, fd in r15d, created flag in the frame
  getpath_return        after fcntl(F_GETPATH)
  sandbox_entry         libsystem_kernel __sandbox_ms entry: policy, request, argument
  sandbox_return        libsystem_kernel __sandbox_ms raw result before cerror
  cf_sandbox_return     after sandbox_passthrough_access in cacheFileInfoForWriting
  reply_error           acceptMessage's error reply text
  cleanup_unlink_return cleanUpIfNecessaryAfterCreatingPlist after unlinkat
"""
import json
import os
from pathlib import Path
import struct
import sys
import time

import gdb

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tools.observer_mapped_image import checked_image_site  # noqa: E402
from tools.preference_subject_snapshot import fd_snapshot, message_snapshot, subject_snapshot  # noqa: E402

CONFIG = json.loads(os.environ['XSIM_PREFWRITE_CONFIG'])
FRAME = CONFIG['frame']
state = dict(outcome='setup', cycles=[], events=[], signals=[], validations={}, config=CONFIG,
             started_unix_time=time.time(), syscalls=[], ignored_hits=0, other_thread_hits=0)
sites = {}
pending = {}
cycle = None
catchpoints = []
last_stop = None
inferior = gdb.selected_inferior()
slides = {}
validated = {}
cache_arguments = {}


def emit(kind, value):
    print('XSIM_PREFWRITE_' + kind + ' ' + json.dumps(value), flush=True)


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
    raise ValueError('unterminated string')


def reg(name):
    return int(gdb.parse_and_eval('$' + name))


def signed(value, bits=64):
    value &= (1 << bits) - 1
    return value - (1 << bits) if value & (1 << (bits - 1)) else value


def safe_string(address, maximum=4096):
    try:
        return string(address, maximum)
    except (gdb.error, ValueError) as error:
        return dict(address=address, error=str(error))


def int32(address):
    return struct.unpack('<i', memory(address, 4))[0]


def identity(pid):
    p = Path('/proc') / str(pid)
    raw = (p / 'stat').read_text()
    return dict(pid=pid, starttime=raw[raw.rindex(')') + 2:].split()[19],
                status=(p / 'status').read_text(),
                command=(p / 'cmdline').read_bytes().decode(errors='replace'),
                maps=(p / 'maps').read_text())


def fd_target(fd):
    try:
        return os.readlink('/proc/%d/fd/%d' % (inferior.pid, fd))
    except OSError as error:
        return dict(error=str(error))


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


def address_of(name):
    image, vm = CONFIG['sites'][name]
    return slides[image] + vm


def validate_all(maps):
    for name, (image, _) in CONFIG['sites'].items():
        spec = CONFIG['images'][image]
        address = address_of(name)
        row = checked_image_site(inferior.pid, maps, spec['suffix'], address, spec['sha256'], memory,
                                 spec.get('aliases', []))
        validated[name] = row
        state['validations'][name] = dict(image=image, **row)


def arm(name):
    address = address_of(name)
    if memory(address, 16).hex() != validated[name]['instruction_bytes']:
        raise ValueError('live instruction bytes changed at ' + name)
    bp = gdb.Breakpoint('*0x%x' % address, type=gdb.BP_HARDWARE_BREAKPOINT, internal=True)
    sites[bp.number] = (name, bp)


def remove(name):
    for number, (label, bp) in list(sites.items()):
        if label == name:
            bp.delete()
            del sites[number]


def armed(name):
    return any(label == name for label, _ in sites.values())


def thread_id():
    return list(gdb.selected_thread().ptid)


def snapshot(name):
    row = dict(name=name, unix_time=time.time(), thread=thread_id(), pc=reg('pc'),
               registers={k: reg(k) for k in ('rax', 'rbx', 'rcx', 'rdx', 'rsi', 'rdi', 'rbp', 'rsp', 'r8', 'r9', 'r10', 'r11', 'r12',
                                               'r13', 'r14', 'r15')})
    rbp = reg('rbp')
    if name == 'select':
        row.update(path=string(rbp - FRAME['path']), dirname=string(rbp - FRAME['dirname']),
                   basename=string(rbp - FRAME['basename']), for_writing=int32(rbp - FRAME['for_writing']),
                   dirfd=signed(reg('rdi'), 32), source=reg('rbx'), frame_chain=frame_chain())
        row['dirfd_target'] = fd_target(row['dirfd'])
        row['source_credentials_metadata'] = dict(euid=int32(row['source'] + 0x74), egid=int32(row['source'] + 0x78))
        row['cache_call_arguments'] = cache_arguments.get(tuple(thread_id()))
        if CONFIG.get('accept_message_return'):
            expected = slides['cf'] + CONFIG['accept_message_return']
            frames = [r for r in row['frame_chain'] if r['caller'] == expected]
            if frames:
                caller_frame = word(frames[0]['frame'])
                row['accept_message_context'] = dict(
                    frame=caller_frame, saved_return=expected,
                    saved_source=word(frames[0]['frame'] - 16), saved_message=word(frames[0]['frame'] - 8),
                    audit_token_hex=memory(caller_frame - 0x50, 32).hex(),
                    connection=word(caller_frame - 0x918),
                    source_matches=word(frames[0]['frame'] - 16) == row['source'],
                    limit='Token is CF requestor metadata, not the Sandbox calling subject.')
    elif name == 'create_join':
        row.update(fd=signed(reg('r15'), 32), created=memory(rbp - FRAME['did_create'], 1)[0],
                   for_writing=int32(rbp - FRAME['for_writing']), source=reg('rbx'))
        row['fd_target'] = fd_target(row['fd']) if row['fd'] >= 0 else None
    elif name == 'getpath_return':
        row.update(result=signed(reg('rax'), 32), fd=signed(reg('r15'), 32))
        if row['result'] != -1:
            row['resolved'] = string(rbp - FRAME['resolved'])
    elif name == 'sandbox_entry':
        argument = reg('rdx')
        row.update(policy=string(reg('rdi'), 64), request=signed(reg('rsi'), 32), argument=argument)
        if argument:
            payload = memory(argument, 16)
            fd, mode = struct.unpack('<qQ', payload)
            row.update(argument_fd=fd, argument_mode=mode, argument_hex=payload.hex(), argument_fd_target=fd_target(fd))
            tid = thread_id()[1]
            row['subject'] = subject_snapshot(inferior.pid, tid, CONFIG['starttime'])
            row['objects'] = fd_snapshot(inferior.pid, tid, fd, cycle['dirfd'], cycle['basename'], CONFIG['starttime'])
            row['gdb_threads'] = [dict(ptid=list(t.ptid), stopped=t.is_stopped()) for t in inferior.threads()]
            cycle['sandbox_open'] = True
    elif name == 'sandbox_return':
        raw = signed(reg('rax'))
        row.update(raw_result=raw, darwin_errno=-raw if -4095 <= raw < 0 else None)
        row['subject'] = subject_snapshot(inferior.pid, thread_id()[1], CONFIG['starttime'])
        cycle['sandbox_open'] = False
    elif name == 'cf_sandbox_return':
        source = reg('rbx')
        row.update(result=signed(reg('rax'), 32), fd=signed(reg('r15'), 32), source=source,
                   requested_path=string(rbp - FRAME['path']), resolved=string(rbp - FRAME['resolved']),
                   actual_path=string(word(source + 0x38)), source_basename=string(word(source + 0x40)),
                   source_dirfd=int32(source + 0x80))
    elif name in CONFIG.get('downstream_sites', []):
        source = reg(CONFIG.get('downstream_source_register', 'r14'))
        row.update(result=signed(reg('rax'), 32), source=source,
                   actual_path_pointer=word(source + 0x38), frame_chain=frame_chain())
    elif name == 'reply_error':
        row.update(error=string(reg('rdi'), 512))
    elif name == 'cleanup_unlink_return':
        source = reg('rbx')
        row.update(result=signed(reg('rax'), 32), source=source, source_basename=string(word(source + 0x40)),
                   source_dirfd=int32(source + 0x80))
        row['source_dirfd_target'] = fd_target(row['source_dirfd'])
    for key, expression in CONFIG.get('snapshots', {}).get(name, {}).items():
        try:
            row[key] = eval(expression, {'__builtins__': {}}, dict(
                reg=reg, word=word, int32=int32, memory=memory, string=string, signed=signed,
                struct=struct, slides=slides, cycle=cycle))
        except (gdb.error, ValueError, OSError) as error:
            row[key] = dict(error=str(error), expression=expression)
    state['events'].append(row)
    emit('EVENT', row)
    return row


PATH_ARGS = {2: ('open', 'rdi'), 257: ('openat', 'rsi'), 4: ('stat', 'rdi'), 6: ('lstat', 'rdi'),
             262: ('newfstatat', 'rsi'), 332: ('statx', 'rsi'), 89: ('readlink', 'rdi'), 267: ('readlinkat', 'rsi'),
             87: ('unlink', 'rdi'), 263: ('unlinkat', 'rsi'), 82: ('rename', 'rdi'), 264: ('renameat', 'rsi'),
             316: ('renameat2', 'rsi'), 83: ('mkdir', 'rdi'), 258: ('mkdirat', 'rsi')}
NAMES = {3: 'close', 5: 'fstat', 72: 'fcntl', 91: 'fchmod', 93: 'fchown', 74: 'fsync', 75: 'fdatasync',
         1: 'write', 18: 'pwrite64', 46: 'sendmsg', 47: 'recvmsg', 44: 'sendto', 45: 'recvfrom'}
CATCH = ('open openat close stat lstat fstat newfstatat statx readlink readlinkat fcntl unlink unlinkat rename '
         'renameat renameat2 mkdir mkdirat fchown fchmod fsync fdatasync write pwrite64 sendmsg recvmsg sendto recvfrom')


def syscall_stop():
    thread = tuple(thread_id())
    number = reg('orig_rax')
    key = (thread, number)
    if key in pending:
        entry = pending.pop(key)
        value = signed(reg('rax'))
        row = dict(entry=entry, return_unix_time=time.time(), result=value,
                   linux_errno=-value if -4095 <= value < 0 else None)
        if number == 47 and entry.get('sandbox_open') and value >= 0:
            row['message_return'] = message_snapshot(memory, entry['registers']['rsi'], value)
        if number in (2, 257) and value >= 0:
            row['fd_target'] = fd_target(value)
        if number in (5, 262) and value == 0:
            address = entry['registers']['rsi' if number == 5 else 'rdx']
            raw = memory(address, 144)
            row['linux_stat'] = dict(st_dev=struct.unpack_from('<Q', raw, 0)[0],
                st_ino=struct.unpack_from('<Q', raw, 8)[0], st_mode=struct.unpack_from('<I', raw, 24)[0],
                st_uid=struct.unpack_from('<I', raw, 28)[0], st_gid=struct.unpack_from('<I', raw, 32)[0],
                st_size=struct.unpack_from('<q', raw, 48)[0], bytes_hex=raw.hex())
        if number in (89, 267) and value > 0:
            try:
                row['resolved_path'] = memory(entry['buffer'], min(value, 4096)).decode(errors='replace')
            except gdb.error as error:
                row['resolved_path_error'] = str(error)
        state['syscalls'].append(row)
        cycle['syscalls'] += 1
        emit('SYSCALL', row)
    elif cycle and thread == tuple(cycle['thread']):
        row = dict(number=number, name=PATH_ARGS.get(number, (NAMES.get(number, str(number)),))[0],
                   thread=list(thread), unix_time=time.time(), cycle=cycle['index'],
                   registers={k: reg(k) for k in ('rdi', 'rsi', 'rdx', 'r10', 'r8', 'r9')})
        if number in PATH_ARGS:
            row['path'] = safe_string(reg(PATH_ARGS[number][1]))
        if number in (257, 262, 263, 264, 267, 316, 332, 258):
            row.update(dirfd=signed(reg('rdi'), 32), dirfd_target=fd_target(signed(reg('rdi'), 32)))
        if number in (89, 267):
            row['buffer'] = reg('rsi' if number == 89 else 'rdx')
        if number in (2, 257):
            row['flags'] = reg('rsi' if number == 2 else 'rdx')
        if number in (82, 264, 316):
            row['destination'] = safe_string(reg('rsi' if number == 82 else 'r10'))
        if number in (3, 5, 72, 91, 93, 74, 75, 1, 18):
            row.update(fd=signed(reg('rdi'), 32), fd_target=fd_target(signed(reg('rdi'), 32)))
        if number in (46, 47) and cycle.get('sandbox_open'):
            row.update(sandbox_open=True, socket_fd=signed(reg('rdi'), 32), socket_target=fd_target(signed(reg('rdi'), 32)))
            if number == 46:
                row['message_entry'] = message_snapshot(memory, reg('rsi'))
        pending[key] = row


def enable_catchpoints(include_rpc=True):
    before = {bp.number for bp in gdb.breakpoints() or ()}
    names = CATCH if include_rpc else ' '.join(n for n in CATCH.split() if n not in ('sendmsg', 'recvmsg', 'sendto', 'recvfrom'))
    state.setdefault('catchpoint_setup', []).append(gdb.execute('catch syscall ' + names, to_string=True))
    catchpoints.extend(bp.number for bp in gdb.breakpoints() or () if bp.number not in before)


def disable_catchpoints():
    while catchpoints:
        gdb.execute('delete %d' % catchpoints.pop(), to_string=True)
    pending.clear()


def close_cycle(reason):
    global cycle
    for name in list(CONFIG['sites']):
        remove(name)
    disable_catchpoints()
    cycle.update(closed=reason, closed_unix_time=time.time())
    emit('CYCLE', cycle)
    cycle = None
    complete = [c for c in state['cycles'] if c['closed'] in ('cleanup-observed', 'request-complete')]
    if len(complete) >= CONFIG['max_cycles'] and CONFIG.get('detach_after_cycles', True):
        return False
    arm('select')
    if CONFIG.get('extended_cycles'):
        arm('cache_entry')
        arm('idle_accept')
    return True


def stopped(event):
    global last_stop
    last_stop = event


def handle_site(name):
    """Return False when observation should stop."""
    global cycle
    if name == 'cache_entry':
        cache_arguments[tuple(thread_id())] = dict(source=reg('rdi'), for_writing=reg('rdx') & 255,
                                                   euid=reg('rcx') & 0xffffffff, egid=reg('r8') & 0xffffffff)
        return True
    if name == 'idle_accept':
        source = reg('r14')
        path = string(word(source + 0x38))
        if not path or CONFIG['path_contains'] not in path or memory(reg('rbp') - 0x8f1, 1)[0] != 1:
            return True
        for label in ('select', 'cache_entry', 'idle_accept'):
            remove(label)
        cycle = dict(index=len(state['cycles']), thread=thread_id(), path=path, source=source,
                     selected_unix_time=time.time(), syscalls=0, closed=None, dirfd=int32(source + 0x80),
                     basename=string(word(source + 0x40)), sandbox_open=False, cached_source=True)
        state['cycles'].append(cycle)
        enable_catchpoints(include_rpc=not CONFIG.get('rpc_only_during_sandbox'))
        arm('reply_error')
        arm('cleanup_unlink_return')
        name = 'pre_validate'
    if name == 'select':
        rbp = reg('rbp')
        path = string(rbp - FRAME['path'])
        if int32(rbp - FRAME['for_writing']) & 0xff != 1 or CONFIG['path_contains'] not in (path or ''):
            state['ignored_hits'] += 1
            return True
        row = snapshot(name)
        cycle = dict(index=len(state['cycles']), thread=row['thread'], path=path, source=row['source'],
                     selected_unix_time=row['unix_time'], syscalls=0, closed=None, dirfd=row['dirfd'],
                     basename=row['basename'], cf_frame=rbp, sandbox_open=False)
        state['cycles'].append(cycle)
        remove('select')
        remove('cache_entry')
        remove('idle_accept')
        for label in ('create_join', 'getpath_return', 'sandbox_entry', 'cleanup_unlink_return'):
            arm(label)
        enable_catchpoints()
        return True
    if not cycle or thread_id() != cycle['thread']:
        state['other_thread_hits'] += 1
        return True
    row = snapshot(name)
    remove(name)
    if name == 'create_join':
        cycle.update(fd=row['fd'], created=row['created'])
        if not row['created'] and not CONFIG.get('extended_cycles'):
            return close_cycle('opened-existing')
        arm('cf_sandbox_return' if row['created'] else 'post_cache')
    elif name == 'getpath_return' and row['result'] == -1:
        arm('reply_error')
    elif name == 'sandbox_entry':
        arm('sandbox_return')
    elif name in ('sandbox_return', 'cf_sandbox_return'):
        if not armed('reply_error'):
            arm('reply_error')
        if name == 'cf_sandbox_return':
            if CONFIG.get('rpc_only_during_sandbox'):
                disable_catchpoints()
                enable_catchpoints(include_rpc=False)
            for label in CONFIG.get('downstream_sites', []):
                arm(label)
    elif name == 'cleanup_unlink_return':
        cycle['unlink_result'] = row['result']
        if not CONFIG.get('extended_cycles'):
            return close_cycle('cleanup-observed')
    action = CONFIG.get('transitions', {}).get(name, {})
    for label in action.get('remove', []):
        remove(label)
    for label in action.get('arm', []):
        if not armed(label):
            arm(label)
    if action.get('close'):
        return close_cycle('cleanup-observed' if 'unlink_result' in cycle else 'request-complete')
    return True


gdb.events.stop.connect(stopped)
try:
    for command in ('set pagination off', 'set confirm off', 'set print thread-events off',
                    'handle SIG34 SIG35 SIGCHLD SIGUSR1 SIGUSR2 SIGPIPE SIGALRM SIGWINCH SIGURG SIGIO nostop noprint pass',
                    'handle SIGTRAP stop print nopass',
                    'handle SIGSEGV SIGBUS SIGILL SIGABRT SIGFPE SIGSYS stop print pass',
                    'handle SIGINT stop print nopass'):
        gdb.execute(command, to_string=True)
    state['identity'] = identity(inferior.pid)
    assert state['identity']['starttime'] == CONFIG['starttime'], 'target identity changed'
    rows = [l.split(maxsplit=5) for l in state['identity']['maps'].splitlines()]
    for image, spec in CONFIG['images'].items():
        row = next(r for r in rows if len(r) == 6 and r[5].endswith(spec['suffix']) and 'x' in r[1])
        slides[image] = int(row[0].split('-')[0], 16) - (int(row[2], 16) - spec['fat_offset']) - spec['text_vm']
    state['slides'] = slides
    validate_all(state['identity']['maps'])
    arm('select')
    if CONFIG.get('extended_cycles'):
        arm('cache_entry')
        arm('idle_accept')
    state['outcome'] = 'armed'
    emit('ARMED', dict(pid=inferior.pid, slides=slides, sites=sorted(validated)))
    deadline = time.monotonic() + CONFIG['max_seconds']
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
            state['signals'].append(dict(signal=signal_name, pc=reg('pc'), thread=thread_id(), unix_time=time.time()))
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
        keep = True
        for bp in getattr(last_stop, 'breakpoints', []):
            if bp.number in sites:
                keep = handle_site(sites[bp.number][0]) and keep
            elif bp.number in catchpoints and cycle:
                syscall_stop()
        if not keep:
            state['outcome'] = 'cycles-observed'
            break
        if cycle and time.time() - cycle['selected_unix_time'] > CONFIG['cycle_seconds']:
            if not close_cycle('cycle-time-bound'):
                state['outcome'] = 'cycles-observed'
                break
        if time.monotonic() > deadline:
            state['outcome'] = 'time-bound'
            break
except (Exception, KeyboardInterrupt) as error:
    state.update(outcome='observer-error', error=repr(error))
finally:
    if inferior.pid:
        try:
            for _, bp in list(sites.values()):
                bp.delete()
            sites.clear()
            disable_catchpoints()
            gdb.execute('delete breakpoints', to_string=True)
            if state.get('detach_signal'):
                gdb.execute('handle ' + state['detach_signal'] + ' stop print pass', to_string=True)
            state['detach'] = gdb.execute('detach', to_string=True)
        except gdb.error as error:
            state['detach_error'] = str(error)
    gdb.events.stop.disconnect(stopped)
    state['finished_unix_time'] = time.time()
    emit('RESULT', state)
