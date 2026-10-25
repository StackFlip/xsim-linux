#!/usr/bin/env python3
"""Bounded shutdown collectors for signals, child waits and final parent state.

Authenticate the selected live image and identity before PTRACE_SEIZE. Only
TRACEEXIT is enabled in the passive comparison mode. Signals retain their delivery semantics; process absence
never supplies a successful exit. Terminal waitpid and exit-event status are
separate evidence. Worker threads run untraced.
"""
import argparse
import ctypes
import errno
import json
import os
from pathlib import Path
import signal
import select
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
import observe_parent_startup as startup
from observe_parent_unload import authenticate, identity, save, sha256
import bootstrap_service_stop as service_stop

TRACEEXIT = 0x40

TAIL_SITES = [('kill_call', 0x100019dda), ('kill_result', 0x100019ddf),
              ('wait_call', 0x100037f48), ('wait_result', 0x100037f4d)]


def tail_phases():
    return [dict(name='shutdown-tail', sites=[dict(name=n, image='parent', vm_address=hex(vm))
                                            for n, vm in TAIL_SITES])]


class AttachedTail(startup.Observer):
    """Four hardware sites: paired original forced-kill and child waits only."""
    def __init__(self, *args):
        super().__init__(*args)
        self.capture = service_stop.Capture(self.memory)
        self.kills = {}
        self.last_waiter = None

    def emit(self, kind, **fields):
        if kind == 'hardware':
            name, regs, tid = fields['name'], fields['registers'], fields['tid']
            if name in ('wait_call', 'wait_result'):
                fields['service_stop'] = self.capture.capture(name, regs, tid)
                if name == 'wait_result':
                    self.last_waiter = tid
            elif name == 'kill_call':
                value = self.capture.capture(name, regs, tid)
                value.update(rsp=regs['rsp'], arguments={k:regs[k] for k in ('rdi','rsi','rdx','rcx')})
                self.kills[tid] = value
                fields['forced_kill'] = value
            elif name == 'kill_result':
                entry = self.kills.pop(tid, None)
                fields['forced_kill'] = dict(entry=entry, paired=bool(entry and entry['rsp']==regs['rsp']),
                                             result_signed32=ctypes.c_int32(regs['rax']).value)
        super().emit(kind, **fields)

    def event(self, tid, status, held=False):
        if os.WIFSTOPPED(status) and status >> 16 == 6:
            value = ctypes.c_ulonglong()
            startup.ptrace(startup.GETEVENTMSG, tid, data=ctypes.addressof(value))
            fields = dict(tid=tid, raw_status=int(value.value))
            if tid in (self.pid, self.last_waiter):
                regs = startup.registers(tid)
                fields.update(registers=regs, frames=[], maps=Path('/proc', str(self.pid), 'maps').read_text())
                frame = regs['rbp']
                for _ in range(12):
                    try:
                        raw = self.memory(frame, 16)
                        if len(raw) != 16:
                            break
                        nxt, pc = int.from_bytes(raw[:8], 'little'), int.from_bytes(raw[8:], 'little')
                        fields['frames'].append(dict(frame=frame, next_frame=nxt, return_pc=pc, raw_hex=raw.hex()))
                        if nxt <= frame or nxt-frame > 1024*1024:
                            break
                        frame = nxt
                    except OSError as error:
                        fields['read_error'] = repr(error)
                        break
            self.emit('exit-event', **fields)
            if not held:
                self.resume(tid)
            return
        return super().event(tid, status, held)

    def run_attached(self):
        try:
            self.check()
            if not self.config.get('qualification_only'):
                prior = json.loads(Path(self.config['startup_observation']).read_text())
                active = json.loads(Path(self.config['activation_verdict']).read_text())
                assert prior['outcome'] in ('bounded-detach','observing') and not prior['remaining_traced_tids']
                if prior['outcome']=='observing':
                    handoff=json.loads(Path(self.config['controller_handoff']).read_text())
                    assert handoff['parent']==self.pid
                    old=Path('/proc',str(handoff['observer']['pid']),'stat').read_text()
                    oldfields=old[old.rindex(')')+2:].split()
                    assert oldfields[0]=='Z' and int(oldfields[49])==signal.SIGINT
                assert not any(prior.get(k) for k in ('error','coverage_invalid','stop_all_error','detach_errors'))
                assert prior['config']['pid']==self.pid and prior['config']['start_ticks']==self.config['start_ticks']
                assert prior['config']['images']==self.config['images']
                assert active['passed'] and active['parent']['pid']==self.pid and len(active['children'])==6
                expected=full_graph_phases() if self.config.get('attached_graph_tail') else tail_phases()
                assert self.config['phases']==expected and self.config['images']['parent']['sha256']==startup.PARENT_SHA
                for child in active['children']:
                    state = identity(child['identity']['pid'], child['identity']['start_ticks'])
                    assert state['ppid']==self.pid and state['state']!='Z'
                self.record['activation'] = active
            for path in Path('/proc', str(self.pid), 'task').iterdir():
                tid = int(path.name)
                if 'TracerPid:\t0\n' not in (path/'status').read_text():
                    raise ValueError('target thread already traced')
                startup.ptrace(startup.SEIZE, tid, data=startup.OPTIONS | TRACEEXIT)
                self.threads.add(tid)
            if self.config.get('attached_graph_tail') and not self.config.get('qualification_only'):
                self.stop_all()
                self.authentic(dict(name='callback',image='parent',vm_address=hex(service_stop.note.PINS['callback'][1])))
                slide=self.record['authenticated_images']['parent']['slide']
                scalar=lambda address:int.from_bytes(self.memory(address,8),'little')
                source=scalar(0x10005f860+slide)
                unote=scalar(source+0x58)
                topology=dict(source=source,unote=unote,target=scalar(source+0x18),
                              context=scalar(source+0x20),owner=(~scalar(unote+8))&((1<<64)-1))
                prior_topology=next(e['topology']for e in prior['events']if e.get('topology'))
                assert topology==prior_topology
                self.note.topology=topology
                self.record['handoff_topology']=topology
                self.phase=3  # Arm the unchanged signal-delivery phase before unload.
            self.advance()
            self.record['outcome'] = 'observing'
            self.flush()
            (self.output/'tail-armed').touch()
            while self.threads and time.monotonic() < self.deadline:
                try:
                    tid, status = self.wait(min(self.deadline, time.monotonic()+.05))
                except TimeoutError:
                    continue
                self.consume_event(tid, status)
            if self.threads:
                self.record['outcome'] = 'bounded-detach'
        except InterruptedError:
            pass
        except BaseException as error:
            self.record.update(outcome='observer-error', error=repr(error))
        finally:
            try:
                self.stop_all()
            except Exception as error:
                self.record['stop_all_error'] = repr(error)
            # Deliver the main thread's pending fault only after workers detach.
            for tid in sorted(self.stopped, key=lambda t:t == self.pid):
                try:
                    self.close_interval(tid, 'detach')
                    self.program(tid, [])
                    startup.ptrace(startup.DETACH, tid, data=self.pending_signals.get(tid,0))
                    self.threads.remove(tid)
                    self.stopped.remove(tid)
                except OSError as error:
                    self.record.setdefault('detach_errors', []).append(repr(error))
            self.record.update(remaining_traced_tids=sorted(self.threads), finished_monotonic_ns=time.monotonic_ns())
            self.flush()
        return int(self.record['outcome']=='observer-error' or bool(self.threads) or
                   bool(self.record.get('stop_all_error')) or bool(self.record.get('detach_errors')))


