"""Bounded, read-only x86-64 GDB hardware observer for parent unload.

Run with --config FILE --gdb PINNED_WRAPPER --gdb-sha256 SHA --output NEW_DIR.
The same file is sourced inside GDB. No inferior calls, memory writes, signal
controls, provider installation, or software breakpoints are used. A send pair
is a caller's instruction immediately before call and immediately after call;
its signed 32-bit arguments/result follow the explicitly configured ABI. The
service proc_terminate wrapper additionally reads its PID field and int* output.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import signal
import struct
import subprocess
import sys
import time

PARENT_SHA = '8ec3fd5577d59c4b44a0b18c3b60790ea5834ec99a8751254eb94f8e4b7a34c3'
CALLBACK_VM = 0x100028b8d
REGISTERS = ('rax', 'rbx', 'rcx', 'rdx', 'rsi', 'rdi', 'rbp', 'rsp',
             'r8', 'r9', 'r10', 'r11', 'r12', 'r13', 'r14', 'r15', 'rip', 'eflags')


def number(value):
    return int(value, 0) if isinstance(value, str) else int(value)


def sha256(path):
    with open(path, 'rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def save(path, value):
    path = Path(path)
    temporary = path.with_suffix(path.suffix + '.tmp')
    temporary.write_text(json.dumps(value, indent=2) + '\n')
    temporary.replace(path)


def identity(pid, start_ticks):
    raw = Path('/proc', str(pid), 'stat').read_text()
    fields = raw[raw.rindex(')') + 2:].split()
    if fields[19] != str(start_ticks):
        raise ValueError('PID/start ticks mismatch')
    status = Path('/proc', str(pid), 'status').read_text()
    namespace_pids = next((list(map(int, l.split()[1:])) for l in status.splitlines()
                           if l.startswith('NSpid:')), [])
    return dict(pid=pid, start_ticks=fields[19], state=fields[0], ppid=int(fields[1]),
                namespace_pids=namespace_pids,
                terminal_raw=int(fields[49]) if fields[0] == 'Z' and len(fields) > 49 else None)


def image_offset(stream, vm):
    """Translate an ELF64 or original x86_64 Mach-O VM address to file offset."""
    stream.seek(0)
    head = stream.read(64)
    if head[:4] == b'\x7fELF':
        if head[4:6] != b'\x02\x01' or struct.unpack_from('<H', head, 18)[0] != 62:
            raise ValueError('only x86-64 little-endian ELF supported')
        offset = struct.unpack_from('<Q', head, 32)[0]
        size, count = struct.unpack_from('<HH', head, 54)
        for i in range(count):
            stream.seek(offset + i * size)
            kind, _, fileoff, address, _, filesz = struct.unpack('<IIQQQQ', stream.read(40))
            if kind == 1 and address <= vm and vm + 16 <= address + filesz:
                return fileoff + vm - address
        raise ValueError('VM site absent from ELF file-backed segments')
    base = 0
    if head[:4] == b'\xca\xfe\xba\xbe':
        count = struct.unpack_from('>I', head, 4)[0]
        for i in range(min(count, 64)):
            stream.seek(8 + i * 20)
            cpu, _, offset, _, _ = struct.unpack('>IIIII', stream.read(20))
            if cpu == 0x01000007:
                base = offset
                break
        else:
            raise ValueError('no x86-64 Mach-O slice')
    stream.seek(base)
    head = stream.read(32)
    if head[:4] != b'\xcf\xfa\xed\xfe' or struct.unpack_from('<I', head, 4)[0] != 0x01000007:
        raise ValueError('only x86-64 Mach-O64 or ELF64 supported')
    cursor = base + 32
    for _ in range(min(struct.unpack_from('<I', head, 16)[0], 4096)):
        stream.seek(cursor)
        cmd, size = struct.unpack('<II', stream.read(8))
        if size < 8:
            raise ValueError('invalid Mach-O command size')
        if cmd == 0x19:
            stream.seek(cursor + 24)
            address, _, fileoff, filesz = struct.unpack('<QQQQ', stream.read(32))
            if address <= vm and vm + 16 <= address + filesz:
                return base + fileoff + vm - address
        cursor += size
    raise ValueError('VM site absent from Mach-O file-backed segments')


def authenticate(pid, start_ticks, spec, images, read_memory):
    before = identity(pid, start_ticks)
    address, vm = number(spec['address']), number(spec['vm_address'])
    image = images[spec['image']]
    rows = [line.split(maxsplit=5) for line in Path('/proc', str(pid), 'maps').read_text().splitlines()]
    row = next((r for r in rows if len(r) == 6 and 'x' in r[1] and
                r[5].endswith(image['suffix']) and
                int(r[0].split('-')[0], 16) <= address and
                address + 16 <= int(r[0].split('-')[1], 16)), None)
    if row is None:
        raise ValueError('no matching executable mapping')
    map_file = Path('/proc', str(pid), 'map_files', row[0])
    aliases = [map_file, Path('/proc', str(pid), 'root', row[5].lstrip('/'))]
    aliases += list(map(Path, image.get('aliases', [])))
    errors = []
    for path in aliases:
        try:
            with path.open('rb') as stream:
                stat = os.fstat(stream.fileno())
                device = (os.major(stat.st_dev), os.minor(stat.st_dev))
                map_device = tuple(int(s, 16) for s in row[3].split(':'))
                if device != map_device:
                    # Btrfs subvolume fstat device may differ from maps. Require
                    # the open descriptor's mount ID, not a guessed path alias.
                    info = Path('/proc/self/fdinfo', str(stream.fileno())).read_text()
                    mount_id = next(l.split()[1] for l in info.splitlines() if l.startswith('mnt_id:'))
                    # A map_files/root descriptor can belong to the target's
                    # mount namespace. Resolve its exact mount ID there too.
                    mounts = [l.split() for namespace in ('self', str(pid))
                              for l in Path('/proc', namespace, 'mountinfo').read_text().splitlines()
                              if l.split()[0] == mount_id]
                    if not mounts or len({m[2] for m in mounts}) != 1:
                        raise ValueError('backing descriptor mount absent or inconsistent across namespaces')
                    mount = mounts[0]
                    device = tuple(map(int, mount[2].split(':')))
                if device != map_device or stat.st_ino != int(row[4]):
                    raise ValueError('mapped backing device/inode mismatch')
                digest = hashlib.file_digest(stream, 'sha256').hexdigest()
                if digest != image['sha256']:
                    raise ValueError('image SHA-256 mismatch')
                offset = int(row[2], 16) + address - int(row[0].split('-')[0], 16)
                if image_offset(stream, vm) != offset:
                    raise ValueError('runtime address does not map to configured VM site')
                stream.seek(offset)
                expected = stream.read(16)
            observed = bytes(read_memory(address, 16))
            if len(expected) != 16 or observed != expected:
                raise ValueError('live instruction bytes mismatch')
            identity(pid, start_ticks)
            return dict(identity=before, mapping=' '.join(row), image_sha256=digest,
                        address=address, vm_address=vm, file_offset=offset,
                        instruction_bytes=observed.hex(), backing_path=str(path),
                        map_files_verified=path == map_file, rejected_aliases=errors)
        except (OSError, ValueError, StopIteration) as error:
            errors.append(dict(path=str(path), error=str(error)))
    raise ValueError('image authentication failed: ' + repr(errors))


def validate(config):
    if not isinstance(config['pid'], int) or config['pid'] <= 0:
        raise ValueError('positive Linux PID required')
    int(config['start_ticks'])
    if not 1 <= config.get('max_events', 128) <= 4096:
        raise ValueError('max_events must be 1..4096')
    callback = config['callback']
    if not config.get('qualification_only', False):
        if config['images'][callback['image']]['sha256'] != PARENT_SHA or number(callback['vm_address']) != CALLBACK_VM:
            raise ValueError('original parent callback image/VM pin mismatch')
    send = config.get('send')
    if send:
        operation = send.get('operation', 'kill')
        if operation not in ('kill', 'service_proc_terminate'):
            raise ValueError('unsupported operation semantics')
        names = ['target_register', 'return_register']
        names += ['signal_register'] if operation == 'kill' else ['signal_output_register']
        for name in names:
            if send[name] not in REGISTERS:
                raise ValueError('unsupported register')
        if operation == 'service_proc_terminate' and not 0 <= number(send['target_offset']) <= 4096:
            raise ValueError('service PID field offset out of range')
        if not send.get('semantics') or send.get('stack_delta', 0) != 0:
            raise ValueError('explicit callsite semantics and unchanged caller RSP required')
        addresses = [number(s['address']) for s in (callback, send['entry'], send['return'])]
        if len(set(addresses)) != 3:
            raise ValueError('callback and send/return sites must differ')
    if config['child']['darwin_pid'] <= 0:
        raise ValueError('selected child requires a positive target PID')
    for value in config['images'].values():
        if len(value['sha256']) != 64 or any(c not in '0123456789abcdef' for c in value['sha256']):
            raise ValueError('exact lowercase SHA-256 required')


def observe():
    import gdb
    config = json.loads(Path(os.environ['XSIM_PARENT_UNLOAD_CONFIG']).read_text())
    validate(config)
    inferior = gdb.selected_inferior()
    output = Path(os.environ['XSIM_PARENT_UNLOAD_OUTPUT'])
    record = dict(config=config, observer_sha256=sha256(__file__), started_unix=time.time(),
                  started_monotonic_ns=time.monotonic_ns(), events=[], coverage={
                      'callback': 'UNKNOWN until hit', 'selected_send': 'UNKNOWN until hit',
                      'selected_return': 'UNKNOWN until paired', 'parent_exit': 'UNKNOWN',
                      'setup_guard_and_source': 'UNKNOWN', 'runtime_domain_membership': 'UNKNOWN',
                      'child_delivery_and_waiter': 'UNKNOWN'}, pending=[], outcome='authenticating')
    breakpoints, pending = [], {}
    event = None
    exited = None
    hardware_stop = False
    def flush():
        record['pending'] = list(pending.values())
        save(output / 'observation.json', record)
    def append(kind, **values):
        row = dict(kind=kind, unix_time=time.time(), monotonic_ns=time.monotonic_ns(), **values)
        record['events'].append(row)
        flush()
        return row
    def regs():
        return {r: int(gdb.parse_and_eval('$' + r)) & ((1 << 64) - 1) for r in REGISTERS}
    def signed32(value):
        value &= 0xffffffff
        return value - (1 << 32) if value & (1 << 31) else value
    def memory(address, size):
        return bytes(inferior.read_memory(address, size))
    def check_target():
        if inferior.pid != config['pid']:
            raise ValueError('attached Linux PID mismatch')
        identity(config['pid'], config['start_ticks'])
    class Site(gdb.Breakpoint):
        def __init__(self, kind, spec):
            self.kind, self.spec = kind, spec
            self.auth = authenticate(config['pid'], config['start_ticks'], spec, config['images'], memory)
            super().__init__('*%#x' % number(spec['address']), type=gdb.BP_HARDWARE_BREAKPOINT, internal=True)
        def stop(self):
            nonlocal hardware_stop
            hardware_stop = True
            try:
                check_target()
                if memory(self.auth['address'], 16).hex() != self.auth['instruction_bytes']:
                    raise ValueError('site changed after arming')
                thread = tuple(gdb.selected_thread().ptid)
                registers = regs()
                values = dict(thread=list(thread), registers=registers, site=self.auth)
                if self.kind == 'callback':
                    record['coverage']['callback'] = 'observed'
                    append('callback', **values)
                elif self.kind == 'send':
                    send = config['send']
                    operation = send.get('operation', 'kill')
                    extra = dict(operation=operation)
                    if operation == 'kill':
                        target, signo = (signed32(registers[send[r]]) for r in ('target_register', 'signal_register'))
                    else:
                        service = registers[send['target_register']]
                        field_address = service + number(send['target_offset'])
                        target = struct.unpack('<i', memory(field_address, 4))[0]
                        signo = 'UNKNOWN until output read at paired return'
                        extra.update(service_address=service, target_field_address=field_address,
                                     signal_output_address=registers[send['signal_output_register']],
                                     public_proc_terminate_entry='UNKNOWN; observing service wrapper call')
                    selected = target == config['child']['darwin_pid']
                    # Every call is retained so an unrelated return cannot be
                    # mistaken for the selected child's result on this thread.
                    row = append('send', target=target, signal=signo, selected=selected,
                                 call_id=len(record['events']), **extra, **values)
                    pending.setdefault(thread, []).append(row)
                    if selected:
                        record['coverage']['selected_send'] = 'observed'
                else:
                    stack = pending.get(thread, [])
                    if stack and stack[-1]['registers']['rsp'] == registers['rsp']:
                        entry = stack.pop()
                        result = signed32(registers[config['send']['return_register']])
                        signo = entry['signal']
                        extra = dict(operation=entry['operation'])
                        if entry['operation'] == 'service_proc_terminate':
                            output_address = entry['signal_output_address']
                            signo = struct.unpack('<i', memory(output_address, 4))[0]
                            extra.update(signal_output_address=output_address,
                                         output_interpretation='raw int32; selected-signal validity depends on return contract')
                        append('return', call_id=entry['call_id'], target=entry['target'],
                               signal=signo, selected=entry['selected'], result_signed32=result,
                               errno='UNKNOWN; not read', **extra, **values)
                        if entry['selected']:
                            record['coverage']['selected_return'] = 'observed'
                    else:
                        append('unpaired_return', reason='no same-thread same-RSP entry', **values)
                return True
            except Exception as error:
                record.update(outcome='observer-error', observer_error=repr(error))
                return True
    def stopped(value):
        nonlocal event
        event = value
    def on_exit(value):
        nonlocal exited
        exited = dict(exit_code=getattr(value, 'exit_code', None),
                      unix_time=time.time(), monotonic_ns=time.monotonic_ns(),
                      terminal_signal='UNKNOWN unless passive terminal status available')
    try:
        check_target()
        if gdb.breakpoints():
            raise ValueError('observer requires a fresh debugger with no preexisting breakpoints')
        if gdb.parameter('non-stop') or any(not thread.is_stopped() for thread in inferior.threads()):
            raise ValueError('all-stop debugger with every thread stopped required')
        for command in ('set pagination off', 'set confirm off', 'set print thread-events off',
                        'set scheduler-locking off',
                        'handle all nostop noprint pass',
                        'handle SIG35 SIGTERM SIGSEGV SIGBUS SIGILL SIGINT stop print pass',
                        'handle SIGTRAP stop print nopass'):
            gdb.execute(command, to_string=True)
        gdb.events.stop.connect(stopped)
        gdb.events.exited.connect(on_exit)
        child = config['child']
        child_pid, child_ticks = child['pid'], child['start_ticks']
        child_identity = identity(child_pid, child_ticks)
        if not child_identity['namespace_pids'] or child_identity['namespace_pids'][-1] != child['darwin_pid']:
            raise ValueError('child target PID must match authenticated innermost NSpid; other providers unsupported')
        with open('/proc/%d/mem' % child_pid, 'rb', buffering=0) as stream:
            record['child_authentication'] = authenticate(child_pid, child_ticks, child['site'],
                config['images'], lambda address, size: os.pread(stream.fileno(), size, address))
        record['child_pid_namespace_association'] = child.get('association', 'UNKNOWN; supplied Darwin PID only')
        sites = [('callback', config['callback'])]
        if config.get('send'):
            sites += [('send', config['send']['entry']), ('return', config['send']['return'])]
        # Authenticate every site before creating any breakpoint.
        for _, spec in sites:
            authenticate(config['pid'], config['start_ticks'], spec, config['images'], memory)
        for kind, spec in sites:
            breakpoints.append(Site(kind, spec))
        record.update(outcome='armed', breakpoint_types=[int(b.type) for b in breakpoints],
                      thread_count=len(inferior.threads()), armed_monotonic_ns=time.monotonic_ns())
        flush()
        (output / 'armed').touch()
        resume = 'continue'
        while inferior.pid:
            event, hardware_stop = None, False
            try:
                gdb.execute(resume)
            except KeyboardInterrupt:
                if not (output / 'stop.request').exists():
                    raise
            if exited is not None or not inferior.pid:
                record['parent_exit'] = exited
                record['coverage']['parent_exit'] = 'observed GDB exit event'
                record['outcome'] = 'parent-exited'
                break
            if (output / 'stop.request').exists():
                # Driver SIGINT interrupts GDB only. Suppress its debugger-made
                # target SIGINT while detaching; ordinary signals still pass.
                gdb.execute('handle SIGINT nopass', to_string=True)
                if not hardware_stop:
                    try:
                        pending_signal = int(gdb.parse_and_eval('$_siginfo.si_signo'))
                        record['boundary_pending_signal'] = pending_signal
                        if pending_signal == 5:
                            gdb.execute('handle SIGTRAP pass', to_string=True)
                    except gdb.error:
                        record['boundary_pending_signal'] = 'UNKNOWN'
                record['outcome'] = 'bounded-detach'
                break
            if hardware_stop:
                resume = 'continue'
                if record['outcome'] == 'observer-error':
                    break
                if len(record['events']) >= config.get('max_events', 128):
                    record['outcome'] = 'event-bound-detach'
                    break
                continue
            signame = getattr(event, 'stop_signal', None)
            if signame is None:
                signo = int(gdb.parse_and_eval('$_siginfo.si_signo'))
                signame = {2:'SIGINT', 4:'SIGILL', 5:'SIGTRAP', 7:'SIGBUS', 11:'SIGSEGV', 15:'SIGTERM', 35:'SIG35'}.get(signo)
            if signame is None:
                raise RuntimeError('unexpected stop; coverage UNKNOWN')
            append('signal', signal=signame, thread=list(gdb.selected_thread().ptid),
                   registers=regs(), siginfo=gdb.execute('p $_siginfo', to_string=True))
            if signame in ('SIGSEGV', 'SIGBUS', 'SIGILL'):
                record['outcome'] = 'fault-detach'
                break
            if len(record['events']) >= config.get('max_events', 128):
                if signame == 'SIGTRAP':
                    gdb.execute('handle SIGTRAP pass', to_string=True)
                record['outcome'] = 'event-bound-detach'
                break
            resume = 'signal SIGTRAP' if signame == 'SIGTRAP' else 'continue'
    except Exception as error:
        record.update(outcome='observer-error', observer_error=repr(error))
    finally:
        for connection, callback in ((gdb.events.stop, stopped), (gdb.events.exited, on_exit)):
            try:
                connection.disconnect(callback)
            except Exception:
                pass
        for breakpoint in breakpoints:
            if breakpoint.is_valid():
                breakpoint.delete()
        if inferior.pid:
            try:
                record['detach'] = gdb.execute('detach', to_string=True)
            except Exception as error:
                record['detach_error'] = repr(error)
        record['finished_monotonic_ns'] = time.monotonic_ns()
        flush()
        print('XSIM_PARENT_UNLOAD_RESULT ' + str(output / 'observation.json'), flush=True)


def driver(args):
    config_path = Path(args.config).resolve()
    config = json.loads(config_path.read_text())
    validate(config)
    identity(config['pid'], config['start_ticks'])
    if sha256(args.gdb) != args.gdb_sha256:
        raise ValueError('pinned GDB wrapper SHA mismatch')
    output = Path(args.output).resolve()
    output.mkdir(parents=True, exist_ok=False)
    (output / 'config.json').write_bytes(config_path.read_bytes())
    argv = [args.gdb, '-q', '-nx', '-batch', '-p', str(config['pid']), '-x', str(Path(__file__).resolve())]
    env = dict(os.environ, XSIM_PARENT_UNLOAD_CONFIG=str(output / 'config.json'), XSIM_PARENT_UNLOAD_OUTPUT=str(output))
    started = time.monotonic()
    record = dict(command=argv, observer_sha256=sha256(__file__), config_sha256=sha256(config_path),
                  gdb_wrapper_sha256=args.gdb_sha256, seconds=args.seconds, flush_seconds=args.flush_seconds,
                  original_parent_image_sha256=config['images'][config['callback']['image']]['sha256'],
                  runtime_image_sha256=config.get('runtime_image_sha256', 'UNKNOWN'),
                  provider_snapshot_sha256=config.get('provider_snapshot_sha256', 'UNKNOWN'),
                  exit_code=None, bounded_interrupt=False)
    with (output / 'gdb.stdout').open('w') as stdout, (output / 'gdb.stderr').open('w') as stderr:
        debugger = subprocess.Popen(argv, stdout=stdout, stderr=stderr, env=env)
        try:
            debugger.wait(timeout=args.seconds)
        except subprocess.TimeoutExpired:
            record['bounded_interrupt'] = True
            (output / 'stop.request').touch()
            debugger.send_signal(signal.SIGINT)
            try:
                debugger.wait(timeout=args.flush_seconds)
            except subprocess.TimeoutExpired:
                record['flush_timeout'] = True
                debugger.kill()  # Debugger only. Never signal the inferior.
                debugger.wait(timeout=3)
        finally:
            record.update(exit_code=debugger.returncode, elapsed_seconds=time.monotonic() - started)
            try:
                record['passive_final_identity'] = identity(config['pid'], config['start_ticks'])
            except (OSError, ValueError) as error:
                record['passive_final_identity'] = dict(status='UNKNOWN', error=str(error))
            save(output / 'driver.json', record)
    observed = output / 'observation.json'
    if debugger.returncode or record.get('flush_timeout') or not observed.exists():
        return 1
    state = json.loads(observed.read_text())
    return int(state['outcome'] == 'observer-error' or 'detach_error' in state)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--config', required=True)
    parser.add_argument('--output', required=True, help='new directory on DATA')
    parser.add_argument('--gdb', required=True)
    parser.add_argument('--gdb-sha256', required=True)
    parser.add_argument('--seconds', type=float, default=30)
    parser.add_argument('--flush-seconds', type=float, default=8)
    args = parser.parse_args()
    if not 0 < args.seconds <= 600 or not 0 < args.flush_seconds <= 30:
        parser.error('bounds must be positive, observation <=600s and flush <=30s')
    return driver(args)


if __name__ == '__main__':
    try:
        import gdb
    except ImportError:
        sys.exit(main())
    else:
        observe()
