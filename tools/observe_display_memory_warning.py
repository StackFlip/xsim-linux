#!/usr/bin/env python3
"""Signal-transparent Linux syscall observation, with no debugger namespace helper."""
import argparse
import json
import os
from pathlib import Path
import signal
import subprocess
import time
from run_display_owned_server import enable_subreaper, identity


def attach(pid, output, timeout=120):
    out = Path(output); out.mkdir(parents=True, exist_ok=True)
    enable_subreaper()
    before = identity(pid)
    proc = Path('/proc') / str(pid)
    for name in ('stat', 'cmdline', 'environ', 'maps', 'mountinfo'):
        (out / ('before-' + name)).write_bytes((proc / name).read_bytes())
    argv = ['strace', '-f', '-yy', '-ttt', '-s', '4096', '-e',
            'trace=open,openat,close,fstat,newfstatat,fcntl',
            '-o', str(out / 'syscalls.log'), '-p', str(pid)]
    started = time.time(); fds = {}; detached = False
    with (out/'stdout').open('wb') as stdout, (out/'stderr').open('wb') as stderr:
        tracer = subprocess.Popen(argv, stdout=stdout, stderr=stderr)
        while tracer.poll() is None:
            try:
                status = (proc/'status').read_text()
                if f'TracerPid:\t{tracer.pid}' in status and not (out/'attached.json').exists():
                    (out/'attached.json').write_text(json.dumps(dict(target=before, tracer=identity(tracer.pid), unix=time.time())))
                for fd in (proc/'fd').iterdir():
                    target = os.readlink(fd)
                    if 'memory_warning_simulation' not in target:
                        continue
                    st = fd.stat(); key = f'{fd.name}-{st.st_dev}-{st.st_ino}'
                    if key not in fds:
                        fds[key] = dict(fd=int(fd.name), path=target, dev=st.st_dev, ino=st.st_ino,
                                        mode=st.st_mode, uid=st.st_uid, gid=st.st_gid, size=st.st_size,
                                        fdinfo=(proc/'fdinfo'/fd.name).read_text(), unix=time.time(),
                                        identity=identity(pid), maps=(proc/'maps').read_text())
                        (out/'opened-objects.json').write_text(json.dumps(fds, indent=2))
            except (FileNotFoundError, ProcessLookupError):
                pass
            if time.time()-started > timeout and not detached:
                tracer.send_signal(signal.SIGINT); detached = True
            time.sleep(.005)
        code = tracer.wait()
    reaped=[]
    while True:
        try:
            child, status=os.waitpid(-1, os.WNOHANG)
        except ChildProcessError:
            break
        if not child:
            raise RuntimeError('observer has a surviving child')
        reaped.append(dict(pid=child,status=status))
    receipt=dict(command=argv, target=before, exit_code=code, started_unix=started,
                 elapsed_seconds=time.time()-started, detached=detached, echild=True, reaped=reaped)
    (out/'command.json').write_text(json.dumps(receipt,indent=2))
    return 0 if detached and code == -signal.SIGINT else code


def registration_loading_ready(target):
    """Delay ptrace until Foundation has loaded, before CoreServices registration."""
    log = Path(target.removeprefix('/Volumes/SystemRoot')).parent/'client-main.log'
    try: return b'foundation_load_return=' in log.read_bytes()
    except FileNotFoundError: return False


def main():
    p=argparse.ArgumentParser();p.add_argument('--pid',type=int);p.add_argument('--target');p.add_argument('--output',required=True)
    a=p.parse_args();out=Path(a.output);out.mkdir(parents=True,exist_ok=True)
    if a.pid: return attach(a.pid,out)
    (out/'ready.json').write_text(json.dumps(dict(unix=time.time(),target=a.target)))
    deadline=time.monotonic()+180
    while time.monotonic()<deadline:
        for proc in Path('/proc').iterdir():
            if not proc.name.isdigit(): continue
            try:
                if (proc/'cmdline').read_bytes().split(b'\0')[0] == os.fsencode(a.target) and registration_loading_ready(a.target):
                    return attach(int(proc.name),out)
            except (OSError,ValueError): pass
        time.sleep(.005)
    raise TimeoutError('target not observed')

if __name__=='__main__': raise SystemExit(main())
