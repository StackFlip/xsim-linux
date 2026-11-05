#!/usr/bin/env python3
"""Bounded, read-only upstream system-container observation (no lifecycle).

Sites/fields are from bootstrap-lsd-before-groups-static-20261105-r1's pinned
CoreServices and libdispatch C/assembly. At 1c906 the prologue has NOT run:
the future dispatch RBP is RSP-8. At 1cb4b RSP still addresses argument seven.
Only a complete saved-frame link to c0f9e selects a dispatch invocation.
XNU osfmk/mach/message.h:1007-1011,1029-1031 defines the receive/timeout bits;
no transport outcome or server identity is inferred from a waiting thread.

The caller owns discovery (one 600-second clock), qualification and lifecycle.
configuration()/render()/run_observer() also support authored host fixtures.
"""

import hashlib
import json
import math
from pathlib import Path
import shutil
import signal
import struct
import subprocess
import tempfile
import time

from tools.observe_lsd_registration import HEADER
from tools.observer_mapped_image import checked_image_site


LSD_SHA = 'c80519c237800dbb3e5c06a19f2c8dcd354cff96799ff1166ebf149d95eb66a1'
CORE_SHA = 'f5c71c6e76b7564fac5342fb7be146862975ee07694aac8bd2c32f0f3e5207be'
DISPATCH_SHA = 'c8916ca8cc53d106df692b89a087324a6ce0b7b74e0772d95b6f1fbf3351c459'
BASE_SHA = '6a5cbe94bcf000a47ab83a51f934d9894cdf5b1771630572d23380ace4983f98'
TOP_SHA = 'c7d2c1d5e2090931a1fac9aa394aee6e631a2c4ec839f4d0394734dcf0fb1040'
KERNEL_SHA = '9a1c51161cf92a0ff1a6aa5639c49862d3c4f8b81a3ce897a359ac6169595c5a'
PROVIDER_SHA = '270792d13b1e06c0563ed63b885240b73708369b33d9d65d50ac08a278bf2b3e'
IDENTITY = ('pid', 'start', 'tid', 'thread_start', 'boot_id', 'pid_namespace')
SITES = dict(container_call=('core', 0xc0f99), container_return=('core', 0xc0f9e),
             dispatch_entry=('dispatch', 0x1c906), receive_pre=('dispatch', 0x1cb46),
             receive_post=('dispatch', 0x1cb4b), outer_return=('core', 0x16ffa1))
MAPS_LIMIT = 4 * 1024 * 1024


def configuration(process, sequence, seconds=60, *, discovery_deadline=None, outer=False,
                  destination=None):
    """Use an already authenticated candidate; never start/reset discovery here."""
    if (type(process['pid']) is not int or process['pid'] <= 0
            or not str(process['start']).isdigit() or int(process['start']) <= 0
            or type(sequence) is not int or sequence < 0
            or type(seconds) not in (int, float) or not math.isfinite(seconds)
            or not 0 < seconds <= 60
            or (discovery_deadline is not None and
                (not math.isfinite(discovery_deadline) or discovery_deadline <= 0))):
        raise ValueError('positive PID/start, sequence and client scope <=60 seconds required')
    def image(suffix, sha, size, offset=0, vm=0, extra=()):
        # Pinned x86_64 LC_SEGMENT_64 layout, with absolute file offsets.
        # In particular, the kernel's added segments follow zero-fill data:
        # their VM offsets are NOT their file offsets. No row-order heuristic.
        segments = [(vm, offset, size), *extra]
        return dict(suffix=suffix, sha256=sha, text_vm=vm, text_file_offset=offset,
                    executable_segments=[dict(vm=v, file_offset=f, size=n)
                                         for v, f, n in segments])
    result = dict(pid=process['pid'], start_ticks=str(process['start']), sequence=sequence,
                seconds=seconds, discovery_seconds=600, discovery_deadline=discovery_deadline,
                outer=outer, provider_sha256=PROVIDER_SHA, max_events=192,
                images=dict(core=image('/CoreServices.framework/CoreServices', CORE_SHA, 0x271000, 0x4000),
                            dispatch=image('/usr/lib/system/libdispatch.dylib', DISPATCH_SHA, 0x45000, 0x4000),
                            lsd=image('/RuntimeRoot/usr/libexec/lsd', LSD_SHA, 0x3000, 0x4000, 0x100000000),
                            base=image('/libxsim_kernel_base.dylib', BASE_SHA, 0x28000),
                            top=image('/libxsim_kernel.dylib', TOP_SHA, 0xd000),
                            kernel=image('/libsystem_kernel.dylib', KERNEL_SHA, 0x93000,
                                         extra=((0xaf000, 0x9d000, 0x2000),
                                                (0xb1000, 0x9f000, 0x1000),
                                                (0xb2000, 0xa0000, 0x1000)))),
                sites={name: dict(image=key, vm=vm) for name, (key, vm) in SITES.items()})
    if destination is not None:
        if outer or discovery_deadline is None:
            raise ValueError('destination requires the original discovery deadline')
        result.update(destination=destination, phase_path=destination['phase_path'])
        result['sites']['main_entry'] = dict(image='core', vm=0x16fdd3)
        result['sites']['final_send'] = dict(image='dispatch', vm=0x20d84)
    return result


