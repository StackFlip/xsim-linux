"""Hardware-only fcntl entry/return capture for bootstrap's SQL observer."""
import os
import pathlib
import struct
import time


def install(env, spec):
    import gdb
    state, memory, emit = (env[k] for k in ('state', 'memory', 'emit'))
    state['lock_calls'] = []
    returns = {}

    def inventory(pid):
        root = pathlib.Path('/proc') / str(pid)
        result = {}
        for fd in (root / 'fd').iterdir():
            try:
                path = os.readlink(fd)
                if 'applicationState.db' in path:
                    result[fd.name] = dict(path=path, fdinfo=(root / 'fdinfo' / fd.name).read_text())
            except OSError:
                pass
        return result

    class Returned(gdb.Breakpoint):
        def __init__(self, address, item):
            super().__init__('*%#x' % address, type=gdb.BP_HARDWARE_BREAKPOINT, internal=True)
            self.item = item
        def stop(self):
            if list(gdb.selected_thread().ptid) != self.item['thread']:
                return False
            value = int(gdb.parse_and_eval('$rax')) & ((1 << 64)-1)
            self.item.update(result=value if value < (1 << 63) else value-(1 << 64), returned_unix_time=time.time())
            self.item['after'] = inventory(gdb.selected_inferior().pid)
            emit('LOCK_RETURN', self.item)
            self.enabled = False
            return False

    class Entry(gdb.Breakpoint):
        def __init__(self):
            super().__init__('*%#x' % env['resolve'](spec), type=gdb.BP_HARDWARE_BREAKPOINT, internal=True)
        def stop(self):
            try:
                fd, cmd, arg, rsp = [int(gdb.parse_and_eval('$'+r)) for r in ('rdi','rsi','rdx','rsp')]
                cmd &= 0xffffffff
                if cmd not in (7,8,9,10,90,91,92,93):
                    return False
                pid = gdb.selected_inferior().pid
                path = os.readlink('/proc/%d/fd/%d' % (pid, fd))
                if 'applicationState.db' not in path:
                    return False
                item = dict(fd=fd, cmd=cmd, argument=arg, path=path, thread=list(gdb.selected_thread().ptid), unix_time=time.time())
                try:
                    raw = memory(arg, 40 if cmd in (10,93) else 24)
                    a,b,c,d,e = struct.unpack('<qqihh', raw[:24])
                    item.update(raw=raw.hex(), start=a, length=b, pid=c, type=d, whence=e)
                    if len(raw)==40:
                        item['timeout'] = list(struct.unpack('<qq', raw[24:]))
                except Exception as error:
                    item['argument_error'] = str(error)
                item['before'] = inventory(pid)
                item['proc_locks'] = pathlib.Path('/proc/locks').read_text()
                item['frame_chain'] = env['frames']()
                state['lock_calls'].append(item)
                emit('LOCK_ENTRY', item)
                address = struct.unpack('<Q', memory(rsp,8))[0]
                if address in returns:
                    returns[address].item = item
                    returns[address].enabled = True
                else:
                    returns[address] = Returned(address, item)
            except Exception as error:
                state.setdefault('lock_errors', []).append(str(error))
                emit('LOCK_ERROR', str(error))
            return False
    Entry()
