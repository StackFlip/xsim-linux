"""One current SQLite busy operation, hardware breakpoints only, no inferior calls.

Wrapper: PID STARTTIME OUTPUT SECONDS --config CONFIG.json [--gdb GDB].
OUTPUT is a prefix for immutable-per-attempt script, streams, result and receipt.
The registration controller selects the process; this wrapper never discovers it.
"""
import hashlib
import json
import os
from pathlib import Path
import struct
import time


def default_config():
    runtime = '/mnt/DATA/xsim-linux-cache/runtime26-mount/root/Library/Developer/CoreSimulator/Profiles/Runtimes/iOS 26.5.simruntime/Contents/Resources/RuntimeRoot'
    return dict(
        images=dict(
            sqlite=dict(suffix='/RuntimeRoot/usr/lib/libsqlite3.dylib',
                        path=runtime + '/usr/lib/libsqlite3.dylib', fat_offset=16384,
                        sha256='3934dcee9b252a44e3732cb06dc8d12b712f6862733b4bff38d01c7b490c3e35'),
            kernel=dict(suffix='/usr/lib/system/libsystem_kernel.dylib', fat_offset=0,
                        path='/mnt/DATA/xsim-linux-cache/native-fcntl-protectionclass-v85-provider-r1/production/libsystem_kernel.dylib',
                        sha256='98906c79be0171ba5c5f10ed5462ec9083edc0c75898cd311e0d5fb364cc1d69'),
            original=dict(suffix='/SpringBoard.app/SpringBoard',
                          sha256='e16fd0529d4bc80fe5a8180e8274a6704167cfe241583f6495f0aef5b612aadb'),
            sql=dict(suffix='/FrontBoard.framework/FrontBoard', fat_offset=16384,
                     path=runtime + '/System/Library/PrivateFrameworks/FrontBoard.framework/FrontBoard',
                     sha256='14faf5aed26f512dfee54de0a4c7b055060bdd75e84a0bd9ef3e05950ce5b99a'),
            dispatch=dict(suffix='/usr/lib/system/libdispatch.dylib', fat_offset=16384,
                          path=runtime + '/usr/lib/system/libdispatch.dylib',
                          sha256='c8916ca8cc53d106df692b89a087324a6ce0b7b74e0772d95b6f1fbf3351c459'),
            pthread=dict(suffix='/usr/lib/system/libsystem_pthread.dylib', fat_offset=0,
                         path='/mnt/DATA/xsim-linux-cache/bootstrap-fcntl-v85-provider-r21/libsystem_pthread.dylib',
                         sha256='4150c8d1a39a0c5c54268c1fff5cefcee62b275ebb3e008e2a26dc9f74c01209')),
        sites=dict(busy=0x267a0, pager_call=0x3ca08, pager_return=0x3ca0b,
                   unix_file=0x439f0, fcntl=0x34e30,
                   kernel_call=0x588d7, kernel_return=0x588dc,
                   syscall=0x4df49, syscall_return=0x4df4b),
        guards=dict(sqlite=[0x267a0, 0x267ad, 0x26870, 0x4c767, 0x4c783,
                            0x4c791, 0x82140, 0x82160, 0x82196,
                            0x2b8f7, 0x2b9e7, 0x2ba1a, 0x3c9fc,
                            0x3eb30, 0x439fb, 0x19eeba],
                    kernel=[0x3d410, 0x3d41e, 0x3d447, 0x3d4c0,
                            0x587ee, 0x58829, 0x588d0, 0x4df42],
                    pthread=[0x41e3, 0x14e70, 0x14e8c, 0x14e10, 0x21c6],
                    dispatch=[0x93df]),
        busy_returns=[0x4c79a, 0x4c7c8], prepare_range=[0x821a4, 0x828b0],
        dispatch_bindings=dict(getter_got=0x454b8, setter_got=0x453f0,
                               getter_vm=0x14e70, setter_vm=0x14e10),
        expected_queue_label='com.apple.baseboard.sqlite.database',
        fcntl_got_vm=0x1bad90, errno_got_vm=0x1b6058, errno_vm=0x3d410,
        expected_xlock_vm=0x3eb30,
        database_suffix='/Library/FrontBoard/applicationState.db',
        provider_snapshot_sha256='d3e03571f9fdd84df1e7b112ff9e9c6a81eea87ff9356a954e7de8296647b1a6',
        max_events=24, max_threads=96, max_frames=40, max_databases=16)


def identity(pid):
    root = Path('/proc') / str(pid)
    raw = (root / 'stat').read_text()
    status = (root / 'status').read_text()
    return dict(pid=int(pid), stat=raw, starttime=raw[raw.rindex(')') + 2:].split()[19],
                status=status, namespace=os.readlink(root / 'ns/pid'),
                argv=(root / 'cmdline').read_bytes().decode(errors='replace').split('\0'),
                tracer_pid=int(next(s.split()[1] for s in status.splitlines()
                                    if s.startswith('TracerPid:'))))


