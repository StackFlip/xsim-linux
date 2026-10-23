"""GDB exception-and-fault capture of original backboardd after data migration.

XSIM_EXCEPTION_CONFIG requires the target start ticks. Hardware breakpoints are armed
at original libobjc's objc_exception_throw and original libc++abi's __cxa_throw, resolved
from the live mappings and validated against each mapped image's SHA-256 and live bytes
before arming; no original instruction byte is modified. On each throw the observer
records the exception object's class name through the disassembly-verified read path
(objc_debug_class_getNameRaw: bits at cls+0x20, mask 0xf007ffffffffff8, class_ro_t name at
+0x18), for the configured exception class (an NSException on originals) its configured
ivar strings (name, reason) read from the object, and the throwing thread's bounded
backtrace symbolized by image, VM and nearest symbol, then continues. It still stops only
on SIGSEGV, SIGBUS, SIGILL and SIGTRAP, records the faulting PC with authenticated image
and VM offset, registers, siginfo and a bounded symbolized backtrace, then detaches with
a fatal signal pending. A SIGTRAP the program itself catches is delivered after a bounded
snapshot. SIGINT bounds the observation.
"""
import hashlib
import json
import os
from pathlib import Path
import struct
import sys
import time

import gdb

sys.path[:0] = [str(Path(__file__).resolve().parents[1]), '/workspace']
from tools.observer_mapped_image import checked_image_site  # noqa: E402

config = json.loads(os.environ['XSIM_EXCEPTION_CONFIG'])
inferior = gdb.selected_inferior()
state = dict(outcome='setup', throws=[], throw_count=0, signals=[], sites={},
             started_unix_time=time.time(), config=config)
event = None
stop_tick = None
sites = {}


def capture(command):
    try:
        return gdb.execute(command, to_string=True)
    except gdb.error as error:
        return str(error)


def memory(address, size):
    return bytes(inferior.read_memory(address, size))


def word(address):
    return struct.unpack('<Q', memory(address, 8))[0]


def u32(address):
    return struct.unpack('<I', memory(address, 4))[0]


def reg(name):
    return int(gdb.parse_and_eval('$' + name))


def cstr(address, maximum=256):
    if not address:
        return None
    raw = bytearray()
    for i in range(maximum):
        char = memory(address + i, 1)
        if char == b'\0':
            return raw.decode('utf-8', errors='replace')
        raw.extend(char)
    return dict(truncated=raw.decode('utf-8', errors='replace'))


def printable(value):
    return isinstance(value, str) and value and all(32 <= ord(c) < 127 for c in value)


