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
    argv = ['strace', '-f', '-i', '-yy', '-ttt', '-xx', '-s', '65536', '-e',
            'trace=execve,exit,exit_group,open,openat,fstat,newfstatat,kill,tgkill,rt_sigqueueinfo,rt_tgsigqueueinfo,sendmsg,recvmsg,recvmmsg,read,write,sendto,recvfrom',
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
            if (time.time()-started > timeout or (out.parent/'stop').exists()) and not detached:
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


def lsd_job_argv(argv):
    parts=argv.split(b'\0')
    return len(parts)>1 and Path(os.fsdecode(parts[0])).name == 'xpcproxy_sim' and parts[1] == b'com.apple.lsd'


def lsd_spec(rt, loader, proxy=False):
    from run_display_ls_client import MainSpec
    import struct
    image=rt/('usr/libexec/xpcproxy_sim' if proxy else 'usr/libexec/lsd'); data=image.read_bytes(); at=16384+32; uuid=None
    for _ in range(struct.unpack_from('<I',data,16384+16)[0]):
        command,size=struct.unpack_from('<II',data,at)
        if command == 27: uuid=data[at+8:at+24].hex()
        at+=size
    target='/Volumes/SystemRoot/mnt/DATA/xsim-linux-cache/display-lsd-r10-overlay/usr/libexec/lsd'
    from run_display_ls_client import digest_file
    return MainSpec(str(image),digest_file(image) if proxy else 'c80519c237800dbb3e5c06a19f2c8dcd354cff96799ff1166ebf149d95eb66a1',uuid,(target,),loader)


def passive_auth_ready(path, pid, birth):
    if path is None:
        return True
    try:
        return any(row['pid'] == pid and row['birth'] == birth
                   for row in passive_records(json.loads(Path(path).read_text())))
    except (OSError, ValueError):
        return False


def passive_records(payload):
    return payload['records'] if 'records' in payload else payload.get('authenticated', {}).values()


def container_spec(rt, loader, relative="usr/libexec/containermanagerd_system"):
    from run_display_ls_client import MainSpec, digest_file
    import struct
    image=rt/relative; data=image.read_bytes(); at=16384+32; uuid=None
    for _ in range(struct.unpack_from('<I',data,16384+16)[0]):
        command,size=struct.unpack_from('<II',data,at)
        if command == 27: uuid=data[at+8:at+24].hex()
        at+=size
    target='/Volumes/SystemRoot/mnt/DATA/xsim-linux-cache/display-lsd-r10-overlay/'+relative
    return MainSpec(str(image),digest_file(image),uuid,(target,str(image),'/'+relative,Path(relative).name),loader)


def main():
    from run_display_ls_client import MainSpec, authenticate, digest_file, PendingMain, mapped_main_spec, executed_environment
    p=argparse.ArgumentParser();p.add_argument('--output',required=True)
    p.add_argument('--auth-records')
    p.add_argument('--container-error',action='store_true')
    p.add_argument('--service', choices=('notifyd','lsd','lsd-job','container-system','cfprefsd','bootstrap-domain','springboard'), default='notifyd')
    a=p.parse_args();out=Path(a.output);out.mkdir(parents=True,exist_ok=False)
    rt=Path('/ios-mount-root/root/Library/Developer/CoreSimulator/Profiles/Runtimes/iOS 26.5.simruntime/Contents/Resources/RuntimeRoot')
    target='/Volumes/SystemRoot/mnt/DATA/xsim-linux-cache/display-lsd-r10-overlay/usr/sbin/notifyd'
    spec=MainSpec(str(rt/'usr/sbin/notifyd'),'156e4931f7bf05d45f7292e44d1a7dfebfefdd3eadbc280c15dde9a5cde87734','505f1cc86007315ea096a9538c3e7a09',(target,),digest_file('/usr/libexec/darling/usr/libexec/darling/mldr'))
    if a.service == 'springboard':
        spec=container_spec(rt,spec.loader_sha256,'System/Library/CoreServices/SpringBoard.app/SpringBoard');target=spec.argv0[0]
    if a.service == 'bootstrap-domain':
        spec=container_spec(rt,spec.loader_sha256,'sbin/launchd_sim'); target=spec.argv0[0]
    if a.service == 'cfprefsd':
        spec=container_spec(rt,spec.loader_sha256,'usr/sbin/cfprefsd'); target=spec.argv0[0]
    if a.service == 'container-system':
        spec=container_spec(rt,spec.loader_sha256); target=spec.argv0[0]
    if a.service in ('lsd','lsd-job'):
        spec=lsd_spec(rt,spec.loader_sha256,proxy=a.service=='lsd-job'); target=spec.argv0[0]
    (out/'ready.json').write_text(json.dumps(dict(unix=time.time(),target=target,scope=a.service+' only; no loader ancestor ptrace')))
    seen=set();deadline=time.monotonic()+2100
    log=Path('/mnt/DATA/xsim-linux-cache/display-l10-prefix/private/var/log/dserver.log')
    while time.monotonic()<deadline and not(out/'stop').exists():
        for proc in Path('/proc').iterdir():
            if a.service=='springboard' and seen:break
            if not proc.name.isdigit():continue
            try:
                row=identity(int(proc.name));key=(row['pid'],row['birth'])
                if key in seen:continue
                if a.service == 'lsd-job' and not lsd_job_argv(bytes.fromhex(row['argv_hex'])):continue
                if not passive_auth_ready(a.auth_records,row['pid'],row['birth']):continue
                selected=mapped_main_spec(row['pid'],spec)
                auth=authenticate(row['pid'],selected,row['birth'])
                if a.container_error:
                    from tools.observe_display_container_error import config, dependencies_mapped
                    if not dependencies_mapped(config(a.service),(proc/'maps').read_text()):continue
                dest=out/(str(row['pid'])+'-'+row['birth']);dest.mkdir()
                (dest/'authentication.json').write_text(json.dumps(auth,indent=2))
                (dest/'executed-environment.json').write_text(json.dumps(executed_environment(row['pid']),indent=2))
                seen.add(key)
                try:
                    if a.container_error:
                        from tools.observe_display_container_error import attach as error_attach
                        error_attach(row['pid'],dest,600 if a.service=='springboard' else 1800,row['birth'],a.service)
                    else:
                        attach(row['pid'],dest,1800,row['birth'])
                finally:
                    if a.service=='springboard':
                        # Passive lifecycle records retain later replacements.
                        (out/'stop').touch()
                if a.service=='springboard':break
            except (OSError,ValueError,RuntimeError,PendingMain) as error:
                with (out/'refusals.jsonl').open('a') as f:f.write(json.dumps(dict(unix=time.time(),pid=proc.name,error=repr(error)))+'\n')
        time.sleep(.01)
    (out/'receipt.json').write_text(json.dumps(dict(lifetimes=[list(k) for k in seen],finished_unix=time.time(),echild=True)))

if __name__=='__main__':main()