def render_gdb(config, source=None, validator_source=None):
    # Inline the existing read-only mapped-file validator so the selected script
    # needs neither repository imports nor a mutable support directory in GDB.
    validator = validator_source if validator_source is not None else (Path(__file__).with_name('observer_mapped_image.py')).read_text()
    source = source if source is not None else Path(__file__).read_text()
    return ('set pagination off\nset confirm off\nset print thread-events off\n'
            'set auto-load off\nset debuginfod enabled off\n'
            'handle SIG34 SIG35 SIGCHLD SIGUSR1 SIGUSR2 SIGPIPE SIGALRM SIGWINCH nostop noprint pass\n'
            'handle SIGTRAP stop print nopass\n'
            'handle SIGSEGV SIGBUS SIGILL SIGABRT stop print pass\n'
            'handle SIGINT stop print nopass\npython\n'
            + 'exec(compile(' + repr(validator) + ", '<frozen-validator>', 'exec'))\n"
            + "_validator = checked_image_site\n"
            + "__name__ = 'xsim_sqlite_busy_embedded'\n"
            + 'exec(compile(' + repr(source) + ", '<frozen-observer>', 'exec'), globals())\n"
            + 'run_gdb(' + repr(config) + ', _validator)\nend\n')


def run_gdb(config, validator):
    """Run inside all-stop GDB. Breakpoint changes occur outside stop callbacks."""
    import gdb
    inferior = gdb.selected_inferior()
    pid = inferior.pid
    root = Path('/proc') / str(pid)
    state = dict(outcome='incomplete', started_unix_time=time.time(), config=config,
                 events=[], pauses=[], signals=[], validations=[], unknowns=dict(
                     holder='UNKNOWN', backend='UNKNOWN', prior_refusal='UNKNOWN'),
                 initial_attachment_pause='UNKNOWN')
    sites = {}
    selected = None
    pending = None
    signal_name = None
    stopped_at = time.time()
    active_fcntl = None
    pager_request = None
    busy = None
    linux_request = None
    selected_worker = None
    slides = {}

    def save(suffix, data):
        Path(config['output'] + suffix).write_text(json.dumps(data, indent=2) + '\n')

    def memory(address, size):
        if not address or size > 8192:
            raise ValueError('invalid bounded memory read')
        return bytes(inferior.read_memory(address, size))

    def u64(address):
        return struct.unpack('<Q', memory(address, 8))[0]

    def i32(address):
        return struct.unpack('<i', memory(address, 4))[0]

    def string(address, bound=256):
        data = bytearray()
        for offset in range(bound):
            value = memory(address + offset, 1)
            if value == b'\0':
                return data.decode(errors='replace')
            data.extend(value)
        raise ValueError('unterminated bounded string')

    def capture(out, field, address, size, fmt=None):
        """Link each read before attempting it, including failed reads and zeros."""
        read = dict(field=field, address=address, size=size)
        out.setdefault('reads', []).append(read)
        try:
            raw = memory(address, size)
            read['bytes'] = raw.hex()
            out[field] = struct.unpack(fmt, raw)[0] if fmt else raw.hex()
            return out[field]
        except Exception as error:
            read['error'] = repr(error)
            raise

    def capture_string(out, field, pointer, bound=256):
        raw = bytearray()
        read = dict(field=field, address=pointer, bound=bound, bytes='')
        out.setdefault('reads', []).append(read)
        try:
            require_pointer(pointer, field)
            for offset in range(bound):
                value = memory(pointer + offset, 1)
                raw.extend(value)
                read['bytes'] = raw.hex()
                if value == b'\0':
                    out[field] = raw[:-1].decode(errors='replace')
                    return out[field]
            raise ValueError('unterminated bounded string')
        except Exception as error:
            read['error'] = repr(error)
            raise

    def require_pointer(pointer, field):
        if not pointer:
            raise ValueError('null ' + field + ' pointer; raw field retained')
        return pointer

    def maps():
        return (root / 'maps').read_text()

    def reg(name):
        return int(gdb.parse_and_eval('$' + name)) & ((1 << 64) - 1)

    def registers():
        return {name: reg(name) for name in
                ['rip', 'rsp', 'rbp', 'rax', 'rbx', 'rdi', 'rsi', 'rdx', 'r14', 'gs_base']}

    def frames():
        result, fp, seen = [], reg('rbp'), set()
        for _ in range(config['max_frames']):
            if fp in seen or fp & 7 or not fp:
                break
            seen.add(fp)
            try:
                previous, returned = struct.unpack('<QQ', memory(fp, 16))
                result.append(dict(frame=fp, previous=previous, returned=returned))
                if previous <= fp or previous - fp > 1048576:
                    break
                fp = previous
            except Exception as error:
                result.append(dict(frame=fp, error=str(error)))
                break
        return result

    def snapshot(all_threads=False):
        current = gdb.selected_thread()
        result = dict(unix_time=time.time(), maps=maps(), threads=[],
                      task_ids=sorted(p.name for p in (root / 'task').iterdir()))
        threads = inferior.threads() if all_threads else [current]
        result['thread_count'] = len(threads)
        if len(threads) > config['max_threads']:
            raise ValueError('thread census exceeds configured cap')
        try:
            for thread in threads:
                thread.switch()
                item = dict(number=thread.num, ptid=list(thread.ptid))
                try:
                    item['registers'] = registers()
                    item['frames'] = frames()
                    item['worker'] = worker_identity(thread)
                except Exception as error:
                    item['error'] = repr(error)
                result['threads'].append(item)
        finally:
            current.switch()
        result['task_ids_after'] = sorted(p.name for p in (root / 'task').iterdir())
        if all_threads:
            result['gdb_lwps'] = sorted(str(t.ptid[1] or t.ptid[0]) for t in threads)
            result['census_matches'] = result['gdb_lwps'] == result['task_ids'] == result['task_ids_after']
            if not result['census_matches']:
                state.setdefault('census_failures', []).append(result)
                raise ValueError('GDB LWP census differs from stopped /proc tasks')
        return result

    def worker_identity(thread=None):
        thread = thread or gdb.selected_thread()
        lwp = thread.ptid[1] or thread.ptid[0]
        task = root / 'task' / str(lwp)
        raw, status = (task / 'stat').read_text(), (task / 'status').read_text()
        return dict(lwp=lwp, number=thread.num, ptid=list(thread.ptid), starttime=raw[raw.rindex(')') + 2:].split()[19],
                    stat=raw, status=status, namespace=os.readlink(task / 'ns/pid'),
                    namespace_ids={line.split(':')[0]: line.split()[1:] for line in status.splitlines()
                                   if line.startswith(('NSpid:', 'NStgid:'))})

    def queue_identity(out):
        gs = reg('gs_base')
        out['gs_base'] = gs
        require_pointer(gs, 'GS')
        pthread = capture(out, 'pthread', gs, 8, '<Q')
        tsd3 = capture(out, 'tsd3', gs + 0x18, 8, '<Q')
        queue = capture(out, 'queue', gs + 0xa0, 8, '<Q')
        require_pointer(pthread, 'pthread')
        mach_name = capture(out, 'mach_name', pthread + 0xf8, 4, '<I')
        capture(out, 'tsd_bytes', gs, 0xb0)
        capture(out, 'pthread_identity_bytes', pthread + 0xe0, 32)
        if gs != pthread + 0xe0 or (tsd3 & 0xffffffff) != mach_name or not mach_name:
            raise ValueError('GS/pthread/TSD3 Mach identity crosscheck failed')
        require_pointer(queue, 'queue')
        label = capture(out, 'label_pointer', queue + 0x48, 8, '<Q')
        capture(out, 'queue_bytes', queue, 128)
        capture_string(out, 'label', label)
        if out['label'] != config['expected_queue_label']:
            raise ValueError('current dispatch queue label does not match selected operation')
        return out

    def address(image, vm):
        if image not in slides:
            im = config['images'][image]
            rows = [line.split(maxsplit=5) for line in maps().splitlines()]
            row = next(row for row in rows if len(row) == 6 and
                       row[5].endswith(im['suffix']) and 'x' in row[1])
            slides[image] = (int(row[0].split('-')[0], 16) -
                             (im.get('text_vm', 0) + int(row[2], 16) - im['fat_offset']))
        return slides[image] + vm

    def validate(image, pc):
        im = config['images'][image]
        value = validator(pid, maps(), im['suffix'], pc, im['sha256'], memory,
                          [im['path']] if im.get('path') else [])
        state['validations'].append(dict(image=image, **value))
        return value

    def fd_snapshot(fd):
        path = root / 'fd' / str(fd)
        stat = path.stat()
        info = (root / 'fdinfo' / str(fd)).read_text()
        mountinfo = (root / 'mountinfo').read_text()
        mount_id = next(line.split()[1] for line in info.splitlines() if line.startswith('mnt_id:'))
        mount = next((line for line in mountinfo.splitlines() if line.split()[0] == mount_id), None)
        return dict(fd=fd, path=os.readlink(path), device=stat.st_dev,
                    device_major=os.major(stat.st_dev), device_minor=os.minor(stat.st_dev),
                    inode=stat.st_ino, size=stat.st_size,
                    fdinfo=info, mount_id=mount_id, mount_record=mount,
                    mount_device=mount.split()[2] if mount else None,
                    mountinfo=mountinfo)

    def lock_snapshot(database):
        """Read lock table, then only PIDs explicitly named by matching rows."""
        raw = Path('/proc/locks').read_text()
        devices = {(database['device_major'], database['device_minor'])}
        if database['mount_device']:
            devices.add(tuple(map(int, database['mount_device'].split(':'))))
        out = dict(unix_time=time.time(), raw=raw, matching_rows=[],
                   fstat_device=[database['device_major'], database['device_minor']],
                   mount_device=database['mount_device'], holder='UNKNOWN')
        for line in raw.splitlines():
            fields = line.split()
            for index, field in enumerate(fields):
                parts = field.split(':')
                if len(parts) != 3:
                    continue
                try:
                    device = tuple(int(x, 16) for x in parts[:2])
                    inode = int(parts[2])
                    holder_pid = int(fields[index - 1])
                except ValueError:
                    continue
                if inode != database['inode'] or device not in devices:
                    continue
                row = dict(raw=line, device=list(device), inode=inode, pid=holder_pid,
                           holder='UNKNOWN')
                out['matching_rows'].append(row)
                if holder_pid <= 0:
                    row['reason'] = 'kernel row has no process holder PID'
                    continue
                try:
                    before = identity(holder_pid)
                    if before['namespace'] != state['initial_identity']['namespace']:
                        raise ValueError('lock PID is not in target PID namespace')
                    holder_root = Path('/proc') / str(holder_pid)
                    fds = list((holder_root / 'fd').iterdir())
                    if len(fds) > 256:
                        raise ValueError('matched holder FD census exceeds bound')
                    matches = []
                    for fd in fds:
                        try:
                            stat = fd.stat()
                            if stat.st_dev == database['device'] and stat.st_ino == inode:
                                matches.append(dict(fd=int(fd.name), path=os.readlink(fd),
                                                    device=stat.st_dev, inode=stat.st_ino,
                                                    fdinfo=(holder_root / 'fdinfo' / fd.name).read_text()))
                        except OSError:
                            pass
                    after = identity(holder_pid)
                    if before['starttime'] != after['starttime'] or not matches:
                        raise ValueError('matched holder generation/FD not authenticated')
                    row.update(identity=before, final_identity=after, fds=matches,
                               holder='authenticated Linux lock-table PID and matching FD; causal role UNKNOWN')
                except (OSError, ValueError) as error:
                    row['error'] = repr(error)
        return out

    def unix_file(pointer, out):
        out.update(address=pointer, layout_authenticated=False)
        require_pointer(pointer, 'file')
        methods = capture(out, 'methods', pointer, 8, '<Q')
        capture(out, 'bytes', pointer, 192)
        require_pointer(methods, 'methods')
        xlock = capture(out, 'xlock', methods + 0x38, 8, '<Q')
        capture(out, 'methods_bytes', methods, 80)
        if xlock != address('sqlite', config['expected_xlock_vm']):
            raise ValueError('xLock binding differs from authenticated unixLock; UnixFile layout unqualified')
        out['xlock_mapping'] = validate('sqlite', xlock)
        out['layout_authenticated'] = True
        inode = capture(out, 'inode_address', pointer + 0x10, 8, '<Q')
        fd = capture(out, 'fd', pointer + 0x18, 4, '<i')
        capture(out, 'lock_state', pointer + 0x1c, 1, '<B')
        capture(out, 'flags', pointer + 0x1e, 2, '<H')
        capture(out, 'last_errno', pointer + 0x20, 4, '<i')
        capture(out, 'timeout', pointer + 0x84, 4, '<i')
        capture(out, 'branch_field', pointer + 0x88, 4, '<i')
        out.update(inode_state='null' if not inode else 'not-read', lock_fd=None,
                   alternate_fd=None, alternate_identity=None)
        out['fd_identity'] = fd_snapshot(fd)
        if not inode:
            # unixLock's state fast path can return before touching the inode.
            # Its longer path dereferences it; do not invent an alternate FD.
            return out
        try:
            alternate = capture(out, 'alternate_fd', inode + 0x58, 4, '<i')
        except Exception:
            out['inode_state'] = 'unreadable'
            raise
        out['inode_state'] = 'partial'
        out['lock_fd'] = fd if alternate == -1 else alternate
        capture(out, 'inode_shared_count', inode + 0x18, 4, '<i')
        capture(out, 'inode_lock_count', inode + 0x1c, 4, '<i')
        capture(out, 'inode_lock_state', inode + 0x20, 1, '<B')
        capture(out, 'inode_bytes', inode, 112)
        out['inode_state'] = 'sampled'
        if alternate >= 0:
            out['alternate_identity'] = fd_snapshot(alternate)
        return out

    def capture_file(out, field, pointer):
        out[field] = {}
        return unix_file(pointer, out[field])

    def connection(db, out):
        out.update(address=db, databases=[])
        require_pointer(db, 'database')
        count = capture(out, 'count', db + 0x28, 4, '<i')
        array = capture(out, 'array', db + 0x20, 8, '<Q')
        capture(out, 'bytes', db, 0x318)
        capture(out, 'callback', db + 0x298, 8, '<Q')
        capture(out, 'context', db + 0x2a0, 8, '<Q')
        capture(out, 'auxiliary_context', db + 0x2a8, 8, '<Q')
        capture(out, 'busy_count', db + 0x2b0, 4, '<i')
        if not 0 < count <= config['max_databases']:
            raise ValueError('database count outside bound')
        require_pointer(array, 'database array')
        for index in range(count):
            slot = array + index * 0x20
            item = dict(index=index, slot=slot)
            out['databases'].append(item)
            try:
                capture(item, 'bytes', slot, 32)
                name = capture(item, 'name_pointer', slot, 8, '<Q')
                btree = capture(item, 'btree', slot + 8, 8, '<Q')
                if name:
                    capture_string(item, 'name', name)
                else:
                    item['name'] = None
                if btree:
                    shared = capture(item, 'shared', btree + 8, 8, '<Q')
                    capture(item, 'btree_bytes', btree, 32)
                    require_pointer(shared, 'BtShared')
                    pager = capture(item, 'pager', shared, 8, '<Q')
                    capture(item, 'shared_db', shared + 8, 8, '<Q')
                    capture(item, 'shared_bytes', shared, 32)
                    require_pointer(pager, 'Pager')
                    file = capture(item, 'file_pointer', pager + 0x48, 8, '<Q')
                    capture(item, 'pager_bytes', pager, 0x100)
                    capture_file(item, 'file', file)
            except Exception as error:
                item['error'] = repr(error)
        return out

    def prepare_join(chain, matches):
        low, high = [address('sqlite', vm) for vm in config['prepare_range']]
        for frame in chain:
            if low <= frame.get('returned', 0) < high:
                fp = frame['previous']
                item = dict(rbp=fp)
                matches.append(item)
                capture(item, 'db', fp - 0x30, 8, '<Q')
                capture(item, 'duplicate_db', fp - 0x1e8, 8, '<Q')
                sql = capture(item, 'sql_pointer', fp - 0x38, 8, '<Q')
                sql_text = capture_string(item, 'sql', sql)
                authenticated = item['sql_mapping'] = validate('sql', sql)
                raw_sql = memory(sql, len(sql_text.encode()) + 1)
                with open(authenticated['path'], 'rb') as stream:
                    stream.seek(authenticated['file_offset'])
                    if stream.read(len(raw_sql)) != raw_sql:
                        raise ValueError('SQL differs from authenticated immutable image bytes')
        return matches

    def capture_prepare(out, chain):
        out['prepare'] = []
        return prepare_join(chain, out['prepare'])

    def errno():
        gs = reg('gs_base')
        pointer = u64(gs + 8) if gs else 0
        return dict(address=pointer, value=i32(pointer) if pointer else None,
                    meaning='errno cell sample; meaningful as error only when return is -1')

    def flock(pointer, command):
        raw = memory(pointer, 24)
        start, length, owner, kind, whence = struct.unpack('<qqihh', raw)
        result = dict(address=pointer, bytes=raw.hex(), start=start, length=length,
                      pid_field=owner, type=kind, whence=whence,
                      holder='UNKNOWN; input l_pid is not a measured holder')
        if command in (10, 93):
            result['timeout_bytes'] = memory(pointer + 24, 16).hex()
        return result

    def linux_flock(pointer):
        raw = memory(pointer, 32)
        return dict(address=pointer, bytes=raw.hex(),
                    type=struct.unpack_from('<h', raw, 0)[0],
                    whence=struct.unpack_from('<h', raw, 2)[0],
                    start=struct.unpack_from('<q', raw, 8)[0],
                    length=struct.unpack_from('<q', raw, 16)[0],
                    pid_field=struct.unpack_from('<i', raw, 24)[0], holder='UNKNOWN')

    class Site(gdb.Breakpoint):
        def __init__(self, name, image, pc, thread=None):
            self.name = name
            validate(image, pc)
            super().__init__('*%#x' % pc, type=gdb.BP_HARDWARE_BREAKPOINT, internal=True)
            if thread is not None:
                self.thread = thread

        def stop(self):
            nonlocal pending, stopped_at
            stopped_at = time.time()
            pending = self.name
            return True

    def arm(name, image, vm=None, pc=None, thread=None):
        sites[name] = Site(name, image, pc if pc is not None else address(image, vm), thread)
        if len(sites) > 4:
            raise ValueError('hardware breakpoint limit exceeded')
        state.setdefault('arming', []).append(dict(name=name, pc=int(sites[name].location[1:], 16),
                                                   thread=thread, unix_time=time.time()))

    def remove(name):
        value = sites.pop(name, None)
        if value is not None:
            value.delete()

    def on_stop(event):
        nonlocal signal_name, stopped_at
        stopped_at = time.time()
        signal_name = getattr(event, 'stop_signal', None)
        # Some GDB builds report an inferior int3 without a SignalEvent.
        if signal_name is None and not isinstance(event, gdb.BreakpointEvent):
            try:
                if int(gdb.parse_and_eval('$_siginfo.si_signo')) == 5:
                    signal_name = 'SIGTRAP'
            except gdb.error:
                pass

    def on_thread_exit(event):
        thread = event.inferior_thread
        item = dict(ptid=list(thread.ptid), number=thread.num, unix_time=time.time())
        state.setdefault('thread_exits', []).append(item)
        if selected_worker is not None and item['number'] == selected_worker['number']:
            state['selected_worker_exit'] = item
            # Stop at the next GDB event boundary, then detach rather than
            # observing another worker through a stale pending return.
            gdb.post_event(lambda: gdb.execute('interrupt', to_string=True))

    gdb.events.stop.connect(on_stop)
    gdb.events.thread_exited.connect(on_thread_exit)
    try:
        state['initial_identity'] = identity(pid)
        if state['initial_identity']['starttime'] != config['expected_starttime']:
            raise ValueError('process generation changed')
        state['initial_snapshot'] = snapshot(True)
        for name, image in config['images'].items():
            row = next(line.split(maxsplit=5) for line in maps().splitlines()
                       if len(line.split(maxsplit=5)) == 6 and 'x' in line.split()[1]
                       and line.split(maxsplit=5)[5].endswith(image['suffix']))
            validate(name, int(row[0].split('-')[0], 16) + 64)
        for image, vms in config['guards'].items():
            for vm in vms:
                validate(image, address(image, vm))
        actual = u64(address('sqlite', config['fcntl_got_vm']))
        expected = address('kernel', config['sites']['fcntl'])
        state['fcntl_binding'] = dict(actual=actual, expected=expected)
        if actual != expected:
            raise ValueError('fcntl GOT binding mismatch')
        actual_errno = u64(address('sqlite', config['errno_got_vm']))
        expected_errno = address('kernel', config['errno_vm'])
        state['errno_binding'] = dict(actual=actual_errno, expected=expected_errno)
        if actual_errno != expected_errno:
            raise ValueError('___error GOT binding mismatch')
        validate('kernel', expected_errno)
        binding = config['dispatch_bindings']
        state['dispatch_bindings'] = {}
        for operation in ('getter', 'setter'):
            actual = u64(address('dispatch', binding[operation + '_got']))
            expected = address('pthread', binding[operation + '_vm'])
            state['dispatch_bindings'][operation] = dict(actual=actual, expected=expected)
            if actual != expected:
                raise ValueError('dispatch pthread binding mismatch: ' + operation)
            validate('pthread', expected)
        arm('busy', 'sqlite', config['sites']['busy'])
        save('.armed.json', dict(unix_time=time.time(), pid=pid, starttime=config['expected_starttime']))
        resume = 'continue'
        while inferior.pid:
            if len(state['events']) >= config['max_events']:
                state['outcome'] = 'event-cap'
                break
            if stopped_at is not None:
                state['pauses'].append(dict(start_unix_time=stopped_at, end_unix_time=time.time(),
                    scope='Python-observed stop through resume; kernel stop overhead UNKNOWN'))
                stopped_at = None
            signal_name, pending = None, None
            gdb.execute(resume)
            resume = 'continue'
            if not inferior.pid:
                state['outcome'] = 'inferior-exited'
                break
            if state.get('selected_worker_exit') or selected is not None and not selected.is_valid():
                state['outcome'] = 'selected-worker-exited'
                break
            if signal_name:
                state['signals'].append(dict(signal=signal_name, unix_time=time.time(),
                                             thread=list(gdb.selected_thread().ptid), registers=registers()))
                if signal_name == 'SIGTRAP':
                    # Only pass a trap to a process with an actual handler/ignore disposition.
                    status = (root / 'status').read_text()
                    mask = 0
                    for line in status.splitlines():
                        if line.startswith(('SigCgt:', 'SigIgn:')):
                            mask |= int(line.split()[1], 16)
                    if mask & (1 << 4):
                        resume = 'signal SIGTRAP'
                        continue
                    state['outcome'] = 'unhandled-trap'
                    break
                if signal_name == 'SIGINT':
                    state['outcome'] = 'bounded-timeout'
                    break
                state.update(outcome='fault-observed', fault_snapshot=snapshot())
                break
            if pending is None:
                raise ValueError('unrecognized stop')
            name = pending
            r, chain = registers(), frames()
            item = dict(name=name, unix_time=time.time(), thread=list(gdb.selected_thread().ptid),
                        registers=r, frames=chain, worker=worker_identity())
            state['events'].append(item)
            current_identity = identity(pid)
            if current_identity['starttime'] != config['expected_starttime']:
                raise ValueError('process generation changed during observation')
            if selected_worker is not None and any(item['worker'][key] != selected_worker[key]
                                                   for key in ('lwp', 'ptid', 'starttime', 'namespace', 'namespace_ids')):
                raise ValueError('selected worker generation/namespace changed')
            if selected_worker is not None:
                item['queue_identity'] = {}
                queue_identity(item['queue_identity'])
                if item['queue_identity']['queue'] != busy['queue_identity']['queue']:
                    raise ValueError('selected current queue changed')
            if name == 'busy':
                db = r['rdi']
                item['queue_identity'] = {}
                queue_identity(item['queue_identity'])
                item['connection'] = {}
                connection(db, item['connection'])
                capture_prepare(item, chain)
                capture(item, 'caller_return', r['rsp'], 8, '<Q')
                if item['caller_return'] not in [address('sqlite', vm) for vm in config['busy_returns']]:
                    raise ValueError('busy callback has no authenticated btree caller')
                if item['connection']['callback'] != address('sqlite', config['sites']['busy']) or item['connection']['context'] != db:
                    raise ValueError('busy callback/context differs from connection')
                if item['connection']['auxiliary_context'] != db:
                    raise ValueError('busy auxiliary context differs from connection')
                if r['rsi'] & 0xffffffff != item['connection']['busy_count'] & 0xffffffff:
                    raise ValueError('busy count differs from connection')
                if not item['prepare'] or any(p['db'] != db or p['duplicate_db'] != db for p in item['prepare']):
                    raise ValueError('busy connection has no matching active prepare frame')
                # At callback entry RBP belongs to btreeInvokeBusyHandler. Its
                # saved caller RBX is the still-active PagerSharedLock's Pager.
                pager = capture(item, 'current_pager', r['rbp'] - 0x10, 8, '<Q')
                candidates = [d for d in item['connection']['databases']
                              if d.get('pager') == pager and d.get('name') == 'main']
                item['pager_candidate_indexes'] = [d['index'] for d in candidates]
                item['incomplete_database_indexes'] = [d['index'] for d in item['connection']['databases']
                                                       if 'error' in d]
                # An unreadable slot can conceal another main/Pager match.
                # Preserve its error, but never infer uniqueness from a partial census.
                if item['incomplete_database_indexes']:
                    raise ValueError('database enumeration incomplete; unique busy Pager join unproven')
                if len(candidates) != 1:
                    raise ValueError('current busy Pager does not join exactly one database FD')
                item['selected_database'] = candidates[0]
                if 'error' in candidates[0]:
                    raise ValueError('selected database chain incomplete: ' + candidates[0]['error'])
                if candidates[0]['shared_db'] != db:
                    raise ValueError('BtShared database differs from busy connection')
                file = candidates[0]['file']
                if not file['fd_identity']['path'].endswith(config['database_suffix']):
                    raise ValueError('selected database file does not match expected path')
                item['locks'] = lock_snapshot(file['fd_identity'])
                item['same_stop_snapshot'] = snapshot(True)
                selected = gdb.selected_thread()
                selected_worker = item['worker']
                busy = item
                save('.busy-ready.json', item)
                remove('busy')
                arm('pager-call', 'sqlite', config['sites']['pager_call'], thread=selected.num)
                arm('unix-file', 'sqlite', config['sites']['unix_file'], thread=selected.num)
                arm('fcntl-entry', 'kernel', config['sites']['fcntl'], thread=selected.num)
            elif name == 'pager-call':
                selected_db = busy['selected_database']
                if r['rbx'] != selected_db['pager'] or r['rdi'] != selected_db['file']['address']:
                    raise ValueError('next xLock is a different Pager/file')
                item.update(level=r['rsi'] & 0xffffffff, expected_rsp=r['rsp'])
                capture_file(item, 'file', r['rdi'])
                capture_prepare(item, chain)
                if not item['prepare'] or item['prepare'] != busy['prepare']:
                    raise ValueError('active prepare frame changed before xLock')
                if u64(r['rax'] + 0x38) != item['file']['xlock']:
                    raise ValueError('actual xLock dispatch differs from file methods')
                item['locks'] = lock_snapshot(item['file']['fd_identity'])
                pager_request = item
                remove(name)
                arm('pager-return', 'sqlite', config['sites']['pager_return'], thread=selected.num)
                arm('unix-lock-entry', 'sqlite', config['expected_xlock_vm'], thread=selected.num)
            elif name == 'unix-lock-entry':
                if (r['rdi'] != pager_request['file']['address'] or
                        r['rsp'] != pager_request['expected_rsp'] - 8 or
                        u64(r['rsp']) != address('sqlite', config['sites']['pager_return'])):
                    raise ValueError('unixLock entry does not join selected caller/stack/file')
                item.update(level=r['rsi'] & 0xffffffff, caller_return=u64(r['rsp']))
                capture_file(item, 'file', r['rdi'])
                state['unix_lock_request'] = item
                remove(name)
            elif name == 'unix-file':
                if pager_request is None or r['rdi'] != pager_request['file']['address']:
                    raise ValueError('unixFileLock has no selected xLock request')
                capture_file(item, 'file', r['rdi'])
                item['flock'] = flock(r['rsi'], 0)
                state['unix_file_request'] = item
                remove(name)
            elif name == 'fcntl-entry':
                if pager_request is None or 'unix_file_request' not in state:
                    # Other fcntls on this worker are outside the selected file lock.
                    item['outside_selected_lock'] = True
                    continue
                fd, command = r['rdi'] & 0xffffffff, r['rsi'] & 0xffffffff
                if fd not in [pager_request['file']['fd'], pager_request['file']['lock_fd']] or command not in (7, 8, 9, 10, 90, 91, 92, 93):
                    item['outside_selected_lock'] = True
                    continue
                item.update(fd=fd, command=command, flock=flock(r['rdx'], command),
                            errno_before=errno(), fd_identity=fd_snapshot(fd),
                            return_pc=u64(r['rsp']), expected_rsp=r['rsp'] + 8)
                item['locks'] = lock_snapshot(item['fd_identity'])
                active_fcntl = item
                remove(name)
                arm('fcntl-return', 'sqlite', pc=item['return_pc'], thread=selected.num)
                arm('kernel-call', 'kernel', config['sites']['kernel_call'], thread=selected.num)
            elif name == 'kernel-call':
                if (active_fcntl is None or r['rdi'] & 0xffffffff != active_fcntl['fd'] or
                        i32(r['rsp']) != 72):
                    raise ValueError('Linux fcntl wrapper call does not join selected Darwin request')
                item.update(fd=r['rdi'] & 0xffffffff, command=r['rsi'] & 0xffffffff,
                            flock=linux_flock(r['rdx']), expected_syscall_rsp=r['rsp'] - 8,
                            expected_syscall_return=address('kernel', config['sites']['kernel_return']),
                            syscall_number_on_stack=i32(r['rsp']),
                            stack_slot_bytes=memory(r['rsp'], 8).hex(),
                            observation='wrapper pre-call only; actual syscall not yet observed')
                linux_request = item
                remove(name)
                arm('linux-syscall', 'kernel', config['sites']['syscall'], thread=selected.num)
            elif name == 'linux-syscall':
                if (r['rax'] != 72 or r['rsp'] != linux_request['expected_syscall_rsp'] or
                        u64(r['rsp']) != linux_request['expected_syscall_return'] or
                        r['rdi'] & 0xffffffff != linux_request['fd'] or
                        r['rsi'] & 0xffffffff != linux_request['command'] or
                        r['rdx'] != linux_request['flock']['address']):
                    raise ValueError('actual Linux syscall does not join selected wrapper call')
                item.update(syscall_number=r['rax'], fd=r['rdi'] & 0xffffffff,
                            command=r['rsi'] & 0xffffffff, flock=linux_flock(r['rdx']),
                            return_pc=u64(r['rsp']))
                remove(name)
                arm('linux-syscall-return', 'kernel', config['sites']['syscall_return'], thread=selected.num)
            elif name == 'linux-syscall-return':
                if r['rsp'] != linux_request['expected_syscall_rsp'] or u64(r['rsp']) != linux_request['expected_syscall_return']:
                    raise ValueError('Linux syscall return stack mismatch')
                raw_result = struct.unpack('<q', struct.pack('<Q', r['rax']))[0]
                item.update(raw_signed_rax=raw_result, linux_errno=-raw_result if -4095 <= raw_result < 0 else None,
                            flock_after=linux_flock(linux_request['flock']['address']),
                            locks=lock_snapshot(active_fcntl['fd_identity']))
                remove(name)
            elif name == 'fcntl-return':
                if r['rsp'] != active_fcntl['expected_rsp']:
                    raise ValueError('fcntl return stack mismatch')
                item.update(signed_eax=struct.unpack('<i', struct.pack('<I', r['rax'] & 0xffffffff))[0],
                            errno_after=errno(), fd_identity=fd_snapshot(active_fcntl['fd']),
                            entry_event=state['events'].index(active_fcntl))
                item['locks'] = lock_snapshot(item['fd_identity'])
                item['flock_after'] = flock(active_fcntl['flock']['address'], active_fcntl['command'])
                for kernel_site in ('kernel-call', 'linux-syscall', 'linux-syscall-return'):
                    remove(kernel_site)
                remove(name)
                # Keep the entry point armed for genuine fallback/retry requests.
                arm('fcntl-entry', 'kernel', config['sites']['fcntl'], thread=selected.num)
            elif name == 'pager-return':
                if r['rsp'] != pager_request['expected_rsp'] or r['rbx'] != busy['selected_database']['pager']:
                    raise ValueError('xLock return stack/Pager mismatch')
                item['signed_eax'] = struct.unpack('<i', struct.pack('<I', r['rax'] & 0xffffffff))[0]
                capture_file(item, 'file', pager_request['file']['address'])
                capture_prepare(item, chain)
                if item['prepare'] != busy['prepare']:
                    raise ValueError('prepare changed before xLock return')
                item['locks'] = lock_snapshot(item['file']['fd_identity'])
                state['outcome'] = 'current-xlock-return-observed'
                break
    except KeyboardInterrupt:
        state['outcome'] = 'bounded-interrupt'
    except Exception as error:
        state.update(outcome='observer-error', error=repr(error))
        if state['events'] and state['events'][0]['name'] == 'busy':
            save('.busy-partial.json', state['events'][0])
    finally:
        for name in list(sites):
            try:
                remove(name)
            except Exception as error:
                state.setdefault('cleanup_errors', []).append(repr(error))
        if inferior.pid:
            try:
                state['before_detach_identity'] = identity(pid)
                if selected_worker is not None:
                    try:
                        state['final_selected_worker'] = worker_identity(selected) if selected.is_valid() else None
                    except Exception as error:
                        state['selected_worker_exit_or_read_error'] = repr(error)
                state['final_snapshot'] = snapshot(True)
            except Exception as error:
                state['final_snapshot_error'] = repr(error)
            try:
                if signal_name in ('SIGTRAP', 'SIGSEGV', 'SIGBUS', 'SIGILL', 'SIGABRT'):
                    gdb.execute('handle ' + signal_name + ' stop print pass', to_string=True)
                    state['detach_signal'] = signal_name
                state['detach_started_unix_time'] = time.time()
                state['detach'] = gdb.execute('detach', to_string=True)
                state['detach_finished_unix_time'] = time.time()
            except Exception as error:
                state['detach_error'] = repr(error)
        if stopped_at is not None:
            state['pauses'].append(dict(start_unix_time=stopped_at, end_unix_time=time.time(),
                                       scope='last Python-observed stop through detach'))
        gdb.events.stop.disconnect(on_stop)
        gdb.events.thread_exited.disconnect(on_thread_exit)
        state['finished_unix_time'] = time.time()
        save('.result.json', state)
        print('XSIM_SQLITE_BUSY_RESULT ' + json.dumps(state), flush=True)


