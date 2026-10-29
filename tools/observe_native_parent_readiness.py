"""Qualified aux parent LC_MAIN and queue activation hardware observation."""
import hashlib
import json
from pathlib import Path
import struct
import subprocess
import signal
import time
from tools.observe_lsd_registration import render as base_render
from tools.observe_native_launchctl_request import identity, capture, parent_startup_image


def configure(image):
    from xsim.macho import MachO
    raw=Path(image).read_bytes();m=MachO(raw)
    commands=[(o,s) for k,o,s in m.commands if k==0x80000028]
    if len(commands)!=1 or commands[0][1]!=24:raise ValueError('unique LC_MAIN required')
    offset=struct.unpack_from('<Q',m.data,commands[0][0]+8)[0]
    text=next(s for s in m.segments if s.name=='__TEXT')
    entry=text.address+offset
    if m.data[m.file_offset(entry):m.file_offset(entry)+12]!=bytes.fromhex('554889e54157415641545348'):
        raise ValueError('unrecognized original main prologue')
    # Original main calls eventq getter, dispatch_activate, then dispatch_main.
    for vm,expected in [(0x10001043b,'e880e3ffff'),(0x100010443,'e8ca280300'),(0x100010448,'e831290300')]:
        if m.data[m.file_offset(vm):m.file_offset(vm)+5]!=bytes.fromhex(expected):raise ValueError('activation call contract changed')
    return dict(image=str(image),sha256=hashlib.sha256(raw).hexdigest(),text_vm=text.address,
        fat_offset=raw.find(m.data[:32]),entry_offset=offset,entry_vm=entry,
        initial=['program_entry'],max_events=8,stages={
        'program_entry':dict(vm=entry,select_thread=True,capture=dict(caller='word(rsp)'),
            static_add=['activate_call','activate_return']),
        'activate_call':dict(vm=0x100010443,selected_only=True,remember=True,capture=dict(queue='rdi')),
        'activate_return':dict(vm=0x100010448,selected_only=True,once=False,
            capture=dict(raw_result='rax',queue="saved['activate_call']['queue']"))})


def render(config,source_root=None):
    script=base_render(config,source_root)
    script=script.replace("row = dict(kind=kind, unix_time=", "task_raw=pathlib.Path('/proc/%d/task/%d/stat'%(pid,gdb.selected_thread().ptid[1])).read_text()\n    row = dict(thread_birth=task_raw[task_raw.rindex(')')+2:].split()[19], kind=kind, unix_time=")
    return script.replace("    if gdb.selected_inferior().pid:\n", "    if gdb.selected_inferior().pid:\n        state['end_stack']=gdb.execute('thread apply all bt 24',to_string=True)\n        state['end_registers']=gdb.execute('info registers',to_string=True)\n        state['end_maps']=pathlib.Path('/proc/%d/maps'%pid).read_text()\n        state['end_unix']=time.time()\n")


def debug(pid,config,out,stop,duration=130,debugger='/mnt/DATA/xsim-linux-cache/bootstrap-sqlite-lock-20261024-r36/observer-development/host-gdb/gdb'):
    if not 0<duration<=130:raise ValueError('observer duration bound')
    out=Path(out);out.mkdir()
    before=capture(pid)
    config=dict(config,pid=pid,start_ticks=before['birth'],release_path=str(out/'armed'))
    (out/'identity.json').write_text(json.dumps(before))
    (out/'config.json').write_text(json.dumps(config))
    script=out/'observer.gdb';script.write_text(render(config))
    cmd=[str(debugger),'-q','-nx','-batch','-p',str(pid),'-x',str(script)]
    start=time.monotonic();reason='exit'
    with (out/'stdout').open('x') as stdout,(out/'stderr').open('x') as stderr:
        child=subprocess.Popen(cmd,stdout=stdout,stderr=stderr)
        try:
            while child.poll() is None:
                if stop.wait(.05):reason='controller stop';break
                if time.monotonic()-start>=duration:reason='duration';break
        finally:
            if child.poll() is None:child.send_signal(signal.SIGINT)
            try:child.wait(timeout=3)
            except subprocess.TimeoutExpired:child.kill();child.wait(timeout=3);reason+=' forced kill'
    try:
        after=capture(pid)
        if after['birth']!=before['birth']:raise ValueError('detach lifetime changed')
    except FileNotFoundError:after=dict(exited=True)
    (out/'after-detach.json').write_text(json.dumps(after))
    text=(out/'stdout').read_text()
    records=[json.loads(line.split('XSIM_REGISTRATION_RESULT ',1)[1]) for line in text.splitlines() if line.startswith('XSIM_REGISTRATION_RESULT ')]
    if child.returncode or len(records)!=1 or records[0]['error'] is not None or 'detach' not in records[0]:
        raise RuntimeError('parent observer did not validate detach/result')
    result=dict(command=cmd,exit_code=child.returncode,reason=reason,elapsed_seconds=time.monotonic()-start,
        pid=pid,birth=before['birth'],duration_limit=duration,detach_grace_seconds=3,kill_grace_seconds=3)
    (out/'receipt.json').write_text(json.dumps(result))
    return result


def observe(controller,stop,ready):
    candidates=json.loads((controller.OUT/'original-launchd-identities.json').read_text())
    parents={int(line.split()[1]) for c in candidates for line in c['process']['status'].splitlines()
             if line.startswith('PPid:') and c['process']['argv'].strip()=='launchd_sim_trampoline_tank'}
    out=controller.OUT/'parent-readiness';out.mkdir()
    (out/'watcher-ready.json').write_text(json.dumps(dict(unix=time.time(),ptrace_attached=False)))
    ready.set() # Helper release does not depend on any future mapping or entry.
    deadline=time.monotonic()+130
    while not stop.is_set() and time.monotonic()<deadline:
        rows=[c['process'] for c in candidates if c['process']['argv'].strip()!='launchd_sim_trampoline_tank']
        rows.extend(p for p in controller.processes() if p['pid'] in parents and p['argv'].startswith('launchd_sim '))
        for row in rows:
            try:
                current=identity(row['pid'])
                if current['birth']!=row['start'] or not current['argv'].startswith('launchd_sim '):continue
                maps=Path('/proc',str(row['pid']),'maps').read_text()
                if parent_startup_image(maps)!='launchd_sim':continue
                config=configure(controller.RT/'sbin/launchd_sim')
                debugger=controller.DATA/'bootstrap-sqlite-lock-20261024-r36/observer-development/host-gdb/gdb'
                if hashlib.sha256(debugger.read_bytes()).hexdigest()!='fe31575e5f07065869db9d9b1e1b49892370a18dd8771d019443aa2fd59d2074':raise ValueError('debugger pin')
                return debug(row['pid'],config,out/'debugger',stop,debugger=debugger)
            except FileNotFoundError:continue
        stop.wait(.05)
    (out/'not-attached.json').write_text(json.dumps(dict(unix=time.time(),reason='controller stop or mapping deadline')))