def full_graph_phases():
    phases = service_stop.phases(backend=True, repaired=True, graph=True)
    # Keep the inherited error branch name. After six successful operations,
    # use this otherwise dormant phase for the four terminal-provenance sites.
    phases[15]['sites'] = tail_phases()[0]['sites']
    return phases


class GraphTail(service_stop.Observer, AttachedTail):
    """Retain r46 operation coverage, measure stops and join its shutdown tail."""
    def __init__(self, *args):
        super().__init__(*args)
        self.observed_stops = {}
        self.record['observed_pause_intervals'] = []
        self.tail_switched = False

    def wait(self, deadline):
        tid, status = super().wait(deadline)
        if os.WIFSTOPPED(status):
            self.observed_stops.setdefault(tid, time.monotonic_ns())
        return tid, status

    def resume(self, tid, signo=0):
        super().resume(tid, signo)
        end = time.monotonic_ns()
        start = self.observed_stops.pop(tid, None)
        if start is not None and self.phase >= 0:
            self.record['observed_pause_intervals'].append(dict(tid=tid, start_monotonic_ns=start,
                end_monotonic_ns=end, signal=signo,
                scope='waitpid observed stop through completed resume; excludes stop time before observation'))

    def event(self, tid, status, held=False):
        if os.WIFSTOPPED(status) and status >> 16 == 6:
            return AttachedTail.event(self, tid, status, held)
        super().event(tid, status, held)
        if self.config.get('qualification_only') or held or self.tail_switched or self.phase != 14:
            return
        operations = [e for e in self.record['events'] if e['kind']=='return' and e.get('operation')=='service_proc_terminate']
        if len(operations) != 6:
            return
        active = json.loads(Path(self.config['activation_verdict']).read_text())
        expected = {c['identity']['namespace_pids'][-1] for c in active['children']}
        if ({e['target'] for e in operations} == expected and
                all(e['result_signed32']==0 and e['signal']==15 for e in operations)):
            self.tail_switched = True
            self.record['tail_switch_after_operations'] = operations
            self.advance('failure')

    def run(self):
        prior = startup.OPTIONS
        startup.OPTIONS |= TRACEEXIT
        try:
            return super().run()
        finally:
            startup.OPTIONS = prior