def object_digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()


def validate_phase(config, phase):
    """Check the sole clock publication without ever deriving a new deadline."""
    try:
        entered = phase['main_monotonic']
        deadline = phase['client_deadline']
        context = phase['context']
        if (set(phase) != {'schema', 'configuration_sha256', 'authentication_sha256',
                'context', 'main_monotonic', 'client_deadline', 'discovery_deadline', 'site'}
                or phase['schema'] != 'bootstrap-startup-main-phase-v1'
                or phase['configuration_sha256'] != object_digest(config)
                or phase['site'] != config['sites']['main_entry']
                or phase['discovery_deadline'] != config['discovery_deadline']
                or type(entered) not in (int, float) or not math.isfinite(entered)
                or not 0 < entered <= config['discovery_deadline']
                or type(deadline) not in (int, float) or not math.isfinite(deadline)
                or deadline != entered + config['seconds']
                or context['pid'] != config['pid'] or context['start'] != str(config['start_ticks'])
                or any(context.get(k) is None for k in IDENTITY)
                or len(phase['authentication_sha256']) != 64
                or any(ch not in '0123456789abcdef' for ch in phase['authentication_sha256'])
                or type(context['tid']) is not int or context['tid'] <= 0
                or any(not isinstance(context[k], str) or not context[k] for k in
                       ('start', 'thread_start', 'boot_id', 'pid_namespace'))):
            raise ValueError('main phase identity/configuration/deadline differs')
    except (KeyError, TypeError, OverflowError) as error:
        raise ValueError('malformed main phase receipt') from error
    return deadline


def read_phase(config):
    from tools.observe_bootstrap_startup_destination import read_handshake
    path = Path(config['phase_path'])
    if not path.exists():
        return None
    phase, _ = read_handshake(path)
    validate_phase(config, phase)
    if phase['main_monotonic'] > time.monotonic():
        raise ValueError('main phase timestamp is in the future')
    return phase


def authenticate_phase(config, authentication, validations, initial, context, registers, mem):
    """Recheck the same exec, image lifetimes and live sites at the phase stop."""
    if not same_identity(initial, context):
        raise ValueError('main entry process/thread lifetime changed')
    for key, image in config['images'].items():
        facts = {}
        select_image_anchor(mem.maps_text, image, facts)
        previous = authentication['images'][key]
        if any(facts[name] != previous[name] for name in ('selected', 'executable_mappings')):
            raise ValueError('main entry exec/image mappings changed')
    for row in validations:
        if mem.exact(row['address'], 16).hex() != row['instruction_bytes']:
            raise ValueError('main entry live image bytes changed')
    row = next(v for v in validations if v['role'] == 'main_entry')
    if registers['rip'] != row['address']:
        raise ValueError('main entry PC differs')


def destination_handshake(config, context, registers, memory, event, deadline):
    """Hold the selected final send until this server acknowledges exact bytes."""
    from tools import observe_bootstrap_startup_destination as destination
    paths = config['destination']
    def wait(path):
        while True:
            if config.get('phase_path'):
                phase = read_phase(config)
                if phase is None or phase['client_deadline'] != deadline:
                    raise ValueError('destination handshake phase changed')
            if any(Path(p).exists() for p in paths['cancel_paths']):
                raise ValueError('destination handshake cancelled')
            if time.monotonic() >= deadline:
                raise ValueError('destination handshake deadline')
            if Path(path).exists():
                return destination.read_handshake(path)
            time.sleep(.01)
    destination.publish(paths['request_path'], dict(sender=context, sequence=config['sequence'],
                        client_deadline=deadline))
    armed, _ = wait(paths['armed_path'])
    if (armed['server'] != paths['server'] or armed['authentication'] != paths['authentication']
            or armed['deadline'] != deadline):
        raise ValueError('destination armed identity/authentication/deadline mismatch')
    selection = destination.select_request(context, config['sequence'], registers,
                                           memory.read, memory.maps_text, event)
    digest = destination.publish(paths['selection_path'], selection)
    ack, _ = wait(paths['acknowledged_path'])
    destination.validate_ack(ack, selection, digest, paths['server'], deadline)
    if not same_identity(thread_identity(context['pid'], context['tid']), context):
        raise ValueError('sender lifetime changed before final send release')
    if time.monotonic() >= deadline:
        raise ValueError('destination acknowledgement missed client deadline')
    return dict(selection=selection, selection_sha256=digest, acknowledgement=ack,
                released_monotonic=time.monotonic())