def main():
    import argparse
    import subprocess
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('pid', type=int)
    parser.add_argument('starttime')
    parser.add_argument('output')
    parser.add_argument('seconds', type=float)
    parser.add_argument('--config', required=True)
    parser.add_argument('--gdb', default='gdb')
    args = parser.parse_args()
    if not 0 < args.seconds <= 300:
        parser.error('seconds must be in (0, 300]')
    output = str(Path(args.output).absolute())
    source_bytes = Path(__file__).read_bytes()
    validator_bytes = Path(__file__).with_name('observer_mapped_image.py').read_bytes()
    config_bytes = Path(args.config).read_bytes()
    config = json.loads(config_bytes)
    config.update(output=output, expected_starttime=args.starttime)
    initial = identity(args.pid)
    if initial['starttime'] != args.starttime or initial['tracer_pid']:
        raise ValueError('target generation changed or already traced')
    script = render_gdb(config, source_bytes.decode(), validator_bytes.decode())
    # Never replace a prior capture, including one interrupted before its receipt.
    with open(output + '.gdb', 'x') as stream:
        stream.write(script)
    command = ['timeout', '--signal=INT', '--kill-after=5', str(args.seconds), args.gdb,
               '-q', '-nx', '-batch', '-iex', 'set auto-load off',
               '-iex', 'set debuginfod enabled off', '-p', str(args.pid), '-x', output + '.gdb']
    started, tick = time.time(), time.monotonic()
    with open(output + '.stdout', 'x') as stdout, open(output + '.stderr', 'x') as stderr:
        process = subprocess.run(command, stdin=subprocess.DEVNULL, stdout=stdout, stderr=stderr,
                                 timeout=args.seconds + 12)
    receipt = dict(command=command, exit_code=process.returncode, initial_identity=initial,
                   started_unix_time=started, finished_unix_time=time.time(),
                   elapsed_seconds=time.monotonic() - tick,
                   helper_sha256=hashlib.sha256(source_bytes).hexdigest(),
                   validator_sha256=hashlib.sha256(validator_bytes).hexdigest(),
                   config_sha256=hashlib.sha256(config_bytes).hexdigest(),
                   script_sha256=hashlib.sha256(script.encode()).hexdigest(), hashes={})
    for suffix in ('.stdout', '.stderr', '.result.json', '.busy-ready.json', '.busy-partial.json'):
        path = Path(output + suffix)
        if path.exists():
            receipt['hashes'][suffix] = hashlib.sha256(path.read_bytes()).hexdigest()
    try:
        final = identity(args.pid)
        receipt.update(final_identity=final, same_generation=final['starttime'] == args.starttime,
                       detached=final['tracer_pid'] == 0)
    except FileNotFoundError:
        receipt['target_exited'] = True
    Path(output + '.receipt.json').write_text(json.dumps(receipt, indent=2) + '\n')
    result_path = Path(output + '.result.json')
    if (process.returncode not in (0, 124) or not result_path.exists()
            or json.loads(result_path.read_text())['outcome'] == 'observer-error'
            or not (receipt.get('target_exited') or
                    receipt.get('same_generation') and receipt.get('detached'))):
        return 1
    return 0


if __name__ == '__main__' and '__file__' in globals():
    raise SystemExit(main())
