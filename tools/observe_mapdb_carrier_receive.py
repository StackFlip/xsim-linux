#!/usr/bin/env python3
"""Read-only startup observer for parent RPC and ordinary Mach-port kevents.

Uses the existing authenticated FIFO/exec/mapping observer. Four hardware sites
cover the client send hook, its actual recvmsg return, and provider kevent64
entry/return. Raw arguments/results are evidence; numeric names imply no owner.
"""
import argparse
import ctypes
import json
import os
from pathlib import Path
import signal
import struct
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
import observe_parent_startup as startup
from observe_parent_unload import save, sha256

RPC_NAMES = {28: 'kqchan_mach_port_open', 38: 'mach_msg_overwrite',
             39: 'mach_port_deallocate', 40: 'mach_port_allocate',
             41: 'mach_port_mod_refs', 42: 'mach_port_move_member',
             43: 'mach_port_insert_right', 44: 'mach_port_insert_member',
             45: 'mach_port_extract_member', 46: 'mach_port_construct',
             47: 'mach_port_destruct', 48: 'mach_port_guard',
             49: 'mach_port_unguard', 50: 'mach_port_request_notification',
             51: 'mach_port_get_attributes', 52: 'mach_port_type'}
PINS = {'kernel': 'c0639e7f383a6f04caa1111d7aa5ce0b0fc66769e77c6ae1f44fe16cf73cdd61',
        'provider': '9812f758d214853deadc3b0c3d6fb4178ac7381d603daa7b49c61e029e0a2d9b',
        'parent': startup.PARENT_SHA}
SITES = [('rpc-send', 'kernel', 0x6a830), ('rpc-recv', 'kernel', 0x6a8dc),
         ('kevent-entry', 'provider', 0x1d5c0), ('kevent-return', 'provider', 0x1dc4a)]


def validate(config):
    # Reuse structural/FIFO validation. The base production allowlist belongs
    # to the separate signal adapter; this adapter supplies its own exact pins.
    startup.validate(dict(config, qualification_only=True))
    if any(config.get(k) for k in ('signal_route', 'send', 'child_config')):
        raise ValueError('receive adapter cannot select signal/send/child phases')
    if config.get('qualification_only'):
        return
    expected = [dict(name=name, image=image, vm_address=vm) for name, image, vm in SITES]
    if (not config.get('wrapper_ready') or config['phases'] != [dict(name='receive-from-startup', sites=expected)]
            or set(config['images']) != set(PINS)
            or any(config['images'][name]['sha256'] != pin for name, pin in PINS.items())
            or config.get('startup_anchor') != dict(name='parent-anchor', image='parent', vm_address=0x100000100)
            or config.get('errno_layout') != dict(image='kernel', tls_offset=8, fallback_vm=0x9bf60)
            or config.get('qualification_record_limit') is not None):
        raise ValueError('receive production sites/images/FIFO/errno pins mismatch')


def signed32(value):
    return ctypes.c_int32(value & 0xffffffff).value


def events64(raw):
    if len(raw) % 48:
        raise ValueError('whole kevent64 records required')
    result = []
    for offset in range(0, len(raw), 48):
        ident, filt, flags, fflags, data, udata, ext0, ext1 = struct.unpack_from('<QhHIqQQQ', raw, offset)
        result.append(dict(ident=ident, filter=filt, flags=flags, fflags=fflags,
                           data=data, udata=udata, ext=[ext0, ext1]))
    return result


def rpc_request(raw):
    if len(raw) < 16:
        raise ValueError('short RPC header')
    number, pid, tid, architecture = struct.unpack_from('<IiiI', raw)
    row = dict(number=number, rpc=RPC_NAMES.get(number, 'other'), pid=pid,
               tid=tid, architecture=architecture, raw_hex=raw.hex())
    body = raw[16:]
    if number == 28:
        p, buffer, size, flags = struct.unpack_from('<I4xQQQ', body)
        row['arguments'] = dict(port_name=p, receive_buffer=buffer,
                                receive_buffer_size=size, saved_filter_flags=flags)
    elif number == 38:
        values = struct.unpack_from('<QiIIIIIQ', body)
        row['arguments'] = dict(zip(('msg', 'option', 'send_size', 'rcv_size',
                                     'rcv_name', 'timeout', 'priority', 'rcv_msg'), values))
    elif number in (42, 44, 45):
        values = struct.unpack_from('<III', body)
        row['arguments'] = dict(zip(('target', 'member', 'port_set'), values))
    elif number == 40:
        target, right, output = struct.unpack_from('<IiQ', body)
        row['arguments'] = dict(target=target, right=right, name_output=output)
    elif number == 46:
        target, options, context, output = struct.unpack_from('<I4xQQQ', body)
        row['arguments'] = dict(target=target, options=options, context=context, name_output=output)
    return row


