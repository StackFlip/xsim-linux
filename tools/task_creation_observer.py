#!/usr/bin/env python3
"""Bounded Linux task events for one process, without syscall single stepping.

Seize its existing threads, follow same-process clones, and detach process
children at their first stop. Record kernel event IDs, clone arguments, parent
registers and frame-pointer links. Forward signal-delivery stops unchanged.
No tracee memory, register, instruction or signal disposition is modified.
Run the isolated signal/fault/detach fixture before attaching to an original.
"""
import argparse
import ctypes as C
import errno
import hashlib
import json
import os
from pathlib import Path
import signal
import struct
import time


LIBC = C.CDLL(None, use_errno=True)
LIBC.ptrace.restype = C.c_long
LIBC.ptrace.argtypes = [C.c_uint, C.c_int, C.c_void_p, C.c_void_p]
SEIZE, INTERRUPT, LISTEN = 0x4206, 0x4207, 0x4208
CONT, DETACH, GETREGS, GETMSG, GETSIGINFO = 7, 17, 12, 0x4201, 0x4202
OPTIONS = 2 | 4 | 8 | 0x40  # fork, vfork, clone, exit; deliberately no EXITKILL
WALL = 0x40000000
REG_NAMES = ('r15 r14 r13 r12 rbp rbx r11 r10 r9 r8 rax rcx rdx rsi '
             'rdi orig_rax rip cs eflags rsp ss fs_base gs_base ds es fs gs').split()


class Registers(C.Structure):
    _fields_ = [(name, C.c_ulonglong) for name in REG_NAMES]


def ptrace(request, tid, address=0, data=0):
    C.set_errno(0)
    result = LIBC.ptrace(request, tid, C.c_void_p(address),
                         C.c_void_p(data) if isinstance(data, int) else data)
    error = C.get_errno()
    if result == -1 and error:
        raise OSError(error, os.strerror(error), str(tid))
    return result


def identity(tid):
    p = Path('/proc') / str(tid)
    raw = (p / 'stat').read_text()
    fields = raw[raw.rindex(')') + 2:].split()
    status = (p / 'status').read_text()
    values = {line.split(':', 1)[0]: line.split(':', 1)[1].split()
              for line in status.splitlines() if ':' in line}
    return dict(tid=tid, tgid=int(values['Tgid'][0]), start_ticks=fields[19],
                state=fields[0], ppid=int(fields[1]), flags=int(fields[6]),
                nspid=list(map(int, values.get('NSpid', []))),
                tracer_pid=int(values['TracerPid'][0]), stat=raw, status=status,
                command=(p / 'cmdline').read_bytes().replace(b'\0', b' ').decode(errors='replace'))


def mappings(tid):
    rows = []
    for line in Path('/proc', str(tid), 'maps').read_text().splitlines():
        parts = line.split(maxsplit=5)
        start, end = [int(value, 16) for value in parts[0].split('-')]
        rows.append(dict(start=start, end=end, permissions=parts[1],
                         offset=int(parts[2], 16), device=parts[3], inode=int(parts[4]),
                         path=parts[5] if len(parts) == 6 else '', raw=line))
    return rows


