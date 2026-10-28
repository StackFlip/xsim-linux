#!/usr/bin/env python3
"""Measure disposable APFS-FUSE lifetimes in an owned private mount namespace."""
import argparse
import array
import ctypes
import json
import os
from pathlib import Path
import signal
import socket
import struct
import subprocess
import sys
import time
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from tools.inspect_runtime_mount_identity import sha, process, mount_rows, connection


def descriptor(fd):
    result={'fd':fd}
    try:
        s=os.fstat(fd)
        result.update(device=s.st_dev,major=os.major(s.st_dev),minor=os.minor(s.st_dev),inode=s.st_ino,
                      fdinfo=Path('/proc/self/fdinfo',str(fd)).read_text())
    except OSError as e:result['fstat_errno']=e.errno
    raw=ctypes.create_string_buffer(120);libc=ctypes.CDLL(None,use_errno=True)
    rc=libc.fstatfs(fd,raw)
    result['fstatfs']={'result':rc,'errno':ctypes.get_errno() if rc else 0,'bytes':raw.raw.hex() if rc==0 else None}
    return result


def send(sock,message,fd=None):
    ancillary=[] if fd is None else [(socket.SOL_SOCKET,socket.SCM_RIGHTS,array.array('i',[fd]))]
    sock.sendmsg([json.dumps(message).encode()],ancillary)


