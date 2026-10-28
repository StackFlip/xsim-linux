#!/usr/bin/env python3
"""Same-PID FIFO/exec/mapping rendezvous and bounded x86-64 hardware observer.

Only PTRACE_SEIZE/INTERRUPT/SYSCALL/CONT/LISTEN/DETACH, GETREGS/GETSIGINFO,
GETEVENTMSG and PEEKUSER/POKEUSER debug registers are used. No inferior calls,
instruction/data/register writes, software breakpoints, or provider operations.
POKEUSER is restricted to DR0..DR3/DR6/DR7. The owned wrapper alone receives
XSIM_STARTUP_RELEASE through its existing FIFO, after authentication.
"""
import argparse
import ctypes
import errno
import hashlib
import json
import os
from pathlib import Path
import signal
import stat
import struct
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
from observe_parent_unload import authenticate, identity, number, save, sha256, image_offset, PARENT_SHA
from parent_signal_route import SignalRoute, validate_route

# Synthetic diagnostics are explicitly opt-in and retain frozen controller bytes.
if os.environ.get('XSIM_FIXTURE_ARMING_DIAGNOSTICS'):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools'))
    from diagnose_fixture_arming import install_from_environment
    install_from_environment()

LIBC = ctypes.CDLL(None, use_errno=True)
LIBC.ptrace.restype = ctypes.c_long
LIBC.ptrace.argtypes = (ctypes.c_uint, ctypes.c_int, ctypes.c_void_p, ctypes.c_void_p)
SEIZE, INTERRUPT, LISTEN = 0x4206, 0x4207, 0x4208
CONT, SYSCALL, DETACH, GETREGS, GETSIGINFO, GETEVENTMSG = 7, 24, 17, 12, 0x4202, 0x4201
PEEKUSER, POKEUSER = 3, 6
OPTIONS = 1 | 8 | 16  # TRACESYSGOOD, TRACECLONE, TRACEEXEC; never EXITKILL.
WALL = 0x40000000
DR_BASE = 848  # Linux x86-64 struct user.u_debugreg, verified by fixture.
REG_NAMES = ('r15','r14','r13','r12','rbp','rbx','r11','r10','r9','r8','rax','rcx','rdx','rsi','rdi',
             'orig_rax','rip','cs','eflags','rsp','ss','fs_base','gs_base','ds','es','fs','gs')


class Registers(ctypes.Structure):
    _fields_ = [(name, ctypes.c_ulonglong) for name in REG_NAMES]


def ptrace(request, pid, address=0, data=0):
    if request == POKEUSER and address not in [DR_BASE + 8*i for i in (0,1,2,3,6,7)]:
        raise ValueError('only hardware debug-register writes permitted')
    ctypes.set_errno(0)
    result = LIBC.ptrace(request, pid, ctypes.c_void_p(address), ctypes.c_void_p(data))
    error = ctypes.get_errno()
    if result == -1 and error:
        raise OSError(error, os.strerror(error))
    return result


def registers(tid):
    value = Registers()
    ptrace(GETREGS, tid, data=ctypes.addressof(value))
    return {key: int(getattr(value, key)) for key in REG_NAMES}


def siginfo(tid):
    value = ctypes.create_string_buffer(128)
    ptrace(GETSIGINFO, tid, data=ctypes.addressof(value))
    signo, error, code = struct.unpack_from('iii', value.raw)
    return dict(signo=signo, errno=error, code=code, raw_hex=value.raw.hex())