class Images:
    """Read-only mapped-image cache: site resolution and frame symbolization."""

    def __init__(self, pid):
        self.pid = pid
        self.refresh()
        self.cache = {}

    def refresh(self):
        self.maps = Path('/proc/%d/maps' % self.pid).read_text()
        self.rows = []
        for line in self.maps.splitlines():
            parts = line.split(maxsplit=5)
            if len(parts) == 6 and 'x' in parts[1]:
                self.rows.append(dict(start=int(parts[0].split('-')[0], 16),
                                       end=int(parts[0].split('-')[1], 16),
                                       offset=int(parts[2], 16), path=parts[5]))

    def row_for(self, address, suffix=None):
        return next((r for r in self.rows if r['start'] <= address < r['end']
                     and (suffix is None or r['path'].endswith(suffix))), None)

    def _read(self, row):
        map_range = '%x-%x' % (row['start'], row['end'])
        for path in (Path('/proc/%d/map_files/%s' % (self.pid, map_range)),
                     Path('/proc/%d/root' % self.pid) / row['path'].lstrip('/')):
            try:
                return path, path.read_bytes()
            except OSError:
                continue
        raise ValueError('mapped image unreadable: ' + row['path'])

    def image(self, row):
        key = (row['offset'], row['path'])
        if key in self.cache:
            return self.cache[key]
        path, raw = self._read(row)
        record = dict(path=row['path'], basename=row['path'].rsplit('/', 1)[-1],
                      sha256=hashlib.sha256(raw).hexdigest(), host=str(path))
        fat = 0
        data = raw
        if raw[:4] == b'\xcf\xfa\xed\xfe':
            pass
        elif raw[:4] == b'\xca\xfe\xba\xbe':
            count = struct.unpack_from('>I', raw, 4)[0]
            fat = next((struct.unpack_from('>5I', raw, 8 + 20 * i)[2]
                        for i in range(count)
                        if struct.unpack_from('>5I', raw, 8 + 20 * i)[0] == 0x01000007), None)
            if fat is None:
                record['kind'] = 'fat-without-x86_64'
                self.cache[key] = record
                return record
            data = raw[fat:]
        else:
            record['kind'] = 'non-macho'
            self.cache[key] = record
            return record
        from xsim.macho import MachO
        macho = MachO(data)
        symbols = sorted((value, name.lstrip('_')) for name, value in macho.symbols.items() if value)
        record.update(kind='macho', fat=fat, macho=macho, symbols=symbols)
        self.cache[key] = record
        return record

    def vm_of(self, row, record, address):
        """Image VM address for a live address inside an executable mapping."""
        if record['kind'] != 'macho':
            return None
        file_offset = row['offset'] + address - row['start'] - record['fat']
        segment = next((s for s in record['macho'].segments
                        if s.file_offset <= file_offset < s.file_offset + s.file_size), None)
        if segment is None:
            return None
        return segment.address + file_offset - segment.file_offset

    def symbolize(self, address):
        row = self.row_for(address)
        if row is None:
            return dict(pc=address, mapped=False)
        record = dict(pc=address, image=row['path'].rsplit('/', 1)[-1], mapping=row['path'],
                      mapping_offset=row['offset'] + address - row['start'])
        image = self.image(row)
        record['image_sha256'] = image['sha256']
        vm = self.vm_of(row, image, address)
        if vm is None:
            record['kind'] = image.get('kind', 'macho')
            return record
        record['image_vm'] = vm
        candidates = [s for s in image['symbols'] if s[0] <= vm]
        if candidates:
            symbol_vm, name = candidates[-1]
            record['symbol'], record['plus'] = name, vm - symbol_vm
        return record

    def resolve_symbol(self, suffix, symbol):
        """Live address of a symbol inside the mapped image whose path ends with suffix."""
        wanted = '_' + symbol.lstrip('_')
        for row in self.rows:
            if not row['path'].endswith(suffix):
                continue
            image = self.image(row)
            if image['kind'] != 'macho':
                continue
            if wanted not in image['macho'].symbols:
                continue
            vm = image['macho'].symbols[wanted]
            segment = next(s for s in image['macho'].segments if s.address <= vm < s.address + s.size)
            file_offset = image['fat'] + segment.file_offset + vm - segment.address
            address = row['start'] + file_offset - row['offset']
            if not row['start'] <= address < row['end']:
                continue
            return row, address, vm, image['sha256']
        raise ValueError('symbol %s not found in any mapped %s' % (wanted, suffix))


def class_name_ro(cls):
    """The disassembly-verified class-name read path of objc_debug_class_getNameRaw."""
    bits = word(cls + 0x20)
    mask = 0xf007ffffffffff8
    if bits >> 63:
        value = word((bits & mask) + 8)
        if value & 1:
            value = word(value & ~1)
    else:
        value = bits & mask
    return cstr(word(value + 0x18)), value


def class_chain(exception_object):
    chain, ros = [], {}
    cls = word(exception_object)
    for _ in range(8):
        if not cls:
            break
        try:
            name, ro = class_name_ro(cls)
            chain.append(dict(cls=cls, name=name))
            if printable(name):
                ros[name] = ro
            cls = word(cls + 8)
        except (gdb.error, ValueError) as error:
            chain.append(dict(cls=cls, error=str(error)))
            break
    return chain, ros


def ivar_offsets(ro, wanted):
    """Offsets of the wanted ivars from a live class_ro_t, validated by name text."""
    result = {}
    ivars = word(ro + 0x30)
    entsize, count = u32(ivars), u32(ivars + 4)
    if not 8 <= entsize <= 64 or count > 128:
        return dict(error='implausible ivar list', entsize=entsize, count=count)
    for i in range(count):
        entry = ivars + 8 + i * entsize
        name = cstr(word(entry + 8), 64)
        if printable(name) and name in wanted:
            result[name] = struct.unpack('<I', memory(word(entry), 4))[0]
    return result