class Capture:
    """Bounded reader, independent of ptrace so exact decoders are testable."""
    def __init__(self, memory, emit, maximum=2000000, errno_reader=None):
        self.memory, self.emit, self.maximum = memory, emit, maximum
        self.pending = {}
        self.rpc_pending = {}
        self.count = 0
        self.errno_reader = errno_reader

    def read(self, address, size):
        if not address or not 0 < size <= 16384:
            raise ValueError('bounded nonnull read required')
        raw = self.memory(address, size)
        if len(raw) != size:
            raise ValueError('short observation read')
        return raw

    def append(self, kind, **fields):
        if self.count >= self.maximum:
            raise ValueError('receive observation record cap')
        self.count += 1
        self.emit(kind, **fields)

    def message(self, pointer, count=None):
        header = self.read(pointer, 56)
        iov, niov = struct.unpack_from('<QQ', header, 16)
        if not 1 <= niov <= 4:
            raise ValueError('bounded iovec count required')
        result = bytearray()
        for i in range(niov):
            address, size = struct.unpack('<QQ', self.read(iov + i * 16, 16))
            size = min(size, 4096 - len(result))
            if count is not None:
                size = min(size, count - len(result))
            if size:
                result.extend(self.read(address, size))
            if len(result) >= 4096 or count is not None and len(result) >= count:
                break
        return bytes(result)

    def hit(self, name, tid, regs):
        if name == 'rpc-send':
            raw = self.message(regs['rsi'])
            row = rpc_request(raw)
            # Include every RPC for chronology. Interrupt/side-channel calls can
            # nest; pair only matching reply number, never a nearest row.
            entry = dict(tid=tid, socket=signed32(regs['rdi']), request=row,
                         call_id=self.count + 1, registers=regs)
            self.rpc_pending.setdefault(tid, []).append(entry)
            self.append('rpc-send', **entry)
        elif name == 'rpc-recv':
            count = ctypes.c_int64(regs['rax']).value
            pointer = int.from_bytes(self.read(regs['rbp'] - 24, 8), 'little')
            raw = self.message(pointer, count) if count > 0 else b''
            row = dict(tid=tid, recvmsg_result=count, raw_hex=raw.hex(), registers=regs)
            control, control_size = struct.unpack_from('<QQ', self.read(pointer, 56), 32)
            row['control_size'] = control_size
            row['control_hex'] = self.read(control, min(control_size, 256)).hex() if control_size else ''
            row['payload_censored'] = count > len(raw)
            if len(raw) >= 8:
                number, code = struct.unpack_from('<Ii', raw)
                row.update(number=number, code=code)
                stack = self.rpc_pending.get(tid, [])
                index = next((i for i in reversed(range(len(stack)))
                              if stack[i]['request']['number'] == number), None)
                if index is not None:
                    call = stack.pop(index)
                    row['call_id'] = call['call_id']
                    args = call['request'].get('arguments', {})
                    if code == 0 and args.get('name_output'):
                        row['name_output'] = int.from_bytes(self.read(args['name_output'], 4), 'little')
                    if code == 0 and number == 38 and args['option'] & 2:
                        row['received_header_hex'] = self.read(args['rcv_msg'] or args['msg'], 24).hex()
            self.append('rpc-recv', **row)
        elif name == 'kevent-entry':
            count = signed32(regs['rdx'])
            capacity = signed32(regs['r8'])
            if not 0 <= count <= 256 or not 0 <= capacity <= 256:
                raise ValueError('bounded event array required')
            timeout = int.from_bytes(self.read(regs['rsp'] + 8, 8), 'little')
            entry = dict(tid=tid, call_id=self.count + 1, rsp=regs['rsp'],
                         caller_pc=int.from_bytes(self.read(regs['rsp'], 8), 'little'),
                         descriptor=signed32(regs['rdi']), change_pointer=regs['rsi'],
                         nchanges=count, output_pointer=regs['rcx'], capacity=capacity,
                         flags=regs['r9'] & 0xffffffff, timeout_pointer=timeout,
                         timeout_hex=self.read(timeout, 16).hex() if timeout else None,
                         changes=events64(self.read(regs['rsi'], count * 48)) if count else [],
                         registers=regs)
            self.pending.setdefault(tid, []).append(entry)
            self.append('kevent-entry', **entry)
        elif name == 'kevent-return':
            stack = self.pending.get(tid, [])
            if not stack or stack[-1]['rsp'] != regs['rsp']:
                raise ValueError('unpaired kevent return')
            entry = stack.pop()
            result = signed32(regs['rax'])
            if result > entry['capacity']:
                raise ValueError('return exceeds event capacity')
            output = events64(self.read(entry['output_pointer'], result * 48)) if result > 0 else []
            self.append('kevent-return', tid=tid, call_id=entry['call_id'],
                        result=result, events=output, registers=regs,
                        errno=self.errno_reader(regs) if self.errno_reader else 'UNKNOWN unless present in EV_ERROR data')
        else:
            raise ValueError('unknown receive site')


