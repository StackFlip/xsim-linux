"""One stopped stack capture, sharing the signal policy tested on a host fixture."""
from tools.aux_timer_observer import SIGNAL_POLICY


def script(pid=None, fixture=False):
    if (pid is None) == (not fixture):
        raise ValueError('Choose an actual attach PID or the synthetic fixture')
    text = SIGNAL_POLICY
    if fixture:
        text += '''break marker
commands
silent
printf "observer-breakpoint\\n"
continue
end
run
'''
    else:
        if not isinstance(pid, int) or pid <= 0:
            raise ValueError('Invalid actual process ID')
        text += f'attach {pid}\n'
    text += '''thread apply all bt full
info registers
python
import gdb, json, struct
inferior = gdb.selected_inferior()
def bounded_memory(label, address, length):
    try:
        data = bytes(inferior.read_memory(address, length))
        print("XSIM_STACK_MEMORY " + json.dumps(dict(label=label, address=address, data=data.hex())))
        return data
    except (gdb.error, OverflowError, ValueError) as error:
        print("XSIM_STACK_MEMORY " + json.dumps(dict(label=label, address=address, error=str(error))))
        return None
for register in ('rsp', 'rbp', 'rsi'):
    bounded_memory(register, int(gdb.parse_and_eval('$' + register)), 384)
frame = int(gdb.parse_and_eval('$rbp'))
for level in range(8):
    data = bounded_memory('frame-' + str(level), frame - 512, 528)
    if data is None:
        break
    previous, returned = struct.unpack_from('<QQ', data, 512)
    print("XSIM_STACK_FRAME " + json.dumps(dict(level=level, frame=frame, previous=previous, returned=returned)))
    if previous <= frame or previous - frame > 65536:
        break
    frame = previous
end
'''
    if not fixture:
        text += 'detach\n'
    return text + 'quit\n'
