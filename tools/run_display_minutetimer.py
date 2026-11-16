"""Authenticated SpringBoard minute timer capture on the prepared r6 composition."""
import json
import os
from pathlib import Path
import subprocess
import sys
import threading
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tools.display_container import container_name
from tools import measure_display_render_present as display
from tools import measure_display_threadpolicy as engine

BASE = Path('/mnt/DATA/xsim-linux-cache')
ROOT = Path(os.environ.get('XSIM_RENDER_OUTPUT', BASE / 'display-recorder-composition-20261109-r7'))
PREFIX = Path(os.environ.get('XSIM_RENDER_PREFIX', BASE / 'display-recorder-r7-prefix'))
FOUNDATION = dict(image='/System/Library/PrivateFrameworks/SpringBoardFoundation.framework/SpringBoardFoundation', sha256='3d8425581b237f5adcc91cf6a2981d7fff170e6b3ad7c4a2dbe4e764f3e06cae', text_vm=0, fat_offset=16384)
SPRINGBOARD = dict(image='/System/Library/PrivateFrameworks/SpringBoard.framework/SpringBoard', sha256='388caface0971705884317126bcfe088da9be8bad013482c18a507afc9dfd32a', text_vm=0, fat_offset=16384)


def configuration(process, role='springboard'):
    if role != 'springboard':
        return engine.configuration(process, role)
    cfg = dict(FOUNDATION, pid=process['pid'], start_ticks=process['start'], images={'sb': SPRINGBOARD}, profile_threads=True, sample_interval=2, max_events=100000)
    s = cfg['stages'] = {}
    s['deadline'] = dict(vm=0xce06e, capture=dict(timespec='opaque(rbp-0xb0,16)', continuous='word(rbp-0x88)', deadline='word(r14) if r14 else None', wall_out='opaque(r12,8)', timebase='opaque(slide+0x13a8c8,8)', clocks='host_clocks()', continuous_base='opaque(0x7fffffe000c0,8)'))
    s['arm'] = dict(vm=0x1f666, selected_only=True, remember=True, capture=dict(timer='rdi', port='word(rdi) & 0xffffffff', flags='rsi', deadline='rdx', leeway='rcx', timer_bytes='opaque(rdi,40)', clocks='host_clocks()'), next_address='word(rsp)', add=['arm_return'])
    s['arm_return'] = dict(vm=0, selected_only=True, capture=dict(raw_return='rax & 0xffffffff', arm="saved['arm']"), remove=['deadline','on_timer'], static_add=['arm','on_timer'])
    s['cf_delivery'] = dict(vm=0x1f5c6, selected_only=True, once=False, capture=dict(message='opaque(rsi,48 if rdx >= 48 else rdx)', message_size='rdx', timer='rcx'))
    s['on_timer'] = dict(vm=0xce49c, selected_only=True, capture=dict(provider='rdi'), static_add=['deadline'])
    s['update_items'] = dict(image='sb', vm=0xacb6c3, once=False, selected_only=True, capture=dict(aggregator='rdi', date='rdx', wrapper='word(rdi+0x2180)', token='word(rdi+0x2188)', time_string='word(rdi+0x2198)', date_string='word(rdi+0x21a8)'))
    # The first deadline sample selects the main thread for all following sites.
    s['deadline']['select_thread'] = True
    cfg['initial'] = ['deadline','arm','cf_delivery','update_items']
    return cfg


def render(config, source_root=None):
    script = engine.render(config, source_root)
    script = script.replace('def evaluate(expression, registers):', "def host_clocks():\n    return dict(realtime_ns=time.clock_gettime_ns(time.CLOCK_REALTIME), monotonic_ns=time.clock_gettime_ns(time.CLOCK_MONOTONIC))\ndef evaluate(expression, registers):")
    return script.replace('word=word, string=string,', 'host_clocks=host_clocks, word=word, string=string,')


def observe():
    display.ROOT.mkdir(parents=True, exist_ok=True)
    display.select_lifecycle()
    display.observer.render = render
    display.lifecycle.observe(configuration_factory=configuration,
        role_pairs=[('springboard','System/Library/CoreServices/SpringBoard.app/SpringBoard')], add_mapped_images=False)


def select_composition():
    original = display.select_lifecycle
    def select():
        original()
        if os.environ.get('XSIM_DISPLAY_DATA_SNAPSHOTS') == '1':
            display.lifecycle.D += ['XSIM_DISPLAY_DATA_SNAPSHOTS=1']
        display.lifecycle.SERVICE_LABELS += ('com.apple.iconservices.iconservicesagent',)
        display.lifecycle.ORIGINAL_SERVICE_LABELS += ('com.apple.iconservices.iconservicesagent',)
    display.select_lifecycle = select


def validate():
    select_composition()
    display.select_lifecycle()
    display.lifecycle.validate_composition()


def execute():
    select_composition()
    def validate_in_container():
        subprocess.run(['docker','exec','--user','root',container_name(),'env',
            'XSIM_DISPLAY_SYSTEMSTATUS=1','XSIM_BUILD_OUTPUT='+os.environ.get('XSIM_BUILD_OUTPUT',''),'XSIM_DISPLAY_CONTAINER='+container_name(),'XSIM_RENDER_OUTPUT='+str(ROOT),
            'XSIM_RENDER_PREFIX='+str(PREFIX),'python3',str(Path(__file__).resolve()),'validate'],check=True)
    recorded = display.lifecycle.command
    def command(label, argv, timeout=120, check=True):
        if label == 'entry':
            argv = [*argv[:-1], ROOT/'installed-report.json']
        if label.startswith('install-') and argv[:2] == ['docker', 'cp']:
            destination = str(argv[3]).split(':', 1)[1]
            argv = ['docker', 'exec', '--user', 'root', container_name(), 'cp', str(argv[2]), destination]
        return recorded(label, argv, timeout, check)
    display.lifecycle.command = command
    display.lifecycle.validate_composition = validate_in_container
    display.execute_passive()


