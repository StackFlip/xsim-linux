"""Read-only GDB lifecycle observer, configured by XSIM_DAEMON_OBSERVER.

The caller authenticates image sites and supplies the target's start ticks.
Signals are delivered unchanged. SIGINT ends observation and detaches; a
fault detaches with the original signal pending. No breakpoint is installed.
"""
import json
import os
from pathlib import Path
import struct
import sys
import time


def run():
    import gdb

    sys.path.insert(0, '/workspace')
    from tools.observer_mapped_image import checked_image_site

    config = json.loads(os.environ['XSIM_DAEMON_OBSERVER'])
    inferior = gdb.selected_inferior()
    root = Path('/proc') / str(inferior.pid)
    raw = (root / 'stat').read_text()
    assert raw[raw.rindex(')') + 2:].split()[19] == str(config['start_ticks'])
    record = dict(pid=inferior.pid, config=config, started=time.time(), signals=[])
    event = None

    def save():
        Path(config['output']).write_text(json.dumps(record, indent=2) + '\n')

    def memory(address, size):
        return bytes(inferior.read_memory(address, size))

    def capture():
        previous = gdb.selected_thread()
        maps = (root / 'maps').read_text()
        result = dict(unix_time=time.time(), maps=maps,
                      status=(root / 'status').read_text(), threads=[])
        for thread in inferior.threads():
            thread.switch()
            row = dict(ptid=thread.ptid, rip=int(gdb.parse_and_eval('$rip')),
                       rbp=int(gdb.parse_and_eval('$rbp')), frames=[])
            frame, seen = row['rbp'], set()
            for _ in range(48):
                if not frame or frame in seen:
                    break
                seen.add(frame)
                try:
                    next_frame, pc = struct.unpack('<QQ', memory(frame, 16))
                except gdb.error as error:
                    row['read_error'] = str(error)
                    break
                row['frames'].append(dict(frame=frame, next_frame=next_frame, return_pc=pc))
                frame = next_frame
            result['threads'].append(row)
        if previous is not None and previous.is_valid():
            previous.switch()
        result['images'] = [checked_image_site(inferior.pid, maps, image['suffix'],
                            image['address'], image['sha256'], memory)
                            for image in config.get('images', [])]
        result['fields'] = {name: memory(field['address'], field['size']).hex()
                            for name, field in config.get('fields', {}).items()}
        return result

    def stopped(value):
        nonlocal event
        event = value

    gdb.events.stop.connect(stopped)
    try:
        for command in ('set pagination off', 'set confirm off',
                        'set print thread-events off', 'handle all nostop noprint pass',
                        'handle SIGTERM SIGTRAP SIGSEGV SIGBUS SIGILL stop print nopass',
                        'handle SIGINT stop print nopass'):
            gdb.execute(command, to_string=True)
        assert not gdb.breakpoints()
        record['initial'] = capture()
        record['outcome'] = 'armed'
        save()
        Path(config['ready']).touch()
        resume = 'continue'
        while inferior.pid:
            event = None
            gdb.execute(resume)
            if not inferior.pid:
                record['outcome'] = 'target-exited'
                break
            signame = getattr(event, 'stop_signal', None)
            if signame is None:
                signo = int(gdb.parse_and_eval('$_siginfo.si_signo'))
                signame = {2: 'SIGINT', 4: 'SIGILL', 5: 'SIGTRAP',
                           7: 'SIGBUS', 11: 'SIGSEGV', 15: 'SIGTERM'}.get(signo)
                if signame is None:
                    raise RuntimeError('unexpected stop signal: ' + str(signo))
            selected = getattr(event, 'inferior_thread', None)
            if selected is not None and selected.is_valid():
                selected.switch()
            info = gdb.execute('p $_siginfo', to_string=True)
            observation = dict(signal=signame, siginfo=info, snapshot=capture())
            record['signals'].append(observation)
            if selected is not None and selected.is_valid():
                selected.switch()
            if signame == 'SIGINT':
                record['outcome'] = 'bounded-pending'
                record['detach'] = gdb.execute('detach', to_string=True)
                break
            caught = int(next(line.split()[1] for line in
                         observation['snapshot']['status'].splitlines()
                         if line.startswith('SigCgt:')), 16)
            if signame in ('SIGSEGV', 'SIGBUS', 'SIGILL') or (
                    signame == 'SIGTRAP' and not caught & (1 << 4)):
                record['outcome'] = 'fault-observed'
                gdb.execute('handle ' + signame + ' pass', to_string=True)
                record['detach'] = gdb.execute('detach', to_string=True)
                break
            save()
            resume = 'signal ' + signame
        save()
    finally:
        gdb.events.stop.disconnect(stopped)
        if inferior.pid:
            record['detach'] = gdb.execute('detach', to_string=True)
        record['finished'] = time.time()
        save()
        print('XSIM_DAEMON_RESULT ' + json.dumps(record), flush=True)


if __name__ == '__main__':
    run()
