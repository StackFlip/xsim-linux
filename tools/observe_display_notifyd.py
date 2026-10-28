#!/usr/bin/env python3
"""Observe an authenticated display notifyd lifetime and preserve natural signals/exit."""
import argparse
import json
import os
from pathlib import Path
import signal
import subprocess
import time
from run_display_owned_server import enable_subreaper, identity


def attach(pid, output, timeout=120, expected_birth=None):
    out = Path(output); out.mkdir(parents=True, exist_ok=True)
    enable_subreaper()
    before = identity(pid)
    if expected_birth is not None and before['birth'] != expected_birth:
        raise ValueError('target lifetime changed before attach')
    for task in (Path('/proc')/str(pid)/'task').iterdir():
        if int(next(l.split()[1] for l in (task/'status').read_text().splitlines() if l.startswith('TracerPid:'))):
            raise ValueError('target already traced')
    proc = Path('/proc') / str(pid)
    for name in ('stat', 'cmdline', 'environ', 'maps', 'mountinfo'):
        (out / ('before-' + name)).write_bytes((proc / name).read_bytes())
    argv = ['strace', '-f', '-i', '-yy', '-ttt', '-s', '4096', '-e',
            'trace=execve,exit,exit_group,open,openat,fstat,newfstatat,kill,tgkill,rt_sigqueueinfo,rt_tgsigqueueinfo',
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



def mach_startup_ready(raw, pid):
    return ("Received call #38 (dserver_callnum_mach_msg_overwrite) from PID "+str(pid)+" (") in raw


def main():
    from run_display_ls_client import MainSpec, authenticate, digest_file, PendingMain
    p=argparse.ArgumentParser();p.add_argument('--output',required=True)
    a=p.parse_args();out=Path(a.output);out.mkdir(parents=True,exist_ok=False)
    rt=Path('/ios-mount-root/root/Library/Developer/CoreSimulator/Profiles/Runtimes/iOS 26.5.simruntime/Contents/Resources/RuntimeRoot')
    target='/Volumes/SystemRoot/mnt/DATA/xsim-linux-cache/display-lsd-r10-overlay/usr/sbin/notifyd'
    spec=MainSpec(str(rt/'usr/sbin/notifyd'),'156e4931f7bf05d45f7292e44d1a7dfebfefdd3eadbc280c15dde9a5cde87734','505f1cc86007315ea096a9538c3e7a09',(target,),digest_file('/usr/libexec/darling/usr/libexec/darling/mldr'))
    (out/'ready.json').write_text(json.dumps(dict(unix=time.time(),target=target,scope='notifyd only; no loader ancestor ptrace')))
    seen=set();deadline=time.monotonic()+380
    log=Path('/mnt/DATA/xsim-linux-cache/display-l10-prefix/private/var/log/dserver.log')
    while time.monotonic()<deadline and not(out/'stop').exists():
        for proc in Path('/proc').iterdir():
            if not proc.name.isdigit():continue
            try:
                if (proc/'cmdline').read_bytes().split(b'\0')[0]!=os.fsencode(target):continue
                row=identity(int(proc.name));key=(row['pid'],row['birth'])
                if key in seen:continue
                auth=authenticate(row['pid'],spec,row['birth'])
                dest=out/(str(row['pid'])+'-'+row['birth']);dest.mkdir()
                (dest/'authentication.json').write_text(json.dumps(auth,indent=2))
                seen.add(key)
                offset=log.stat().st_size;carry=b''
                while not(out/'stop').exists() and time.monotonic()<deadline:
                    if identity(row['pid'])['birth']!=row['birth']:raise ValueError('startup lifetime changed')
                    with log.open('rb') as f:
                        f.seek(offset);raw=f.read(4*1024*1024);offset=f.tell()
                    text=(carry+raw).decode(errors='replace');carry=raw[-256:] if raw else carry
                    if mach_startup_ready(text,row['pid']):
                        (dest/'startup-gate.json').write_text(json.dumps(dict(unix=time.time(),offset=offset,scope='first observed post-auth Mach call, not main or service check-in')))
                        auth=authenticate(row['pid'],spec,row['birth'])
                        (dest/'attach-authentication.json').write_text(json.dumps(auth,indent=2))
                        break
                    time.sleep(.005)
                else:continue
                attach(row['pid'],dest,240,row['birth'])
            except (OSError,ValueError,RuntimeError,PendingMain) as error:
                with (out/'refusals.jsonl').open('a') as f:f.write(json.dumps(dict(unix=time.time(),pid=proc.name,error=repr(error)))+'\n')
        time.sleep(.01)
    (out/'receipt.json').write_text(json.dumps(dict(lifetimes=[list(k) for k in seen],finished_unix=time.time(),echild=True)))

if __name__=='__main__':main()