def capture_stop(events, now_ns, home_at, now, boundaries=5):
    """Wait for home boundaries or thirty minutes after the first arm."""
    arms = [row for row in events if row['kind'] == 'arm']
    if home_at is not None and int(now//60)-int(home_at//60) >= boundaries:
        return 'minute-boundaries-after-home'
    if home_at is None and arms:
        first = arms[0].get('clocks', {}).get('monotonic_ns')
        if first is not None and now_ns - first >= 1800_000_000_000:
            return '30-minutes-after-first-arm-without-home'
    return None


def request_observer_stop(root):
    """A container handoff may already own this marker; do not retouch it."""
    marker = Path(root)/'application-followup/observer-stop'
    if not marker.exists():
        marker.touch()


def launch():
    from tools.run_display_savedreply import process_cpu, qemu_cpu
    from tools.measure_display_clockstop import ClockStop
    root = ROOT
    (root/'application-followup').mkdir(exist_ok=True)
    gate = subprocess.run(['pgrep','-af','[u]nittest|[m]easure_|[o]bserve_'], capture_output=True, text=True)
    floor = subprocess.run(['python3','tools/disk_floor.py'], capture_output=True, text=True)
    load = os.getloadavg()
    display.save(root/'minutetimer-gate.json', dict(command=gate.args, exit_code=gate.returncode, stdout=gate.stdout, stderr=gate.stderr, load=load, floor=dict(command=floor.args, exit_code=floor.returncode, stdout=floor.stdout, stderr=floor.stderr), unix=time.time()))
    if gate.returncode != 1 or load[0] >= 6 or floor.returncode:
        return 2
    env = dict(os.environ, XSIM_RENDER_OUTPUT=str(ROOT), XSIM_RENDER_PREFIX=str(PREFIX), XSIM_DISPLAY_KEEP_SERVING='1', XSIM_DISPLAY_SYSTEMSTATUS='1', XSIM_DISPLAY_FRAME_CAPTURE='1', XSIM_DISPLAY_HOST_PROVIDER=str(BASE/'display-sfb-lookup-20261109-r2/provider'), XSIM_DISPLAY_DESKTOP=os.environ.get('XSIM_DISPLAY_DESKTOP', ':1'), XSIM_DISPLAY_DATA_SNAPSHOTS='1')
    started = time.time()
    cmd = ['setsid','nohup',sys.executable,str(Path(__file__).resolve()),'execute']
    child = subprocess.Popen(cmd, env=env, stdout=(root/'lifecycle.stdout').open('wb'), stderr=(root/'lifecycle.stderr').open('wb'))
    display.save(root/'launch.json', dict(command=cmd, environment={k:v for k,v in env.items() if k.startswith('XSIM_')}, pid=child.pid, unix=started))
    cmd = ['setsid','nohup','docker','exec','--user','root',container_name(),'env','XSIM_DISPLAY_KEEP_SERVING=1','XSIM_RENDER_OUTPUT='+str(root/'application-followup'),'XSIM_RENDER_PREFIX='+str(PREFIX),'python3',str(Path(__file__).resolve()),'observe']
    watcher = subprocess.Popen(cmd, stdout=(root/'followup.stdout').open('wb'), stderr=(root/'followup.stderr').open('wb'))
    display.save(root/'followup-launch.json',dict(command=cmd,pid=watcher.pid,unix=time.time()))
    clock = ClockStop(root)
    home_at = None
    input_controller = None
    if os.environ.get('XSIM_HOME_INPUT') == '1':
        from tools.run_display_home_input import InputController
        input_controller = InputController(root, env['XSIM_DISPLAY_DESKTOP'])
    while child.poll() is None:
        clock.check(time.time())
        if clock.home and home_at is None:
            home_at = time.time()
        events = []
        trace = root/'application-followup/observe-springboard/stdout'
        if trace.exists():
            for line in trace.read_text(errors='replace').splitlines():
                if line.startswith('XSIM_REGISTRATION_EVENT '):
                    try: events.append(json.loads(line.split(' ', 1)[1]))
                    except ValueError: pass
        reason = capture_stop(events, time.monotonic_ns(), home_at, time.time(),
                              int(os.environ.get('XSIM_MINUTE_BOUNDARIES', '3')))
        if input_controller is not None:
            try:
                reason = input_controller.check(clock.home, events)
            except Exception as error:
                display.save(root/'input-error.json', dict(error=repr(error), unix=time.time()))
                reason = 'input-controller-error'
        if reason and not (root/'minute-boundaries.json').exists():
            display.save(root/'minute-boundaries.json',dict(home_unix=home_at,stop_unix=time.time(),reason=reason))
            if not (root/'finish').exists():
                (root/'finish').touch()
        with (root/'host-load.jsonl').open('a') as stream:
            stream.write(json.dumps(dict(unix=time.time(),load=os.getloadavg(),process_cpu=process_cpu(),qemu_cpu=qemu_cpu()))+'\n')
        time.sleep(10)
    if input_controller is not None:
        input_controller.close()
    request_observer_stop(root)
    watcher.wait(timeout=60)
    from tools.display_data_snapshots import snapshot
    snapshot(root, 'shutdown')
    display.save(root/'launcher-result.json',dict(exit_code=child.returncode,elapsed_seconds=time.time()-started,observer_exit_code=watcher.poll(),unix=time.time()))
    return child.returncode


if __name__ == '__main__':
    raise SystemExit({'launch':launch,'execute':execute,'observe':observe,'validate':validate}[sys.argv[1]]())
