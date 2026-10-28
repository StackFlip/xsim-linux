#!/usr/bin/env python3
"""Observer: original backboardd unote lifetime (r3).

Question: does the current original backboardd retain its unote owner through
the disabled-DISPATCH2 deletion, terminal delivery/acknowledgement and the
consuming receive?  The renderer reuses the pinned historical 72-byte kevent
decoder (unote bytes at udata, owner word at udata+8) and the authenticated
all-stop signal discipline, adding only the current composition's workloop
deliver call-site.  Every stage keeps raw values; nothing is decoded into an
invented identity.  No Apple file, provider byte or native source changes.
"""
import argparse
import contextlib
import hashlib
import json
import os
from pathlib import Path
import shutil
import struct
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tools import run_bootstrap_lsd_user_container as base
from tools import run_bootstrap_unote_lifetime as replay

NAME = 'bootstrap-unote-lifetime-20261028-r3'
STORAGE = Path('/mnt/DATA/xsim-linux-cache') / NAME
EVIDENCE = ROOT / '.cache/evidence' / NAME
DEBUGGER = Path('/mnt/DATA/xsim-linux-cache/bootstrap-sqlite-lock-20261024-r36'
                '/observer-development/host-gdb/gdb')
DEBUGGER_SHA = 'fe31575e5f07065869db9d9b1e1b49892370a18dd8771d019443aa2fd59d2074'
OBSERVE_SECONDS = 240
POST_WAIT_SECONDS = 90

# The single call through the workloop engine's registered callback in the
# accepted 85fc6aad libxsim_kernel.dylib: _worker+0x67d (inlined deliver),
# 'callq *_callback'.  The displacement resolves to _callback in __DATA.
DELIVER_SITE = {'suffix': 'libdispatch-checked-libxsim_kernel.dylib'.replace('libdispatch-checked-', ''),
                'offset': 0xd3cd, 'instruction': 'ff15edaf0100', 'callback_bss': 0x283c0}
LIBDISPATCH_SITES = {'receive_entry': 0x26b63, 'fault_site': 0x26b9b}

