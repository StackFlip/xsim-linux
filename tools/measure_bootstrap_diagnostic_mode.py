"""Measure stderr-only logging using the owned v84 prefix and qualified stages."""
import json
from pathlib import Path
import sys
import time
import threading
import traceback
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tools import receive_bootstrap_sandbox_v84 as prior
from tools import profile_bootstrap_registration as profile
from tools.observe_native_getcwd import record

target_mapped = profile.prior.target_mapped
c = prior.c
ROOT = c.LARGE / 'bootstrap-diagnostic-mode-removal-20261102-r8'
SELF = '/workspace/tools/measure_bootstrap_diagnostic_mode.py'
BASE_CONFIGURATION = prior.configuration


def configuration(process, role='lsd'):
    cfg = profile.lookup_config(process, 'lsd')
    cfg['initial'] = ['registration_entry', 'registration_return']
    stages = cfg['stages']
    stages['registration_entry']['static_add'] = ['prewarm']
    stages['prewarm'] = dict(image='cs', vm=0x17616f, capture={}, once=True)
    tail = prior.mapdb.configure(cfg, prior.PREPARED)
    cfg['images']['cf'] = tail['images']['cf']
    stages['registration_return']['finish'] = False
    stages['registration_return']['static_add'] = ['registration_log', 'runloop', 'listener']
    for name, spec in tail['stages'].items():
        if name != 'registration_return':
            spec['image'] = 'cf' if spec.get('image') == 'cf' else 'cs'
            stages[name] = spec
    cfg.update(observer_seconds=1200, profile_seconds=1200, sample_interval=5)
    return cfg


def render(config, source_root=None):
    return profile.render(config, source_root).replace('profile_deadline=time.monotonic()+600',
                                                      'profile_deadline=time.monotonic()+1200').replace(
        'if time.monotonic()>=profile_deadline:',
        "if (CONFIG.get('stop_path') and pathlib.Path(CONFIG['stop_path']).exists()) or time.monotonic()>=profile_deadline:")



def marker_lifetime(output, prepared, prefix):
    marker = Path(prefix)/'.init.pid'
    if not marker.exists(): return None
    pid = int(marker.read_text())
    paths = [*(c.LARGE/'bootstrap-lsd-registration-profile-20261102-r7/artifacts').glob('run*/candidate-owner.stdout'),
             *ROOT.glob('artifacts/run*/candidate-owner.stdout')]
    rows = [json.loads(p.read_text())['server'][0] for p in paths]
    rows = {(r['pid'], r['start']): r for r in rows if r['pid'] == pid and r['argv'][1] == prefix}
    if len(rows) == 1: return next(iter(rows.values()))
    return profile.marker_lifetime(output, prepared, prefix)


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
                    if target_mapped(maps,suffix,role):
                        selected = p, maps
                        break
                if selected: break
                time.sleep(.1)
            else: raise RuntimeError('no original '+role+' mappings')
            p, maps = selected
            proof = c.authenticate_original(p,maps,suffix,digest)
            c.save(output/(role+'-identity.json'), dict(process=p,maps=maps,proof=proof))
            profile.validate_profile_mounts(Path('/proc',str(p['pid']),'mountinfo').read_text())
            cfg = configuration(p,role)
            cfg['stop_path'] = str(output/'observer-stop-request.json')
            cfg['registration_ready'] = str(output/'registration-ready.json')
            cfg['release_path'] = str(output/(role+'-armed'))
            c.save(output/(role+'-config.json'),cfg)
            script = output/(role+'.gdb')
            script.write_text(render(cfg,c.ROOT))
            debugger = prior.prior.m.DEBUGGER
            assert c.sha(debugger) == 'fe31575e5f07065869db9d9b1e1b49892370a18dd8771d019443aa2fd59d2074'
            result = controlled_debugger([str(debugger),'-q','-nx','-batch','-p',str(p['pid']),'-x',str(script)],
                output/'observer-stop-request.json',1200,output/(role+'.stdout'),output/(role+'.stderr'))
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


def main():
    ROOT.mkdir(exist_ok=True)
    if '--record' in sys.argv:
        i = sys.argv.index('--record')
        return record(ROOT, sys.argv[i+1], sys.argv[i+2:], 10800).returncode
    prior.ROOT = ROOT
    prior.SELF = SELF
    prior.stage.capture = capture
    prior.configuration = BASE_CONFIGURATION
    prior.stage.marker_lifetime = marker_lifetime
    profile.ROOT = ROOT
    original_run = c.run
    def routed(label, command, *args, **kwargs):
        if label == 'original-run':
            command = list(command)
            i = command.index('--post-helper-seconds')
            command[i+1] = '1200'
            if args: args = (1500, *args[1:])
        if label == 'volume-observation' and args: args = (1500, *args[1:])
        return original_run(label, command, *args, **kwargs)
    c.run = routed
    return prior.main()


if __name__ == '__main__':
    sys.exit(main())
