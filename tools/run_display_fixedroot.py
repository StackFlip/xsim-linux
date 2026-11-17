"""One fixed-root lifetime, passive census and one private Qt Settings tap."""
from tools.display_container import container_name
import json
import os
import re
from pathlib import Path
import subprocess
import sys
import time
from tools.display_data_snapshots import command
from tools.run_display_home_input import point,private_display


def symptom(text):
    """Only terminal launch evidence; importer diagnostics also occur on success."""
    for line in text.splitlines():
        if 'Preferences' not in line or 'during system shutdown' in line:continue
        if ('job state = spawn failed' in line or 'exited due to' in line or
            ('posix_spawn' in line and 'failed' in line) or
            re.search(r'internal event: INIT, code = [1-9][0-9]*',line)):
            return line
    return None


def follow_handshake(root):
    """Extend the app window only after its server-side handshake is logged."""
    from tools.display_preferences_watch import PREDICATES
    path = Path(root)/'ui-logs/com.apple.SpringBoard.stderr.log'
    return path.exists() and re.search(PREDICATES['handshake'], path.read_text(errors='replace')) is not None


def execute():
    from tools import run_display_minutetimer as clock
    clock.execute()


def check_private_markers(root):
    """Refuse reused stop state before starting any observer or live process."""
    root = Path(root).resolve()
    names = ('finish', 'observer-stop', 'notify-stop', 'census-stop', 'candidate/stop',
             'application-followup/observer-stop')
    paths = [root / name for name in names]
    stale = [str(path) for path in paths if path.exists() or path.is_symlink()]
    receipt = dict(root=str(root), markers=[str(path) for path in paths],
                   stale=stale, unix=time.time())
    (root/'marker-preflight.json').write_text(json.dumps(receipt, indent=2))
    if stale:
        raise RuntimeError('stale stop markers: ' + ', '.join(stale))
    return receipt


def request_stop(path):
    """A container may have already created this marker as root."""
    if not path.exists():
        path.touch()


class HomeWait:
    """Bound home startup by SpringBoard log progress and a monotonic cap."""
    def __init__(self, root, started):
        self.root = Path(root)
        self.started = self.advanced = started
        self.signature = None

    def check(self, now):
        path = self.root/'ui-logs/com.apple.SpringBoard.stderr.log'
        try:
            stat = path.stat()
            signature = (stat.st_ino, stat.st_size)
        except FileNotFoundError:
            signature = None
        if signature is not None and signature != self.signature and signature[1]:
            self.advanced = now
        self.signature = signature
        elapsed, idle = now-self.started, now-self.advanced
        reason = None
        if elapsed >= 1800:
            reason = 'SpringBoard home not recognized within 1800 seconds'
        elif idle >= 300:
            reason = 'SpringBoard log has not advanced for 300 seconds without home'
        (self.root/'home-wait.json').write_text(json.dumps(dict(
            elapsed_seconds=elapsed, idle_seconds=idle, log_signature=signature,
            reason=reason), indent=2))
        return reason


def detach(root, argv=None):
    """Keep the controller and all its host children outside the agent session."""
    root = Path(root)
    args = ['nohup', *(argv or [sys.executable, '-m', 'tools.run_display_fixedroot', 'launch'])]
    with (root/'controller.stdout').open('wb') as out, (root/'controller.stderr').open('wb') as err:
        child = subprocess.Popen(args, stdin=subprocess.DEVNULL, stdout=out,
                                 stderr=err, start_new_session=True)
    (root/'detached-launch.json').write_text(json.dumps(dict(
        command=args, pid=child.pid, unix=time.time(), start_new_session=True,
        environment={k:v for k,v in os.environ.items() if k.startswith('XSIM_')}), indent=2))
    return child.pid


def pending_settings_point(frame):
    """A home label can arrive one frame before its icon pixels."""
    try:
        return point(frame, 'Settings')
    except ValueError:
        return None