def kernel_signals(config, tracefs, output, seconds):
    """Read an isolated tracefs instance; never stop or signal a tracee.

    signal_generate supplies the Linux sender TID and global target PID.
    kill/tgkill entry and return events retain actual syscall arguments/results.
    The caller supplies independently joined host PIDs, not Darwin PID guesses.
    """
    targets = config['target_host_pids']
    if not targets or any(type(p) is not int or p <= 0 for p in targets):
        raise ValueError('positive independently joined host PIDs required')
    output = Path(output)
    output.mkdir(exist_ok=False)
    instance = Path(tracefs)/'instances'/('xsim-tail-%d' % os.getpid())
    instance.mkdir()
    record = dict(config=config, source_sha256=sha256(__file__),
                  started_monotonic_ns=time.monotonic_ns(), instance=str(instance),
                  event_formats={}, outcome='starting')
    enabled = []
    pipe = None
    try:
        (instance/'tracing_on').write_text('0')
        (instance/'trace_clock').write_text('mono')
        signals = 'sig == 9 || sig == 15 || sig == 35 || sig == 5 || sig == 11'
        events = {'signal/signal_generate': '('+signals+') && ('+' || '.join('pid == %d' % p for p in targets)+')',
                  'signal/signal_deliver': '('+signals+') && ('+' || '.join('common_pid == %d' % p for p in targets)+')'}
        for call in ('kill','tkill','tgkill','rt_sigqueueinfo','rt_tgsigqueueinfo'):
            events['syscalls/sys_enter_'+call] = 'sig == 9 || sig == 15'
            events['syscalls/sys_exit_'+call] = None
        for name, rule in events.items():
            event = instance/'events'/name
            record['event_formats'][name] = (event/'format').read_text()
            if rule:
                (event/'filter').write_text(rule)
            (event/'enable').write_text('1')
            enabled.append(event)
        pipe = os.open(instance/'trace_pipe', os.O_RDONLY | os.O_NONBLOCK)
        (instance/'tracing_on').write_text('1')
        save(output/'armed.json', record)
        deadline = time.monotonic()+seconds
        with (output/'trace.txt').open('xb') as stream:
            while time.monotonic() < deadline:
                if select.select([pipe], [], [], .02)[0]:
                    try:
                        stream.write(os.read(pipe, 1024*1024))
                        stream.flush()
                    except BlockingIOError:
                        pass
                if config.get('stop_file') and Path(config['stop_file']).exists():
                    break
            (instance/'tracing_on').write_text('0')
            while True:
                try:
                    data = os.read(pipe, 1024*1024)
                except BlockingIOError:
                    break
                if not data:
                    break
                stream.write(data)
        record['cpu_stats'] = {p.parent.name:p.read_text() for p in (instance/'per_cpu').glob('cpu*/stats')}
        record['outcome'] = 'captured'
    except BaseException as error:
        record.update(outcome='collector-error', error=repr(error))
    finally:
        (instance/'tracing_on').write_text('0')
        if pipe is not None:
            os.close(pipe)
        for event in enabled:
            (event/'enable').write_text('0')
        instance.rmdir()
        record.update(finished_monotonic_ns=time.monotonic_ns(), instance_removed=not instance.exists())
        save(output/'observation.json', record)
    return int(record['outcome'] != 'captured')


