"""GDB script: record an icon agent's throws and fatal signals until it exits.

Runs inside `gdb -batch -p PID -x tools/icon_crash_observer.py` with the JSON
configuration in XSIM_CRASH_CONFIG. It never calls inferior functions and never
writes inferior memory except the one software breakpoint GDB plants on the
Objective-C throw entry. Every signal the process would receive is delivered:
ordinary run signals pass without stopping; a SIGTRAP the observer did not
cause, and every fault signal, stop once for a record and are then delivered
with `signal N`, so a handler inside the process (Darling's own, or Apple's)
sees exactly what it would have seen and a fatal fault still kills the process
naturally. The record is rewritten after every event so a killed observer
leaves what it saw. The breakpoint is removed before detaching.
"""
import json
import os
from pathlib import Path
import struct
import time

FAULTS = {4: 'SIGILL', 6: 'SIGABRT', 7: 'SIGBUS', 8: 'SIGFPE', 11: 'SIGSEGV'}


def frame_chain(memory, rip, rsp, rbp, limit=64):
    """Walk saved-rbp frames; stops at the first implausible link."""
    frames = [{'pc': rip}]
    try:
        frames.append({'pc': struct.unpack('<Q', memory(rsp, 8))[0], 'from': 'rsp'})
    except Exception as error:
        frames.append({'error': str(error)})
    frame = rbp
    for _ in range(limit):
        if not rsp <= frame < rsp + (16 << 20):
            break
        try:
            prev, ret = struct.unpack('<QQ', memory(frame, 16))
        except Exception as error:
            frames.append({'frame': frame, 'error': str(error)})
            break
        frames.append({'frame': frame, 'pc': ret})
        if prev <= frame or prev - frame > 1 << 20:
            break
        frame = prev
    return frames


def mapping_of(maps, address):
    for line in maps.splitlines():
        fields = line.split(maxsplit=5)
        lo, hi = (int(n, 16) for n in fields[0].split('-'))
        if lo <= address < hi:
            return {'line': line, 'path': fields[5] if len(fields) == 6 else '',
                    'file_offset': int(fields[2], 16) + address - lo, 'perms': fields[1]}
    return None