RENDERER = r'''set pagination off
set confirm off
set print thread-events off
handle SIG34 SIG35 SIGCHLD SIGUSR1 SIGUSR2 SIGPIPE SIGALRM SIGWINCH nostop noprint pass
handle SIGTRAP stop print nopass
handle SIGSEGV SIGBUS SIGILL SIGABRT stop print pass
python
import gdb, json, os, pathlib, struct, sys, time
state = dict(outcome='incomplete', started_unix_time=time.time(), exceptions=[],
             kevents=[], armed=[], images={}, truncated=False, dropped=0,
             deliver_site=json.loads(os.environ.get('XSIM_UNOTE_DELIVER_SITE', '{}')))
LIMIT = 2000
def stopped(event):
    stop_signal = getattr(event, 'stop_signal', None)
    if stop_signal is None and not isinstance(event, gdb.BreakpointEvent):
        try:
            if int(gdb.parse_and_eval('$_siginfo.si_signo')) == 5:
                stop_signal = 'SIGTRAP'
        except gdb.error:
            pass
    if stop_signal:
        state['signal'] = stop_signal
        state.setdefault('signals', []).append(dict(signal=stop_signal,
            thread=list(gdb.selected_thread().ptid), unix_time=time.time()))
gdb.events.stop.connect(stopped)
def capture(command):
    try:
        return gdb.execute(command, to_string=True)
    except gdb.error as error:
        return 'GDB capture error: ' + str(error)
def emit(kind, value):
    print('XSIM_' + kind + ' ' + json.dumps(value), flush=True)
def memory(address, size):
    return bytes(gdb.selected_inferior().read_memory(address, size))
def word(address):
    return struct.unpack('<Q', memory(address, 8))[0]
def safe_bytes(address, size):
    try:
        return memory(address, size).hex()
    except Exception as error:
        return str(error)
def maps():
    return pathlib.Path('/proc/%d/maps' % gdb.selected_inferior().pid).read_text()
def rows():
    for line in maps().splitlines():
        f = line.split(maxsplit=5)
        lo, hi = (int(x, 16) for x in f[0].split('-'))
        yield lo, hi, f, line
def frames():
    result = []
    try:
        fp = int(gdb.parse_and_eval('$rbp'))
        for i in range(20):
            nxt, pc = struct.unpack('<QQ', memory(fp, 16))
            result.append({'fp': fp, 'pc': pc})
            if nxt <= fp or nxt - fp > 1048576:
                break
            fp = nxt
    except Exception as error:
        result.append({'error': str(error)})
    return result
def thread_frame_chains():
    original = gdb.selected_thread()
    result = []
    try:
        for thread in gdb.selected_inferior().threads():
            try:
                thread.switch()
                registers = {name: int(gdb.parse_and_eval('$' + name))
                             for name in ('rip', 'rsp', 'rbp')}
                result.append(dict(thread=list(thread.ptid), registers=registers,
                                   frames=frames()))
            except Exception as error:
                result.append(dict(thread=list(thread.ptid), error=str(error)))
    finally:
        if original and original.is_valid():
            original.switch()
    return result
def kevents(address, count):
    result = []
    for index in range(min(max(count, 0), 32)):
        location = address + index * 72
        try:
            raw = memory(location, 72)
            ident, filt, flags, qos, udata, fflags, xflags, data, *ext = struct.unpack('<QhHiQIIq4Q', raw)
            item = dict(address=location, raw=raw.hex(), ident=ident, filter=filt,
                        flags=flags, qos=qos, udata=udata, fflags=fflags,
                        xflags=xflags, data=data, ext=ext)
            if filt == -8 and udata > 4096:
                item['unote'] = safe_bytes(udata, 64)
                try:
                    item['owner_word'] = word(udata + 8)
                except Exception:
                    pass
            result.append(item)
        except Exception as error:
            result.append(dict(address=location, error=str(error)))
    return result
def append(item):
    if len(state['kevents']) >= LIMIT:
        state['truncated'] = True
        state['dropped'] += 1
        return
    item['sequence'] = len(state['kevents'])
    state['kevents'].append(item)
    emit('KEVENT', item)
def registers(*names):
    mask = (1 << 64) - 1
    return {name: int(gdb.parse_and_eval('$' + name)) & mask for name in names}
class KeventReturned(gdb.FinishBreakpoint):
    def __init__(self, item):
        super().__init__(internal=True)
        self.item = item
    def stop(self):
        try:
            count = int(gdb.parse_and_eval('$rax'))
            if count >= 1 << 63:
                count -= 1 << 64
            item = dict(kind='kevent-return', call=self.item['sequence'],
                        result=count, thread=list(gdb.selected_thread().ptid),
                        unix_time=time.time())
            if 0 < count <= 32:
                item['events'] = kevents(self.item['output'], count)
            append(item)
        except Exception as error:
            state['exceptions'].append(dict(stage='kevent-return', error=str(error)))
            emit('KEVENT_ERROR', dict(error=str(error)))
        return False
class Site(gdb.Breakpoint):
    def __init__(self, kind, address, source):
        super().__init__('*%#x' % address, internal=True)
        self.kind, self.source = kind, source
    def stop(self):
        try:
            item = dict(kind=self.kind, sequence=len(state['kevents']), source=self.source,
                        thread=list(gdb.selected_thread().ptid), unix_time=time.time())
            regs = registers('rdi', 'rsi', 'rdx', 'rcx', 'r8', 'r9', 'rsp')
            item['registers'] = regs
            if self.kind == 'kevent-entry':
                item.update(id=regs['rdi'], changes=kevents(regs['rsi'], regs['rdx']),
                            output=regs['rcx'], nevents=regs['r8'],
                            flags=word(regs['rsp'] + 16) & 0xffffffff)
                KeventReturned(item)
            elif self.kind == 'workloop-deliver':
                item.update(id=word(regs['rdi']), arena=word(regs['rsi']),
                            count=struct.unpack('<i', memory(regs['rdx'], 4))[0])
                item['events'] = kevents(item['arena'], item['count'])
            elif self.kind == 'mach-receive':
                item.update(udata=regs['rdi'], unote=safe_bytes(regs['rdi'], 64),
                            message=safe_bytes(regs['rdx'], 128), frames=frames())
                try:
                    item['owner_word'] = word(regs['rdi'] + 8)
                except Exception:
                    pass
            append(item)
        except Exception as error:
            state['exceptions'].append(dict(stage=self.kind, error=str(error)))
            emit('KEVENT_ERROR', dict(kind=self.kind, error=str(error)))
        return False
def note_arm(entry):
    state['armed'].append(entry)
    emit('ARM', entry)
def arm():
    for name, kind in (('xsim_sys_kevent_id', 'kevent-entry'),
                       ('xsim_fixture_deliver', 'workloop-deliver'),
                       ('xsim_fixture_mach_receive', 'mach-receive')):
        try:
            address = int(gdb.parse_and_eval('&' + name))
            Site(kind, address, 'symbol:' + name)
            note_arm(dict(kind=kind, address=address, source='symbol:' + name))
        except gdb.error:
            pass
    try:
        from xsim.macho import MachO
    except ImportError:
        note_arm(dict(kind='note', source='images',
                      note='xsim.macho unavailable; image sites not armed'))
        return
    site = state['deliver_site']
    for lo, hi, f, line in rows():
        if len(f) != 6 or 'r-x' not in f[1]:
            continue
        path = f[5]
        wanted = site.get('suffix') if site.get('suffix') else None
        is_engine = wanted and path.endswith('/' + wanted)
        is_dispatch = path.endswith('/libdispatch.dylib')
        if not is_engine and not is_dispatch:
            continue
        try:
            imagepath = pathlib.Path(path)
            if not imagepath.exists():
                imagepath = pathlib.Path('/proc/%d/root' % gdb.selected_inferior().pid) / path.lstrip('/')
            raw = imagepath.read_bytes()
            image = MachO(raw)
            fat = 0
            if raw[:4] == b'\xca\xfe\xba\xbe':
                fat = next(struct.unpack_from('>5I', raw, 8 + 20 * i)[2]
                           for i in range(struct.unpack_from('>I', raw, 4)[0])
                           if struct.unpack_from('>I', raw, 8 + 20 * i)[0] == 0x01000007)
            off = int(f[2], 16) - fat
            seg = next(s for s in image.segments
                       if s.file_offset <= off < s.file_offset + s.file_size)
            slide = lo - (seg.address + off - seg.file_offset)
            record = dict(slide=slide, sha256=hashlib.sha256(raw).hexdigest()
                          if False else __import__('hashlib').sha256(raw).hexdigest())
            state['images'][path] = record
            if is_engine:
                address = slide + site['offset']
                live = memory(address, len(bytes.fromhex(site['instruction'])))
                if live.hex() != site['instruction']:
                    note_arm(dict(kind='workloop-deliver', address=address, refused=True,
                                  expected=site['instruction'], observed=live.hex()))
                else:
                    Site('workloop-deliver', address, 'call-site:%s+%#x' % (wanted, site['offset']))
                    note_arm(dict(kind='workloop-deliver', address=address,
                                  source='call-site:%s+%#x' % (wanted, site['offset']),
                                  instruction=live.hex()))
                for symbol in ('_xsim_sys_kevent_id',):
                    if symbol in image.symbols:
                        address = slide + image.symbols[symbol]
                        Site('kevent-entry', address, 'image:' + symbol)
                        note_arm(dict(kind='kevent-entry', address=address,
                                      source='image:' + symbol + '@' + path))
            if is_dispatch:
                record['receive_entry_bytes'] = safe_bytes(slide + 0x26b63, 16)
                record['fault_site_bytes'] = safe_bytes(slide + 0x26b9b, 16)
                if '__dispatch_kevent_mach_msg_recv' in image.symbols:
                    address = slide + image.symbols['__dispatch_kevent_mach_msg_recv']
                    Site('mach-receive', address, 'image:__dispatch_kevent_mach_msg_recv')
                    note_arm(dict(kind='mach-receive', address=address,
                                  source='image:__dispatch_kevent_mach_msg_recv@' + path))
        except Exception as error:
            state['exceptions'].append(dict(path=path, error=repr(error)))
try:
    state['pid'] = gdb.selected_inferior().pid
    arm()
    state['armed_breakpoint_count'] = len(gdb.breakpoints() or [])
    emit('ARMED', dict(count=state['armed_breakpoint_count'], images=state['images']))
    if os.environ.get('XSIM_UNOTE_FIXTURE_RELEASE'):
        pathlib.Path(os.environ['XSIM_UNOTE_FIXTURE_RELEASE']).touch()
    resume = 'continue'
    while gdb.selected_inferior().pid:
        state['signal'] = None
        command, resume = resume, 'continue'
        gdb.execute(command)
        if state['signal'] == 'SIGTRAP':
            resume = 'signal SIGTRAP'
            continue
        if state['signal'] == 'SIGINT':
            state.update(outcome='stall-observed', reason='bounded-observation-interrupt',
                         unix_time=time.time())
            break
        if state['signal'] in ('SIGSEGV', 'SIGBUS', 'SIGILL', 'SIGABRT'):
            state.update(outcome='fault-observed', unix_time=time.time(),
                         rip=int(gdb.parse_and_eval('$pc')),
                         faulting_thread=list(gdb.selected_thread().ptid))
            state['maps'] = maps()
            state['frame_chain'] = frames()
            for command in ('p/x $pc', 'info registers', 'p $_siginfo', 'x/i $pc',
                            'bt 20', 'thread apply all bt 8'):
                print('XSIM_CAPTURE ' + command + '\n' + capture(command), flush=True)
            break
    if state['outcome'] == 'incomplete':
        state['reason'] = 'process-exited-without-fault'
except KeyboardInterrupt:
    state['reason'] = 'observer-interrupted'
except Exception as error:
    state['reason'] = 'observer-error: ' + repr(error)
finally:
    if gdb.selected_inferior().pid:
        try:
            state['final_maps'] = maps()
        except OSError as error:
            state['final_maps_error'] = str(error)
        state['final_threads'] = capture('info threads')
        state['final_stacks'] = capture('thread apply all bt 20')
        state['final_frame_chains'] = thread_frame_chains()
        try:
            state['final_environment'] = pathlib.Path(
                '/proc/%d/environ' % gdb.selected_inferior().pid).read_bytes().replace(
                    b'\0', b'\n').decode(errors='replace')
        except OSError as error:
            state['final_environment_error'] = str(error)
        state['detach'] = capture('detach')
    state['elapsed_seconds'] = time.time() - state['started_unix_time']
    print('XSIM_FAULT_RESULT ' + json.dumps(state), flush=True)
end
'''


