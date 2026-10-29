"""Qualified GDB all-thread current-operation capture; no inserted breakpoints."""
import hashlib
import json
import os
from pathlib import Path
import signal
import struct
import threading
import time
import gdb


def capture(command):
    try:
        return gdb.execute(command, to_string=True)
    except gdb.error as error:
        return str(error)


def snapshot(inferior):
    maps = Path('/proc/%d/maps' % inferior.pid).read_text()
    rows = []
    for thread in inferior.threads():
        thread.switch()
        regs = {n: int(gdb.parse_and_eval('$' + n)) for n in
                ('rip', 'rsp', 'rbp', 'rax', 'rdi', 'rsi', 'rdx', 'r10', 'r8', 'r9')}
        frames = []
        fp = regs['rbp']
        for _ in range(96):
            try:
                nxt, ret = struct.unpack('<QQ', inferior.read_memory(fp, 16))
                frames.append(dict(fp=fp, return_pc=ret))
                if not fp < nxt < fp + 1048576:
                    break
                fp = nxt
            except gdb.error:
                break
        pointed = {}
        for name in ('rdi','rsi','rdx','rbp'):
            try:
                pointed[name] = bytes(inferior.read_memory(regs[name],256)).hex()
            except (gdb.error, OverflowError):
                pass
        # Raw Linux msghdr candidate, interpreted only during later instruction review.
        iovecs = []
        try:
            header = bytes(inferior.read_memory(regs['rsi'],56))
            iov, count = struct.unpack_from('<QQ',header,16)
            if 0 < count <= 8:
                for i in range(count):
                    address,size = struct.unpack('<QQ',inferior.read_memory(iov+i*16,16))
                    iovecs.append(dict(address=address,size=size,hex=bytes(inferior.read_memory(address,min(size,4096))).hex()))
        except (gdb.error, OverflowError):
            pass
        rows.append(dict(pointed=pointed,msghdr_candidate_iovecs=iovecs,ptid=list(thread.ptid), registers=regs, frames=frames,
                         backtrace=capture('bt 96'), instructions=capture('x/16i $pc'),
                         stack=capture('x/128gx $rsp')))
    return dict(unix=time.time(), maps=maps, threads=rows)


def run():
    config = json.loads(os.environ['XSIM_PARENT_CONFIG'])
    inferior = gdb.selected_inferior()
    raw = Path('/proc/%d/stat' % inferior.pid).read_text()
    assert raw[raw.rindex(')') + 2:].split()[19] == config['starttime']
    maps = Path('/proc/%d/maps' % inferior.pid).read_text()
    path = config['image']
    assert any(len(p := line.split(maxsplit=5)) == 6 and p[5] == path and 'x' in p[1]
               for line in maps.splitlines()), 'expected executable mapping absent'
    image = Path('/proc/%d/root' % inferior.pid) / path.lstrip('/')
    assert hashlib.sha256(image.read_bytes()).hexdigest() == config['sha256']
    for cmd in ('set pagination off', 'set confirm off', 'set print thread-events off',
                'handle all nostop noprint pass', 'handle SIGSEGV SIGBUS SIGILL stop print pass',
                'handle SIGTRAP stop print nopass', 'handle SIGINT stop noprint nopass'):
        gdb.execute(cmd, to_string=True)
    assert not gdb.breakpoints()
    state = dict(config=config, snapshots=[snapshot(inferior)], signals=[], breakpoints=0)
    print('XSIM_PARENT_INITIAL ' + json.dumps(state['snapshots'][0]), flush=True)
    print('XSIM_PARENT_ARMED', flush=True)
    if config.get('seconds') == 0:
        state['detach'] = capture('detach')
        print('XSIM_PARENT_RESULT ' + json.dumps(state), flush=True)
        return
    if config.get('fixture_go'):
        Path(config['fixture_go']).touch()
    timer = threading.Timer(config.get('seconds', 4), lambda: os.kill(os.getpid(), signal.SIGINT))
    timer.start()
    event = []
    def stopped(value):
        event.append(getattr(value, 'stop_signal', None))
    gdb.events.stop.connect(stopped)
    try:
        resume = 'continue'
        while inferior.pid:
            event.clear()
            gdb.execute(resume)
            if not inferior.pid:
                break
            sig = event[-1] if event else None
            if not sig:
                sig = {5:'SIGTRAP', 11:'SIGSEGV', 7:'SIGBUS', 4:'SIGILL', 2:'SIGINT'}.get(int(gdb.parse_and_eval('$_siginfo.si_signo')))
            state['signals'].append(sig)
            if sig != 'SIGTRAP':
                break
            status = Path('/proc/%d/status' % inferior.pid).read_text()
            caught = next(int(l.split()[1],16) for l in status.splitlines() if l.startswith('SigCgt:'))
            if not caught & 16:
                gdb.execute('handle SIGTRAP stop print pass',to_string=True)
                break
            resume = 'signal SIGTRAP'
        if inferior.pid:
            state['snapshots'].append(snapshot(inferior))
            state['detach'] = capture('detach')
    except (Exception, KeyboardInterrupt) as error:
        state['error'] = repr(error)
        if inferior.pid:
            state['snapshots'].append(snapshot(inferior))
            state['detach'] = capture('detach')
    finally:
        timer.cancel()
        gdb.events.stop.disconnect(stopped)
    print('XSIM_PARENT_RESULT ' + json.dumps(state), flush=True)


if __name__ == '__main__':
    run()