def select_image_anchor(maps, image, facts):
    """Select a pinned text origin, retaining all executable candidates on refusal.

    Every matching executable row must describe the SAME device/inode/slide
    using one pinned segment. A second partial load cannot hide behind the
    unique primary text row. Split text mappings are fine if the origin remains.
    Backing identity, full SHA and live bytes still go through checked_image_site.
    """
    facts.update(executable_mappings=[], candidates=[], text_candidates=[], authenticated=False)
    for line in maps.splitlines():
        row = line.split(maxsplit=5)
        if len(row) == 6 and 'x' in row[1] and row[5].endswith(image['suffix']):
            facts['executable_mappings'].append(' '.join(row))
    try:
        for mapping in facts['executable_mappings']:
            row = mapping.split(maxsplit=5)
            lo, hi = (int(v, 16) for v in row[0].split('-'))
            offset = int(row[2], 16)
            matches = [s for s in image['executable_segments']
                       if s['file_offset'] <= offset and
                       offset + hi-lo <= s['file_offset'] + s['size']]
            candidate = dict(mapping=mapping, segments=matches)
            facts['candidates'].append(candidate)
            if lo <= 0 or hi <= lo or not row[1].startswith('r-x') or len(matches) != 1:
                raise ValueError('executable row has no unique pinned segment')
            segment = matches[0]
            slide = lo - (segment['vm'] + offset - segment['file_offset'])
            candidate.update(slide=slide, device=row[3], inode=int(row[4]))
            text_offset = image['text_file_offset']
            if offset <= text_offset and text_offset + 16 <= offset + hi-lo:
                address = lo + text_offset - offset
                if address - image['text_vm'] != slide:
                    raise ValueError('text origin disagrees with pinned segment')
                facts['text_candidates'].append(dict(mapping=mapping, address=address,
                    slide=slide, file_offset=text_offset, device=row[3], inode=int(row[4])))
        if len(facts['text_candidates']) != 1:
            raise ValueError('missing/ambiguous primary text origin')
        selected = facts['text_candidates'][0]
        if any(any(row[key] != selected[key] for key in ('slide', 'device', 'inode'))
               for row in facts['candidates']):
            raise ValueError('conflicting executable image loads or backing identity')
        facts['selected'] = selected
        return selected
    except (KeyError, TypeError, ValueError) as error:
        facts['error'] = str(error)
        raise


def start_ticks(path):
    raw = Path(path).read_text()
    return raw[raw.rindex(')') + 2:].split()[19]


def thread_identity(pid, tid):
    root = Path('/proc') / str(pid)
    task = root / 'task' / str(tid)
    start, birth = start_ticks(root / 'stat'), start_ticks(task / 'stat')
    result = dict(pid=pid, start=start, tid=tid, thread_start=birth,
                  boot_id=Path('/proc/sys/kernel/random/boot_id').read_text().strip(),
                  pid_namespace=str((root / 'ns/pid').readlink()))
    if start_ticks(root / 'stat') != start or start_ticks(task / 'stat') != birth:
        raise ValueError('lifetime changed during observation')
    return result


def same_identity(left, right):
    return all(left.get(k) is not None and left[k] == right.get(k) for k in IDENTITY)


class Memory:
    """Every read is bounded and checked against the stopped process's maps."""
    def __init__(self, read, maps):
        self.maps_text = maps
        self.read = read
        self.maps = []
        for line in maps.splitlines():
            row = line.split(maxsplit=5)
            lo, hi = (int(v, 16) for v in row[0].split('-'))
            self.maps.append((lo, hi, row[1], row[5] if len(row) == 6 else ''))

    def mapping(self, address, size=1, permission='r'):
        if (type(address) is not int or type(size) is not int or address <= 0
                or size < 0 or size > 65536 or address + size > 1 << 64):
            raise ValueError('invalid bounded address/length')
        for lo, hi, perms, path in self.maps:
            if lo <= address and address + size <= hi and permission in perms:
                return dict(start=lo, end=hi, permissions=perms, path=path,
                            offset=address-lo)
        raise ValueError('unmapped or unreadable range')

    def exact(self, address, size):
        self.mapping(address, size)
        data = bytes(self.read(address, size))
        if len(data) != size:
            raise ValueError('short memory read')
        return data

    def integer(self, address, size=8):
        return int.from_bytes(self.exact(address, size), 'little')

    def sample(self, address, size, cap=1024):
        length = min(size, cap) if type(size) is int and size >= 0 else -1
        row = dict(address=address, requested=size, captured=0, capped=length != size)
        try:
            row['bytes'] = self.exact(address, length).hex()
            row['captured'] = length
        except (OSError, ValueError, RuntimeError) as error:
            row['unavailable'] = str(error)
        return row

    def cstring(self, address, limit=1024):
        data = bytearray()
        row = dict(address=address, terminated=False)
        try:
            if not 0 < limit <= 1024:
                raise ValueError('invalid string bound')
            for offset in range(limit):
                byte = self.exact(address+offset, 1)
                if byte == b'\0':
                    row['terminated'] = True
                    break
                data.extend(byte)
            else:
                row['unavailable'] = 'unterminated bounded string'
        except (OSError, ValueError, RuntimeError) as error:
            row['unavailable'] = str(error)
        return dict(row, bytes=data.hex(), text=data.decode(errors='replace'))

    def walk(self, frame, max_frames=48, span=1024*1024):
        rows, origin = [], frame
        for _ in range(max_frames):
            try:
                if frame % 8 or frame < origin or frame-origin > span:
                    raise ValueError('unaligned, backwards or excessive frame gap')
                raw = self.exact(frame, 16)
                saved, pc = struct.unpack('<QQ', raw)
                mapping = self.mapping(pc, permission='x')
                rows.append(dict(frame=frame, saved_frame=saved, return_pc=pc,
                                 mapping=mapping, raw=raw.hex()))
                if saved == 0:
                    return dict(frames=rows, stop='root')
                if saved <= frame:
                    raise ValueError('cyclic or backwards frame')
                frame = saved
            except (OSError, ValueError, RuntimeError) as error:
                return dict(frames=rows, stop=str(error), stopped_frame=frame)
        return dict(frames=rows, stop='frame-bound', stopped_frame=frame)