def deliver_site_is_consistent(site=None):
    """The pinned call-site displacement must resolve to the callback slot."""
    site = site or DELIVER_SITE
    instruction = bytes.fromhex(site['instruction'])
    if len(instruction) != 6 or instruction[:2] != b'\xff\x15':
        return False
    displacement = struct.unpack('<i', instruction[2:])[0]
    return site['offset'] + 6 + displacement == site['callback_bss']


def deliver_site_spec():
    site = dict(DELIVER_SITE)
    assert deliver_site_is_consistent(site)
    return site


def site_address(maps_text, suffix, file_offset):
    """Executable mapping slide for one image suffix, or None."""
    from xsim.macho import MachO
    for line in maps_text.splitlines():
        f = line.split(maxsplit=5)
        if len(f) != 6 or 'r-x' not in f[1] or not f[5].endswith('/' + suffix):
            continue
        imagepath = Path(f[5])
        raw = imagepath.read_bytes()
        image = MachO(raw)
        fat = 0
        if raw[:4] == b'\xca\xfe\xba\xbe':
            fat = next(struct.unpack_from('>5I', raw, 8 + 20 * i)[2]
                       for i in range(struct.unpack_from('>I', raw, 4)[0])
                       if struct.unpack_from('>I', raw, 8 + 20 * i)[0] == 0x01000007)
        off = int(f[2], 16) - fat
        seg = next(s for s in image.segments
                   if s.file_offset <= off < s.file_offset + s.file_size)
        start = int(f[0].split('-')[0], 16)
        return start, start - (seg.address + off - seg.file_offset), hashlib.sha256(raw).hexdigest()
    return None