class Observer:
    def __init__(self, args):
        self.args = args
        self.root = args.output
        self.root.mkdir(parents=True, exist_ok=False)
        self.stream = (self.root / 'events.jsonl').open('x', buffering=1)
        self.traced, self.stopped, self.children = set(), set(), set()
        self.existing, self.created = set(), set()
        self.images, self.counts, self.pending = {}, {}, {}
        self.stop_requested = False
        self.started = time.monotonic()
        self.ready = None
        self.error = None

    def save(self, name, value):
        with (self.root / name).open('x') as out:
            out.write(json.dumps(value, indent=2) + '\n')

    def emit(self, event, **fields):
        self.counts[event] = self.counts.get(event, 0) + 1
        self.stream.write(json.dumps(dict(event=event, monotonic=time.monotonic(),
                                          unix_time=time.time(), **fields)) + '\n')

    def read(self, tid, address, size):
        fd = os.open('/proc/%d/mem' % tid, os.O_RDONLY)
        try:
            raw = os.pread(fd, size, address)
            if len(raw) != size:
                raise ValueError('short tracee memory read')
            return raw
        finally:
            os.close(fd)

    def image(self, tid, row):
        key = '%s:%d:%s' % (row['device'], row['inode'], row['path'])
        if key not in self.images:
            record = dict(key=key, mapping=row)
            try:
                fd, method = self.open_backing(tid, row)
                with os.fdopen(fd, 'rb') as source:
                    st = os.fstat(source.fileno())
                    record.update(sha256=hashlib.file_digest(source, 'sha256').hexdigest(),
                                  size=st.st_size, file_inode=st.st_ino,
                                  file_device='%02x:%02x' % (os.major(st.st_dev), os.minor(st.st_dev)),
                                  access_method=method)
                assert record['file_inode'] == row['inode']
                record['device_matches_maps'] = record['file_device'] == row['device']
                # Keep both device values. Filesystems such as Btrfs can expose
                # a subvolume st_dev that differs from the VMA's device. Compare
                # the complete executable mapping as well as individual PCs.
                size = row['end'] - row['start']
                if size <= 16 << 20:
                    fd, _ = self.open_backing(tid, row)
                    try:
                        backing = os.pread(fd, size, row['offset'])
                    finally:
                        os.close(fd)
                    live = self.read(tid, row['start'], size)
                    record.update(text_start=row['start'], text_size=size,
                                  live_text_sha256=hashlib.sha256(live).hexdigest(),
                                  file_text_sha256=hashlib.sha256(backing).hexdigest(),
                                  text_bytes_match=live == backing)
            except (OSError, ValueError, AssertionError) as error:
                record['error'] = repr(error)
            self.images[key] = record
            self.emit('image', **record)
        return key

    def open_backing(self, tid, row):
        path = '/proc/%d/map_files/%x-%x' % (tid, row['start'], row['end'])
        method = 'map_files'
        try:
            fd = os.open(path, os.O_RDONLY)
        except PermissionError:
            if not row['path'].startswith('/') or row['path'].endswith(' (deleted)'):
                raise
            fd = os.open('/proc/%d/root%s' % (tid, row['path']), os.O_RDONLY)
            method = 'root-path-with-matching-inode-and-recorded-device'
        st = os.fstat(fd)
        if st.st_ino != row['inode']:
            os.close(fd)
            raise ValueError('backing file inode differs from live mapping')
        return fd, method

    def pc(self, tid, pc, maps):
        result = dict(pc=pc)
        row = next((m for m in maps if m['start'] <= pc < m['end']), None)
        if row is None:
            return dict(result, error='address has no mapping')
        result.update(mapping=row, file_offset=pc - row['start'] + row['offset'])
        if row['inode'] and 'x' in row['permissions']:
            result['image_key'] = self.image(tid, row)
            try:
                begin = max(row['start'], pc - 8)
                size = min(16, row['end'] - begin)
                live = self.read(tid, begin, size)
                fd, _ = self.open_backing(tid, row)
                try:
                    backing = os.pread(fd, size, begin - row['start'] + row['offset'])
                finally:
                    os.close(fd)
                result.update(bytes_address=begin, live_bytes=live.hex(),
                              file_bytes=backing.hex(), bytes_match=live == backing)
            except (OSError, ValueError) as error:
                result['bytes_error'] = repr(error)
        return result

    def stack(self, tid, regs):
        maps = mappings(tid)
        frames = [dict(kind='instruction', **self.pc(tid, regs['rip'], maps))]
        cursor = regs['rbp']
        reason = 'frame limit'
        for _ in range(16):
            if not regs['rsp'] <= cursor < regs['rsp'] + (8 << 20) or cursor % 8:
                reason = 'frame pointer outside bounded current stack'
                break
            try:
                raw = self.read(tid, cursor, 16)
            except (OSError, ValueError) as error:
                reason = repr(error)
                break
            following, pc = struct.unpack('<QQ', raw)
            frames.append(dict(kind='frame-pointer-return', frame_pointer=cursor,
                               raw_link=raw.hex(), next_frame=following,
                               **self.pc(tid, pc, maps)))
            if following <= cursor:
                reason = 'non-increasing frame pointer'
                break
            cursor = following
        # These words are candidates only, never claimed as an unwind.
        candidates = []
        try:
            raw = self.read(tid, regs['rsp'], 1024)
            for offset in range(0, len(raw), 8):
                pc, = struct.unpack_from('<Q', raw, offset)
                if any(m['start'] <= pc < m['end'] and 'x' in m['permissions'] for m in maps):
                    candidates.append(dict(stack_slot=regs['rsp'] + offset,
                                           **self.pc(tid, pc, maps)))
        except (OSError, ValueError) as error:
            candidates.append(dict(error=repr(error)))
        return dict(frames=frames, unwind_end=reason, stack_candidates=candidates)

    def resume(self, tid, delivered=0):
        try:
            ptrace(CONT, tid, data=delivered)
            self.stopped.discard(tid)
            self.pending.pop(tid, None)
        except OSError as error:
            if error.errno != errno.ESRCH:
                raise

    def detach_process_child(self, tid):
        before = identity(tid)
        ptrace(DETACH, tid, data=self.pending.get(tid, 0))
        self.emit('process-child-detached', identity=before,
                  forwarded_signal=self.pending.get(tid, 0))
        self.traced.discard(tid)
        self.stopped.discard(tid)
        self.pending.pop(tid, None)

    def handle(self, tid, status, detaching=False):
        if os.WIFEXITED(status) or os.WIFSIGNALED(status):
            self.emit('wait-exit', tid=tid, raw_wait_status=status,
                      exit_code=os.WEXITSTATUS(status) if os.WIFEXITED(status) else None,
                      signal=os.WTERMSIG(status) if os.WIFSIGNALED(status) else None)
            self.traced.discard(tid)
            self.stopped.discard(tid)
            self.pending.pop(tid, None)
            return
        if not os.WIFSTOPPED(status):
            self.emit('other-wait', tid=tid, raw_wait_status=status)
            return
        self.traced.add(tid)
        self.stopped.add(tid)
        sig, event = os.WSTOPSIG(status), status >> 16
        if event in (1, 2, 3):
            message = C.c_ulonglong()
            ptrace(GETMSG, tid, data=C.byref(message))
            child = int(message.value)
            self.traced.add(child)
            self.created.add(child)
            parent = identity(tid)
            child_id = identity(child)
            if child_id['tgid'] != self.args.pid:
                self.children.add(child)
            registers = Registers()
            ptrace(GETREGS, tid, data=C.byref(registers))
            regs = {name: getattr(registers, name) for name in REG_NAMES}
            syscall, flags, extra = regs['orig_rax'], None, {}
            if syscall == 56:
                flags = regs['rdi']
            elif syscall == 435:
                try:
                    raw = self.read(tid, regs['rdi'], min(regs['rsi'], 88))
                    flags, = struct.unpack_from('<Q', raw)
                    extra['clone3_bytes'] = raw.hex()
                except (OSError, ValueError, struct.error) as error:
                    extra['clone3_error'] = repr(error)
            self.emit('creation', kernel_event=event, parent=parent, child=child_id,
                      same_process=child_id['tgid'] == self.args.pid, clone_flags=flags,
                      registers=regs, stack=self.stack(tid, regs), **extra)
            if child in self.stopped:
                if child in self.children:
                    self.detach_process_child(child)
                elif not detaching:
                    self.resume(child)
        elif event == 6:
            message = C.c_ulonglong()
            ptrace(GETMSG, tid, data=C.byref(message))
            self.emit('exit-event', identity=identity(tid), exit_wait_status=message.value)
        elif event == 128:
            self.emit('ptrace-stop', tid=tid, signal=sig, detaching=detaching)
            if tid not in self.existing and tid not in self.created and not detaching:
                self.emit('newborn-await-parent', tid=tid)
                return
        elif event:
            self.emit('unexpected-event', tid=tid, kernel_event=event, signal=sig)
            raise RuntimeError('unsupported ptrace event')
        else:
            info = C.create_string_buffer(128)
            try:
                ptrace(GETSIGINFO, tid, data=C.byref(info))
                self.emit('signal-delivery', tid=tid, signal=sig,
                          siginfo=info.raw.hex(), detaching=detaching)
                self.pending[tid] = sig
            except OSError as error:
                if error.errno != errno.EINVAL:
                    raise
                self.emit('group-stop', tid=tid, signal=sig, detaching=detaching)
                if not detaching:
                    ptrace(LISTEN, tid)
                    self.stopped.discard(tid)
                    return
        if tid in self.children:
            self.detach_process_child(tid)
        elif not detaching:
            self.resume(tid, self.pending.get(tid, 0))

    def drain(self, detaching=False):
        activity = False
        deadline = time.monotonic() + .05
        while time.monotonic() < deadline:
            try:
                tid, status = os.waitpid(-1, os.WNOHANG | WALL)
            except ChildProcessError:
                break
            if tid == 0:
                break
            activity = True
            self.handle(tid, status, detaching)
        return activity

    def detach(self):
        deadline = time.monotonic() + 5
        interrupted = set()
        while self.traced and time.monotonic() < deadline:
            for tid in self.traced - self.stopped - interrupted:
                try:
                    ptrace(INTERRUPT, tid)
                    interrupted.add(tid)
                except OSError as error:
                    if error.errno != errno.ESRCH:
                        self.emit('interrupt-error', tid=tid, error=repr(error))
            self.drain(detaching=True)
            for tid in list(self.stopped):
                try:
                    ptrace(DETACH, tid, data=self.pending.get(tid, 0))
                    self.emit('detached', tid=tid, forwarded_signal=self.pending.get(tid, 0))
                    self.traced.discard(tid)
                    self.stopped.discard(tid)
                    self.pending.pop(tid, None)
                except OSError as error:
                    if error.errno != errno.ESRCH:
                        raise
            for tid in list(self.traced):
                try:
                    if identity(tid)['tracer_pid'] != os.getpid():
                        self.traced.discard(tid)
                except FileNotFoundError:
                    self.traced.discard(tid)
            time.sleep(.001)
        self.emit('detach-complete', remaining=sorted(self.traced))
        if self.traced:
            raise RuntimeError('bounded detach did not release every task')

    def run(self):
        try:
            target = identity(self.args.pid)
            assert target['tgid'] == self.args.pid and target['start_ticks'] == self.args.start
            assert target['tracer_pid'] == 0
            p = Path('/proc') / str(self.args.pid)
            self.save('target-before.json', dict(identity=target,
                namespaces={n: os.readlink(p / 'ns' / n) for n in ('pid', 'pid_for_children', 'mnt')},
                environment=(p / 'environ').read_bytes().replace(b'\0', b'\n').decode(errors='replace'),
                maps=(p / 'maps').read_text()))
            self.save('observer.json', dict(identity=identity(os.getpid()), argv=os.sys.argv,
                source_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
                ptrace_options=OPTIONS, duration=self.args.duration, max_events=self.args.max_events))
            # Authenticate only the selected executable before seizing. Other
            # images are hashed when an actual creating stack reaches them.
            selected = 0
            for row in mappings(self.args.pid):
                if (row['inode'] and 'x' in row['permissions'] and
                        row['path'].endswith(tuple(self.args.image_suffix))):
                    self.image(self.args.pid, row)
                    selected += 1
            assert selected, 'selected original executable is not mapped'
            for _ in range(3):
                for task in (p / 'task').iterdir():
                    tid = int(task.name)
                    if tid in self.traced:
                        continue
                    try:
                        found = identity(tid)
                        if found['tracer_pid'] == os.getpid():
                            self.traced.add(tid)
                            continue
                        assert found['tgid'] == self.args.pid and found['tracer_pid'] == 0
                        ptrace(SEIZE, tid, data=OPTIONS)
                        self.traced.add(tid)
                        self.existing.add(tid)
                        self.emit('seized-existing', identity=found)
                    except FileNotFoundError:
                        continue
                    except OSError as error:
                        if error.errno != errno.ESRCH:
                            raise
                self.drain()
            assert identity(self.args.pid)['start_ticks'] == self.args.start
            self.ready = time.monotonic()
            self.save('ready.json', dict(unix_time=time.time(), monotonic=self.ready,
                       tids=sorted(self.traced), target=identity(self.args.pid)))
            while self.traced and not self.stop_requested:
                if time.monotonic() - self.ready >= self.args.duration:
                    break
                if self.counts.get('creation', 0) >= self.args.max_events:
                    break
                if self.args.stop_file and self.args.stop_file.exists():
                    break
                if not self.drain():
                    time.sleep(.001)
        except BaseException as error:
            self.error = repr(error)
            self.emit('observer-error', error=self.error)
        finally:
            try:
                self.detach()
            except BaseException as error:
                self.error = self.error or repr(error)
                self.emit('detach-error', error=repr(error))
            try:
                self.save('target-after.json', identity(self.args.pid))
            except FileNotFoundError:
                self.save('target-after.json', dict(absent=True))
            self.save('images.json', self.images)
            self.save('result.json', dict(error=self.error, counts=self.counts,
                remaining_traced=sorted(self.traced), elapsed_seconds=time.monotonic()-self.started,
                ready_monotonic=self.ready, finished_monotonic=time.monotonic(),
                maximum_creation_events=self.args.max_events))
            self.stream.close()
        return 1 if self.error else 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--pid', type=int, required=True)
    parser.add_argument('--start', required=True)
    parser.add_argument('--duration', type=float, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--max-events', type=int, default=5000)
    parser.add_argument('--image-suffix', action='append', required=True)
    parser.add_argument('--stop-file', type=Path)
    args = parser.parse_args()
    if not 0 < args.duration <= 30 or not 0 < args.max_events <= 10000:
        parser.error('duration must be at most 30 seconds and events at most 10000')
    observer = Observer(args)
    for sig in (signal.SIGTERM, signal.SIGINT):
        signal.signal(sig, lambda *_: setattr(observer, 'stop_requested', True))
    return observer.run()


if __name__ == '__main__':
    raise SystemExit(main())