def message(memory, address):
    """dispatch_mach_msg: uint32 at +48; inline bytes or pointer at +58."""
    row = dict(object=address)
    try:
        mode = memory.integer(address+0x48, 4)
        location = memory.integer(address+0x58) if mode else address+0x58
        row.update(storage=mode, location=location, layout='pointer' if mode else 'inline')
        raw = memory.exact(location, 24)
        fields = struct.unpack('<6I', raw)
        row['header'] = dict(zip(('bits', 'size', 'remote', 'local', 'voucher', 'id'), fields))
        row['header_bytes'] = raw.hex()
        if fields[1] < 24:
            row['unavailable'] = 'message size smaller than Mach header'
        else:
            row['data'] = memory.sample(location, fields[1])
    except (OSError, ValueError, RuntimeError) as error:
        row['unavailable'] = str(error)
    return row


class Observation:
    """Pure staged state machine; the GDB adapter owns only stops and sites."""
    def __init__(self, config, addresses):
        self.config, self.addresses = config, addresses
        self.active = ({'main_entry'} if config.get('phase_path') else
                       {'container_call', 'container_return', 'dispatch_entry'})
        self.container = self.dispatch = self.pending = None
        self.result = dict(schema='bootstrap-startup-container-v1', events=[], site_changes=[],
                           hit_counts={}, rejections={}, receives=[], error=None,
                           transaction_join='unproved', path_result='unobserved',
                           before_db_bootstrap='unproved', outcome='observing')

    def reject(self, role, reason):
        key = role+':'+reason
        self.result['rejections'][key] = self.result['rejections'].get(key, 0)+1

    def emit(self, role, context, registers, **fields):
        self.result['events'].append(dict(kind=role, context=context, registers=registers,
                                         monotonic_ns=time.monotonic_ns(), **fields))

    def matched(self, context, registers, frame):
        return same_identity(frame['context'], context) and registers['rbp'] == frame['frame']

    def hit(self, role, context, r, mem):
        self.result['hit_counts'][role] = self.result['hit_counts'].get(role, 0)+1
        if len(self.result['events']) >= self.config['max_events']:
            self.result['outcome'] = 'event-bound'
            return
        if role == 'container_call':
            if self.container is not None:
                self.reject(role, 'already-selected')
                return
            chain = mem.walk(r['rbp'])
            self.container = dict(context=context, frame=r['rbp'], rsp=r['rsp'],
                                  caller=mem.integer(r['rbp']+8), slot=r['rsi'], chain=chain)
            self.result['container'] = self.container
            self.result['path_result'] = 'unreturned'
            self.container['slot_matches_frame'] = r['rsi'] == r['rbp']-0x448
            self.container['outer_frames'] = [f for f in chain['frames']
                if f['return_pc'] == self.addresses['outer_return']]
            self.emit(role, context, r, identifier=mem.cstring(r['rdi']),
                      error_slot=mem.sample(r['rsi'], 8), chain=chain,
                      slot_matches_frame=self.container['slot_matches_frame'])
            self.active.remove('container_call')
            if self.config['outer'] and self.container['outer_frames']:
                self.active.add('outer_return')
        elif role == 'container_return':
            if not self.container or not self.matched(context, r, self.container):
                self.reject(role, 'frame-or-lifetime')
                return
            if (r['rsp'] != self.container['rsp'] or
                    mem.integer(r['rbp']+8) != self.container['caller']):
                self.reject(role, 'caller-or-stack')
                return
            path = mem.cstring(r['rax']) if r['rax'] else None
            self.emit(role, context, r, rax=r['rax'], path=path,
                      error_slot=mem.sample(self.container['slot'], 8),
                      branch='null-to-c101f' if not r['rax'] else 'nonnull-to-c0fa3')
            self.result['path_result'] = 'nonnull' if r['rax'] else 'null'
            if (path and path['terminated'] and self.container['slot_matches_frame']
                    and self.container['outer_frames']):
                self.result['before_db_bootstrap'] = 'path-returned-on-pinned-startup-chain'
            self.active.intersection_update({'outer_return'})
            if not self.active:
                self.result['outcome'] = 'container-return'
        elif role == 'dispatch_entry':
            if not self.container or not same_identity(context, self.container['context']):
                self.reject(role, 'no-active-call-on-thread-lifetime')
                return
            chain = mem.walk(r['rbp'])
            # The callee frame immediately below the container frame must carry
            # its exact return site; the container's own saved caller must agree.
            link = any(f['saved_frame'] == self.container['frame'] and
                       f['return_pc'] == self.addresses['container_return']
                       for f in chain['frames'])
            direct = (r['rbp'] == self.container['frame'] and
                      mem.integer(r['rsp']) == self.addresses['container_return'])
            own = any(f['frame'] == self.container['frame'] and
                      f['return_pc'] == self.container['caller'] for f in chain['frames'])
            joined = (link or direct) and own and self.container['slot_matches_frame']
            self.emit(role, context, r, chain=chain, joined=joined,
                      request=message(mem, r['rsi']), channel=r['rdi'], flags=r['rdx'] & 0xffffffff,
                      channel_flags=mem.sample(r['rdi']+0x74, 4))
            if not joined:
                self.reject(role, 'missing-caller-chain-link')
                return
            self.dispatch = dict(context=context, frame=r['rsp']-8, caller_frame=r['rbp'],
                                 caller=mem.integer(r['rsp']), channel=r['rdi'], message=r['rsi'])
            self.result['dispatch'] = self.dispatch
            self.result['transaction_join'] = 'proved-stopped-client-frame-chain'
            self.active.remove('dispatch_entry')
            if self.config.get('destination'):
                self.active.add('final_send')
            else:
                self.active.update(('receive_pre', 'receive_post'))
        elif role == 'final_send':
            chain = mem.walk(r['rbp'])
            if (not self.dispatch or not same_identity(context, self.dispatch['context'])
                    or not any(f['frame'] == self.dispatch['frame']
                               and f['saved_frame'] == self.dispatch['caller_frame']
                               and f['return_pc'] == self.dispatch['caller'] for f in chain['frames'])
                    or r['r14'] != self.dispatch['message']
                    or mem.integer(r['rbp']-0x70) != self.dispatch['channel']):
                self.reject(role, 'dispatch-frame-channel-request-or-lifetime')
                return
            self.emit(role, context, r, joined=True, chain=chain)
            self.active.remove('final_send')
            self.active.update(('receive_pre', 'receive_post'))
        elif role in ('receive_pre', 'receive_post'):
            if not self.dispatch or not self.matched(context, r, self.dispatch):
                self.reject(role, 'frame-or-lifetime')
                return
            if (mem.integer(r['rbp']+8) != self.dispatch['caller'] or
                    mem.integer(r['rbp']) != self.dispatch['caller_frame']):
                self.reject(role, 'saved-caller')
                return
            if role == 'receive_pre':
                if self.pending is not None:
                    self.reject(role, 'unpaired-previous-receive')
                    return
                args = dict(zip(('buffer', 'options', 'send_size', 'receive_size',
                                 'receive_name', 'timeout'),
                                (r[k] if k == 'rdi' else r[k] & 0xffffffff
                                 for k in ('rdi', 'rsi', 'rdx', 'rcx', 'r8', 'r9'))))
                args['notify'] = mem.integer(r['rsp'], 4)
                saved = {name: mem.sample(r['rbp']+offset, 8) for name, offset in
                         (('preallocation_rsp', -0x48), ('reply_port', -0x38),
                          ('channel', -0x58), ('notify', -0x68))}
                def saved_value(name):
                    raw = saved[name].get('bytes')
                    return int.from_bytes(bytes.fromhex(raw), 'little') if raw else None
                matches = dict(channel=saved_value('channel') == self.dispatch['channel'],
                               reply_port=saved_value('reply_port') == args['receive_name'],
                               notify=saved_value('notify') == args['notify'])
                self.pending = dict(context=context, frame=r['rbp'], rsp=r['rsp'],
                                    args=args, status='unreturned', before=mem.sample(
                                        args['buffer'], args['receive_size']), saved=saved,
                                    saved_argument_matches=matches,
                                    receive_join='proved' if all(matches.values()) else 'unproved')
                self.result['receives'].append(self.pending)
                self.emit(role, context, r, receive_index=len(self.result['receives'])-1)
            else:
                if not self.pending or r['rsp'] != self.pending['rsp']:
                    self.reject(role, 'missing-pre-or-stack')
                    return
                value = r['rax'] & 0xffffffff
                self.pending.update(status='returned', eax=value,
                                    retry_branch=value == 0x10004004,
                                    branch_target=0x1cb5d if value == 0x10004004 else 0x1cbb8,
                                    after=mem.sample(self.pending['args']['buffer'],
                                                     self.pending['args']['receive_size']))
                self.emit(role, context, r, receive_index=len(self.result['receives'])-1,
                          eax=value, retry_branch=value == 0x10004004)
                self.pending = None
        elif role == 'outer_return':
            frames = self.container['outer_frames'] if self.container else []
            if (not self.container or not same_identity(context, self.container['context'])
                    or not any(f['saved_frame'] == r['rbp'] and f['frame']+16 == r['rsp']
                               for f in frames)):
                self.reject(role, 'outer-frame-or-lifetime')
                return
            self.emit(role, context, r, object=r['rax'])
            self.active.clear()
            self.result['outcome'] = 'outer-return'

    def terminal_stack(self, context, r, mem):
        same = self.dispatch and same_identity(context, self.dispatch['context'])
        row = dict(context=context, registers=r, chain=mem.walk(r['rbp']),
                   selected_lifetime=bool(same))
        if same:
            row['saved_dispatch_frame'] = mem.walk(self.dispatch['frame'])
            row['preallocation_rsp'] = mem.sample(self.dispatch['frame']-0x48, 8)
            row['dispatch_in_current_chain'] = any(
                f['frame'] == self.dispatch['frame'] for f in row['chain']['frames'])
        self.result['terminal_stack'] = row