def extract_unote_lifetime(records, outcome):
    """Join only ordered raw userspace identities; kernel generations stay unknown.

    A pointer/port can be reused. An intervening add/delete closes a candidate;
    missing registration cannot be borrowed from an earlier process lifetime.
    """
    result = dict(following_outcome=outcome, gaps=[], joins=[], candidates=[],
                  request_generation=None, right_generation=None, knote_generation=None,
                  unote_generation=None)
    rows = [r for r in records if isinstance(r, dict)]
    sequences = [r.get('sequence') for r in rows]
    if any(type(n) is not int for n in sequences) or sequences != sorted(set(sequences)):
        result['gaps'].append('invalid-event-order')
        return result
    def identity(row, event):
        values = (row.get('id'), event.get('ident'), event.get('filter'), event.get('udata'))
        return values if all(type(v) is int for v in values) and values[2] == -8 and values[3] > 4096 else None
    def after(row, prior):
        return row['sequence'] > prior['sequence']
    for delete in rows:
        if delete.get('kind') != 'kevent-entry':
            continue
        for event in delete.get('changes', []):
            key = identity(delete, event)
            if (key is None or event.get('flags', 0) & 0x182 != 0x182
                    or event.get('flags', 0) & 0x4):
                continue
            candidate = dict(identity=list(key), delete=delete, delete_event=event)
            prior = [(r, e) for r in rows if r.get('kind') == 'kevent-entry'
                     and r['sequence'] < delete['sequence'] for e in r.get('changes', [])
                     if identity(r, e) == key and e.get('flags', 0) & 3]
            if prior and prior[-1][1].get('flags', 0) & 1:
                candidate['registration'] = prior[-1][0]
            returns = [r for r in rows if r.get('kind') == 'kevent-return'
                       and r.get('call') == delete['sequence'] and after(r, delete)
                       and r.get('thread') == delete.get('thread')]
            if len(returns) == 1:
                candidate['delete_result'] = returns[0]
            # Terminal deferred-delete is delivered with EV_DELETE. A callback
            # may run before the deleting caller's return on another thread.
            for delivery in rows:
                if delivery.get('kind') != 'workloop-deliver' or not after(delivery, delete):
                    continue
                for terminal in delivery.get('events', []):
                    if identity(delivery, terminal) != key:
                        continue
                    candidate.update(delivery=delivery, terminal_event=terminal,
                                     terminal_semantics_proved=False)
                    later = [r for r in rows if after(r, delivery)]
                    # Consumption occurs in the callback, before its subsequent
                    # kevent acknowledgement. Preserve that actual order.
                    receive = next((r for r in later if r.get('kind') == 'mach-receive'
                                    and r.get('udata') == key[3]
                                    and r.get('thread') == delivery.get('thread')), None)
                    if receive:
                        candidate['receive'] = receive
                    ack = next((r for r in later if r.get('kind') == 'kevent-entry'
                                and r.get('thread') == delivery.get('thread')
                                and any(identity(r, e) == key and e.get('flags', 0) & 2
                                        for e in r.get('changes', []))), None)
                    if ack:
                        candidate['acknowledgement'] = ack
                    break
                if 'delivery' in candidate:
                    break
            end = candidate.get('acknowledgement', candidate.get('receive', delete))['sequence']
            candidate['intervening_lifecycle_change'] = any(
                r.get('kind') == 'kevent-entry' and delete['sequence'] < r['sequence'] < end
                and r is not candidate.get('acknowledgement')
                and any(identity(r, e) == key and e.get('flags', 0) & 3 for e in r.get('changes', []))
                for r in rows)
            result['candidates'].append(candidate)
    if len(result['candidates']) != 1:
        result['gaps'].append('missing-or-ambiguous-disabled-DISPATCH2-delete')
    else:
        selected = result['candidates'][0]
        result['selected'] = selected
        for stage in ('registration', 'delete_result', 'delivery', 'receive', 'acknowledgement'):
            if stage not in selected:
                result['gaps'].append(stage)
        if selected['intervening_lifecycle_change']:
            result['gaps'].append('identity-reuse-or-intervening-lifecycle-change')
    result['gaps'] += ['kernel-generations-unobserved', 'disabled-knote-state-unobserved',
                       'encoded-owner-word-not-decoded', 'terminal-event-semantics-unproved']
    return result