def launch(root):
    from tools.measure_display_clockstop import ClockStop
    root=Path(root);started=time.time()
    home_wait=HomeWait(root, time.monotonic())
    check_private_markers(root)
    if os.environ.get('XSIM_CLEAN_GATE') == '1':
        from tools.run_display_suite_gate import suite_processes
        ps = subprocess.run(['ps', '-eo', 'pid,ppid,lstart,args'], capture_output=True, text=True)
        active = suite_processes()
        floor = subprocess.run([sys.executable, 'tools/disk_floor.py'], capture_output=True, text=True)
        (root/'clean-launch-gate.json').write_text(json.dumps(dict(unix=time.time(), active=active, ps=dict(command=ps.args, exit_code=ps.returncode, stdout=ps.stdout, stderr=ps.stderr), disk=dict(command=floor.args, exit_code=floor.returncode, stdout=floor.stdout, stderr=floor.stderr)), indent=2))
        if active or floor.returncode or ps.returncode:
            raise RuntimeError('clean launch gate refused')
    env=dict(os.environ,XSIM_DISPLAY_KEEP_SERVING='1',XSIM_DISPLAY_SYSTEMSTATUS='1',XSIM_DISPLAY_FRAME_CAPTURE='1',XSIM_DISPLAY_HOST_PROVIDER=os.environ.get('XSIM_DISPLAY_HOST_PROVIDER','/mnt/DATA/xsim-linux-cache/display-sfb-lookup-20261109-r2/provider'),XSIM_DISPLAY_DATA_SNAPSHOTS='1')
    xvfb=subprocess.Popen(['Xvfb','-displayfd','1','-screen','0','480x800x24','-nolisten','tcp','-noreset'],stdout=subprocess.PIPE,stderr=(root/'private-xvfb.stderr').open('w'),text=True)
    display=private_display(':'+xvfb.stdout.readline().strip());env['XSIM_DISPLAY_DESKTOP']=display
    census=subprocess.Popen(['docker','exec','--user','root',container_name(),'python3','-m','tools.display_process_census',str(root)],stdout=(root/'census.stdout').open('w'),stderr=(root/'census.stderr').open('w'))
    child=None;tap=None;reason=None;watch=ClockStop(root)
    passive=None
    notify=None
    interaction=None
    if os.environ.get("XSIM_SETTINGS_INTERACT") == "1":
        from tools.display_settings_interact import SettingsInteraction
        interaction=SettingsInteraction(root, os.environ.get("XSIM_SETTINGS_SECOND_BOOT") == "1")
    process_fault=None
    if os.environ.get('XSIM_PROCESS_FAULT'):
        from tools.display_general_fault import ProcessFault
        process_fault=ProcessFault(root,os.environ['XSIM_PROCESS_FAULT'])
    general=None
    if os.environ.get("XSIM_GENERAL_FAULT") == "1":
        from tools.display_general_fault import GeneralFault
        general=GeneralFault(root)
    if os.environ.get("XSIM_PREFERENCES_WATCH") == "1":
        passive=subprocess.Popen(["docker","exec","--user","root",container_name(),"python3","-m","tools.display_preferences_watch",str(root)],stdout=(root/"preferences-watch.stdout").open("w"),stderr=(root/"preferences-watch.stderr").open("w"))
    if os.environ.get('XSIM_NOTIFY_TIMING') == '1':
        args=['docker','exec','--user','root',container_name(),'env', *[k+'='+v for k,v in os.environ.items() if k.startswith('XSIM_')], 'python3','-m','tools.display_notify_timing']
        notify=subprocess.Popen(args, stdout=(root/'notify.stdout').open('w'), stderr=(root/'notify.stderr').open('w'))
        (root/'notify-command.json').write_text(json.dumps(dict(command=args, unix=time.time())))
    prefix=Path(os.environ['XSIM_RENDER_PREFIX'])
    launchlog=prefix/'private/var/tmp/org.xsim.device.43b7326b-fa62-45de-8bdf-7836e1d245ca.launchd_sim/launchd.log'
    baseline=subprocess.run(['docker','exec','--user','root',container_name(),'cat',str(launchlog)],capture_output=True).stdout
    offset=len(baseline)
    try:
        deadline=time.monotonic()+30
        while not (root/'census-ready').exists():
            if census.poll() is not None or time.monotonic()>deadline:raise RuntimeError('census failed before launch')
            time.sleep(.1)
        args=[sys.executable,'-m','tools.run_display_fixedroot','execute']
        child=subprocess.Popen(args,env=env,stdout=(root/'lifecycle.stdout').open('w'),stderr=(root/'lifecycle.stderr').open('w'))
        command_env=dict(os.environ,DISPLAY=display)
        (root/'launch.json').write_text(json.dumps(dict(command=args,environment={k:v for k,v in env.items() if k.startswith('XSIM_')},pid=child.pid,unix=started),indent=2))
        while child.poll() is None:
            # Preserve complete launchd diagnostics throughout startup and shutdown.
            logs=list(root.glob('logs/*launchd*.log'))+list(root.glob('ui-logs/*runningboard*.log'))
            logread=subprocess.run(['docker','exec','--user','root',container_name(),'cat',str(launchlog)],capture_output=True)
            if len(logread.stdout)<offset:offset=0
            (root/'launchd-live.log').write_bytes(logread.stdout)
            text=logread.stdout[offset:].decode(errors='replace')+'\n'+'\n'.join(p.read_text(errors='replace') for p in logs)
            if tap:
                reason=symptom(text)
                if reason:break
            if process_fault:
                reason=process_fault.check()
                if reason:break
            if general:
                reason=general.check()
                if reason:break
            if interaction and tap:
                reason=interaction.check(time.time())
                if reason:break
            watch.check(time.time())
            if os.environ.get('XSIM_NOTIFY_PAUSE') == '1' and not watch.home:
                from tools.display_notify_pause import stop_reason
                reason = stop_reason(root)
                if reason:break
            if not watch.home:
                reason=home_wait.check(time.monotonic())
                if reason:break
            if watch.home and tap is None:
                rows=[json.loads(l) for l in (root/'frames/manifest.jsonl').read_text().splitlines()]
                frame=root/'frames'/rows[-1]['file'];geometry=pending_settings_point(frame)
                if geometry is None:
                    if time.time()-started > 2700:
                        reason='Settings icon not ready within observation deadline';break
                    time.sleep(2)
                    continue
                ids=command(root,'window-Settings',['xdotool','search','--name','^iOS runtime display'],env=command_env).stdout.split()
                if len(ids)!=1:raise RuntimeError('ambiguous Qt window')
                wid=ids[0]
                command(root,'geometry-Settings',['xdotool','windowsize',wid,'480','800','windowmove',wid,'0','0'],env=command_env)
                command(root,'move-Settings',['xdotool','mousemove','--window',wid,*map(str,geometry['point'])],env=command_env)
                tap=time.time()
                try:
                    command(root,'down-Settings',['xdotool','mousedown','1'],env=command_env);time.sleep(.1)
                finally:command(root,'up-Settings',['xdotool','mouseup','1'],env=command_env)
                (root/'tap.json').write_text(json.dumps(dict(unix=tap,geometry=geometry,display=display,window=wid)))
            if census.poll() is not None:raise RuntimeError('passive census exited')
            extended = os.environ.get('XSIM_PREFERENCES_FOLLOW_HANDSHAKE') == '1' and follow_handshake(root)
            if time.time()-started>2700 or tap and time.time()-tap>300 and not extended:
                reason='bounded observation deadline';break
            time.sleep(2)
    finally:
        (root/'stop-reason.json').write_text(json.dumps(dict(reason=reason,unix=time.time(),tap=tap)))
        request_stop(root/'finish')
        request_stop(root/'notify-stop')
        if notify:notify.wait(timeout=40)
        if passive:passive.wait(timeout=30)
        if child:child.wait(timeout=240)
        final_args=['docker','exec','--user','root',container_name(),'cat',str(launchlog)]
        result=subprocess.run(final_args,capture_output=True,text=True)
        (root/'launchd-final-read.json').write_text(json.dumps(dict(command=final_args,exit_code=result.returncode,stdout=result.stdout,stderr=result.stderr,unix=time.time())))
        request_stop(root/'census-stop');census.wait(timeout=30)
        xvfb.terminate();xvfb.wait(timeout=10)
        (root/'fixedroot-result.json').write_text(json.dumps(dict(exit_code=None if child is None else child.returncode,census_exit=census.returncode,xvfb_exit=xvfb.returncode,elapsed=time.time()-started,reason=reason,tap=tap),indent=2))

if __name__=='__main__':
    if sys.argv[1]=='execute':execute()
    elif sys.argv[1]=='detach':detach(os.environ['XSIM_RENDER_OUTPUT'])
    else:launch(os.environ['XSIM_RENDER_OUTPUT'])
