"""GDB signal capture and authenticated named hardware sites for SFB send-dead.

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
state = dict(outcome='setup', signals=[], hits=[], sites=[], started_unix_time=time.time(), config=config)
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


class NamedSite(gdb.Breakpoint):
    def __init__(self, spec, address):
        self.spec = spec
        super().__init__('*0x%x' % address, type=gdb.BP_HARDWARE_BREAKPOINT, internal=True)

    def stop(self):
        row = dict(name=self.spec['name'], symbol=self.spec['symbol'],
                   pc=int(gdb.parse_and_eval('$pc')), unix_time=time.time(),
                   monotonic=time.monotonic(), thread=list(gdb.selected_thread().ptid),
                   registers={r:int(gdb.parse_and_eval('$'+r)) for r in ('rdi','rsi','rdx','rcx','rax')},
                   backtrace=capture('bt 8'))
        state['hits'].append(row)
        print('XSIM_SENDDEAD_HIT ' + json.dumps(row), flush=True)
        return len(state['hits']) >= 64


def arm_sites():
    specs = config.get('sites', [])
    assert len(specs) <= 4, 'x86 hardware breakpoint capacity'
    if not specs:
        return
    path = Path(config['image'])
    data = path.read_bytes()
    assert hashlib.sha256(data).hexdigest() == config['image_sha256']
    maps = Path('/proc/%d/maps' % inferior.pid).read_text()
    for spec in specs:
        if data[:4] == b'\x7fELF':
            address = int(gdb.parse_and_eval('&' + spec['symbol'])) + spec.get('offset', 0)
        else:
            from xsim.macho import MachO
            image = MachO(data)
            fat = next((struct.unpack_from('>5I', data, 8+20*i)[2]
                        for i in range(struct.unpack_from('>I', data, 4)[0])
                        if struct.unpack_from('>I', data, 8+20*i)[0] == 0x01000007), 0) if data[:4] == b'\xca\xfe\xba\xbe' else 0
            vm = image.symbols[spec['symbol']] + spec.get('offset', 0)
            segment = next(s for s in image.segments if s.address <= vm < s.address+s.file_size)
            offset = fat + segment.file_offset + vm - segment.address
            row = next(r for line in maps.splitlines()
                       if len(r := line.split(maxsplit=5)) == 6 and r[5] == str(path)
                       and 'x' in r[1] and int(r[2],16) <= offset < int(r[2],16)+int(r[0].split('-')[1],16)-int(r[0].split('-')[0],16))
            address = int(row[0].split('-')[0],16) + offset-int(row[2],16)
        auth = checked_image_site(inferior.pid, maps, str(path), address,
                                  config['image_sha256'], memory)
        state['sites'].append(dict(spec=spec, authentication=auth))
    for site in state['sites']:
        NamedSite(site['spec'], site['authentication']['address'])


gdb.events.stop.connect(stopped)
try:
    for command in ('set pagination off', 'set confirm off', 'set print thread-events off',
                    'handle all nostop noprint pass',
                    'handle SIGSEGV SIGBUS SIGILL SIGTRAP stop print nopass',
                    'handle SIGINT stop print nopass'):
        gdb.execute(command, to_string=True)
    raw = Path('/proc/%d/stat' % inferior.pid).read_text()
    assert raw[raw.rindex(')') + 2:].split()[19] == config['starttime'], 'target changed'
    if config.get('main_image_sha256'):
        maps = Path('/proc/%d/maps' % inferior.pid).read_text()
        row = next(r for l in maps.splitlines() if len(r:=l.split(maxsplit=5))==6 and r[5].endswith('/usr/libexec/backboardd') and 'x' in r[1])
        state['main_authentication'] = checked_image_site(inferior.pid, maps, '/usr/libexec/backboardd', int(row[0].split('-')[0],16), config['main_image_sha256'], memory)
    arm_sites()
    state['armed_breakpoint_count'] = len(gdb.breakpoints() or [])
    assert state['armed_breakpoint_count'] == len(config.get('sites', []))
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
        if isinstance(event, gdb.BreakpointEvent):
            state['outcome'] = 'hit-limit'
            break
        if signal == 'SIGINT':
            state['outcome'] = 'bounded-interrupt'
            state['bounded_stacks'] = capture('thread apply all bt 12')
            state['bounded_maps'] = Path('/proc/%d/maps' % inferior.pid).read_text()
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
    for bp in list(gdb.breakpoints() or []):
        bp.delete()
    if inferior.pid:
        if state.get('detach_signal'):
            gdb.execute('handle ' + state['detach_signal'] + ' stop print pass', to_string=True)
        state['detach'] = capture('detach')
    gdb.events.stop.disconnect(stopped)
    state['finished_unix_time'] = time.time()
    print('XSIM_SIGNAL_RESULT ' + json.dumps(state), flush=True)