def parse_renderer_output(text):
    records = []
    result = None
    for line in text.splitlines():
        if line.startswith('XSIM_KEVENT '):
            records.append(json.loads(line[len('XSIM_KEVENT '):]))
        elif line.startswith('XSIM_FAULT_RESULT '):
            result = json.loads(line[len('XSIM_FAULT_RESULT '):])
    return records, result


def classification(extracted, observation):
    """Raw nonzero owner storage is not proof of a retained owner object."""
    selected = extracted.get('selected', {})
    gaps = list(extracted.get('gaps', []))
    for name in ('truncated', 'exceptions'):
        if observation.get(name):
            gaps.append('observer-' + name)
    if not observation or observation.get('outcome') == 'incomplete':
        gaps.append('incomplete-observation')
    return dict(classification='Partial' if selected else 'Unverified', gaps=gaps,
                raw_owner_at_delete=selected.get('delete_event', {}).get('owner_word'),
                raw_owner_at_delivery=selected.get('terminal_event', {}).get('owner_word'),
                raw_owner_before_consumption=selected.get('receive', {}).get('owner_word'),
                following_outcome=extracted.get('following_outcome'), owner_survival_proved=False)


def require_qualification():
    from tools.launch_qualified_observer import validate
    receipt = 'qualification-container.json' if ROOT == Path('/workspace') else 'qualification.json'
    validate('suite-v1', STORAGE / receipt, [Path(__file__)],
             tests=[ROOT / 'tests/test_backboardd_unote_lifetime_observer.py'])


def bounded_window(source, offset, limit=1048576):
    """A source-indexed bounded byte window, never a whole giant copy."""
    size = source.stat().st_size
    length = max(0, min(size - offset, limit))
    with source.open('rb') as stream:
        stream.seek(offset)
        data = stream.read(length)
    return dict(path=str(source), offset=offset, file_size=size, window_bytes=length,
                truncated=size - offset > limit, sha256=hashlib.sha256(data).hexdigest(),
                data=data)


def scan_target():
    """The authenticated finder: post-exec original backboardd, untraced."""
    for p in Path('/proc').iterdir():
        if not p.name.isdigit():
            continue
        try:
            maps = (p / 'maps').read_text()
            if not any(l.endswith('/RuntimeRoot/usr/libexec/backboardd') for l in maps.splitlines()):
                continue
            if not any(l.endswith('/usr/lib/system/libdispatch.dylib') and 'r-xp' in l
                       for l in maps.splitlines()):
                continue
            if not any(l.endswith('/usr/lib/system/libsystem_kernel.dylib') and 'r-xp' in l
                       for l in maps.splitlines()):
                continue
            raw = (p / 'stat').read_text()
            fields = raw[raw.rindex(')') + 2:].split()
            status = (p / 'status').read_text()
            tracer = next(l.split()[1] for l in status.splitlines() if l.startswith('TracerPid:'))
            if tracer != '0':
                continue
            return dict(pid=int(p.name), start=fields[19], state=fields[0], maps=maps,
                        status=status, argv=[v.decode(errors='replace') for v in
                                             (p / 'cmdline').read_bytes().split(b'\0') if v])
        except OSError:
            continue
    return None


def authenticate_target(target, out):
    """Image/ABI authentication incl. the deliver call-site, before attach."""
    from tools.observer_mapped_image import checked_image_site
    proofs = {}
    proc = Path('/proc', str(target['pid']))
    fd = os.open(proc / 'mem', os.O_RDONLY)
    try:
        reader = lambda address, size: os.pread(fd, size, address)
        for image, pin in replay.PINS.items():
            suffix = '/RuntimeRoot/' + image
            if any('r-x' in l and l.endswith(suffix) for l in target['maps'].splitlines()):
                proofs[image] = base.authenticate_original(target, target['maps'], suffix, pin)
        engine = site_address(target['maps'], DELIVER_SITE['suffix'], None)
        if engine:
            start, slide, digest = engine
            address = slide + DELIVER_SITE['offset']
            instruction = bytes.fromhex(DELIVER_SITE['instruction'])
            observed = os.pread(fd, len(instruction), address)
            proofs['deliver-site'] = dict(mapping_suffix=DELIVER_SITE['suffix'],
                                          address=address, slide=slide, image_sha256=digest,
                                          expected=DELIVER_SITE['instruction'],
                                          observed=observed.hex(),
                                          verified=observed == instruction)
        mapping = proofs.get('usr/lib/system/libdispatch.dylib', {}).get('mapping', '')
        if mapping:
            start = int(mapping.split()[0].split('-')[0], 16)
            for name, offset in LIBDISPATCH_SITES.items():
                proofs[name] = checked_image_site(
                    target['pid'], target['maps'], '/RuntimeRoot/usr/lib/system/libdispatch.dylib',
                    start + offset, replay.PINS['usr/lib/system/libdispatch.dylib'], reader)
    finally:
        os.close(fd)
    base.save(out, proofs)
    return proofs


