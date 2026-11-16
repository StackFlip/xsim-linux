"""One stopped, read-only all-thread snapshot; qualified with the same bytes.

Run inside GDB after attaching, with XSIM_STACK_CONFIG containing starttime and
an output path. fixture_go is used only by the offline signal qualification.
No breakpoint, inferior call, register write or original-process continuation
is performed. Detach resumes the live target from its attachment stop.
"""
import json
import os
from pathlib import Path
import struct
import time

import gdb


def command(text):
    try:
        return gdb.execute(text, to_string=True)
    except gdb.error as error:
        return str(error)


config = json.loads(os.environ['XSIM_STACK_CONFIG'])
inferior = gdb.selected_inferior()
state = dict(started_unix_time=time.time(), config=config, threads=[], signals=[])
pending_fault = False
try:
    for text in ('set pagination off', 'set confirm off', 'set print thread-events off',
                 'handle all nostop noprint pass',
                 'handle SIGTRAP SIGSEGV SIGBUS SIGILL stop print nopass',
                 'handle SIGABRT stop print nopass' if config.get('await_abort') else 'handle SIGABRT nostop noprint pass'):
        gdb.execute(text, to_string=True)
    root = Path('/proc') / str(inferior.pid)
    stat = (root / 'stat').read_text()
    assert stat[stat.rindex(')') + 2:].split()[19] == config['starttime'], 'target changed'
    assert not (gdb.breakpoints() or []), 'observer must not insert breakpoints'
    state.update(pid=inferior.pid, initial_stat=stat, status=(root / 'status').read_text())
    if config.get('fixture_go') or config.get('await_fault') or config.get('await_abort'):
        if config.get('fixture_go'):
            Path(config['fixture_go']).touch()
        if config.get('ready'):
            Path(config['ready']).touch()
        resume = 'continue'
        while True:
            gdb.execute(resume, to_string=True)
            signo = int(gdb.parse_and_eval('$_siginfo.si_signo'))
            state['signals'].append(signo)
            if signo == 5:
                resume = 'signal SIGTRAP'
                continue
            assert signo in ((6,) if config.get('await_abort') else (4, 7, 11)), signo
            state['fault_signal'] = signo
            pending_fault = True
            break
    if pending_fault:
        state['siginfo'] = command('p $_siginfo')
        if not config.get('await_abort'):
            state['fault_address'] = int(gdb.parse_and_eval('$_siginfo._sifields._sigfault.si_addr'))
        state['fault_ptid'] = list(gdb.selected_thread().ptid)
        pc = int(gdb.parse_and_eval('$pc'))
        state['fault_pc'] = pc
        state['instruction_hex'] = bytes(inferior.read_memory(pc, 32)).hex()
        state['instructions'] = command('x/12i $pc')
    state['snapshot_unix_time'] = time.time()
    state['maps'] = (root / 'maps').read_text()
    state['gdb_threads'] = command('info threads')
    for thread in inferior.threads():
        thread.switch()
        row = dict(ptid=list(thread.ptid), name=thread.name,
                   backtrace=command('bt 40'), registers=command('info all-registers'),
                   register_values={}, frames=[])
        for register in ('rip', 'rsp', 'rbp', 'rax', 'rdi', 'rsi', 'rdx', 'rcx', 'r8', 'r9'):
            try:
                row['register_values'][register] = int(gdb.parse_and_eval('$' + register))
            except (gdb.error, ValueError) as error:
                row.setdefault('errors', []).append(str(error))
        frame = row['register_values'].get('rbp', 0)
        stack = row['register_values'].get('rsp', 0)
        try:
            row['stack_address'] = stack
            row['stack_hex'] = bytes(inferior.read_memory(stack, 8192)).hex()
        except gdb.error as error:
            row['stack_error'] = str(error)
        for level in range(48):
            if not stack <= frame < stack + (16 << 20) or frame % 8:
                row['frame_end'] = 'outside bounded stack or unaligned'
                break
            try:
                previous, returned = struct.unpack('<QQ', bytes(inferior.read_memory(frame, 16)))
            except gdb.error as error:
                row['frame_end'] = str(error)
                break
            row['frames'].append(dict(level=level, frame=frame, previous=previous, returned=returned))
            if previous <= frame or previous - frame > (1 << 20):
                row['frame_end'] = 'non-increasing or oversized frame'
                break
            frame = previous
        state['threads'].append(row)
    state['outcome'] = 'captured'
except (Exception, KeyboardInterrupt) as error:
    state.update(outcome='observer-error', error=repr(error))
finally:
    state['before_detach_unix_time'] = time.time()
    if inferior.pid:
        if pending_fault:
            signal_name = {4: 'SIGILL', 6: 'SIGABRT', 7: 'SIGBUS', 11: 'SIGSEGV'}[state['fault_signal']]
            gdb.execute('handle ' + signal_name + ' stop print pass', to_string=True)
        state['detach'] = command('detach')
    state['finished_unix_time'] = time.time()
    Path(config['output']).write_text(json.dumps(state, indent=2) + '\n')
    print('XSIM_STACK_RESULT ' + json.dumps(dict(
        outcome=state['outcome'], threads=len(state['threads']), detach=state.get('detach'),
        output=config['output'], elapsed_seconds=state['finished_unix_time'] - state['started_unix_time'])), flush=True)
