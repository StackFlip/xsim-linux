"""Measure default libtrace streaming with the original diagnosticd job."""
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
ROOT = c.LARGE / 'bootstrap-log-stream-selection-20261102-r9'
SELF = '/workspace/tools/measure_bootstrap_log_stream.py'
BASE_CONFIGURATION = prior.configuration


def configuration(process, role='lsd'):
    cfg = profile.lookup_config(process, 'lsd')
    cfg['initial'] = ['registration_entry', 'registration_return']
    stages = cfg['stages']
    stages['registration_entry']['static_add'] = ['prewarm', 'stream_decision']
    cfg['images']['trace'] = dict(image='/RuntimeRoot/usr/lib/system/libsystem_trace.dylib',
        sha256='7af6b3407f78b0d38639cfb00f867a1dd0bd9f1882904f49bf0fdf0f09d9c1e6', text_vm=0, fat_offset=16384)
    stages['stream_decision'] = dict(image='trace', vm=0x14bc6, once=True, capture=dict(
        level='r15 & 0x7f', stream='opaque(rbp-0x1270,4)',
        process_stream='opaque(rip-0x14bc6+0x2057c,12)',
        activity_flags='opaque(rip-0x14bc6+0x20510,4)',
        log_flags='opaque(word(rbp-0x1250)+0x3c,4)',
        pipe='opaque(rip-0x14bc6+0x20570,8)'))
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
             *(c.LARGE/'bootstrap-diagnostic-mode-removal-20261102-r8').glob('artifacts/run*/candidate-owner.stdout'),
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
            environment = Path('/proc',str(p['pid']),'environ').read_bytes().split(b'\0')
            c.save(output/'lsd-log-environment.json', [v.decode() for v in environment if v.startswith((b'OS_ACTIVITY',b'OS_LOG',b'ACTIVITY_LOG'))])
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
                output/'observer-stop-request.json',1500,output/(role+'.stdout'),output/(role+'.stderr'))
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
    monitor_stop = threading.Event()
    monitor = threading.Thread(target=monitor_daemons, args=(output, monitor_stop))
    monitor.start()
    for worker in workers: worker.start()
    for worker in workers: worker.join()
    monitor_stop.set(); monitor.join()
    c.save(output/'dual-observer.json',dict(errors=errors))
    if not errors:
        text = (output/'lsd.stdout').read_text()
        (output/'user-resource.stdout').write_text(text)
        (output/'registration-observer.stdout').write_text(text)
        c.save(output/'observer-detach-validation.json',dict(validated=True,tracer_pid=0,completed=True))
    c.save(output/'observer-finished.json',dict(time=time.time(),errors=errors))
    if errors: raise RuntimeError(errors)



def daemon_rows(processes, read_maps):
    rows = []
    for process in processes:
        if process['comm'] != 'mldr' or process['state'] == 'Z': continue
        try: maps = read_maps(process['pid'])
        except OSError: continue
        for name in ('logd', 'diagnosticd'):
            suffix = '/RuntimeRoot/usr/libexec/' + name
            if target_mapped(maps, suffix, name):
                rows.append(dict(process=process, name=name, maps=maps))
    return rows


def monitor_daemons(output, stop):
    authenticated = set()
    with (output/'logging-daemons.jsonl').open('x') as stream:
        while True:
            rows = daemon_rows(c.census(), lambda pid: Path('/proc',str(pid),'maps').read_text())
            for row in rows:
                process = row['process']; key = (process['pid'], process['start'])
                if key not in authenticated:
                    image = c.RT / 'usr/libexec' / row['name']
                    digest = c.sha(image)
                    row['proof'] = c.authenticate_original(process, row['maps'],
                        '/RuntimeRoot/usr/libexec/'+row['name'], digest)
                    row['sha256'] = digest
                    authenticated.add(key)
                else:
                    del row['maps']
            stream.write(json.dumps(dict(unix_time=time.time(), daemons=rows))+'\n'); stream.flush()
            if stop.wait(5): break