def run_inner(attempt):
    require_qualification()
    out = STORAGE / ('attempt-%d' % attempt)
    out.mkdir()
    base.OUT = out
    dependencies = {str(path): base.sha(path) for path in (Path(__file__),
        Path(base.__file__), Path(replay.__file__), ROOT / 'tools/observer_mapped_image.py',
        ROOT / 'tools/replay_ui_snapshot.py', ROOT / 'xsim/macho.py')}
    base.save(out / 'dependency-pins.json', dependencies)
    state = base.owned_state('accepted')
    prefix = state['names']['prefix']
    with (out / 'owner-before.json').open('x') as stream, contextlib.redirect_stdout(stream):
        base.inspect('accepted')
    base.save(out / 'original-pins.json', dict(
        provider_snapshot_sha256=state['source_snapshot_sha256'],
        runtime_dmg_sha256=base.sha('/runtime-image.dmg'),
        images={p: base.sha(base.RT / p) for p in replay.PINS},
        debugger=dict(path=str(DEBUGGER), sha256=base.sha(DEBUGGER), expected=DEBUGGER_SHA)))
    assert base.sha(DEBUGGER) == DEBUGGER_SHA
    script = out / 'observe.gdb'
    script.write_text(RENDERER)
    base.save(out / 'renderer-pin.json', dict(path=str(script), sha256=base.sha(script),
                                              deliver_site=deliver_site_spec()))
    target = out / 'configuration'
    base.save(out / 'configuration-source-pins.json', replay.stage(replay.SOURCE, target, prefix))
    parent = '/Volumes/SystemRoot' + str(target / 'parent-job.plist')
    caller = ['env', 'DPREFIX=' + prefix, 'timeout', '--kill-after=5', '120', 'darling', 'shell']
    rendezvous = caller + ['/usr/bin/env', 'XSIM_BOOTSTRAP_REGISTRAR_EUID=1000',
        '/Volumes/SystemRoot/mnt/DATA/xsim-linux-cache/bootstrap-host-rendezvous-numeric-v53-v2/bootstrap-host-rendezvous']
    manifest = json.loads((target / 'manifest.json').read_text())
    tail = [manifest['darwin_runtime_root'] + '/usr/lib/system/host/liblaunch_sim.dylib',
            manifest['parent_service']]
    log = Path(prefix) / 'private/var/log/dserver.log'
    log_offset = log.stat().st_size
    base.save(out / 'dserver-log-offset.json', dict(path=str(log), offset=log_offset,
                                                    unix_time=time.time()))
    known = {}
    loaded = registered = False
    hosts = []
    observation = None
    try:
        plan, paths = replay.bridge_plan(prefix, STORAGE)
        base.save(out / 'frozen-capture-dependencies.json', dict(
            viewer=dict(command=[paths.get(a, a) for a in plan[0]['command']],
                        sha256=base.sha(Path(plan[0]['command'][0]))),
            hosts={item['name']: dict(environment=item['environment'],
                                      arguments=[paths.get(a, a) for a in item['arguments']],
                                      helper=caller and str(Path(prefix + '-bridge/launchctl-context')))
                   for item in plan if item['side'] == 'darwin-host' and item['name'] != 'indigo-host-probe'},
            debugger=dict(path=str(DEBUGGER), sha256=base.sha(DEBUGGER)),
            renderer=dict(sha256=base.sha(script), deliver_site=deliver_site_spec())))
        for item in plan:
            if item['side'] != 'darwin-host' or item['name'] == 'indigo-host-probe':
                continue
            command, remove = replay.host_job(item, prefix, STORAGE, paths)
            hosts.append(remove)
            base.run('submit-' + item['name'], caller + command, 130)
            deadline = time.monotonic() + 30
            logfile = STORAGE / (item['name'] + '.log')
            while not logfile.exists() or item['ready_marker'] not in logfile.read_text(errors='replace'):
                if time.monotonic() >= deadline:
                    raise RuntimeError('host not ready: ' + item['name'])
                time.sleep(.1)
        loaded = True
        base.run('load-original', caller + ['/bin/launchctl', 'load', parent], 130)
        registered = True
        base.run('register-parent', rendezvous + ['register-parent'] + tail, 130)
        deadline = time.monotonic() + 180
        target_row = None
        while time.monotonic() < deadline:
            target_row = scan_target()
            if target_row:
                break
            time.sleep(.25)
        if not target_row:
            raise RuntimeError('no untraced original backboardd within 120 seconds')
        base.save(out / 'pre-auth-target.json', target_row)
        known[(target_row['pid'], target_row['start'])] = target_row
        proofs = authenticate_target(target_row, out / ('identity-%d-%s.json' % (
            target_row['pid'], target_row['start'])))
        assert proofs['usr/libexec/backboardd']
        assert proofs['deliver-site']['verified']
        guard = ("python import pathlib; s=pathlib.Path('/proc/%d/stat').read_text(); "
                 "assert s[s.rindex(')')+2:].split()[19] == %r" % (target_row['pid'], target_row['start']))
        command = ['env', 'PYTHONPATH=/workspace', 'PYTHONDONTWRITEBYTECODE=1',
                   'XSIM_UNOTE_DELIVER_SITE=' + json.dumps(deliver_site_spec()),
                   'timeout', '--signal=INT', '--kill-after=60', str(OBSERVE_SECONDS),
                   str(DEBUGGER), '-q', '-nx', '-batch', '-iex', 'set non-stop off',
                   '-p', str(target_row['pid']), '-ex', guard, '-x', str(script)]
        assert all(base.sha(Path(p)) == pin for p, pin in dependencies.items()), 'capture dependency drift'
        started = time.time()
        result = base.run('observe-unote-lifetime', command, OBSERVE_SECONDS + 90, False)
        observation = dict(command=command, exit_code=result['exit_code'],
                           started_unix=started, elapsed_seconds=time.time() - started)
        for name in ('stdout', 'stderr'):
            observation[name] = str(out / ('observe-unote-lifetime.' + name))
            observation[name + '_sha256'] = base.sha(out / ('observe-unote-lifetime.' + name))
        records, final = parse_renderer_output((out / 'observe-unote-lifetime.stdout').read_text())
        observation['record_count'] = len(records)
        observation['outcome'] = final.get('outcome') if final else None
        observation['reason'] = final.get('reason') if final else 'missing-final-result'
        base.save(out / 'observer-run.json', observation)
        if final:
            final_kevents = final.get('kevents', [])
            base.save(out / 'unote-timeline.json', dict(
                records=final_kevents, truncated=final.get('truncated', False),
                dropped=final.get('dropped', 0), armed=final.get('armed', []),
                images=final.get('images', {}), outcome=final.get('outcome'),
                reason=final.get('reason'), fault_rip=final.get('rip'),
                signal=final.get('signal'), pid=final.get('pid'),
                elapsed_seconds=final.get('elapsed_seconds'),
                detach=final.get('detach'), exceptions=final.get('exceptions', [])))
            extracted = extract_unote_lifetime(
                final_kevents, dict(outcome=final.get('outcome'), rip=final.get('rip'),
                                    signal=final.get('signal'),
                                    reason=final.get('reason')))
        else:
            extracted = extract_unote_lifetime(
                records, dict(outcome='observer-incomplete', reason='missing-final-result'))
        base.save(out / 'unote-extract.json', extracted)
        base.save(out / 'classification.json', classification(extracted, final or {}))
        # The actual terminal wait of the observed lifetime, separate from cleanup.
        wait = dict(pid=target_row['pid'], start=target_row['start'], samples=[])
        deadline = time.monotonic() + POST_WAIT_SECONDS
        while time.monotonic() < deadline:
            try:
                raw = Path('/proc', str(target_row['pid']), 'stat').read_text()
                fields = raw[raw.rindex(')') + 2:].split()
                wait['samples'].append(dict(unix_time=time.time(), state=fields[0],
                                            observed_start=fields[19]))
                if fields[0] == 'Z':
                    wait['terminal_state'] = 'zombie'
                    break
                time.sleep(1)
                continue
            except OSError:
                wait['terminal_state'] = 'gone'
                break
        wait['unix_time'] = time.time()
        base.save(out / 'actual-wait.json', wait)
    finally:
        base.save(out / 'cleanup-boundary.json', dict(unix_time=time.time(),
                                                      known_lifetimes=list(known)))
        if registered:
            base.run('unregister-parent', rendezvous + ['unregister-parent'] + tail, 130, False)
        if loaded:
            base.run('unload-original', caller + ['/bin/launchctl', 'unload', parent], 130, False)
        deadline = time.monotonic() + 45
        with (out / 'cleanup-samples.jsonl').open('x') as stream:
            while True:
                row = scan_target()
                stream.write(json.dumps(dict(unix_time=time.time(),
                                             found=bool(row))) + '\n')
                stream.flush()
                if not row or time.monotonic() >= deadline:
                    break
                time.sleep(1)
        cleanup = []
        for key in list(known):
            pid, start = key
            try:
                raw = Path('/proc', str(pid), 'stat').read_text()
                fields = raw[raw.rindex(')') + 2:].split()
            except OSError:
                continue
            if fields[0] != 'Z' and fields[19] == start:
                os.kill(pid, 9)
                cleanup.append(dict(pid=pid, start=start))
        base.save(out / 'cleanup-signals.json', dict(explicit_cleanup_sigkill=cleanup,
                                                     unix_time=time.time()))
        for index, remove in enumerate(reversed(hosts)):
            base.run('remove-host-%d' % index, caller + remove, 130, False)
        window = bounded_window(log, log_offset)
        (out / 'dserver-window.log').write_bytes(window.pop('data'))
        base.save(out / 'dserver-window.json', window)
        logs = Path('/mnt/DATA/xsim-linux-cache/device26-bootstrap-ui-replay-v42/data/Library/Logs')
        listing = []
        if logs.exists():
            for path in sorted(logs.rglob('*')):
                if path.is_file():
                    listing.append(dict(path=str(path), size=path.stat().st_size,
                                        mtime=path.stat().st_mtime))
        base.save(out / 'original-logs-index.json', dict(root=str(logs), entries=listing))
        base.save(out / 'dependency-final.json', {p: base.sha(Path(p)) for p in dependencies})
        base.run('mach-list', caller + ['/bin/launchctl', 'list'], 130, False)
        time.sleep(5)
        with (out / 'owner-after.json').open('x') as stream, contextlib.redirect_stdout(stream):
            base.inspect('accepted')
    return observation


