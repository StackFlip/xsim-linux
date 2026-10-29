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
                row=dict(thread=gdb.selected_thread().ptid,kmsg=int(msg),header=str(header),bytes_hex=raw.hex(),proof=proof(),stack=gdb.execute('bt 18',to_string=True))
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


def resume():
    """Pass user-generated traps only; hardware traps belong to GDB.

    SIGTRAP's global 'pass' policy also forwards hardware hook traps during
    concurrent step-over. Keep it nopass and explicitly deliver only a stopped
    user signal, identified by Linux siginfo's nonpositive si_code.
    """
    import gdb
    stopped=[]
    def stop(event):
        stopped.append(event)
    gdb.events.stop.connect(stop)
    action='continue'
    try:
        while True:
            stopped.clear()
            gdb.execute(action)
            event=stopped[-1] if stopped else None
            # This GDB reports SIGTRAP as plain StopEvent, not SignalEvent.
            if event is None or not gdb.selected_inferior().pid:
                break
            if int(gdb.parse_and_eval('$_siginfo.si_signo'))!=5:
                break
            code=int(gdb.parse_and_eval('$_siginfo.si_code'))
            if code>0:
                raise RuntimeError('unexpected non-user SIGTRAP stop: '+str(code))
            gdb.write('RECEIVER_USER_TRAP '+json.dumps(dict(code=code,thread=gdb.selected_thread().ptid))+'\n')
            action='signal SIGTRAP'
    finally:
        gdb.events.stop.disconnect(stop)


def command(pid):
    directory=str(Path(__file__).resolve().parent)
    return ['gdb','-q','-nx','-batch',
            '-iex','add-auto-load-safe-path /usr/lib/x86_64-linux-gnu/libthread_db.so.1',
            '-p',str(pid),'-ex','set pagination off',
            '-ex','handle SIG35 nostop noprint pass','-ex','handle SIGTRAP stop print nopass',
            '-ex',f'python import sys;sys.path.insert(0,{directory!r});import observe_display_hid_receiver as r;r.arm()',
            '-ex','python r.resume()','-ex',"python import gdb;gdb.execute('thread apply all bt 10') if gdb.selected_inferior().pid else None;gdb.execute('detach') if gdb.selected_inferior().pid else None"]


def qualification_inputs():
    root=Path(__file__).resolve().parents[1]
    return dict(observers=[root/'tools'/('observe_display_hid_'+n+'.py') for n in ('loader','parent','registrar','receiver')],
                dependencies=[root/p for p in ('tools/observe_display_backboardd_hid.py','tools/verify_display_backboardd_hid.py','tools/run_display_hid_aux.py','tools/observer_mapped_image.py','tools/launch_qualified_observer.py','xsim/macho.py')],
                tests=[root/'tests'/('test_'+n+'.py') for n in ('display_hid_loader','display_hid_parent','display_backboardd_hid','display_hid_aux','display_hid_registrar','display_hid_receiver')])


def validate_qualification(receipt):
    """Validate the exact complete receipt, translating only the container bind."""
    from launch_qualified_observer import validate, completed
    root=Path(__file__).resolve().parents[1]
    record=json.loads(Path(receipt).read_text())
    original_root=Path(next(iter(record['inputs']['observers']))).parent.parent
    inputs=qualification_inputs()
    if original_root==root:
        return validate('suite-v1',receipt,**inputs)
    if root!=Path('/workspace') or original_root!=Path('/home/sal/dev/xsim-linux'):
        raise ValueError('unexpected qualification root')
    expected={group:{str(original_root/p.relative_to(root)):hashlib.sha256(p.read_bytes()).hexdigest() for p in paths} for group,paths in inputs.items()}
    if record['inputs']!=expected:raise ValueError('qualification input mismatch or source drift')
    if record['contract']!='suite-v1' or record['completed'] is not True or record['successful'] is not True:
        raise ValueError('incomplete qualification')
    if record['used_inputs']!=sorted(p for paths in expected.values() for p in paths):raise ValueError('unused input')
    for field in ('failures','errors','skips','unexpected_successes'):
        if type(record[field]) is not int or record[field]!=0:raise ValueError('qualification failure')
    if record['command'][1:]!=['-m','unittest',*[p.stem for p in inputs['tests']]]:raise ValueError('test command mismatch')
    translated=dict(record)
    for field in ('stdout','stderr'):
        translated[field]=str(root/Path(record[field]).relative_to(original_root))
    if completed(translated)!=record['tests_run'] or record['tests_run']<=0:raise ValueError('test count')
    return record


def attach(pid,birth,receipt=None,baseline=None):
    if receipt is None or baseline is None:
        raise RuntimeError('live receiver attachment disabled: multithread signal qualification required')
    validate_qualification(receipt)
    from run_display_hid_aux import authenticate_lifetimes
    rows=authenticate_lifetimes(baseline)
    if rows[0]['pid']!=pid or rows[0]['birth']!=birth:raise ValueError('server lifetime mismatch')
    return subprocess.call(command(pid))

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
    p=argparse.ArgumentParser();p.add_argument('--pid',type=int);p.add_argument('--birth');p.add_argument('--qualify-fixture',type=Path);p.add_argument('--qualification',type=Path);p.add_argument('--baseline',type=Path);a=p.parse_args()
    if a.qualify_fixture:
        if any(x is not None for x in (a.pid,a.birth,a.qualification,a.baseline)):p.error('fixture mode cannot attach an existing PID')
        raise SystemExit(qualify_fixture(a.qualify_fixture))
    if a.pid is None or a.birth is None:p.error('--pid and --birth required')
    raise SystemExit(attach(a.pid,a.birth,a.qualification,a.baseline))
