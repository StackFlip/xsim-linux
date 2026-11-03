"""Profile original lsd on the unchanged bootstrap v84 composition."""
import json
from pathlib import Path
import sys
import time
import threading
import traceback
import subprocess
import signal
import os
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from tools import measure_bootstrap_diagnosticd as prior
from tools.observe_bootstrap_diagnosticd import configuration as lookup_config, render as lookup_render
from tools.observe_native_getcwd import record
c=prior.c
ROOT=c.LARGE/'bootstrap-lsd-registration-profile-20261102-r7'
SELF='/workspace/tools/profile_bootstrap_registration.py'


def render(config, source_root=None):
    script=lookup_render(config, source_root)
    helper=r'''
import threading, os, signal
profile_stop=threading.Event()
def profile_interrupt():
    # Run through GDB's event loop on its main thread, rather than delivering
    # an OS signal into Python while it is handling a breakpoint or fault.
    if profile_stop.is_set() or state['outcome']!='observing': return
    thread=gdb.selected_thread()
    if thread is not None and thread.is_running(): gdb.execute('interrupt')
def profile_timer():
    # GDB's native SIGINT handler must run on its main thread. Python-created
    # workers inherit an unblocked mask, so kill(getpid(), SIGINT) can otherwise
    # select this sender and trigger GDB's is_main_thread internal assertion.
    signal.pthread_sigmask(signal.SIG_BLOCK, {signal.SIGINT})
    while not profile_stop.wait(CONFIG.get('sample_interval',2)):
        gdb.post_event(profile_interrupt)
def profile_sample():
    begin=time.time(); rows=[]
    for thread in gdb.selected_inferior().threads():
        thread.switch()
        regs={n:int(gdb.parse_and_eval('$'+n)) for n in ('rip','rsp','rbp','rax','rdi','rsi','rdx')}
        frames=[]; address=regs['rbp']
        for i in range(48):
            if not regs['rsp']<=address<regs['rsp']+(16<<20) or address%8: break
            try:
                parent=word(address); returned=word(address+8)
            except gdb.error: break
            frames.append(returned)
            if parent<=address or parent-address>1048576: break
            address=parent
        task=pathlib.Path('/proc/%d/task/%d'%(pid,thread.ptid[1]))
        proc={}
        for name in ('stat','syscall','wchan'):
            try: proc[name]=(task/name).read_text()
            except OSError as error: proc[name]=repr(error)
        rows.append(dict(thread=list(thread.ptid),registers=regs,frames=frames,proc=proc))
    print('XSIM_PROFILE '+json.dumps(dict(unix_time=begin,finished=time.time(),threads=rows)),flush=True)
'''
    script=script.replace('global selected_thread, selected_scope, pending_change', 'global selected_thread, selected_scope, pending_change, profile_deadline')
    script=script.replace('def memory(a, n):',helper+'\ndef memory(a, n):')
    script=script.replace("    resume='continue'", "    profile_worker=threading.Thread(target=profile_timer,daemon=True); profile_worker.start()\n    profile_deadline=time.monotonic()+CONFIG.get('profile_seconds',600)\n    resume='continue'",1)
    script=script.replace("        command,resume=resume,'continue'; gdb.execute(command)","""        command,resume=resume,'continue'
        try: gdb.execute(command)
        except KeyboardInterrupt:
            if last_signal is None: last_signal='SIGINT'
        if last_signal=='SIGINT':
            profile_sample()
            if time.monotonic()>=profile_deadline:
                state['outcome']='bounded'; break
            continue""")
    script=script.replace("            if self.role=='registration_entry' and CONFIG.get('registration_ready'):","            if self.role=='registration_entry': profile_deadline=time.monotonic()+600\n            if self.role=='registration_entry' and CONFIG.get('registration_ready'):")
    # A timer tick can already be in flight when a fault stops the inferior.
    # Ignore SIGINT before joining the timer and taking the final snapshot:
    # KeyboardInterrupt is a BaseException and otherwise escapes that cleanup,
    # losing the final receipt after a perfectly valid fault observation.
    script=script.replace('finally:\n    for site', "finally:\n    signal.signal(signal.SIGINT, signal.SIG_IGN)\n    profile_stop.set()\n    if 'profile_worker' in globals(): profile_worker.join()\n    for site")
    return script


def configuration(process,role):
    cfg=lookup_config(process,'lsd')
    # Only stage boundaries: no per-log or per-file debugger stops.
    cfg['initial']=['registration_entry','registration_return']
    s=cfg['stages']
    s['registration_entry']['static_add']=['prewarm']
    s['prewarm']=dict(image='cs',vm=0x17616f,capture=dict(),once=True)
    cfg['profile_seconds']=900 # startup allowance; registration window below resets it
    return cfg


def validate_profile_mounts(mountinfo):
    """Refuse the observer-created mount topology that confounded this round."""
    for line in mountinfo.splitlines():
        fields=line.split()
        if len(fields)>6 and fields[4] in ('/sys/kernel/tracing','/tmp/xsim-r7-tracefs') and ' - tracefs ' in line:
            raise ValueError('observer tracefs mount is visible to original lsd: '+fields[4])

