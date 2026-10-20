"""Observe syscall 440 arguments without changing its result or guest memory."""
from tools.aux_timer_observer import SIGNAL_POLICY


def script(pid=None, image_sha=None, ready=None, fixture=False):
    if not fixture and (not isinstance(pid, int) or pid <= 0 or not image_sha or not ready):
        raise ValueError('Provide the actual process, frozen image hash and readiness path')
    setup = 'file {binary}\n' if fixture else f'attach {pid}\n'
    text = (SIGNAL_POLICY + 'handle SIGSTOP nostop noprint nopass\n'
            'handle SIGCONT nostop noprint pass\n' + setup +
            'python\nimport gdb, json, pathlib, sys\n')
    if not fixture:
        text += "sys.path.insert(0, '/workspace')\nfrom tools.observer_mapped_image import checked_image_site\n"
    text += '''class MemorystatusBreakpoint(gdb.Breakpoint):
    def stop(self):
        number = int(gdb.parse_and_eval('$rax'))
        if number != 440:
            return False
        registers = {name:int(gdb.parse_and_eval('$' + name))
                     for name in ('rdi','rsi','rdx','rcx','r8','rsp','rip')}
        record = dict(syscall=number, command=registers['rdi'] & 0xffffffff,
                      pid=registers['rsi'] & 0xffffffff,
                      flags=registers['rdx'] & 0xffffffff,
                      buffer=registers['rcx'], buffersize=registers['r8'],
                      registers=registers,
                      thread=gdb.selected_thread().ptid)
        print('XSIM_MEMORYSTATUS_CALL ' + json.dumps(record))
        print(gdb.execute('bt 12', to_string=True))
        return False
armed = False
catch_number = None
def maybe_arm():
    global armed
    if armed:
        return
    inferior = gdb.selected_inferior()
    if not inferior.pid:
        return
'''
    if fixture:
        text += "    address = int(gdb.parse_and_eval('&observer_site'))\n"
    else:
        text += f'''    maps = pathlib.Path('/proc/{pid}/maps').read_text()
    rows = [line.split(maxsplit=5) for line in maps.splitlines()
            if line.endswith('/libsystem_kernel.dylib') and 'r-xp' in line]
    if not rows:
        return
    if len(rows) != 1:
        raise RuntimeError('Ambiguous executable kernel mapping')
    row = rows[0]
    address = int(row[0].split('-')[0],16) - int(row[2],16) + 0x50070
    checked = checked_image_site({pid}, maps, '/libsystem_kernel.dylib', address,
        {image_sha!r}, inferior.read_memory)
    print('XSIM_MEMORYSTATUS_SITE ' + json.dumps(checked))
'''
    text += '''    MemorystatusBreakpoint('*' + hex(address))
    armed = True
    gdb.execute('disable ' + str(catch_number))
    print('XSIM_MEMORYSTATUS_ARMED')
end
catch syscall mmap
python
catch_number = gdb.breakpoints()[-1].number
end
commands
silent
python
maybe_arm()
end
continue
end
'''
    if not fixture:
        text += f'python pathlib.Path({str(ready)!r}).write_text("ready\\n")\n'
    text += 'run\n' if fixture else 'continue\n'
    text += 'info registers\n' if fixture else ''
    return text + 'quit\n'