def receive(sock):
    raw,anc,flags,_=sock.recvmsg(65536,socket.CMSG_SPACE(16))
    if flags & (socket.MSG_TRUNC|socket.MSG_CTRUNC):raise RuntimeError('truncated keeper message')
    fds=[]
    for level,kind,data in anc:
        if (level,kind)==(socket.SOL_SOCKET,socket.SCM_RIGHTS):
            a=array.array('i');a.frombytes(data[:len(data)//a.itemsize*a.itemsize]);fds.extend(a)
    return json.loads(raw),fds


def keeper(sock):
    held=[]
    try:
        while True:
            msg,fds=receive(sock)
            held.extend(fds)
            if msg['op']=='close':
                closed=[]
                while held:
                    fd=held.pop();os.close(fd);closed.append(fd)
                send(sock,{'closed_order':closed,'pid':os.getpid()})
            elif msg['op']=='stop':break
            else:send(sock,{'pid':os.getpid(),'namespace':os.readlink('/proc/self/ns/mnt'),'descriptors':[descriptor(fd) for fd in held]})
    finally:
        for fd in held:os.close(fd)
        sock.close()


def run(output):
    output=Path(output);output.mkdir(exist_ok=False,parents=True)
    log=[];mounts=[];daemons=[];anchors=[]
    def save():
        (output/'lifetime.json').write_text(json.dumps(log,indent=2,default=lambda x:os.fsdecode(x)))
    def command(argv,check=True):
        start=time.time();p=subprocess.run(argv,capture_output=True,text=True,timeout=90)
        log.append({'command':argv,'exit_code':p.returncode,'elapsed':time.time()-start,'stdout':p.stdout,'stderr':p.stderr});save()
        if check and p.returncode:raise RuntimeError(str(argv))
        return p
    def inspect_keeper(label):
        send(parent,{'op':'inspect'});r,_=receive(parent);log.append({'keeper_stage':label,**r});save();return r
    image='/runtime-image.dmg';image_stat=os.stat(image);image_digest=sha(image)
    image_key=(image_stat.st_dev,image_stat.st_ino,image_stat.st_size,image_stat.st_mtime_ns)
    exe='/mnt/DATA/xsim-linux-cache/apfs-fuse/build/apfs-fuse'
    baseline=Path('/proc/self/mountinfo').read_text()
    log.append({'kernel':os.uname(),'version':Path('/proc/version').read_text(),'boot_id':Path('/proc/sys/kernel/random/boot_id').read_text(),
                'image_sha256':image_digest,'image_key':image_key,'kernel_notes_sha256':sha('/sys/kernel/notes'),'executable_sha256':sha(exe),'namespace':os.readlink('/proc/self/ns/mnt'),'mountinfo_before':baseline})
    parent,child=socket.socketpair(socket.AF_UNIX,socket.SOCK_SEQPACKET)
    keeper_pid=os.fork()
    if keeper_pid==0:
        parent.close();keeper(child);os._exit(0)
    child.close();log.append({'keeper_identity':process(keeper_pid)})
    stage=output/'mounts';stage.mkdir()
    def attach(label):
        path=stage/label;path.mkdir();mounts.append(path)
        command([exe,'-o','ro',image,str(path)])
        matches=[]
        for proc in Path('/proc').iterdir():
            if not proc.name.isdigit():continue
            try:
                args=(proc/'cmdline').read_bytes().split(b'\0')
                if os.fsencode(str(path)) in args and args[0]==os.fsencode(exe):matches.append(int(proc.name))
            except (FileNotFoundError,PermissionError,ProcessLookupError):pass
        assert len(matches)==1,matches
        pid=matches[0];identity=process(pid);daemons.append((pid,identity['birth']))
        fds=[];loaded=[];images=[]
        for f in (Path('/proc')/str(pid)/'fd').iterdir():
            if os.readlink(f)==image:
                st=f.stat();key=(st.st_dev,st.st_ino,st.st_size,st.st_mtime_ns)
                assert key==image_key,'daemon opened a different image'
                images.append({'fd':int(f.name),'key':key,'sha256':image_digest,'hash_join':'same device/inode/size/mtime as read-only image hashed before attach','fdinfo':(Path('/proc')/str(pid)/'fdinfo'/f.name).read_text()})
            if os.readlink(f)=='/dev/fuse':fds.append({'fd':int(f.name),'connection':connection((Path('/proc')/str(pid)/'fdinfo'/f.name).read_text())})
        for line in (Path('/proc')/str(pid)/'maps').read_text().splitlines():
            if 'libfuse' in line and line.split()[2]=='00000000':
                mapped=Path('/proc')/str(pid)/'map_files'/line.split()[0]
                loaded.append({'map':line,'sha256':sha(mapped),'inode':mapped.stat().st_ino,'device':mapped.stat().st_dev})
        fd=os.open(path,os.O_PATH|os.O_CLOEXEC)
        row=[r for r in mount_rows(Path('/proc/self/mountinfo').read_text()) if r['path']==str(path)]
        assert len(row)==1 and row[0]['type']=='fuse' and 'ro' in row[0]['options'].split(',')
        info=descriptor(fd);assert row[0]['device']==f"{info['major']}:{info['minor']}"
        assert len(images)==len(fds)==len(loaded)==1
        log.append({'image_fds':images,'attachment':label,'daemon':identity,'fuse':fds,'libfuse':loaded,'mount':row[0],'descriptor':info});save()
        return path,fd,pid
    def detach(path,pid):
        command(['umount','-l',str(path)]);mounts.remove(path)
        # SIGTERM asks libfuse's installed handler to leave the session.
        try:os.kill(pid,signal.SIGTERM);log.append({'signal':signal.SIGTERM,'pid':pid})
        except ProcessLookupError:log.append({'already_exited':pid})
        deadline=time.monotonic()+8
        while time.monotonic()<deadline:
            try:
                raw=Path('/proc',str(pid),'stat').read_text()
                if raw[raw.rfind(')')+2:].split()[0]=='Z':break
            except FileNotFoundError:break
            time.sleep(.05)
        else:raise RuntimeError('owned daemon did not exit after SIGTERM')
        log.append({'daemon_dead':pid,'birth':next(b for p,b in daemons if p==pid),'terminal_stat':Path('/proc',str(pid),'stat').read_text() if Path('/proc',str(pid),'stat').exists() else None,'mountinfo':Path('/proc/self/mountinfo').read_text()});save()
    try:
        path,fd,pid=attach('anchor');anchors.append(fd)
        send(parent,{'op':'retain'},fd);reply,_=receive(parent);log.append({'scm_rights_received':reply})
        duplicate=os.dup(fd);anchors.append(duplicate)
        for name in ('root','root/Library'):
            other=os.open(path/name,os.O_PATH);log.append({'independent_file':name,'descriptor':descriptor(other)});os.close(other)
        alias=stage/'alias';alias.mkdir();mounts.append(alias)
        command(['mount','--bind',str(path),str(alias)])
        other=os.open(alias/'root',os.O_PATH);log.append({'bind_alias':descriptor(other)});os.close(other)
        command(['unshare','--mount','--propagation','private','python3',str(Path(__file__).resolve()),'--alias',str(path),str(stage/'private-alias')])
        second,second_fd,second_pid=attach('separate');os.close(second_fd);detach(second,second_pid)
        command(['umount',str(alias)]);mounts.remove(alias)
        detach(path,pid)
        log.append({'held_after_detach_death':[descriptor(f) for f in anchors]});inspect_keeper('after-detach-death')
        for i in range(6):
            fresh,fresh_fd,fresh_pid=attach('held-%02d'%i);os.close(fresh_fd);detach(fresh,fresh_pid)
        inspect_keeper('after-held-sample')
        for f in reversed(anchors):os.close(f);log.append({'controller_close':f})
        anchors.clear();inspect_keeper('controller-duplicates-closed')
        send(parent,{'op':'close'});reply,_=receive(parent);log.append({'keeper_final_close':reply});save()
        for i in range(12):
            fresh,fresh_fd,fresh_pid=attach('released-%02d'%i);os.close(fresh_fd);detach(fresh,fresh_pid)
    finally:
        for f in anchors:os.close(f)
        for path in reversed(mounts):command(['umount','-l',str(path)],False)
        for pid,birth in daemons:
            try:
                if process(pid)['birth']==birth:os.kill(pid,signal.SIGTERM)
            except (ProcessLookupError,FileNotFoundError):pass
        send(parent,{'op':'close'});reply,_=receive(parent);log.append({'cleanup_keeper_close':reply})
        send(parent,{'op':'stop'});parent.close();log.append({'keeper_wait':os.waitpid(keeper_pid,0)})
        after=Path('/proc/self/mountinfo').read_text()
        log.append({'mountinfo_after':after,'mountinfo_equal':after==baseline});save()
        for path in sorted(stage.iterdir()):path.rmdir()
        stage.rmdir()


def main():
    if sys.argv[1]=='--alias':
        source,target=sys.argv[2:];Path(target).mkdir();subprocess.run(['mount','--bind',source,target],check=True)
        try:
            fd=os.open(Path(target)/'root',os.O_PATH)
            try:print(json.dumps({'namespace':os.readlink('/proc/self/ns/mnt'),'descriptor':descriptor(fd),'mountinfo':Path('/proc/self/mountinfo').read_text()}))
            finally:os.close(fd)
        finally:subprocess.run(['umount',target],check=True)
    else:run(sys.argv[1])
if __name__=='__main__':main()