def main():
    require_qualification()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--inner', type=int, dest='attempt', help='run one attempt inside the container')
    parser.add_argument('--outer', type=int, default=1, dest='attempts')
    args = parser.parse_args()
    if not 1 <= args.attempts <= 3:
        parser.error('one to three attempts required')
    if args.attempt is not None:
        run_inner(args.attempt)
        return 0
    STORAGE.mkdir(exist_ok=True)
    if not EVIDENCE.exists():
        EVIDENCE.symlink_to(STORAGE, target_is_directory=True)
    base.OUT = STORAGE
    viewer = None
    power = replay.power_identity()
    base.save(STORAGE / 'power-before.json', power)
    attempts = []
    try:
        state = base.owned_state('accepted')
        plan, paths = replay.bridge_plan(state['names']['prefix'], STORAGE)
        command = [paths.get(arg, arg) for arg in plan[0]['command']] + ['--timeout', '600']
        with (STORAGE / 'viewer.stdout').open('x') as stream:
            viewer = subprocess.Popen(command, stdout=stream, stderr=subprocess.STDOUT,
                                      env=dict(os.environ, QT_QPA_PLATFORM='offscreen'))
        base.save(STORAGE / 'viewer-command.json', dict(command=command, pid=viewer.pid))
        deadline = time.monotonic() + 15
        while not (STORAGE / 'f.sock').exists():
            if viewer.poll() is not None or time.monotonic() >= deadline:
                raise RuntimeError('viewer socket absent')
            time.sleep(.1)
        for attempt in range(1, args.attempts + 1):
            directory = STORAGE / ('attempt-%d' % attempt)
            if directory.exists():
                continue
            result = base.run('original-controller-%d' % attempt, base.DOCKER + [
                'env', 'PYTHONPATH=/workspace', 'PYTHONDONTWRITEBYTECODE=1', 'python3', '-B',
                '/workspace/tools/launch_qualified_observer.py', '--contract', 'suite-v1', '--qualify',
                '--receipt', str(STORAGE / 'qualification-container.json'),
                '--observer', '/workspace/tools/observe_backboardd_unote_lifetime.py',
                '--test', '/workspace/tests/test_backboardd_unote_lifetime_observer.py', '--',
                'python3', '-B', '/workspace/tools/observe_backboardd_unote_lifetime.py', '--inner', str(attempt)],
                OBSERVE_SECONDS + 700, False)
            attempts.append(json.loads((directory / 'observer-run.json').read_text())
                            if (directory / 'observer-run.json').exists() else
                            dict(attempt=attempt, exit_code=result['exit_code'], failed=True))
            done = (directory / 'classification.json').exists() and json.loads(
                (directory / 'classification.json').read_text()).get('classification') != 'Unverified'
            if done:
                break
    finally:
        if viewer:
            viewer.terminate()
            viewer.wait(timeout=10)
            base.save(STORAGE / 'viewer-exit.json', dict(returncode=viewer.returncode))
        after = replay.power_identity()
        base.save(STORAGE / 'power-after.json', after)
        assert power == after
    report = dict(question=__doc__.splitlines()[0],
                  attempts=[json.loads((STORAGE / ('attempt-%d' % a) / 'classification.json').read_text())
                            if (STORAGE / ('attempt-%d' % a) / 'classification.json').exists() else None
                            for a in range(1, args.attempts + 1)],
                  pins=dict(provider=base.owned_state('accepted')['source_snapshot_sha256'],
                            debugger=DEBUGGER_SHA),
                  commit='Pending coordinator; no commit or delegation')
    base.save(STORAGE / 'report.json', report)
    return 0


if __name__ == '__main__':
    sys.exit(main())
