"""Reuse the installed v84 composition and prefix for one dual-process capture."""
import json
from pathlib import Path
import sys
import threading
import time
import traceback
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tools import receive_bootstrap_sandbox_v84 as previous
from tools.observe_bootstrap_diagnosticd import configuration, render
from tools.observe_native_getcwd import record

c = previous.c
ROOT = c.LARGE / 'bootstrap-diagnosticd-lookup-20261102-r6'
SELF = '/workspace/tools/measure_bootstrap_diagnosticd.py'


def target_mapped(maps, suffix, role):
    # launchd_sim_trampoline shares the substring but is a different original.
    executable = any('r-x' in line and line.endswith(suffix) for line in maps.splitlines())
    return executable and (role == 'launchd' or any(
        'r-x' in line and line.endswith('/RuntimeRoot/usr/lib/system/libxpc.dylib')
        for line in maps.splitlines()))


def capture(output):
    from tools.observe_bootstrap_container_result import controlled_debugger
    output = Path(output)
    c.OUT = output
    c.save(output/'observer-required.json', dict(time=time.time()))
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
                    if target_mapped(maps,suffix,role):
                        selected = p, maps
                        break
                if selected: break
                time.sleep(.1)
            else: raise RuntimeError('no original '+role+' mappings')
            p, maps = selected
            proof = c.authenticate_original(p,maps,suffix,digest)
            c.save(output/(role+'-identity.json'), dict(process=p,maps=maps,proof=proof))
            cfg = configuration(p,role)
            cfg['registration_ready'] = str(output/'registration-ready.json')
            cfg['release_path'] = str(output/(role+'-armed'))
            c.save(output/(role+'-config.json'),cfg)
            script = output/(role+'.gdb')
            script.write_text(render(cfg,c.ROOT))
            debugger = previous.prior.m.DEBUGGER
            assert c.sha(debugger) == 'fe31575e5f07065869db9d9b1e1b49892370a18dd8771d019443aa2fd59d2074'
            result = controlled_debugger([str(debugger),'-q','-nx','-batch','-p',str(p['pid']),'-x',str(script)],
                output/'observer-stop-request.json',600 if role == 'launchd' else 560,output/(role+'.stdout'),output/(role+'.stderr'))
            c.save(output/(role+'-debugger.json'),result)
            text = (output/(role+'.stdout')).read_text()
            rows = [json.loads(l.split(' ',1)[1]) for l in text.splitlines() if l.startswith('XSIM_REGISTRATION_RESULT ')]
            assert len(rows)==1 and rows[0]['error'] is None and rows[0].get('detach') and result['exit_code']==0, (role,result,rows)
            raw = Path('/proc',str(p['pid']),'stat').read_text()
            assert raw[raw.rindex(')')+2:].split()[19] == str(p['start'])
            status = Path('/proc',str(p['pid']),'status').read_text()
            assert '\nTracerPid:\t0\n' in status
            c.save(output/(role+'-detach.json'),dict(validated=True,tracer_pid=0,process=p,outcome=rows[0]['outcome']))
        except BaseException as error:
            errors.append(dict(role=role,error=repr(error),traceback=traceback.format_exc()))
    workers = [threading.Thread(target=observe,args=args) for args in (
        ('launchd','/RuntimeRoot/sbin/launchd_sim','8ec3fd5577d59c4b44a0b18c3b60790ea5834ec99a8751254eb94f8e4b7a34c3'),
        ('lsd','/RuntimeRoot/usr/libexec/lsd','c80519c237800dbb3e5c06a19f2c8dcd354cff96799ff1166ebf149d95eb66a1'))]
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


def main():
    ROOT.mkdir(exist_ok=True)
    if '--record' in sys.argv:
        i=sys.argv.index('--record')
        return record(ROOT,sys.argv[i+1],sys.argv[i+2:],10800).returncode
    previous.ROOT = ROOT
    previous.SELF = SELF
    previous.stage.capture = capture
    previous.stage.marker_lifetime = marker_lifetime
    oldrun = c.run
    def routed(label,command,*args,**kw):
        if label == 'genuine-request':
            deadline=time.monotonic()+60
            while time.monotonic()<deadline:
                if (c.OUT/'launchd-armed').exists(): break
                time.sleep(.1)
            else: raise RuntimeError('launchd observer not armed before genuine lsd trigger')
        return oldrun(label,command,*args,**kw)
    c.run = routed
    return previous.main()


def marker_lifetime(output, prepared, prefix):
    marker=Path(prefix)/'.init.pid'
    if not marker.exists(): return None
    pid=int(marker.read_text())
    old=c.LARGE/'bootstrap-sandbox-v84-receiving-20261102-r5/artifacts/run1/candidate-owner.stdout'
    row=json.loads(old.read_text())['server'][0]
    if row['pid']==pid and row['argv'][1]==prefix: return row
    return ORIGINAL_MARKER(output,prepared,prefix)


ORIGINAL_MARKER=previous.stage.marker_lifetime
if __name__ == '__main__': sys.exit(main())
