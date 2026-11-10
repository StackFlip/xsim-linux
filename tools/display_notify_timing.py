"""Bounded, authenticated timezone RPC observations using the qualified renderer."""
import time
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from tools.display_preferences_watch import identities
from tools import measure_display_threadpolicy as engine
from tools import measure_display_render_present as display

render = engine.render
NOTIFY = dict(image='/usr/lib/system/libsystem_notify.dylib', sha256='0d730187419b58ca5f5f86c57eb2f4295f302b288b4c1b8b0ba4470006b284eb', text_vm=0, fat_offset=16384)
LIBC = dict(image='/usr/lib/system/libsystem_c.dylib', sha256='a9c74bab7c339a1b7402366d89c4632d677151a4938c868595ba4f9085787928', text_vm=0, fat_offset=16384)
NOTIFYD = dict(image='/usr/sbin/notifyd', sha256='156e4931f7bf05d45f7292e44d1a7dfebfefdd3eadbc280c15dde9a5cde87734', text_vm=0x100000000, fat_offset=16384)


SPRINGBOARD_PID = 0


def configuration(process, role):
    cfg = dict(NOTIFY if role == 'springboard' else NOTIFYD, pid=process['pid'], start_ticks=process['start'], images={}, stages={}, max_events=160, profile_threads=False, sample_interval=10)
    if role == 'springboard':
        cfg['images']['libc'] = LIBC
        main = "thread_birth()['ptid'][1] == %d" % process['pid']
        cfg['stages'] = {
            'register': dict(image='libc', vm=0x52529, once=False, accept=main, remember=True, capture=dict(name='string(rdi)', token_out='rsi')),
            'registered': dict(image='libc', vm=0x5252e, once=False, accept=main+" and 'register' in saved", capture=dict(status='rax & 0xffffffff', token="word(saved['register']['token_out']) & 0xffffffff", registration="saved['register']")),
            'send': dict(vm=0x7b95, once=False, accept=main, remember=True, capture=dict(message='rdi', bytes='opaque(rdi,36)', options='rsi', send_size='rdx', receive_size='rcx', reply_port='r8', timeout='r9')),
            'reply': dict(vm=0x7b9a, once=False, accept=main+" and 'send' in saved", capture=dict(transport='rax & 0xffffffff', bytes="opaque(saved['send']['message'],52)", request="saved['send']")),
        }
    else:
        cfg['stages'] = {
            'handler': dict(vm=0x10000886a, once=False, accept='word(rdi+76) & 0xffffffff == '+str(SPRINGBOARD_PID), capture=dict(request='opaque(rdi,100)', reply_address='rsi')),
            'reply_constructed': dict(vm=0x10000899c, once=False, accept='word(r15) & 0xffffffff == '+str(SPRINGBOARD_PID), capture=dict(reply='opaque(rbx,44)', client_pid='word(r15) & 0xffffffff', token='r14 & 0xffffffff')),
        }
    cfg['initial'] = list(cfg['stages'])
    return cfg


def main():
    global SPRINGBOARD_PID
    display.select_lifecycle()
    while not (display.ROOT/'notify-stop').exists():
        row=identities(display.ROOT/'process-census.jsonl').get('SpringBoard')
        if row:
            SPRINGBOARD_PID=row['pid']
            break
        time.sleep(.1)
    else:
        return
    display.observer.render = render
    display.lifecycle.observe(configuration_factory=configuration, role_pairs=[('notifyd','usr/sbin/notifyd'), ('springboard','System/Library/CoreServices/SpringBoard.app/SpringBoard')], add_mapped_images=False, stop_path=display.ROOT/'notify-stop')


if __name__ == '__main__':
    main()