def capture(output):
    from tools.observe_bootstrap_container_result import controlled_debugger
    output = Path(output)
    c.OUT = output
    c.save(output/'observer-required.json', dict(time=time.time()))
    (output/'launchd-armed').touch()
    errors = []
    def observe(role, suffix, digest):
        try:
            deadline = time.monotonic()+600
            while time.monotonic()<deadline:
                if any((output/name).exists() for name in ('observer-stop-request.json','wire-stop.json')):
                    raise RuntimeError('owner cleanup before '+role+' discovery')
                selected = None
                for p in c.census():
                    if p['comm'] != 'mldr' or p['state'] == 'Z': continue
                    try: maps = Path('/proc',str(p['pid']),'maps').read_text()
                    except OSError: continue
                    if prior.target_mapped(maps,suffix,role):
                        selected = p, maps
                        break
                if selected: break
                time.sleep(.1)
            else: raise RuntimeError('no original '+role+' mappings')
            p, maps = selected
            proof = c.authenticate_original(p,maps,suffix,digest)
            c.save(output/(role+'-identity.json'), dict(process=p,maps=maps,proof=proof))
            from tools.trace_registration_perf import command as perf_command
            validate_profile_mounts(Path('/proc',str(p['pid']),'mountinfo').read_text())
            c.save(output/'perf-probes.json',[])
            perf_argv=perf_command(p['pid'])
            perf_out=(output/'perf.stdout').open('w');perf_err=(output/'perf.stderr').open('w')
            perf_started=time.time();perf=subprocess.Popen(perf_argv,stdout=perf_out,stderr=perf_err)
            cfg = configuration(p,role)
            cfg['registration_ready'] = str(output/'registration-ready.json')
            cfg['release_path'] = str(output/(role+'-armed'))
            c.save(output/(role+'-config.json'),cfg)
            script = output/(role+'.gdb')
            script.write_text(render(cfg,c.ROOT))
            debugger = prior.previous.prior.m.DEBUGGER
            assert c.sha(debugger) == 'fe31575e5f07065869db9d9b1e1b49892370a18dd8771d019443aa2fd59d2074'
            result = controlled_debugger([str(debugger),'-q','-nx','-batch','-p',str(p['pid']),'-x',str(script)],
                output/'observer-stop-request.json',1750,output/(role+'.stdout'),output/(role+'.stderr'))
            c.save(output/(role+'-debugger.json'),result)
            perf.send_signal(signal.SIGINT);perf_code=perf.wait(timeout=20)
            perf_out.close();perf_err.close()
            c.save(output/'perf-command.json',dict(command=perf_argv,exit_code=perf_code,started=perf_started,finished=time.time()))
            text = (output/(role+'.stdout')).read_text()
            rows = [json.loads(l.split(' ',1)[1]) for l in text.splitlines() if l.startswith('XSIM_REGISTRATION_RESULT ')]
            assert len(rows)==1 and rows[0]['error'] is None and rows[0].get('detach') and result['exit_code']==0, (role,result,rows)
            raw = Path('/proc',str(p['pid']),'stat').read_text()
            assert raw[raw.rindex(')')+2:].split()[19] == str(p['start'])
            status = Path('/proc',str(p['pid']),'status').read_text()
            assert '\nTracerPid:\t0\n' in status
            c.save(output/(role+'-detach.json'),dict(validated=True,tracer_pid=0,process=p,outcome=rows[0]['outcome']))
        except BaseException as error:
            if 'perf' in locals() and perf.poll() is None:
                perf.send_signal(signal.SIGINT);perf.wait(timeout=20)
                perf_out.close();perf_err.close()
            errors.append(dict(role=role,error=repr(error),traceback=traceback.format_exc()))
    workers = [threading.Thread(target=observe,args=args) for args in (

        ('lsd','/RuntimeRoot/usr/libexec/lsd','c80519c237800dbb3e5c06a19f2c8dcd354cff96799ff1166ebf149d95eb66a1'),)]
    for worker in workers: worker.start()
    for worker in workers: worker.join()
    c.save(output/'dual-observer.json',dict(errors=errors))
    if not errors:
        text = (output/'lsd.stdout').read_text()
        (output/'user-resource.stdout').write_text(text)
        (output/'registration-observer.stdout').write_text(text)
        c.save(output/'observer-detach-validation.json',dict(validated=True,tracer_pid=0,completed=True))
    c.save(output/'observer-finished.json',dict(time=time.time(),errors=errors))
    if errors: raise RuntimeError(errors)


def marker_lifetime(output,prepared,prefix):
    marker=Path(prefix)/'.init.pid'
    if not marker.exists(): return None
    pid=int(marker.read_text())
    paths=[*(c.LARGE/'bootstrap-diagnosticd-lookup-20261102-r6/artifacts').glob('run*/candidate-owner.stdout'),*ROOT.glob('artifacts/run*/candidate-owner.stdout')]
    rows=[json.loads(p.read_text())['server'][0] for p in paths]
    rows=[row for row in rows if row['pid']==pid and row['argv'][1]==prefix]
    unique={ (row['pid'],row['start']):row for row in rows }
    if len(unique)==1: return next(iter(unique.values()))
    return prior.ORIGINAL_MARKER(output,prepared,prefix)

def main():
    ROOT.mkdir(exist_ok=True)
    if '--record' in sys.argv:
        i=sys.argv.index('--record');return record(ROOT,sys.argv[i+1],sys.argv[i+2:],10800).returncode
    prior.ROOT=ROOT;prior.SELF=SELF
    prior.configuration=configuration;prior.render=render
    prior.capture=capture
    prior.marker_lifetime=marker_lifetime
    oldrun=c.run
    def routed(label,command,*args,**kwargs):
        if label=='original-run':
            command=list(command);i=command.index('--post-helper-seconds');command[i+1]='1800'
            if args:args=(2100,*args[1:])
        if label=='volume-observation' and args:args=(2100,*args[1:])
        return oldrun(label,command,*args,**kwargs)
    c.run=routed
    return prior.main()

if __name__=='__main__':sys.exit(main())