def validate(config):
    if sys.platform != 'linux' or os.uname().machine != 'x86_64':
        raise ValueError('Linux x86-64 required')
    if not isinstance(config['pid'], int) or config['pid'] <= 0:
        raise ValueError('positive Linux PID required')
    int(config['start_ticks'])
    if not config['association_evidence'] or not config['exec_argv']:
        raise ValueError('wrapper/job association evidence and exact exec argv required')
    if not config.get('qualification_only') and not config.get('wrapper_ready'):
        raise ValueError('original receiver requires measured wrapper ready evidence')
    phases = config['phases']
    if not 1 <= len(phases) <= 16:
        raise ValueError('1..16 bounded phases required')
    if len({p['name'] for p in phases}) != len(phases):
        raise ValueError('distinct phase names required')
    for phase in phases:
        sites = phase['sites']
        if not 1 <= len(sites) <= 4 or len({s['name'] for s in sites}) != len(sites):
            raise ValueError('each phase requires 1..4 distinct hardware sites')
        for spec in sites:
            number(spec['vm_address'])
            for field in spec.get('reads', []):
                if field['size'] not in (1,4,8) or field.get('register', 'rsp') not in REG_NAMES:
                    raise ValueError('bounded read size/register required')
    send = config.get('send')
    if send:
        if send['operation'] not in ('kill','service_proc_terminate'):
            raise ValueError('unsupported send semantics')
        names = ['target_register','return_register'] + (['signal_register'] if send['operation']=='kill' else ['signal_output_register'])
        if any(send[k] not in REG_NAMES for k in names):
            raise ValueError('unsupported send register')
        if send['operation']=='service_proc_terminate' and not 0 <= number(send['target_offset']) <= 4096:
            raise ValueError('bounded target offset required')
    for phase in phases:
        for spec in phase['sites']:
            if spec.get('role') in ('send','return') and not send:
                raise ValueError('send capture role requires explicit semantics')
            targets = [spec['next_phase']] if spec.get('next_phase') else []
            targets += [b['phase'] for b in spec.get('branches',[])]
            if any(t not in [p['name'] for p in phases] for t in targets):
                raise ValueError('unknown phase branch')
    if not 1 <= config.get('max_events', 512) <= 4096:
        raise ValueError('bounded event limit required')
    for image in list(config['images'].values()) + list(config['wrapper_images'].values()):
        digest = image['sha256']
        if len(digest) != 64 or any(c not in '0123456789abcdef' for c in digest):
            raise ValueError('exact lowercase SHA-256 required')
    validate_route(config)


