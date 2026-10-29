#!/usr/bin/env python3
"""Bounded read-only server message/receive identity capture."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import time


def arm():
    import gdb
    from observer_mapped_image import checked_image_site
    pid=gdb.selected_inferior().pid
    def emit(kind, **row):
        gdb.write(kind+' '+json.dumps(dict(unix=time.time(),**row))+'\n');gdb.flush()
    def proof():
        maps=Path(f'/proc/{pid}/maps').read_text();pc=int(gdb.parse_and_eval('$pc'))
        line=next(l for l in maps.splitlines() if int(l.split('-')[0],16)<=pc<int(l.split()[0].split('-')[1],16))
        path=line.split(maxsplit=5)[5];image=Path(f'/proc/{pid}/root')/path.lstrip('/')
        return checked_image_site(pid,maps,path,pc,hashlib.sha256(image.read_bytes()).hexdigest(),lambda a,n:gdb.selected_inferior().read_memory(a,n))
    class Message(gdb.Breakpoint):
        def stop(self):
            try:
                msg=gdb.parse_and_eval('(struct ipc_kmsg *)$rdi');header=msg['ikm_header'].dereference()
                if int(header['msgh_id'])!=702:return False
                size=int(header['msgh_size'])
                if not 24<=size<=65536:raise ValueError('message size')
                raw=bytes(gdb.selected_inferior().read_memory(int(msg['ikm_header']),size))
                row=dict(kmsg=int(msg),header=str(header),bytes_hex=raw.hex(),proof=proof(),stack=gdb.execute('bt 18',to_string=True))
                if self.location=='ipc_kmsg_send':
                    port=gdb.parse_and_eval('(struct ipc_port *)'+str(int(header['msgh_remote_port'])))
                    row.update(port=int(port),port_state=str(port.dereference()),queue=int(port['ip_messages'].address))
                    space=port['data']['receiver'];row['receiver_space']=int(space)
                    if int(space):
                        row['space_state']=str(space.dereference());task=space['is_task'];row['receiver_task']=int(task)
                        if int(task):row['task_audit_token']=str(task['audit_token'])
                else:
                    space=gdb.parse_and_eval('(struct ipc_space *)$rsi');row['copyout_space']=int(space)
                    row['space_state']=str(space.dereference())
                emit('SERVER_MESSAGE',operation=self.location,**row)
            except Exception as ex:emit('SERVER_CAPTURE_ERROR',error=str(ex),operation=self.location)
            return False
    for name in ('ipc_kmsg_send','ipc_kmsg_copyout'):Message(name,type=gdb.BP_HARDWARE_BREAKPOINT)
    emit('RECEIVER_ARMED',pid=pid)


def command(pid):
    directory=str(Path(__file__).resolve().parent)
    return ['gdb','-q','-nx','-batch','-p',str(pid),'-ex','set pagination off',
            '-ex','handle SIG35 nostop noprint pass','-ex','handle SIGTRAP nostop noprint pass',
            '-ex',f'python import sys;sys.path.insert(0,{directory!r});import observe_display_hid_receiver as r;r.arm()',
            '-ex','continue','-ex',"python import gdb;gdb.execute('thread apply all bt 10') if gdb.selected_inferior().pid else None;gdb.execute('detach') if gdb.selected_inferior().pid else None"]


def attach(pid,birth):
    raise RuntimeError('live receiver attachment disabled: r6 server SIGTRAP; multithread signal qualification required')

def qualify_fixture(executable):
    """Exercise the command on a newly spawned child, never an existing PID.

    This path cannot select a live server. Production attach remains guarded.
    The fixture handshake precedes attaching the identical GDB command.
    """
    child = subprocess.Popen([str(Path(executable).resolve(strict=True))],
                             stdout=subprocess.PIPE, text=True)
    try:
        if child.stdout.readline() != 'ready\n':
            raise RuntimeError('missing fixture readiness')
        result = subprocess.run(command(child.pid), capture_output=True,
                                text=True, timeout=25)
        print(result.stdout, end='', flush=True)
        print(result.stderr, end='', flush=True)
        status = child.wait(timeout=5)
        print(child.stdout.read(), end='', flush=True)
        print('FIXTURE_RESULT '+json.dumps(dict(observer_exit=result.returncode,
                                               fixture_exit=status)), flush=True)
        return result.returncode
    finally:
        if child.poll() is None:
            child.kill()
            child.wait()
        child.stdout.close()

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--pid',type=int);p.add_argument('--birth');p.add_argument('--qualify-fixture',type=Path);a=p.parse_args()
    if a.qualify_fixture:
        if a.pid is not None or a.birth is not None:p.error('fixture mode cannot attach an existing PID')
        raise SystemExit(qualify_fixture(a.qualify_fixture))
    if a.pid is None or a.birth is None:p.error('--pid and --birth required')
    raise SystemExit(attach(a.pid,a.birth))