def observe():
    import gdb
    from tools.icon_exception_observer import read_object
    cfg = json.loads(os.environ['XSIM_CRASH_CONFIG'])
    inf = gdb.selected_inferior()
    result = dict(config=cfg, started=time.time(), events=[], passed_traps=0)
    out = Path(cfg['output'])

    def save():
        out.write_text(json.dumps(result, indent=1) + '\n')

    def cmd(text):
        try:
            return gdb.execute(text, to_string=True)
        except gdb.error as error:
            return 'ERROR ' + str(error)

    def value(expr):
        try:
            return int(gdb.parse_and_eval(expr))
        except gdb.error:
            return None

    def snapshot(kind):
        memory = lambda p, n: bytes(inf.read_memory(p, n))
        regs = {r: value('$' + r) for r in ('rip', 'rsp', 'rbp', 'rax', 'rbx', 'rcx', 'rdx', 'rsi',
                                            'rdi', 'r8', 'r9', 'r10', 'r11', 'r12', 'r13', 'r14',
                                            'r15', 'eflags', 'fs_base', 'gs_base')}
        maps = Path('/proc/%d/maps' % inf.pid).read_text()
        event = dict(kind=kind, unix=time.time(), thread=list(gdb.selected_thread().ptid),
                     registers=regs, pc_mapping=mapping_of(maps, regs['rip']))
        try:
            event['pc_bytes'] = memory(regs['rip'], 16).hex()
        except Exception as error:
            event['pc_bytes_error'] = str(error)
        event['instructions'] = cmd('x/8i $pc')
        event['frames'] = frame_chain(memory, regs['rip'], regs['rsp'], regs['rbp'])
        for frame in event['frames']:
            if 'pc' in frame:
                frame['mapping'] = mapping_of(maps, frame['pc'])
        try:
            end = next(int(l.split()[0].split('-')[1], 16) for l in maps.splitlines()
                       if int(l.split()[0].split('-')[0], 16) <= regs['rsp'] < int(l.split()[0].split('-')[1], 16))
            event['stack_hex'] = memory(regs['rsp'], min(8192, end - regs['rsp'])).hex()
        except Exception as error:
            event['stack_error'] = str(error)
        event['threads'] = cmd('info threads')
        if not result.get('maps'):
            result['maps'] = maps
        return event, memory, regs

    bp = None
    try:
        stat = Path('/proc/%s/stat' % inf.pid).read_text()
        assert stat[stat.rindex(')') + 2:].split()[19] == cfg['starttime'], 'start time changed'
        result['pid'] = inf.pid
        for text in ('set pagination off', 'set confirm off', 'set print thread-events off',
                     'handle all nostop noprint pass',
                     'handle SIGTRAP SIGSEGV SIGBUS SIGILL SIGABRT SIGFPE stop print nopass'):
            cmd(text)
        if cfg.get('breakpoint'):
            bp = gdb.Breakpoint('*' + str(cfg['breakpoint']))
        # Value probes: software breakpoints that only read registers and
        # memory at fixed instructions, then continue. Disabled after a bound.
        probes = {p['address']: p for p in cfg.get('probes', [])}
        probe_bps = [gdb.Breakpoint('*' + str(a)) for a in probes]
        result['probe_hits'] = []
        save()
        if cfg.get('fixture_go'):
            Path(cfg['fixture_go']).touch()
        resume = 'continue'
        while len(result['events']) < cfg.get('max_events', 12):
            gdb.execute(resume, to_string=True)
            if not inf.pid or not inf.is_valid() or inf.pid == 0:
                break
            pc = value('$pc')
            if pc in probes:
                probe = probes[pc]
                hit = dict(name=probe['name'], unix=time.time(), thread=list(gdb.selected_thread().ptid),
                           registers={r: value('$' + r) for r in ('rax', 'rdi', 'rsi', 'rdx', 'rcx', 'r8',
                                                                  'r12', 'r13', 'r14', 'r15', 'rbx', 'rsp', 'rbp')})
                memory = lambda p, n: bytes(inf.read_memory(p, n))
                for label, expr in probe.get('qwords', {}).items():
                    try:
                        hit[label] = struct.unpack('<Q', memory(value(expr), 8))[0]
                    except Exception as error:
                        hit[label] = 'error: ' + str(error)
                if probe.get('map_register'):
                    maps = Path('/proc/%d/maps' % inf.pid).read_text()
                    hit['mapping'] = mapping_of(maps, hit['registers'][probe['map_register']])
                result['probe_hits'].append(hit)
                if len(result['probe_hits']) >= cfg.get('max_probe_hits', 60):
                    for item in probe_bps:
                        item.enabled = False
                save()
                resume = 'continue'
                continue
            if bp is not None and pc == cfg['breakpoint']:
                event, memory, regs = snapshot('throw')
                event['object'] = read_object(memory, regs['rdi'])
                result['events'].append(event)
                save()
                resume = 'continue'
                continue
            signo = value('$_siginfo.si_signo')
            if signo == 5:
                result['passed_traps'] += 1
                resume = 'signal SIGTRAP'
                continue
            event, memory, regs = snapshot(FAULTS.get(signo, 'signal'))
            event['signal'] = dict(signo=signo, code=value('$_siginfo.si_code'),
                                   addr=value('$_siginfo._sifields._sigfault.si_addr'),
                                   sender_pid=value('$_siginfo._sifields._kill.si_pid'))
            result['events'].append(event)
            save()
            resume = 'signal %d' % signo
        result['end'] = 'exited' if not inf.pid else 'event-limit'
    except (Exception, KeyboardInterrupt) as error:
        result['end'] = 'observer-error'
        result['error'] = repr(error)
    finally:
        for item in ([bp] if bp is not None else []) + list(locals().get('probe_bps', [])):
            try:
                item.delete()
            except Exception:
                pass
        if inf.pid:
            # A recorded fault stays pending on detach and is delivered.
            for signo in FAULTS:
                cmd('handle %d stop print pass' % signo)
            result['detach'] = cmd('detach')
        result['exit_code'] = value('$_exitcode')
        result['exit_signal'] = cmd('print $_exitsignal').strip()
        result['finished'] = time.time()
        save()


if __name__ == '__main__':
    observe()