class Observer:
    def __init__(self, config, output, seconds):
        self.config, self.output, self.seconds = config, output, seconds
        self.pid = config['pid']
        self.threads, self.stopped, self.current, self.pending_signals = set(), set(), {}, {}
        self.phase = -1
        self.sites = []
        self.deadline = time.monotonic() + seconds
        self.record = dict(config=config, source_sha256=sha256(__file__),
                           authentication_source_sha256=sha256(Path(__file__).with_name('observe_parent_unload.py')),
                           signal_route_source_sha256=sha256(Path(__file__).with_name('parent_signal_route.py')),
                           started_monotonic_ns=time.monotonic_ns(), events=[], intervals=[],
                           outcome='authenticating', original_result_claim=False,
                           child_delivery='UNKNOWN', original_waiter='UNKNOWN', domain_membership='UNKNOWN')
        self.execs = 0
        self.syscalls = 0
        self.child_auth = None
        self.release_fd = None
        self.pending_sends = {}
        self.route = SignalRoute(config['signal_route'], self.memory, self.emit) if config.get('signal_route') else None
        self.unload_armed = False

    def emit(self, kind, **fields):
        self.record['events'].append(dict(kind=kind, monotonic_ns=time.monotonic_ns(), unix_ns=time.time_ns(), **fields))

    def flush(self):
        save(self.output/'observation.json', self.record)

    def publish_marker(self, name):
        # Persist every buffered event before the controller can release a target.
        # Intermediate nested events need no separate filesystem replacement.
        self.flush()
        (self.output/name).touch()

    def memory(self, address, size):
        with open('/proc/%d/mem' % self.pid, 'rb', buffering=0) as stream:
            result = os.pread(stream.fileno(), size, address)
        return result

    def check(self):
        return identity(self.pid, self.config['start_ticks'])

    def resolve(self, spec, pid=None, ticks=None, images=None):
        """Find a live address from pinned VM/file offset, then use r2 full authentication."""
        pid = pid or self.pid
        ticks = ticks or self.config['start_ticks']
        images = images or self.config['images']
        if spec.get('address') is not None:
            return dict(spec)
        image = images[spec['image']]
        for line in Path('/proc', str(pid), 'maps').read_text().splitlines():
            row = line.split(maxsplit=5)
            if len(row) != 6 or 'x' not in row[1] or not row[5].endswith(image['suffix']):
                continue
            aliases = [Path('/proc', str(pid), 'map_files', row[0]), Path('/proc', str(pid), 'root', row[5].lstrip('/'))]
            aliases += list(map(Path, image.get('aliases', [])))
            for alias in aliases:
                try:
                    with alias.open('rb') as stream:
                        offset = image_offset(stream, number(spec['vm_address']))
                    low, high = [int(a,16) for a in row[0].split('-')]
                    address = low + offset - int(row[2],16)
                    if low <= address and address+16 <= high:
                        return dict(spec, address=address)
                except OSError:
                    continue
        raise LookupError('target executable site not mapped yet: '+spec['name'])

    def authentic(self, spec):
        auth = authenticate(self.pid, self.config['start_ticks'], self.resolve(spec), self.config['images'], self.memory)
        auth.update(image=spec['image'], slide=auth['address']-auth['vm_address'])
        slides = self.record.setdefault('authenticated_images', {})
        previous = slides.get(spec['image'])
        if previous and previous['slide'] != auth['slide']:
            raise ValueError('authenticated image slide changed')
        slides[spec['image']] = dict(sha256=auth['image_sha256'], slide=auth['slide'], authentication=auth)
        return auth

    def census(self, reason, require_stopped=False):
        """Independent /proc enumeration, never inferred from clone messages."""
        self.check()
        rows = []
        for path in sorted(Path('/proc', str(self.pid), 'task').iterdir(), key=lambda p:int(p.name)):
            raw = (path/'stat').read_text()
            status = (path/'status').read_text().splitlines()
            rows.append(dict(tid=int(path.name), start_ticks=raw[raw.rindex(')')+2:].split()[19],
                tracer_pid=next(int(l.split()[1]) for l in status if l.startswith('TracerPid:')),
                tgid=next(int(l.split()[1]) for l in status if l.startswith('Tgid:'))))
        live = {r['tid'] for r in rows}
        exact = live == self.threads == set(self.current)
        if require_stopped:
            exact = exact and live == self.stopped
        exact = exact and all(r['tgid'] == self.pid and r['tracer_pid'] == os.getpid() for r in rows)
        self.emit('task-census', reason=reason, tasks=rows, tracked=sorted(self.threads),
                  covered=sorted(self.current), stopped=sorted(self.stopped), exact=exact)
        if not exact:
            self.record['coverage_invalid'] = True
            raise ValueError('independent task census lacks complete hardware coverage')
        return rows

    def close_interval(self, tid, reason):
        interval = self.current.pop(tid, None)
        if interval:
            interval.update(end_monotonic_ns=time.monotonic_ns(), end_reason=reason)

    def program(self, tid, auths):
        # Refuse an existing debugger's DR state. Reprogram only our stopped threads.
        if tid not in self.stopped:
            raise ValueError('hardware programming requires stopped thread')
        ptrace(POKEUSER, tid, DR_BASE+7*8, 0)
        for index in range(4):
            ptrace(POKEUSER, tid, DR_BASE+index*8, auths[index]['address'] if index < len(auths) else 0)
        ptrace(POKEUSER, tid, DR_BASE+6*8, 0)
        control = sum(1 << (index*2) for index in range(len(auths)))
        ptrace(POKEUSER, tid, DR_BASE+7*8, control)
        if ptrace(PEEKUSER, tid, DR_BASE+7*8) != control:
            raise ValueError('hardware DR7 readback mismatch')
        for index, auth in enumerate(auths):
            if ptrace(PEEKUSER, tid, DR_BASE+index*8) != auth['address']:
                raise ValueError('hardware DR address readback mismatch')
        if auths:
            interval = dict(tid=tid, phase=self.phase, phase_name=self.config['phases'][self.phase]['name'],
                            sites=[s['name'] for s in self.sites], hardware_slots=len(auths),
                            armed_monotonic_ns=time.monotonic_ns(), end_monotonic_ns=None,
                            debug_register_readbacks={str(i): ptrace(PEEKUSER,tid,DR_BASE+i*8) for i in (0,1,2,3,6,7)})
            self.record['intervals'].append(interval)
            self.current[tid] = interval

    def wait(self, deadline):
        while time.monotonic() < deadline:
            for tid in list(self.threads):
                try:
                    got, status = os.waitpid(tid, os.WNOHANG | WALL)
                except ChildProcessError:
                    continue
                if got:
                    if os.WIFSTOPPED(status):
                        self.stopped.add(tid)
                    return tid, status
            time.sleep(.002)
        raise TimeoutError('observer bound')

    def resume(self, tid, signo=0):
        request = SYSCALL if self.phase < 0 else CONT
        ptrace(request, tid, data=signo)
        self.stopped.discard(tid)
        self.pending_signals.pop(tid, None)

    def consume_event(self, tid, status, held=False):
        """Retain a dying TID until its actual terminal wait is collected."""
        try:
            self.event(tid, status, held)
        except ProcessLookupError:
            # A queued clone/signal stop can lose its task before inspection.
            # ESRCH is not an exit status, including for a dying group leader.
            self.stopped.discard(tid)
            self.emit('stop-lost-to-exit', tid=tid, raw_status=status,
                      terminal_status='UNKNOWN until terminal waitpid')

    def stop_all(self):
        # One absolute budget for the entire rendezvous, including clone/signal stops.
        stop_deadline = time.monotonic()+3
        stop_events = 0
        for tid in self.threads - self.stopped:
            try:
                ptrace(INTERRUPT, tid)
            except OSError as error:
                if error.errno != errno.ESRCH:
                    raise
        while self.threads - self.stopped:
            if stop_events >= self.config.get('max_events',512):
                raise TimeoutError('all-thread stop event bound')
            tid, status = self.wait(stop_deadline)
            stop_events += 1
            self.consume_event(tid, status, held=True)

    def advance(self, target=None):
        self.stop_all()
        for tid in self.threads:
            self.close_interval(tid, 'phase change while all threads stopped')
        self.phase = self.phase + 1 if target is None else next(i for i,p in enumerate(self.config['phases']) if p['name'] == target)
        if self.phase >= len(self.config['phases']):
            raise ValueError('phase transition past configured end')
        self.sites = self.config['phases'][self.phase]['sites']
        auths = [self.authentic(spec) for spec in self.sites]
        for tid in self.threads:
            self.program(tid, auths)
        self.census('phase-arm', require_stopped=True)
        self.emit('phase-armed', phase=self.phase, name=self.config['phases'][self.phase]['name'],
                  authentication=auths, threads=sorted(self.threads),
                  callback_send_coverage='ONLY sites listed in per-thread intervals; no continuity across phases')
        self.publish_marker('startup-armed' if self.phase == 0 else 'phase-%d-armed' % self.phase)
        self.child_check()
        for tid in list(self.stopped):
            self.resume(tid, self.pending_signals.get(tid,0))

    def child_check(self, refresh=False):
        path = self.config.get('child_config')
        if path and (self.child_auth is None or refresh) and Path(path).exists():
            child = json.loads(Path(path).read_text())
            if self.child_auth and child != self.child_auth['config']:
                raise ValueError('child configuration changed after authentication')
            state = identity(child['pid'], child['start_ticks'])
            if state['ppid'] != self.pid or not state['namespace_pids'] or state['namespace_pids'][-1] != child['darwin_pid']:
                raise ValueError('child PPid/NSpid association mismatch')
            if not child['association_evidence']:
                raise ValueError('child job association evidence required')
            spec = self.resolve(child['site'], child['pid'], child['start_ticks'], child['images'])
            with open('/proc/%d/mem' % child['pid'], 'rb', buffering=0) as stream:
                auth = authenticate(child['pid'], child['start_ticks'], spec, child['images'],
                                    lambda address,size:os.pread(stream.fileno(),size,address))
            self.child_auth = dict(config=child, authentication=auth)
            self.record['child_authentication'] = self.child_auth
            self.emit('child-authenticated', **self.child_auth)
        if self.phase >= 0 and self.config['phases'][self.phase].get('unload') and self.child_auth and not self.unload_armed:
            if self.route and not self.route.ready:
                raise ValueError('unload phase reached without source/queue/dispatch_main proof')
            self.stop_all()
            # Refresh exact child identity/backing, parent sites and derived topology
            # while every currently live thread is stopped, before publishing release.
            self.unload_armed = True  # recursion guard; failure never publishes a marker
            self.child_check(refresh=True)
            [self.authentic(s) for s in self.sites]
            if self.route:
                slide = self.record['authenticated_images'][self.config['signal_route']['parent_image']]['slide']
                self.route.capture('recheck', {}, self.pid, slide)
            self.census('before-unload', require_stopped=True)
            self.emit('unload-ready', phase=self.phase, child_authentication=self.child_auth)
            self.publish_marker('unload-armed')
            for tid in list(self.stopped):
                self.resume(tid, self.pending_signals.get(tid,0))

    def event(self, tid, status, held=False):
        if os.WIFEXITED(status) or os.WIFSIGNALED(status):
            self.close_interval(tid, 'terminal ptrace wait event')
            self.threads.remove(tid)
            self.stopped.discard(tid)
            self.emit('terminal', tid=tid, raw_status=status,
                      exit_code=os.WEXITSTATUS(status) if os.WIFEXITED(status) else None,
                      signal=os.WTERMSIG(status) if os.WIFSIGNALED(status) else None,
                      original_waiter='UNKNOWN; this is tracer wait only')
            if tid == self.pid:
                self.record['outcome'] = 'parent-exited'
            return
        signo, event = os.WSTOPSIG(status), status >> 16
        if event == 3:  # Kernel clone event, no inserted instruction.
            value = ctypes.c_ulonglong()
            ptrace(GETEVENTMSG, tid, data=ctypes.addressof(value))
            new_tid = int(value.value)
            self.threads.add(new_tid)
            self.emit('clone', tid=tid, new_tid=new_tid)
        elif event == 4:
            self.check()
            self.execs += 1
            if self.release_fd is not None:
                os.close(self.release_fd)
                self.release_fd = None
            self.emit('exec', tid=tid, same_pid=True, executable_sha256=sha256('/proc/%d/exe' % self.pid))
            if self.phase >= 0:
                raise ValueError('unexpected exec after target hardware coverage')
        elif event == 128 and signo != signal.SIGTRAP:
            self.emit('group-stop', tid=tid, signal=signo)
            if held:
                raise ValueError('group stop during hardware phase transition; preserve stopped state')
            ptrace(LISTEN,tid)
            self.stopped.discard(tid)
            return
        elif event == 128:
            status_text = Path('/proc',str(tid),'status').read_text()
            tgid = next(int(l.split()[1]) for l in status_text.splitlines() if l.startswith('Tgid:'))
            if tgid != self.pid:
                raise ValueError('clone is not a thread of authenticated parent')
            if self.phase >= 0 and tid not in self.current:
                self.emit('thread-initial-stop',tid=tid,tgid=tgid)
                self.program(tid, [self.authentic(s) for s in self.sites])
        elif signo == (signal.SIGTRAP | 0x80):
            self.syscalls += 1
            regs = registers(tid)
            # Mapping syscall EXIT only. On x86 syscall entry RAX is -ENOSYS.
            if self.phase < 0 and self.execs and regs['orig_rax'] in (9,10,329) and regs['rax'] != (1<<64)-errno.ENOSYS:
                try:
                    [self.resolve(s) for s in self.config['phases'][0]['sites']]
                except LookupError:
                    pass
                else:
                    if regs['rax'] >= (1<<64)-4095:
                        raise ValueError('target mapping discovered at failed syscall')
                    self.emit('mapping-rendezvous', tid=tid, registers=regs,
                              kernel_stop='successful mmap/mprotect/pkey_mprotect syscall exit before user resume')
                    self.advance()
                    return
        elif event == 0:
            info, regs = siginfo(tid), registers(tid)
            if signo == signal.SIGTRAP and info['code'] == 4:
                index = next((i for i,s in enumerate(self.sites) if self.authentic(s)['address'] == regs['rip']),None)
                if index is None:
                    raise ValueError('hardware stop outside configured sites')
                spec = self.sites[index]
                auth = self.authentic(spec)
                reads = {}
                try:
                    for field in spec.get('reads', []):
                        address = (number(field['vm_address']) + auth['address']-auth['vm_address'] if 'vm_address' in field
                                   else regs[field['register']] + number(field.get('offset',0)))
                        reads[field['name']] = dict(address=address, size=field['size'])
                        raw = self.memory(address,field['size'])
                        reads[field['name']].update(raw_hex=raw.hex(), unsigned=int.from_bytes(raw,'little'),
                                                   signed=int.from_bytes(raw,'little',signed=True))
                        if len(raw) != field['size']:
                            raise ValueError('short memory read')
                        if 'expect_vm' in field and int.from_bytes(raw,'little') != number(field['expect_vm']) + auth['address']-auth['vm_address']:
                            raise ValueError('captured return PC does not match qualified activation return')
                except Exception as error:
                    self.emit('hardware', tid=tid, phase=self.phase, name=spec['name'], registers=regs,
                              reads=reads, site=auth, held_during_transition=held, error=repr(error))
                    raise
                self.emit('hardware', tid=tid, phase=self.phase, name=spec['name'], registers=regs,
                          reads=reads, site=auth, held_during_transition=held)
                if self.route and spec.get('route_role'):
                    slide = self.record['authenticated_images'][self.config['signal_route']['parent_image']]['slide']
                    route_row = self.route.capture(spec['route_role'], regs, tid, slide)
                    if route_row['classification'] == 'selected-callback' and not self.config.get('qualification_only'):
                        self.record['outcome'] = 'callback-detach'
                        raise InterruptedError('proved callback entry; bounded route observation complete')
                role = spec.get('role')
                send = self.config.get('send', {})
                if role == 'send':
                    operation = send['operation']
                    target = ctypes.c_int32(regs[send['target_register']] & 0xffffffff).value
                    extra = {}
                    if operation == 'service_proc_terminate':
                        field_address = regs[send['target_register']] + number(send['target_offset'])
                        target = int.from_bytes(self.memory(field_address,4),'little',signed=True)
                        extra = dict(target_field_address=field_address,
                                     output_address=regs[send['signal_output_register']],
                                     public_proc_terminate_entry='UNKNOWN; service wrapper only')
                    selected_pid = self.child_auth['config']['darwin_pid'] if self.child_auth else None
                    entry = dict(call_id=len(self.record['events']),tid=tid,rsp=regs['rsp'],target=target,
                                 selected=target == selected_pid if selected_pid else 'UNKNOWN; child not authenticated',
                                 operation=operation, signal=ctypes.c_int32(regs[send.get('signal_register','rsi')]).value
                                 if operation == 'kill' else 'UNKNOWN until paired output read', **extra)
                    self.pending_sends.setdefault(tid,[]).append(entry)
                    self.emit('send',**entry)
                elif role == 'return':
                    stack = self.pending_sends.get(tid,[])
                    if stack and stack[-1]['rsp'] == regs['rsp']:
                        entry = stack.pop()
                        result = ctypes.c_int32(regs[send['return_register']] & 0xffffffff).value
                        value = dict(entry, result_signed32=result, errno='UNKNOWN; not read')
                        if entry['operation'] == 'service_proc_terminate':
                            value['signal'] = int.from_bytes(self.memory(entry['output_address'],4),'little',signed=True)
                            value['output_meaning'] = 'raw int32; selected-signal validity depends on return contract'
                        self.emit('return',**value)
                    else:
                        self.emit('unpaired-return',tid=tid,rsp=regs['rsp'])

                if spec.get('advance') and not held:
                    target = spec.get('next_phase')
                    for branch in spec.get('branches', []):
                        if reads[branch['read']]['unsigned'] == number(branch['equals']):
                            target = branch['phase']
                            break
                    self.advance(target)
                    return
            else:
                self.emit('signal', tid=tid, signal=signo, siginfo=info, registers=regs)
                self.pending_signals[tid] = signo
                if self.route and signo == signal.SIGTERM:
                    self.census('SIGTERM')
                if signo in (signal.SIGSEGV,signal.SIGBUS,signal.SIGILL):
                    self.record['outcome'] = 'fault-detach'
                    if not held:
                        raise InterruptedError('real target fault; detach preserving pending signal')
        else:
            raise ValueError('unexpected kernel stop')
        if not held and tid in self.threads:
            self.resume(tid,self.pending_signals.get(tid,0))

    def run(self):
        try:
            state = self.check()
            if state['state'] == 'Z' or len(list(Path('/proc',str(self.pid),'task').iterdir())) != 1:
                raise ValueError('single-thread live source-owned wrapper required')
            gate = Path(self.config['gate'])
            if not stat.S_ISFIFO(gate.stat().st_mode):
                raise ValueError('existing source-owned FIFO required')
            ptrace(SEIZE,self.pid,data=OPTIONS)
            self.threads.add(self.pid)
            ptrace(INTERRUPT,self.pid)
            tid,status = self.wait(time.monotonic()+3)
            if status >> 16 != 128 or os.WSTOPSIG(status) != signal.SIGTRAP:
                raise ValueError('wrapper must be blocked at normal FIFO rendezvous, not group stopped')
            self.check()
            spec = self.config['wrapper_site']
            if self.config.get('wrapper_ready'):
                ready_path = Path(self.config['wrapper_ready'])
                ready = json.loads(ready_path.read_text())
                if ready['exec_argv'] != self.config['exec_argv'] or ready['task4_result'] or not ready['task4_port']:
                    raise ValueError('wrapper ready argv/Task4 evidence mismatch')
                if not state['namespace_pids'] or state['namespace_pids'][-1] != ready['darwin_pid']:
                    raise ValueError('wrapper ready namespace PID mismatch')
                self.record['wrapper_ready'] = dict(value=ready,sha256=sha256(ready_path))
            self.record['wrapper_authentication'] = authenticate(self.pid,self.config['start_ticks'],spec,
                                                               self.config['wrapper_images'],self.memory)
            if any(ptrace(PEEKUSER,self.pid,DR_BASE+i*8) for i in (0,1,2,3,7)):
                raise ValueError('preexisting hardware debugger state')
            self.emit('wrapper-authenticated', identity=state, exec_argv=self.config['exec_argv'],
                      association_evidence=self.config['association_evidence'])
            self.flush()
            self.resume(self.pid)
            # Opening/writing only the authored FIFO releases the owned wrapper.
            self.release_fd = os.open(gate,os.O_RDWR|os.O_NONBLOCK)
            if os.fstat(self.release_fd).st_ino != gate.stat().st_ino:
                raise ValueError('FIFO changed at release')
            os.write(self.release_fd,b'XSIM_STARTUP_RELEASE\n')
            self.emit('wrapper-released')
            self.record['outcome'] = 'observing'
            while self.threads:
                self.child_check()
                if len(self.record['events']) >= self.config.get('max_events',512):
                    self.record['outcome'] = 'event-bound-detach'
                    break
                try:
                    tid,status = self.wait(min(self.deadline,time.monotonic()+.05))
                except TimeoutError:
                    if time.monotonic() >= self.deadline:
                        self.record['outcome'] = 'bounded-detach' if self.phase >= 0 else 'startup-not-reached'
                        break
                    continue
                self.consume_event(tid,status)
        except InterruptedError:
            pass
        except Exception as error:
            self.record.update(outcome='observer-error', error=repr(error))
        finally:
            try:
                self.stop_all()
            except Exception as error:
                self.record['stop_all_error'] = repr(error)
            for tid in sorted(self.stopped, key=lambda t: t == self.pid):
                try:
                    self.close_interval(tid,'detach')
                    self.program(tid,[])
                    ptrace(DETACH,tid,data=self.pending_signals.get(tid,0))
                    self.emit('detached',tid=tid,preserved_signal=self.pending_signals.get(tid,0))
                    self.threads.discard(tid)
                    self.stopped.discard(tid)
                except OSError as error:
                    if error.errno == errno.ESRCH and not Path('/proc',str(tid)).exists():
                        self.emit('vanished-during-detach',tid=tid,terminal_status='UNKNOWN')
                        self.threads.discard(tid)
                        self.stopped.discard(tid)
                    else:
                        self.record.setdefault('detach_errors',[]).append(dict(tid=tid,error=repr(error)))
            if self.release_fd is not None:
                os.close(self.release_fd)
                self.release_fd = None
            self.record['outstanding_sends'] = list(self.pending_sends.values())
            if self.route:
                self.record['signal_route'] = self.route.summary()
                self.record['absence_claim_valid'] = False  # owner must assess intervals, gaps and census receipts
            self.record.update(finished_monotonic_ns=time.monotonic_ns(), kernel_exec_events=self.execs,
                               pre_mapping_syscall_stops=self.syscalls, remaining_traced_tids=sorted(self.threads))
            self.flush()
        return int(self.record['outcome'] in ('observer-error','startup-not-reached') or
                   bool(self.record.get('detach_errors')) or bool(self.record.get('stop_all_error')) or bool(self.threads))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--config',required=True)
    parser.add_argument('--output',required=True)
    parser.add_argument('--seconds',type=float,default=60)
    args = parser.parse_args()
    if not 0 < args.seconds <= 600:
        parser.error('seconds must be positive and <=600')
    config = json.loads(Path(args.config).read_text())
    validate(config)
    output = Path(args.output).resolve()
    output.mkdir(parents=True,exist_ok=False)
    (output/'config.json').write_bytes(Path(args.config).read_bytes())
    started = time.monotonic()
    observer = Observer(config,output,args.seconds)
    code = observer.run()
    save(output/'driver.json',dict(command=sys.argv, exit_code=code, elapsed_seconds=time.monotonic()-started,
                                  source_sha256=sha256(__file__), runtime_image_sha256=config.get('runtime_image_sha256','UNKNOWN'),
                                  provider_snapshot_sha256=config.get('provider_snapshot_sha256','UNKNOWN')))
    return code


if __name__ == '__main__':
    sys.exit(main())