def collect(config, output, seconds):
    output = Path(output)
    output.mkdir(exist_ok=False)
    active = set()
    stopped = set()
    pending = {}
    record = dict(command=sys.argv, source_sha256=sha256(__file__), config=config,
                  events=[], authentication=[], terminal_waits={}, outcome='authenticating',
                  runtime_image_sha256=config.get('runtime_image_sha256'),
                  provider_snapshot_sha256=config.get('provider_snapshot_sha256'))
    stream = (output/'events.jsonl').open('x')
    def emit(kind, **fields):
        row = dict(kind=kind, monotonic_ns=time.monotonic_ns(), unix_ns=time.time_ns(), **fields)
        record['events'].append(row)
        stream.write(json.dumps(row)+'\n')
        stream.flush()
    def consume(pid, status, detach=False):
        if os.WIFEXITED(status) or os.WIFSIGNALED(status):
            active.remove(pid)
            stopped.discard(pid)
            record['terminal_waits'][str(pid)] = status
            emit('terminal-wait', pid=pid, raw_status=status)
            return
        stopped.add(pid)
        signo, event = os.WSTOPSIG(status), status >> 16
        deliver = 0
        if event == 6:
            value = ctypes.c_ulonglong()
            startup.ptrace(startup.GETEVENTMSG, pid, data=ctypes.addressof(value))
            emit('exit-event', pid=pid, raw_status=int(value.value))
        elif event == 128:
            if signo != signal.SIGTRAP:
                emit('group-stop', pid=pid, signal=signo)
                if not detach:
                    startup.ptrace(startup.LISTEN, pid)
                    stopped.discard(pid)
                    return
        elif event == 0:
            info = startup.siginfo(pid)
            deliver = signo
            pending[pid] = deliver
            emit('signal', pid=pid, signal=signo, siginfo=info)
        else:
            raise ValueError('unexpected exit collector event')
        if not detach:
            startup.ptrace(startup.CONT, pid, data=deliver)
            stopped.discard(pid)
            pending.pop(pid, None)
    def receive(detach=False):
        got_any = False
        for pid in list(active):
            try:
                got, status = os.waitpid(pid, os.WNOHANG | startup.WALL)
            except ChildProcessError:
                continue
            if got:
                got_any = True
                try:
                    consume(pid, status, detach)
                except ProcessLookupError:
                    stopped.discard(pid)
                    emit('stop-lost-to-exit', pid=pid, raw_status=status,
                         terminal_status='UNKNOWN until terminal waitpid')
        return got_any
    started = time.monotonic()
    try:
        for target in config['targets']:
            pid, ticks = target['pid'], target['start_ticks']
            state = identity(pid, ticks)
            if state['state'] == 'Z' or state['ppid'] != target['ppid'] or state['namespace_pids'] != target['namespace_pids']:
                raise ValueError('target identity/parent/namespace mismatch')
            if 'TracerPid:\t0\n' not in Path('/proc', str(pid), 'status').read_text():
                raise ValueError('target already traced')
            with open('/proc/%d/mem' % pid, 'rb', buffering=0) as memory:
                auth = authenticate(pid, ticks, target['site'], target['images'],
                                    lambda a,n:os.pread(memory.fileno(),n,a))
            record['authentication'].append(auth)
            startup.ptrace(startup.SEIZE, pid, data=TRACEEXIT)
            active.add(pid)
            identity(pid, ticks)
            emit('seized', pid=pid, options=TRACEEXIT)
        save(output/'armed.json', record)
        record['outcome'] = 'observing'
        deadline = started + seconds
        while active and time.monotonic() < deadline:
            if not receive():
                time.sleep(.0005)
        record['outcome'] = 'all-terminal-waits' if not active else 'bounded-detach'
    except BaseException as error:
        record.update(outcome='collector-error', error=repr(error))
    finally:
        for pid in active - stopped:
            try:
                startup.ptrace(startup.INTERRUPT, pid)
            except OSError as error:
                if error.errno != errno.ESRCH:
                    record.setdefault('cleanup_errors', []).append(repr(error))
        until = time.monotonic()+3
        while active - stopped and time.monotonic() < until:
            if not receive(detach=True):
                time.sleep(.0005)
        for pid in list(stopped):
            try:
                startup.ptrace(startup.DETACH, pid, data=pending.get(pid,0))
                emit('detached', pid=pid, preserved_signal=pending.get(pid,0))
                active.remove(pid)
                stopped.remove(pid)
            except OSError as error:
                record.setdefault('cleanup_errors', []).append(repr(error))
        record.update(remaining_traced_pids=sorted(active), elapsed_seconds=time.monotonic()-started)
        stream.close()
        save(output/'observation.json', record)
    return int(record['outcome']=='collector-error' or bool(active) or bool(record.get('cleanup_errors')))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--config', required=True)
    parser.add_argument('--output', required=True)
    parser.add_argument('--seconds', type=float, default=45)
    parser.add_argument('--tracefs', help='collect kernel signal/syscall events in a private instance')
    args = parser.parse_args()
    if not 0 < args.seconds <= 600:
        parser.error('positive bound <=600 required')
    config = json.loads(Path(args.config).read_text())
    if args.tracefs:
        return kernel_signals(config, args.tracefs, args.output, args.seconds)
    if config.get('attached_tail'):
        output = Path(args.output)
        output.mkdir(exist_ok=False)
        save(output/'config.json', config)
        observer = (GraphTail if config.get('attached_graph_tail') else AttachedTail)(config, output, args.seconds)
        code = observer.run_attached()
        save(output/'driver.json', dict(command=sys.argv, source_sha256=sha256(__file__), exit_code=code))
        return code
    if config.get('full_graph_tail') or config.get('qualification_only') and 'phases' in config:
        checked = dict(config)
        if not config.get('qualification_only'):
            if config['phases'] != full_graph_phases():
                raise ValueError('pinned full graph and tail phases required')
            checked['phases'] = service_stop.phases(backend=True, repaired=True, graph=True)
        service_stop.validate(checked)
        output = Path(args.output)
        output.mkdir(exist_ok=False)
        save(output/'config.json', config)
        started = time.monotonic()
        observer = GraphTail(config, output, args.seconds)
        code = observer.run()
        save(output/'driver.json', dict(command=sys.argv, source_sha256=sha256(__file__), exit_code=code,
                                       elapsed_seconds=time.monotonic()-started))
        return code
    return collect(config, args.output, args.seconds)


if __name__ == '__main__':
    sys.exit(main())