def decode_string(pointer):
    """Bounded read-only decode of one string object, with optional inferior calls."""
    out = dict(object=pointer)
    try:
        out['head_hex'] = memory(pointer, 32).hex()
    except (gdb.error, ValueError) as error:
        out['head_error'] = str(error)
    try:
        flags, length, bytes_pointer = u32(pointer + 8), u32(pointer + 12), word(pointer + 16)
        out['constant_layout'] = dict(flags=flags, length=length, bytes=bytes_pointer)
        if 0 < length <= 512:
            raw = memory(bytes_pointer, length * 2)
            out['raw_hex'] = raw.hex()
            stop = raw.find(b'\0')
            out['ascii_attempt'] = raw[:stop if 0 <= stop <= length else length].decode('utf-8', 'replace')
            out['utf16_attempt'] = memory(bytes_pointer, length * 2).decode('utf-16-le', 'replace')
    except (gdb.error, ValueError) as error:
        out['constant_error'] = str(error)
    for key, address in string_calls.items():
        try:
            if key == 'cstr_ptr':
                value = int(gdb.parse_and_eval(
                    '((char*(*)(unsigned long, unsigned int))0x%x)(%d, 0x08000100)' % (address, pointer)))
                out['cstr_ptr_call'] = value
                if value:
                    out['cstr_ptr_call_string'] = cstr(value)
            else:
                buffer = reg('rsp') - 0x10000
                ok = int(gdb.parse_and_eval(
                    '((unsigned char(*)(unsigned long, char*, unsigned long, unsigned int))0x%x)'
                    '(%d, %d, 4096, 0x08000100)' % (address, pointer, buffer)))
                out['cstr_get_call'] = bool(ok)
                if ok:
                    out['cstr_get_call_string'] = memory(buffer, 4096).split(b'\0', 1)[0].decode('utf-8', 'replace')
        except (gdb.error, ValueError) as error:
            out[key + '_error'] = str(error)
    return out


def frames(images, limit):
    out = []
    frame = gdb.newest_frame()
    while frame is not None and len(out) < limit:
        try:
            out.append(images.symbolize(int(frame.pc())))
        except (gdb.error, ValueError) as error:
            out.append(dict(error=str(error)))
            break
        frame = frame.older()
    return out


def record_throw(images, name):
    tick = time.monotonic()
    row = dict(site=name, unix_time=time.time(), thread=list(gdb.selected_thread().ptid),
               pc=reg('pc'), registers=capture('info registers'),
               backtrace_text=capture('bt %d' % config['backtrace_frames']))
    exception = dict(object=reg('rdi'))
    if name == 'objc_throw':
        if exception['object'] >> 63:
            exception['tagged'] = True
        else:
            chain, ros = class_chain(exception['object'])
            exception['class_chain'] = chain
            modeled = config.get('modeled_exception') or {}
            target = modeled.get('class')
            if target in ros:
                wanted = modeled.get('ivar_names', ['name', 'reason'])
                try:
                    offsets = ivar_offsets(ros[target], wanted)
                except (gdb.error, ValueError) as error:
                    offsets = dict(error=str(error))
                if all(w in offsets for w in wanted):
                    exception['ivar_offsets'] = offsets
                else:
                    exception['ivar_offsets'] = dict(fallback=True,
                                                     **{w: 8 * (i + 1) for i, w in enumerate(wanted)})
                    offsets = exception['ivar_offsets']
                exception['strings'] = {w: decode_string(word(exception['object'] + offsets[w]))
                                        for w in wanted}
    else:
        type_info = reg('rsi')
        exception['type_info'] = type_info
        exception['type_name'] = cstr(word(type_info + 8)) if type_info else None
    row['exception'] = exception
    row['frames'] = frames(images, config['backtrace_frames'])
    row['stopped_seconds'] = time.monotonic() - tick
    state['throws'].append(row)
    print('XSIM_EXCEPTION_THROW ' + json.dumps(row), flush=True)


def fault_row(images, signal):
    tick = time.monotonic()
    pc = reg('pc')
    images.refresh()
    site = images.symbolize(pc)
    mapping = site.get('mapping')
    if mapping:
        try:
            row = images.row_for(pc)
            digest = images.image(row)['sha256']
            site['authenticated'] = checked_image_site(inferior.pid, images.maps, Path(mapping).name,
                                                       pc, digest, memory)
        except (OSError, ValueError, StopIteration, gdb.error) as error:
            site['authentication_error'] = str(error)
    row = dict(signal=signal, pc=pc, unix_time=time.time(), thread=list(gdb.selected_thread().ptid),
               siginfo=capture('p $_siginfo'),
               fault_address=capture('p/x $_siginfo._sifields._sigfault.si_addr'),
               registers=capture('info registers'), backtrace_text=capture('bt %d' % config['backtrace_frames']),
               instructions=capture('x/12i $pc'), stack=capture('x/32gx $rsp'), maps=images.maps,
               site=site, frames=frames(images, config['backtrace_frames']))
    row['stopped_seconds'] = time.monotonic() - tick
    state['signals'].append(row)
    print('XSIM_EXCEPTION_FAULT ' + json.dumps(row), flush=True)


def stopped(value):
    global event
    event = value


