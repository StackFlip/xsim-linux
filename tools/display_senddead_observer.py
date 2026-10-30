"""GDB signals-only capture of the event thread, with no breakpoint insertion.

XSIM_SIGNAL_CONFIG requires the target start ticks. Caught SIGTRAP is delivered
to the program after its bounded snapshot. An unhandled trap or fault ends the
observation and detaches with that signal pending. SIGINT bounds observation.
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
from tools.observer_mapped_image import checked_image_site

config = json.loads(os.environ['XSIM_SIGNAL_CONFIG'])
inferior = gdb.selected_inferior()
state = dict(outcome='setup', signals=[], started_unix_time=time.time(), config=config)
event = None


def capture(command):
    try:
        return gdb.execute(command, to_string=True)
    except gdb.error as error:
        return str(error)


def memory(address, size):
    return bytes(inferior.read_memory(address, size))


def mapped_site(pc, maps):
    row = next((r for line in maps.splitlines()
                if len(r := line.split(maxsplit=5)) == 6 and 'x' in r[1]
                and int(r[0].split('-')[0], 16) <= pc < int(r[0].split('-')[1], 16)), None)
    if row is None:
        return dict(error='PC has no executable file mapping')
    map_range = '-'.join('%x' % int(part, 16) for part in row[0].split('-'))
    mapped = Path('/proc/%d/map_files/%s' % (inferior.pid, map_range))
    attempts = []
    for path in (mapped, Path('/proc/%d/root' % inferior.pid) / row[5].lstrip('/')):
        try:
            raw = path.read_bytes()
            digest = hashlib.sha256(raw).hexdigest()
            result = checked_image_site(inferior.pid, maps, row[5], pc, digest, memory)
            result.update(hash_source=str(path), map_files_attempts=attempts)
            if raw[:4] in (b'\xcf\xfa\xed\xfe', b'\xca\xfe\xba\xbe'):
                from xsim.macho import MachO
                image = MachO(raw)
                fat = 0
                if raw[:4] == b'\xca\xfe\xba\xbe':
                    fat = next(struct.unpack_from('>5I', raw, 8 + 20*i)[2]
                               for i in range(struct.unpack_from('>I', raw, 4)[0])
                               if struct.unpack_from('>I', raw, 8 + 20*i)[0] == 0x01000007)
                offset = result['file_offset'] - fat
                segment = next(s for s in image.segments
                               if s.file_offset <= offset < s.file_offset + s.file_size)
                result['image_vm'] = segment.address + offset - segment.file_offset
            return result
        except Exception as error:
            attempts.append(dict(path=str(path), error=str(error)))
    return dict(error='mapped image authentication failed', attempts=attempts)


def stopped(value):
    global event
    event = value


gdb.events.stop.connect(stopped)
try:
    for command in ('set pagination off', 'set confirm off', 'set print thread-events off',
                    'handle all nostop noprint pass',
                    'handle SIGSEGV SIGBUS SIGILL SIGTRAP stop print nopass',
                    'handle SIGINT stop print nopass'):
        gdb.execute(command, to_string=True)
    raw = Path('/proc/%d/stat' % inferior.pid).read_text()
    assert raw[raw.rindex(')') + 2:].split()[19] == config['starttime'], 'target changed'
    state['armed_breakpoint_count'] = len(gdb.breakpoints() or [])
    assert state['armed_breakpoint_count'] == 0
    state['outcome'] = 'armed'
    print('XSIM_SIGNAL_ARMED ' + json.dumps(dict(pid=inferior.pid, unix_time=time.time())), flush=True)
    resume = 'continue'
    while inferior.pid:
        event = None
        gdb.execute(resume)
        if not inferior.pid:
            state['outcome'] = 'target-exited'
            break
        thread = getattr(event, 'inferior_thread', None)
        if thread is not None and thread.is_valid():
            thread.switch()
        signal = getattr(event, 'stop_signal', None)
        if signal is None:
            signo = int(gdb.parse_and_eval('$_siginfo.si_signo'))
            signal = {5:'SIGTRAP', 11:'SIGSEGV', 7:'SIGBUS', 4:'SIGILL', 2:'SIGINT'}.get(signo)
        if signal == 'SIGINT':
            state['outcome'] = 'bounded-interrupt'
            break
        assert signal in ('SIGSEGV', 'SIGBUS', 'SIGILL', 'SIGTRAP'), signal
        tick = time.monotonic()
        pc = int(gdb.parse_and_eval('$pc'))
        maps = Path('/proc/%d/maps' % inferior.pid).read_text()
        row = dict(signal=signal, pc=pc, unix_time=time.time(), thread=list(gdb.selected_thread().ptid),
                   siginfo=capture('p $_siginfo'), fault_address=capture('p/x $_siginfo._sifields._sigfault.si_addr'),
                   registers=capture('info registers'), backtrace=capture('bt 16'),
                   instructions=capture('x/12i $pc'), stack=capture('x/32gx $rsp'), maps=maps,
                   image=mapped_site(pc, maps))
        row['stopped_seconds'] = time.monotonic() - tick
        state['signals'].append(row)
        print('XSIM_SIGNAL_SNAPSHOT ' + json.dumps(row), flush=True)
        dispositions = {line.split(':')[0]:int(line.split()[1], 16)
                        for line in Path('/proc/%d/status' % inferior.pid).read_text().splitlines()
                        if line.startswith(('SigCgt:', 'SigIgn:'))}
        if signal == 'SIGTRAP' and (dispositions['SigCgt'] | dispositions['SigIgn']) & (1 << 4):
            resume = 'signal SIGTRAP'
            continue
        state.update(outcome='fault-observed', detach_signal=signal)
        break
except (Exception, KeyboardInterrupt) as error:
    state.update(outcome='observer-error', error=repr(error))
finally:
    if inferior.pid:
        if state.get('detach_signal'):
            gdb.execute('handle ' + state['detach_signal'] + ' stop print pass', to_string=True)
        state['detach'] = capture('detach')
    gdb.events.stop.disconnect(stopped)
    state['finished_unix_time'] = time.time()
    print('XSIM_SIGNAL_RESULT ' + json.dumps(state), flush=True)