def regenerate():
    import shutil
    from tools.prepare_simulator_bootstrap import regenerate_log_stream_service
    config = prior.PREPARED / 'configuration'
    backup = ROOT / 'configuration-before'
    manifest = json.loads((config/'manifest.json').read_text())
    before = c.sha(config/'manifest.json')
    assert before == 'c62956db09436f6a565354a0f48c3ed18002417c34371a3402406d16f8332411'
    if backup.exists():
        assert c.sha(backup/'manifest.json') == before
    else:
        shutil.copytree(config, backup)
        shutil.copy2(prior.PREPARED/'run-spec.json', ROOT/'run-spec-before.json')
    generated = ROOT/'regenerated'
    regenerate_log_stream_service(backup, generated, str(prior.PREFIX),
                                  manifest['exception_logging']['log_directory'])
    for path in generated.rglob('*'):
        if path.is_file():
            target = config/path.relative_to(generated)
            target.parent.mkdir(exist_ok=True, parents=True)
            if target.exists(): target.chmod(0o644)
            shutil.copyfile(path, target); target.chmod(0o444)
    spec = json.loads((prior.PREPARED/'run-spec.json').read_text())
    spec['manifest_sha256'] = c.sha(config/'manifest.json')
    spec['job_sha256'] = c.sha(config/'jobs/com.apple.lsd.plist')
    c.save(prior.PREPARED/'run-spec.json', spec)
    c.save(ROOT/'composition.json', dict(before=before, after=spec['manifest_sha256'],
        provider=c.sha(prior.PREPARED/'provider/snapshot.json'), prefix=str(prior.PREFIX)))
    c.save(ROOT/'composition-files.json', {str(p.relative_to(config)):c.sha(p)
        for p in config.rglob('*') if p.is_file()})


def log_cursors(directory):
    return {str(p): p.stat().st_size for p in Path(directory).glob('*.log')}


def retain_log_deltas(directory, cursors, output):
    result = []
    output = Path(output); output.mkdir(exist_ok=True)
    for path in Path(directory).glob('*.log'):
        offset = cursors.get(str(path), 0)
        if path.stat().st_size < offset:
            raise ValueError('original log shrank during lifecycle: '+str(path))
        with path.open('rb') as stream:
            stream.seek(offset); data = stream.read()
        (output/path.name).write_bytes(data)
        result.append(dict(path=str(path), offset=offset, size=len(data), sha256=c.sha(output/path.name)))
    return result


def main():
    ROOT.mkdir(exist_ok=True)
    if '--record' in sys.argv:
        i = sys.argv.index('--record')
        return record(ROOT, sys.argv[i+1], sys.argv[i+2:], 10800).returncode
    if '--regenerate' in sys.argv:
        return regenerate()
    for flag in ('--logs-before', '--logs-after'):
        if flag in sys.argv:
            output = Path(sys.argv[sys.argv.index(flag)+1])
            manifest = json.loads((prior.PREPARED/'configuration/manifest.json').read_text())
            logs = manifest['exception_logging']['log_directory'].removeprefix('/Volumes/SystemRoot')
            cursor_path = output/'original-log-cursors.json'
            if flag == '--logs-before':
                c.save(cursor_path, log_cursors(logs))
            else:
                c.save(output/'original-log-deltas.json', retain_log_deltas(logs,
                    json.loads(cursor_path.read_text()), output/'logging-output'))
            return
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
            command[i+1] = '1400'
            if args: args = (1750, *args[1:])
        if label == 'volume-observation' and args: args = (1750, *args[1:])
        if label == 'original-run':
            original_run('log-cursors', c.DOCKER+['python3','-B',SELF,'--logs-before',str(c.OUT)])
            try:
                return original_run(label, command, *args, **kwargs)
            finally:
                original_run('retain-logs', c.DOCKER+['python3','-B',SELF,'--logs-after',str(c.OUT)])
        return original_run(label, command, *args, **kwargs)
    c.run = routed
    return prior.main()


if __name__ == '__main__':
    sys.exit(main())