gdb.events.stop.connect(stopped)
string_calls = {}
try:
    for command in ('set pagination off', 'set confirm off', 'set print thread-events off',
                    'handle all nostop noprint pass',
                    'handle SIGSEGV SIGBUS SIGILL SIGTRAP stop print nopass',
                    'handle SIGINT stop print nopass'):
        gdb.execute(command, to_string=True)
    raw = Path('/proc/%d/stat' % inferior.pid).read_text()
    assert raw[raw.rindex(')') + 2:].split()[19] == config['starttime'], 'target changed'
    images = Images(inferior.pid)
    for name, spec in config['sites'].items():
        if spec.get('kind') == 'macho':
            row, address, vm, digest = images.resolve_symbol(spec['suffix'], spec['symbol'])
        else:
            address = spec['address']
            row = images.row_for(address, spec['suffix'])
            assert row is not None, 'absolute site outside its mapping: ' + name
            path, raw_image = images._read(row)
            digest = hashlib.sha256(raw_image).hexdigest()
        validation = checked_image_site(inferior.pid, images.maps, spec['suffix'], address, digest, memory)
        assert validation['sha256'] == digest
        if spec.get('sha256'):
            assert digest == spec['sha256'], 'unexpected image for ' + name
        breakpoint = gdb.Breakpoint('*0x%x' % address, type=gdb.BP_HARDWARE_BREAKPOINT, internal=True)
        sites[breakpoint.number] = (name, breakpoint)
        state['sites'][name] = dict(spec=spec, address=address, image_sha256=digest, validation=validation,
                                    symbol_vm=vm if spec.get('kind') == 'macho' else None)
    for key, spec in (config.get('string_calls') or {}).items():
        row, address, vm, digest = images.resolve_symbol(spec['suffix'], spec['symbol'])
        string_calls[key] = address
        state['sites']['string_' + key] = dict(spec=spec, address=address, image_sha256=digest, symbol_vm=vm)
    state['armed_breakpoint_count'] = len(sites)
    state['gdb_breakpoint_count'] = len(gdb.breakpoints() or [])
    state['outcome'] = 'armed'
    print('XSIM_EXCEPTION_ARMED ' + json.dumps(dict(pid=inferior.pid, unix_time=time.time(),
                                                    sites={k: v['address'] for k, v in state['sites'].items()})), flush=True)
    started = time.monotonic()
    resume = 'continue'
    while inferior.pid:
        event = None
        gdb.execute(resume)
        resume = 'continue'
        if not inferior.pid:
            state['outcome'] = 'target-exited'
            break
        thread = getattr(event, 'inferior_thread', None)
        if thread is not None and thread.is_valid():
            thread.switch()
        hits = {b.number for b in (getattr(event, 'breakpoints', None) or []) if b.is_valid()}
        if hits:
            state['throw_count'] += 1
            if len(state['throws']) < config['max_throws']:
                for number, (name, _) in sites.items():
                    if number in hits:
                        record_throw(images, name)
            else:
                print('XSIM_EXCEPTION_THROW_SKIPPED ' + json.dumps(dict(count=state['throw_count'])), flush=True)
            if time.monotonic() - started > config['max_seconds']:
                state['outcome'] = 'bounded-time'
                break
            continue
        signal = getattr(event, 'stop_signal', None)
        if signal is None:
            signo = int(gdb.parse_and_eval('$_siginfo.si_signo'))
            signal = {5: 'SIGTRAP', 11: 'SIGSEGV', 7: 'SIGBUS', 4: 'SIGILL', 2: 'SIGINT'}.get(signo)
        if signal == 'SIGINT':
            state['outcome'] = 'bounded-interrupt'
            break
        assert signal in ('SIGSEGV', 'SIGBUS', 'SIGILL', 'SIGTRAP'), signal
        dispositions = {line.split(':')[0]: int(line.split()[1], 16)
                        for line in Path('/proc/%d/status' % inferior.pid).read_text().splitlines()
                        if line.startswith(('SigCgt:', 'SigIgn:'))}
        if signal == 'SIGTRAP' and (dispositions['SigCgt'] | dispositions['SigIgn']) & (1 << 4):
            fault_row(images, signal)
            print('XSIM_EXCEPTION_DELIVER ' + json.dumps(dict(signal=signal)), flush=True)
            resume = 'signal SIGTRAP'
            if time.monotonic() - started > config['max_seconds']:
                state['outcome'] = 'bounded-time'
                break
            continue
        fault_row(images, signal)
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
    print('XSIM_EXCEPTION_RESULT ' + json.dumps(state), flush=True)
