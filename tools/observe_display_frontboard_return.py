"""GDB hardware capture of a main-thread getter, method return and later call.

XSIM_FRONTBOARD_CONFIG pins the process birth, argv and every image hash. Entry
and return are joined by Linux thread birth, stack pointer and saved caller PC.
Only reads and hardware breakpoints are used. No inferior function is called.
"""
import json
import os
from pathlib import Path
import struct
import sys
import time

import gdb

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tools.observer_mapped_image import checked_image_site


def run():
    config = json.loads(os.environ['XSIM_FRONTBOARD_CONFIG'])
    inferior = gdb.selected_inferior()
    root = Path('/proc') / str(inferior.pid)
    state = dict(config=config, pid=inferior.pid, started_unix_time=time.time(),
                 events=[], validations={}, outcome='setup')
    active, pending = {}, {}
    event = None

    def emit(kind, row):
        print('XSIM_FRONTBOARD_' + kind + ' ' + json.dumps(row), flush=True)

    def memory(address, size):
        return bytes(inferior.read_memory(address, size))

    def word(address):
        return struct.unpack('<Q', memory(address, 8))[0]

    def birth(path):
        return path.read_text().rsplit(')', 1)[1].split()[19]

    def thread_key():
        ptid = list(gdb.selected_thread().ptid)
        return ptid, birth(root / 'task' / str(ptid[1]) / 'stat')

    def string(address):
        raw = bytearray()
        for i in range(256):
            char = memory(address + i, 1)
            if char == b'\0':
                return raw.decode(errors='replace')
            raw.extend(char)
        return dict(truncated=raw.hex())

    def snapshot(name):
        regs = {r: int(gdb.parse_and_eval('$' + r)) & ((1 << 64) - 1)
                for r in ('rip', 'rsp', 'rbp', 'rax', 'rdi', 'rsi', 'rdx',
                          'rcx', 'rbx', 'r12', 'r13', 'r14', 'r15')}
        ptid, start = thread_key()
        frames = []
        fp = regs['rbp']
        try:
            for _ in range(32):
                nxt, pc = struct.unpack('<QQ', memory(fp, 16))
                frames.append(dict(fp=fp, pc=pc))
                if nxt <= fp or nxt - fp > 1048576:
                    break
                fp = nxt
        except gdb.error as error:
            frames.append(dict(error=str(error)))
        return dict(name=name, unix_time=time.time(), registers=regs, thread=ptid,
                    thread_starttime=start, frame_chain=frames,
                    instructions=gdb.execute('x/8i $pc', to_string=True),
                    maps=(root / 'maps').read_text())

    def validation(spec, address):
        return checked_image_site(inferior.pid, (root / 'maps').read_text(),
                                  spec['suffix'], address, spec['sha256'], memory,
                                  spec.get('aliases', []))

    def resolve(spec):
        if 'address' in spec:
            return spec['address']
        rows = [line.split(maxsplit=5) for line in (root / 'maps').read_text().splitlines()]
        row = next(r for r in rows if len(r) == 6 and 'x' in r[1]
                   and r[5].endswith(spec['suffix']))
        return (int(row[0].split('-')[0], 16) - int(row[2], 16)
                + spec.get('fat_offset', 16384) + spec['vm'])

    def arm(name, spec, address=None):
        address = resolve(spec) if address is None else address
        proof = validation(spec, address)
        bp = gdb.Breakpoint('*%#x' % address, type=gdb.BP_HARDWARE_BREAKPOINT, internal=True)
        active[bp.number] = (name, bp, spec)
        state['validations'][name] = proof
        assert len(active) <= 4, 'hardware breakpoint budget exceeded'

    def remove(number):
        active.pop(number)[1].delete()

    def record(row):
        state['events'].append(row)
        emit('EVENT', row)

    def stopped(value):
        nonlocal event
        event = value

    gdb.events.stop.connect(stopped)
    try:
        for command in ('set pagination off', 'set confirm off', 'set print thread-events off',
                        'handle all nostop noprint pass',
                        'handle SIGSEGV SIGBUS SIGILL SIGABRT SIGTRAP SIGINT stop print nopass'):
            gdb.execute(command, to_string=True)
        assert birth(root / 'stat') == config['starttime'], 'target birth changed'
        assert (root / 'cmdline').read_bytes().hex() == config['cmdline_hex'], 'target argv changed'
        for name in ('getter_call', 'getter_return', 'target_entry', 'following_call'):
            arm(name, config['sites'][name])
        state['outcome'] = 'armed'
        emit('ARMED', dict(pid=inferior.pid, unix_time=time.time(), validations=state['validations']))
        if config.get('go'):
            Path(config['go']).touch()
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
            hits = [b.number for b in getattr(event, 'breakpoints', []) if b.number in active]
            if hits:
                for number in hits:
                    name, bp, spec = active[number]
                    ptid, start = thread_key()
                    if ptid[1] != inferior.pid:
                        continue
                    row = snapshot(name)
                    regs = row['registers']
                    if name == 'getter_call':
                        row['selector'] = string(regs['rsi'])
                        pending['getter'] = row
                        remove(number)
                    elif name == 'getter_return':
                        call = pending.get('getter')
                        assert call and (call['thread'], call['thread_starttime'], call['registers']['rsp']) == (ptid, start, regs['rsp']), 'unpaired getter return'
                        row['call'] = call
                        state['getter_returned'] = True
                        remove(number)
                    elif name == 'target_entry':
                        if not state.get('getter_returned') or 'target' in pending:
                            continue
                        row['selector'] = string(regs['rsi'])
                        assert row['selector'] == config['target_selector'], 'unexpected target selector'
                        row['receiver'] = regs['rdi']
                        row['argument'] = regs['rdx']
                        row['return_pc'] = word(regs['rsp'])
                        pending['target'] = row
                        arm('target_return', config['return_image'], row['return_pc'])
                        remove(number)
                    elif name == 'target_return':
                        call = pending['target']
                        if (ptid, start, regs['rsp']) != (call['thread'], call['thread_starttime'], call['registers']['rsp'] + 8):
                            continue
                        row.update(call=call, receiver=call['receiver'], argument=call['argument'], result=regs['rax'])
                        state['target_returned'] = True
                        remove(number)
                    elif name == 'following_call':
                        if not state.get('target_returned'):
                            continue
                        row['selector'] = string(regs['rsi'])
                        pending['following'] = row
                        remove(number)
                        arm('following_return', config['sites']['following_return'])
                    elif name == 'following_return':
                        call = pending['following']
                        assert (ptid, start, regs['rsp']) == (call['thread'], call['thread_starttime'], call['registers']['rsp']), 'unpaired following return'
                        row.update(call=call, result=regs['rax'])
                        remove(number)
                        state['outcome'] = 'following-returned'
                    record(row)
                if state['outcome'] == 'following-returned':
                    break
                continue
            signal = getattr(event, 'stop_signal', None)
            if signal is None:
                signo = int(gdb.parse_and_eval('$_siginfo.si_signo'))
                signal = {2: 'SIGINT', 4: 'SIGILL', 5: 'SIGTRAP', 6: 'SIGABRT',
                          7: 'SIGBUS', 11: 'SIGSEGV'}.get(signo)
            if signal == 'SIGINT':
                state['outcome'] = 'bounded-interrupt'
                break
            assert signal in ('SIGSEGV', 'SIGBUS', 'SIGILL', 'SIGABRT', 'SIGTRAP'), signal
            row = snapshot(signal)
            record(row)
            if signal == 'SIGTRAP':
                status = (root / 'status').read_text().splitlines()
                masks = [int(l.split()[1], 16) for l in status if l.startswith(('SigCgt:', 'SigIgn:'))]
                if any(mask & (1 << 4) for mask in masks):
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
            state['final_snapshot'] = snapshot('detach')
            state['detach'] = gdb.execute('detach', to_string=True)
        gdb.events.stop.disconnect(stopped)
        state['finished_unix_time'] = time.time()
        emit('RESULT', state)


if __name__ == '__main__':
    run()