def render(config, source_root=None):
    root = str(source_root or Path(__file__).resolve().parents[1])
    return (HEADER + '\npython\nimport sys\nsys.path.insert(0, '+repr(root)+')\n'
            'from tools.observe_bootstrap_startup_container import _observe_gdb\n'
            '_observe_gdb('+repr(config)+')\nend\n')


def _observe_gdb(config):
    import gdb
    import threading

    begun = time.monotonic()
    phase_mode = bool(config.get('phase_path'))
    deadline = config['discovery_deadline'] if phase_mode else begun+config['seconds']
    phase = None
    sites, addresses, validations = {}, {}, []
    stopped = threading.Event()
    pending_role = None
    last_signal = None
    observation = None
    authentication = dict(pid=config['pid'], start_ticks=str(config['start_ticks']),
                          maps_limit=MAPS_LIMIT, maps_text=None, images={})
    result = dict(schema='bootstrap-startup-container-v1', error=None, outcome='authentication',
                  events=[], receives=[], transaction_join='unproved', path_result='unobserved')
    pid = gdb.selected_inferior().pid

    def memory(address, size):
        try:
            return bytes(gdb.selected_inferior().read_memory(address, size))
        except gdb.error as error:
            raise ValueError(str(error)) from error

    def snapshot():
        tid = gdb.selected_thread().ptid[1]
        context = thread_identity(pid, tid)
        if context['start'] != str(config['start_ticks']):
            raise ValueError('process lifetime changed')
        r = {n: int(gdb.parse_and_eval('$'+n)) & ((1 << 64)-1)
             for n in ('rax', 'rbx', 'rdi', 'rsi', 'rdx', 'rcx', 'r8', 'r9',
                       'r12', 'r13', 'r14', 'r15', 'rsp', 'rbp', 'rip')}
        return context, r, Memory(memory, Path('/proc/%d/maps' % pid).read_text())

    class Site(gdb.Breakpoint):
        def __init__(self, role):
            super().__init__('*%#x' % addresses[role], gdb.BP_HARDWARE_BREAKPOINT, internal=True)
            self.role = role

        def stop(self):
            nonlocal pending_role
            pending_role = self.role
            return True

    def on_stop(event):
        nonlocal last_signal
        last_signal = getattr(event, 'stop_signal', None)
        # GDB sometimes emits a generic StopEvent for an authored int3 after
        # attaching, as in the shared observer's qualified signal handling.
        if last_signal is None and not isinstance(event, gdb.BreakpointEvent):
            try:
                if int(gdb.parse_and_eval('$_siginfo.si_signo')) == 5:
                    last_signal = 'SIGTRAP'
            except gdb.error:
                pass

    def interrupt_at_deadline():
        cancelled = config.get('destination') and any(
            Path(p).exists() for p in config['destination']['cancel_paths'])
        if not stopped.is_set() and (time.monotonic() >= deadline or cancelled):
            thread = gdb.selected_thread()
            if thread is not None and thread.is_running():
                gdb.execute('interrupt')

    def timer():
        signal.pthread_sigmask(signal.SIG_BLOCK, {signal.SIGINT})
        while not stopped.wait(.025):
            gdb.post_event(interrupt_at_deadline)

    connected = False
    worker = None
    try:
        if pid != config['pid'] or start_ticks('/proc/%d/stat' % pid) != str(config['start_ticks']):
            raise ValueError('PID/start mismatch')
        if begun >= deadline:
            raise ValueError('client deadline expired before attachment')
        if config['discovery_deadline'] is not None and begun >= config['discovery_deadline']:
            raise ValueError('original discovery deadline expired before attachment')
        with Path('/proc/%d/maps' % pid).open('rb') as stream:
            raw_maps = stream.read(MAPS_LIMIT + 1)
        maps = raw_maps[:MAPS_LIMIT].decode('utf-8', errors='surrogateescape')
        authentication.update(maps_text=maps, maps_sha256=hashlib.sha256(
            raw_maps[:MAPS_LIMIT]).hexdigest(), truncated=len(raw_maps) > MAPS_LIMIT)
        if authentication['truncated']:
            raise ValueError('authentication maps exceed bounded snapshot')
        slides = {}
        for key, image in config['images'].items():
            facts = authentication['images'][key] = {}
            selected = select_image_anchor(maps, image, facts)
            slides[key] = selected['slide']
            validations.append(dict(checked_image_site(pid, maps, image['suffix'], selected['address'],
                                                       image['sha256'], memory), role=key))
            facts['authenticated'] = True
        for role, spec in config['sites'].items():
            image = config['images'][spec['image']]
            addresses[role] = slides[spec['image']]+spec['vm']
            validations.append(dict(checked_image_site(pid, maps, image['suffix'], addresses[role],
                                                       image['sha256'], memory), role=role))
        if config['discovery_deadline'] is not None and time.monotonic() >= config['discovery_deadline']:
            raise ValueError('original discovery deadline expired during authentication')
        initial_context = thread_identity(pid, gdb.selected_thread().ptid[1])
        observation = Observation(config, addresses)
        result = observation.result
        gdb.events.stop.connect(on_stop)
        connected = True
        for role in sorted(observation.active):
            sites[role] = Site(role)
        result['site_changes'].append(dict(active=sorted(sites), monotonic_ns=time.monotonic_ns()))
        result['armed_monotonic'] = time.monotonic()
        print('XSIM_STARTUP_CONTAINER_ARMED '+json.dumps(dict(pid=pid, deadline=deadline)), flush=True)
        if config.get('release_path'):
            Path(config['release_path']).touch()
        worker = threading.Thread(target=timer, daemon=True)
        worker.start()
        resume = 'continue'
        while result['outcome'] == 'observing' and gdb.selected_inferior().pid:
            if config.get('destination') and any(Path(p).exists() for p in config['destination']['cancel_paths']):
                result['outcome'] = 'cancelled'
                break
            if time.monotonic() >= deadline:
                result['outcome'] = 'prerequisite-not-reached' if phase_mode and phase is None else 'bounded'
                break
            last_signal, pending_role = None, None
            gdb.execute(resume)
            resume = 'continue'
            if pending_role is not None:
                context, registers, mem = snapshot()
                count = len(result['events'])
                if pending_role == 'main_entry':
                    if phase is not None:
                        raise ValueError('main phase already published')
                    entered = time.monotonic()
                    if entered > config['discovery_deadline']:
                        result['outcome'] = 'prerequisite-not-reached'
                        break
                    authenticate_phase(config, authentication, validations,
                                       initial_context, context, registers, mem)
                    phase = dict(schema='bootstrap-startup-main-phase-v1',
                        configuration_sha256=object_digest(config),
                        authentication_sha256=object_digest(authentication), context=context,
                        main_monotonic=entered, client_deadline=entered+config['seconds'],
                        discovery_deadline=config['discovery_deadline'], site=config['sites']['main_entry'])
                    deadline = validate_phase(config, phase)
                    from tools.observe_bootstrap_startup_destination import publish
                    result['phase_sha256'] = publish(config['phase_path'], phase)
                    result['phase'] = phase
                    result['hit_counts']['main_entry'] = 1
                    observation.emit('main_entry', context, registers)
                    observation.active = {'container_call', 'container_return', 'dispatch_entry'}
                else:
                    observation.hit(pending_role, context, registers, mem)
                if pending_role == 'final_send' and len(result['events']) > count:
                    event = next(row for row in result['events']
                                 if row['kind'] == 'dispatch_entry' and row.get('joined'))
                    result['destination'] = destination_handshake(config, context, registers, mem, event, deadline)
                desired = observation.active
                if desired != set(sites):
                    for role in sorted(set(sites)-desired):
                        sites.pop(role).delete()
                    for role in sorted(desired-set(sites)):
                        if len(sites) >= 4:
                            raise ValueError('four-site budget exceeded')
                        sites[role] = Site(role)
                    result['site_changes'].append(dict(active=sorted(sites),
                                                        monotonic_ns=time.monotonic_ns()))
            elif last_signal == 'SIGTRAP':
                traps = result.setdefault('traps', [])
                if len(traps) >= config['max_events']:
                    result['outcome'] = 'trap-bound'
                else:
                    traps.append(dict(pc=int(gdb.parse_and_eval('$pc'))))
                    resume = 'signal SIGTRAP'
            elif last_signal in ('SIGSEGV', 'SIGBUS', 'SIGILL', 'SIGABRT'):
                result.update(outcome='fault', fault=last_signal)
            elif last_signal == 'SIGINT':
                result['outcome'] = 'bounded'
        if result['outcome'] == 'observing':
            result['outcome'] = 'exited'
    except KeyboardInterrupt:
        result['outcome'] = 'bounded'
    except Exception as error:
        result.update(outcome='observer-error', error=repr(error))
    finally:
        # A cooperative stop and its parent's SIGINT may race. Protect the
        # debugger's detach/receipt, without changing the inferior's signals.
        signal.signal(signal.SIGINT, signal.SIG_IGN)
        if config.get('destination') and any(Path(p).exists() for p in config['destination']['cancel_paths']):
            if result['outcome'] == 'bounded':
                result['outcome'] = 'cancelled'
        if phase_mode and phase is None and result['outcome'] == 'bounded':
            result['outcome'] = 'prerequisite-not-reached'
        stopped.set()
        if worker:
            worker.join(timeout=1)
        if observation and gdb.selected_inferior().pid:
            try:
                selected = observation.dispatch or observation.container
                if selected:
                    tid = selected['context']['tid']
                    thread = next(t for t in gdb.selected_inferior().threads() if t.ptid[1] == tid)
                    thread.switch()
                observation.terminal_stack(*snapshot())
            except Exception as error:
                result['terminal_stack'] = dict(unavailable=repr(error))
        for site in sites.values():
            try:
                if site.is_valid():
                    site.delete()
            except gdb.error as error:
                result['error'] = repr(error)
        if connected:
            gdb.events.stop.disconnect(on_stop)
        try:
            if gdb.selected_inferior().pid:
                if last_signal in ('SIGTRAP', 'SIGSEGV', 'SIGBUS', 'SIGILL', 'SIGABRT'):
                    gdb.execute('handle '+last_signal+' stop print pass', to_string=True)
                result['detach'] = gdb.execute('detach', to_string=True)
            else:
                result['detach'] = 'inferior-exited'
        except gdb.error as error:
            result['error'] = repr(error)
            result['detach'] = 'failed'
        result.update(validations=validations, authentication=authentication,
                      elapsed_seconds=time.monotonic()-begun,
                      client_deadline=deadline if not phase_mode or phase is not None else None,
                      discovery_deadline=config['discovery_deadline'],
                      sequence=config['sequence'], provider_sha256=config['provider_sha256'])
        if config.get('destination'):
            result['observer_started_monotonic'] = begun
            result['observation_deadline'] = deadline
        print('XSIM_STARTUP_CONTAINER_RESULT '+json.dumps(result), flush=True)