class Observer(startup.Observer):
    def __init__(self, config, output, seconds):
        super().__init__(config, output, seconds)
        self.capture = Capture(self.memory, self.append_capture,
                               maximum=config.get('qualification_record_limit', 2000000),
                               errno_reader=self.read_errno)
        self.cached_authentication = {}
        self.hit_counts = {}
        self.cleaning = False

    def stop_all(self):
        if self.record['outcome'] != 'observing':
            # Cleanup can encounter queued hardware stops. Never try to append
            # to a full/broken recorder while gathering threads for detach.
            self.cleaning = True
        return super().stop_all()

    def wait(self, deadline):
        # The inherited 2 ms poll delay applies twice to every loader syscall.
        # Keep the same bounded wait/status semantics with a shorter host poll.
        while time.monotonic() < deadline:
            for tid in list(self.threads):
                try:
                    got, status = os.waitpid(tid, os.WNOHANG | startup.WALL)
                except ChildProcessError:
                    continue
                if got:
                    if os.WIFSTOPPED(status):
                        self.stopped.add(tid)
                    return tid, status
            time.sleep(.0001)
        raise TimeoutError('receive observer bound')

    def read_errno(self, regs):
        layout = self.config.get('errno_layout')
        if layout is None:
            return 'UNKNOWN; no qualified errno layout'
        # c0639e7f ___error reads the GS slot at offset 8, then uses the
        # image's real fallback global if that pointer is null. No call occurs.
        pointer = int.from_bytes(self.capture.read(regs['gs_base'] + layout['tls_offset'], 8), 'little')
        if not pointer:
            image = self.record['authenticated_images'][layout['image']]
            pointer = image['slide'] + layout['fallback_vm']
        return dict(address=pointer, signed32=int.from_bytes(self.capture.read(pointer, 4), 'little', signed=True),
                    meaningful_on_error_only=True)

    def append_capture(self, kind, **fields):
        with (self.output / 'receive.jsonl').open('a') as stream:
            stream.write(json.dumps(dict(kind=kind, monotonic_ns=time.monotonic_ns(),
                                         unix_ns=time.time_ns(), **fields)) + '\n')

    def resolve(self, spec, **kwargs):
        anchor = self.config.get('startup_anchor')
        if anchor and self.phase < 0:
            super().resolve(anchor)
        return super().resolve(spec, **kwargs)

    def authentic(self, spec):
        # Initial authentication pins inode, full image hash, VM and live bytes.
        # Later hits compare bytes, avoiding a full-image hash at every event.
        key = spec['name']
        if key not in self.cached_authentication:
            self.cached_authentication[key] = super().authentic(spec)
        auth = self.cached_authentication[key]
        if self.memory(auth['address'], 16).hex() != auth['instruction_bytes']:
            raise ValueError('observed site instruction bytes changed')
        return auth

    def advance(self, target=None):
        if self.config.get('startup_anchor'):
            anchor = self.config['startup_anchor']
            self.record['startup_anchor'] = startup.authenticate(
                self.pid, self.config['start_ticks'], super().resolve(anchor),
                self.config['images'], self.memory)
        super().advance(target)

    def event(self, tid, status, held=False):
        if os.WIFSTOPPED(status) and status >> 16 == 0 and os.WSTOPSIG(status) == signal.SIGTRAP:
            info = startup.siginfo(tid)
            if info['code'] == 4:
                regs = startup.registers(tid)
                spec = next((s for s in self.sites if self.authentic(s)['address'] == regs['rip']), None)
                if spec is None:
                    raise ValueError('hardware stop outside receive sites')
                self.hit_counts[spec['name']] = self.hit_counts.get(spec['name'], 0) + 1
                if not self.cleaning:
                    self.capture.hit(spec['name'], tid, regs)
                if not held:
                    self.resume(tid, self.pending_signals.get(tid, 0))
                return
        super().event(tid, status, held)

    def flush(self):
        if hasattr(self, 'capture'):
            self.record.update(receive_records=self.capture.count, hit_counts=self.hit_counts,
                               pending_kevents=self.capture.pending, pending_rpcs=self.capture.rpc_pending,
                               absence_claim_valid=False)
        super().flush()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--config', required=True, type=Path)
    parser.add_argument('--output', required=True, type=Path)
    parser.add_argument('--seconds', type=float, default=520)
    args = parser.parse_args()
    if not 0 < args.seconds <= 600:
        parser.error('positive bound <=600 required')
    config = json.loads(args.config.read_text())
    validate(config)
    args.output.mkdir(parents=True, exist_ok=False)
    save(args.output / 'config.json', config)
    started = time.monotonic()
    observer = Observer(config, args.output, args.seconds)
    code = observer.run()
    save(args.output / 'driver.json', dict(command=sys.argv, exit_code=code,
         elapsed_seconds=time.monotonic() - started, source_sha256=sha256(__file__),
         runtime_image_sha256=config.get('runtime_image_sha256'),
         provider_snapshot_sha256=config.get('provider_snapshot_sha256')))
    return code


if __name__ == '__main__':
    sys.exit(main())
