#!/usr/bin/env python3
"""Bounded Linux open/read/exec observation of the existing parent descendants.

This observes Linux syscall boundaries only. It does not infer mldr_path RPC
output or a Darwin wrapper's internal operations from matching path strings.
"""
import hashlib
import json
import os
from pathlib import Path
import signal
import subprocess
import time


def digest(path):
    h=hashlib.sha256()
    with Path(path).open('rb') as f:
        for block in iter(lambda:f.read(1024*1024),b''):h.update(block)
    return h.hexdigest()


def identity(pid):
    root=Path('/proc',str(pid))
    raw=(root/'stat').read_text();fields=raw[raw.rindex(')')+2:].split()
    return dict(pid=pid,birth=fields[19],namespace=os.readlink(root/'ns/pid'))


def mapped_provider_files(process_root, maps, host_paths):
    """Hash actual mapped paths through this process's root, including prefixes.

    A matching basename selects a witness; the recorded content hash, rather
    than that name, determines whether it matches an installed provider.
    """
    names={Path(path).name for path in host_paths.values()}
    files={}
    for line in maps.splitlines():
        fields=line.split(None,5)
        if len(fields)==6 and fields[5].startswith('/') and Path(fields[5]).name in names:
            files[fields[5]]=digest(Path(process_root)/fields[5].lstrip('/'))
    return files


def tasks_untraced(target):
    try:
        now=identity(target['pid'])
    except FileNotFoundError:return dict(target,absent=True)
    if now!=target:raise RuntimeError('trace target lifetime/namespace changed')
    states={}
    for task in Path('/proc',str(target['pid']),'task').iterdir():
        status=(task/'status').read_text()
        states[task.name]=next(int(l.split()[1]) for l in status.splitlines() if l.startswith('TracerPid:'))
    if any(states.values()):raise RuntimeError('trace task remains attached')
    return dict(target,tasks=states)


class Trace:
    def __init__(self,targets,out,executable='/usr/bin/strace',pin=None):
        self.targets=[identity(pid) for pid in targets]
        if not self.targets:raise ValueError('no authenticated parent trace targets')
        self.out=Path(out);self.out.mkdir(parents=True,exist_ok=False)
        self.executable=executable;actual=digest(executable)
        if pin is not None and actual!=pin:raise ValueError('strace executable differs from qualification')
        self.pin=actual;self.finished=False
        self.command=[executable,'-f','-ttt','-s','2048','-yy','-e',
            'trace=open,openat,read,execve,execveat,clone,clone3,fork,vfork,exit,exit_group',
            '-o',str(self.out/'syscalls.log')]
        for target in self.targets:
            tasks_untraced(target)
            self.command+=['-p',str(target['pid'])]
        self.started=time.monotonic()
        self.err=(self.out/'strace.stderr').open('xb')
        self.child=subprocess.Popen(self.command,stdout=subprocess.DEVNULL,stderr=self.err)
        self.tracer=identity(self.child.pid)
        deadline=time.monotonic()+5
        try:
            while time.monotonic()<deadline:
                if self.child.poll() is not None:raise RuntimeError('strace exited before attachment')
                statuses=[Path('/proc',str(t['pid']),'status').read_text() for t in self.targets]
                if all(any(l.startswith('TracerPid:') and int(l.split()[1])==self.child.pid for l in s.splitlines()) for s in statuses):break
                time.sleep(.01)
            else:raise RuntimeError('strace attachment readiness deadline')
        except BaseException:
            self.finish();raise

    def finish(self):
        if self.finished:return
        attached=[]
        for directory in Path('/proc').iterdir():
            if not directory.name.isdigit():continue
            try:
                status=(directory/'status').read_text()
                if any(l.startswith('TracerPid:') and int(l.split()[1])==self.child.pid for l in status.splitlines()):
                    attached.append(identity(int(directory.name)))
            except FileNotFoundError:continue
        if self.child.poll() is None:
            if identity(self.child.pid)!=self.tracer:raise RuntimeError('strace lifetime changed')
            self.child.send_signal(signal.SIGINT)
        try:code=self.child.wait(timeout=10)
        except subprocess.TimeoutExpired:
            raise RuntimeError('strace detach/reap deadline; restoration refused')
        finally:self.err.close()
        detached=[tasks_untraced(t) for t in {t['pid']:t for t in self.targets+attached}.values()]
        receipt=dict(command=self.command,exit_code=code,elapsed_seconds=time.monotonic()-self.started,
            executable_sha256=self.pin,targets=self.targets,detached=detached,reaped=True,
            stdout='DEVNULL',stderr_sha256=digest(self.out/'strace.stderr'),
            trace_sha256=digest(self.out/'syscalls.log') if (self.out/'syscalls.log').exists() else None)
        (self.out/'receipt.json').write_text(json.dumps(receipt,indent=2)+'\n')
        self.finished=True


def start_capture(r,host_paths):
    """Called after candidate-start, before load-original; explicit route only."""
    import plistlib
    out=r.OUT
    installed={n:digest(p) for n,p in host_paths.items()}
    r.save('exec-installed-host',installed)
    plist=r.PREPARED/'configuration/parent-job.plist'
    r.save('exec-parent-input',dict(path=str(plist),sha256=digest(plist),plist=plistlib.loads(plist.read_bytes())))
    images={n:dict(path=str(r.RT/n),sha256=digest(r.RT/n),uid=os.geteuid(),namespace=os.readlink('/proc/self/ns/mnt'))
        for n in ('sbin/launchd_sim_trampoline','sbin/launchd_sim')}
    if images['sbin/launchd_sim_trampoline']['sha256']!='793d78bfdb8897256fc6161227af4d1de2e194a431082fa96d7eba0192b7e5c3':
        raise ValueError('original trampoline differs')
    r.save('exec-live-access',images)
    targets=[];mapped=[]
    for row in r.processes():
        if row['comm'] not in ('mldr','darlingserver'):continue
        maps=Path('/proc',str(row['pid']),'maps').read_text()
        files=mapped_provider_files(Path('/proc',str(row['pid']),'root'),maps,host_paths)
        mapped.append(dict(identity=identity(row['pid']),maps=maps,files=files))
        targets.append(row['pid'])
    r.save('exec-mapped-parents',mapped)
    pin=os.environ.get('XSIM_EXEC_STRACE_SHA256')
    if not pin:raise RuntimeError('qualified strace pin required')
    trace_out=r.DATA/'native-parent-exec-path-20261030-r30'/r.OUT.name/'exec-trace'
    r.EXEC_TRACE=Trace(targets,trace_out,pin=pin)
    if (r.OUT/'exec-trace').resolve()!=trace_out.resolve():
        (r.OUT/'exec-trace').symlink_to(trace_out)
    r.save('exec-trace-ready',dict(targets=r.EXEC_TRACE.targets,command=r.EXEC_TRACE.command))