def run_observer(config, output, debugger='gdb'):
    """Attach only to explicit PID; save outputs even on error, verify all detach TIDs."""
    if config['discovery_deadline'] is not None and time.monotonic() >= config['discovery_deadline']:
        raise ValueError('original discovery deadline expired before debugger launch')
    output = Path(output)
    output.mkdir(exist_ok=False)
    executable = shutil.which(debugger)
    if executable is None:
        raise ValueError('host debugger unavailable')
    (output/'configuration.json').write_text(json.dumps(config, indent=2)+'\n')
    script = render(config)
    started = time.time()
    watchdog = False
    phase_error = None
    with tempfile.TemporaryDirectory(prefix='startup-container-observer-') as temporary:
        path = Path(temporary)/'observer.gdb'
        path.write_text(script)
        argv = [executable, '-q', '-nx', '-batch', '-p', str(config['pid']), '-x', str(path)]
        child = subprocess.Popen(argv, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        try:
            if config.get('phase_path'):
                published = None
                cancelled_at = None
                while True:
                    phase = read_phase(config)
                    if published is not None and phase != published:
                        raise ValueError('main phase changed after publication')
                    published = phase
                    end = validate_phase(config, phase) if phase else config['discovery_deadline']
                    if cancelled_at is None and any(Path(p).exists() for p in config['destination']['cancel_paths']):
                        cancelled_at = time.monotonic()
                        child.send_signal(signal.SIGINT)
                    if cancelled_at is not None:
                        end = min(end, cancelled_at)
                    remaining = end + 15 - time.monotonic()
                    if remaining <= 0:
                        raise subprocess.TimeoutExpired(argv, 0)
                    try:
                        stdout, stderr = child.communicate(timeout=min(.1, remaining))
                        break
                    except subprocess.TimeoutExpired:
                        continue
            else:
                stdout, stderr = child.communicate(timeout=config['seconds']+15)
        except (ValueError, OSError) as error:
            phase_error = str(error)
            child.send_signal(signal.SIGINT)
            try:
                stdout, stderr = child.communicate(timeout=5)
            except subprocess.TimeoutExpired:
                child.kill()
                stdout, stderr = child.communicate()
        except subprocess.TimeoutExpired:
            watchdog = True
            child.send_signal(signal.SIGINT)
            try:
                stdout, stderr = child.communicate(timeout=5)
            except subprocess.TimeoutExpired:
                child.kill()
                stdout, stderr = child.communicate()
    for name, data in (('stdout', stdout), ('stderr', stderr)):
        (output/('gdb.'+name)).write_bytes(data)
    record = dict(argv=argv, exit_code=child.returncode, started_unix_time=started,
                  elapsed_seconds=time.time()-started, watchdog=watchdog, phase_error=phase_error,
                  debugger_sha256=hashlib.sha256(Path(executable).read_bytes()).hexdigest(),
                  generated_observer_sha256=hashlib.sha256(script.encode()).hexdigest(),
                  stdout_sha256=hashlib.sha256(stdout).hexdigest(),
                  stderr_sha256=hashlib.sha256(stderr).hexdigest())
    rows = [json.loads(line.split(' ', 1)[1]) for line in stdout.decode(errors='replace').splitlines()
            if line.startswith('XSIM_STARTUP_CONTAINER_RESULT ')]
    detached = []
    root = Path('/proc')/str(config['pid'])
    if root.exists():
        try:
            if start_ticks(root/'stat') != str(config['start_ticks']):
                raise ValueError('PID lifetime changed')
            for task in sorted((root/'task').iterdir()):
                tracer = next(line.split()[1] for line in (task/'status').read_text().splitlines()
                              if line.startswith('TracerPid:'))
                detached.append(dict(tid=int(task.name), tracer_pid=int(tracer)))
        except FileNotFoundError:
            pass  # A racing exit is not a surviving traced thread.
        except ValueError as error:
            record['detach_error'] = str(error)
    record['threads_after_detach'] = detached
    (output/'command.json').write_text(json.dumps(record, indent=2)+'\n')
    if len(rows) == 1:
        (output/'result.json').write_text(json.dumps(rows[0], indent=2)+'\n')
    if (len(rows) != 1 or child.returncode or watchdog or phase_error or rows[0]['error']
            or rows[0].get('detach') in (None, 'failed') or record.get('detach_error')
            or any(t['tracer_pid'] for t in detached)):
        raise RuntimeError('observer/detach did not finish cleanly; see '+str(output))
    return rows[0]
