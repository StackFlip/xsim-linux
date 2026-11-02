"""Measure original diagnosticd's filter publication in the owned bootstrap domain."""
import json
import os
from pathlib import Path
import shutil
import sys
import threading
import time
import traceback

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tools import measure_bootstrap_log_stream as previous
from tools.observe_lsd_registration import render as base_render
from tools.observe_native_getcwd import record

c = previous.c
prior = previous.prior
ROOT = c.LARGE / 'bootstrap-diagnosticd-filter-20261102-r10'
SELF = '/workspace/tools/measure_bootstrap_diagnostic_filter.py'
OLD_ROOT = previous.ROOT
BASE_CONFIGURATION = previous.configuration
BASE_RENDER = previous.render
BASE_MARKER = previous.marker_lifetime
SIGNED = '(rax & 0xffffffff)-0x100000000 if rax & 0x80000000 else rax & 0xffffffff'
DIAGNOSTIC_SHA = '5c5d0a5df447a4f0e21328fe8df580e32338ceee873d785c7de959580c45f896'


def configuration(process, role='lsd'):
    cfg = BASE_CONFIGURATION(process, role)
    stages = cfg['stages']
    stages['registration_return']['capture']['process_stream'] = "opaque(image_address('trace',0x2057c),8)"
    stages['registration_return']['static_add'].append('managed_syscall')
    stages['registration_return']['remove'] = ['prewarm', 'stream_decision']
    cfg['images']['kernel'] = dict(image='/usr/libexec/darling/usr/lib/system/libsystem_kernel.dylib',
        sha256='c0639e7f383a6f04caa1111d7aa5ce0b0fc66769e77c6ae1f44fe16cf73cdd61', text_vm=0, fat_offset=0)
    stages['managed_syscall'] = dict(image='kernel', vm=0x46590, once=True, remember=True,
        accept="rdi in (2,4,6,257,262,332) and 'ManagedSettings.framework' in string(rdx if rdi in (257,262,332) else rsi)",
        capture=dict(number='rdi', path='string(rdx if rdi in (257,262,332) else rsi)',
                     arguments='[rsi,rdx,rcx,r8,r9,word(rsp+8)]', caller='word(rsp)'),
        next_address='word(rsp)', add=['managed_syscall_return'])
    stages['managed_syscall_return'] = dict(vm=0, capture=dict(result=SIGNED, request="saved['managed_syscall']"))
    # Count a complete twenty minutes after registration starts, rather than
    # including the cold loader time in that requested window.
    cfg.update(observer_seconds=1800, profile_seconds=1800)
    return cfg


def capture_configuration(process, role='lsd'):
    from tools.observe_bootstrap_bundle_node import configuration as bundle_configuration
    cfg = configuration(process, role)
    maps = Path('/proc',str(process['pid']),'maps').read_text()
    cfg['images'].update(bundle_configuration(process,maps)['images'])
    return cfg


def render(config, source_root=None):
    script = BASE_RENDER(config, source_root)
    helper = '''def image_address(name, vm):
    image=CONFIG['images'][name]
    rows=pathlib.Path('/proc/%d/maps'%pid).read_text().splitlines()
    row=next(line.split(maxsplit=5) for line in rows if 'r-x' in line and line.endswith(image['image']))
    return int(row[0].split('-')[0],16)-(image['text_vm']+int(row[2],16)-image['fat_offset'])+vm
'''
    script = script.replace('def memory(a, n):', helper+'\ndef memory(a, n):')
    script = script.replace('registration_ready=registration_ready,', 'image_address=image_address, registration_ready=registration_ready,')
    needle = "            if spec.get('select_thread'): selected_thread=tid"
    script = script.replace(needle, "            if self.role=='managed_syscall_return' and r['rax'] & 0xffffffffffffffff != 0xfffffffffffffffe: spec=dict(spec,static_add=['managed_syscall'])\n"+needle)
    # The previous renderer resets at registration entry to 1200 seconds.
    return script


def diagnostic_configuration(process):
    cfg = dict(image='/RuntimeRoot/usr/libexec/diagnosticd', sha256=DIAGNOSTIC_SHA,
               text_vm=0x100000000, fat_offset=16384, pid=process['pid'],
               start_ticks=process['start'], max_events=100, initial=['writer', 'self_client'], stages={})
    def site(vm, capture=None, **kw):
        return dict(vm=0x100000000+vm, capture=capture or {}, **kw)
    cfg['stages'] = dict(
        writer=site(0x3c22, dict(filter_pointer='word(slide+0x1000082f0)', caller='word(rsp)'),
                    once=False),
        self_client=site(0x4600, static_add=['mkstemp']),
        mkstemp=site(0x3d41, dict(path='string(rdi)', destination='string(rbp-0x430)'),
                     remember=True, static_add=['mkstemp_return']),
        mkstemp_return=site(0x3d46, dict(result=SIGNED, request="saved['mkstemp']"),
                            static_add=['rename']),
        rename=site(0x3dde, dict(source='string(rdi)', destination='string(rsi)'),
                    remember=True, static_add=['rename_return']),
        rename_return=site(0x3de3, dict(result=SIGNED, request="saved['rename']"),
                           remove=['writer'], finish=True))
    return cfg


def observe_diagnostic(output):
    from tools.observe_bootstrap_container_result import controlled_debugger
    deadline = time.monotonic()+900
    while time.monotonic() < deadline:
        if (output/'observer-stop-request.json').exists():
            raise RuntimeError('owner cleanup before diagnosticd discovery')
        selected = previous.daemon_rows(c.census(), lambda pid: Path('/proc', str(pid), 'maps').read_text())
        selected = next((row for row in selected if row['name']=='diagnosticd'), None)
        if selected: break
        time.sleep(.1)
    else: raise RuntimeError('no original diagnosticd mappings')
    process, maps = selected['process'], selected['maps']
    proof = c.authenticate_original(process, maps, '/RuntimeRoot/usr/libexec/diagnosticd', DIAGNOSTIC_SHA)
    c.save(output/'diagnosticd-identity.json', dict(process=process, maps=maps, proof=proof))
    cfg = diagnostic_configuration(process)
    c.save(output/'diagnosticd-config.json', cfg)
    script = output/'diagnosticd.gdb'; script.write_text(base_render(cfg, c.ROOT))
    debugger = prior.prior.m.DEBUGGER
    result = controlled_debugger([str(debugger),'-q','-nx','-batch','-p',str(process['pid']),'-x',str(script)],
        output/'observer-stop-request.json',1600,output/'diagnosticd.stdout',output/'diagnosticd.stderr')
    c.save(output/'diagnosticd-debugger.json', result)
    rows = [json.loads(line.split(' ',1)[1]) for line in (output/'diagnosticd.stdout').read_text().splitlines()
            if line.startswith('XSIM_REGISTRATION_RESULT ')]
    assert result['exit_code']==0 and len(rows)==1 and rows[0]['error'] is None, (result,rows)
    status = Path('/proc',str(process['pid']),'status').read_text()
    assert '\nTracerPid:\t0\n' in status
    c.save(output/'diagnosticd-detach.json', dict(validated=True,tracer_pid=0,result=rows[0]))


def retain_filter(directory, output, previous_digest=None):
    path = Path(directory)/'com.apple.diagnosticd.filter.plist'
    if not path.exists(): return previous_digest
    raw = path.read_bytes()
    import hashlib
    digest = hashlib.sha256(raw).hexdigest()
    if digest != previous_digest:
        target = Path(output)/('filter-'+digest+'.plist')
        target.write_bytes(raw)
        c.save(Path(output)/('filter-'+digest+'.json'), dict(path=str(path),unix_time=time.time(),
            sha256=digest,bytes_hex=raw.hex(),stat=list(path.stat())))
    return digest


def capture(output):
    output = Path(output)
    errors = []
    def diagnostic():
        try: observe_diagnostic(output)
        except BaseException as error:
            errors.append(dict(error=repr(error),traceback=traceback.format_exc()))
    monitor_stop = threading.Event()
    def monitor():
        digest = None
        directory = prior.PREPARED/'device/data/Library/Preferences/Logging'
        while True:
            digest = retain_filter(directory, output, digest)
            if monitor_stop.wait(.25): break
    worker = threading.Thread(target=diagnostic)
    monitor_worker = threading.Thread(target=monitor)
    worker.start(); monitor_worker.start()
    try:
        ORIGINAL_CAPTURE(output)
    finally:
        worker.join(timeout=40)
        monitor_stop.set(); monitor_worker.join()
        if worker.is_alive(): errors.append(dict(error='diagnostic observer did not stop'))
        c.save(output/'filter-observers.json', dict(errors=errors))
    if errors: raise RuntimeError(errors)


def marker_lifetime(output, prepared, prefix):
    marker = Path(prefix)/'.init.pid'
    if marker.exists():
        pid = int(marker.read_text())
        paths = list((OLD_ROOT/'artifacts').glob('run*/candidate-owner.stdout'))
        rows = [json.loads(p.read_text())['server'][0] for p in paths]
        rows = [r for r in rows if r['pid']==pid and r['argv'][1]==prefix]
        if len(rows)==1: return rows[0]
    return BASE_MARKER(output, prepared, prefix)


def regenerate():
    from tools.prepare_simulator_bootstrap import regenerate_diagnostic_filter_directory, prepare_logging_directories
    config = prior.PREPARED/'configuration'
    before = c.sha(config/'manifest.json')
    assert before == '1ffe9403cc8d9293167b3c6525bb018a1a5d1d3018c7053eee04cd1cbe95817f'
    shutil.copytree(config, ROOT/'configuration-before')
    shutil.copy2(prior.PREPARED/'run-spec.json', ROOT/'run-spec-before.json')
    manifest = regenerate_diagnostic_filter_directory(config, ROOT/'regenerated')
    prepare_logging_directories(manifest['data_root'])
    target = config/'manifest.json'; target.chmod(0o644)
    shutil.copyfile(ROOT/'regenerated/manifest.json', target); target.chmod(0o444)
    spec = json.loads((prior.PREPARED/'run-spec.json').read_text())
    spec['manifest_sha256'] = c.sha(target)
    c.save(prior.PREPARED/'run-spec.json',spec)
    c.save(ROOT/'composition.json', dict(before=before,after=spec['manifest_sha256'],
        provider=c.sha(prior.PREPARED/'provider/snapshot.json'),prefix=str(prior.PREFIX)))
    c.save(ROOT/'composition-files.json', {str(p.relative_to(config)):c.sha(p)
        for p in config.rglob('*') if p.is_file()})


def main():
    ROOT.mkdir(exist_ok=True)
    if '--record' in sys.argv:
        i = sys.argv.index('--record')
        return record(ROOT,sys.argv[i+1],sys.argv[i+2:],10800).returncode
    if '--regenerate' in sys.argv: return regenerate()
    previous.ROOT = ROOT; previous.SELF = SELF
    previous.configuration = capture_configuration; previous.render = render
    previous.marker_lifetime = marker_lifetime
    prior.stage.capture = capture
    previous.capture = capture
    original_run = c.run
    def routed(label, command, *args, **kwargs):
        if label in ('original-run','volume-observation'):
            if args: args = (2400, *args[1:])
        if label == 'original-run':
            command = list(command)
            command[command.index('--post-helper-seconds')+1] = '2100'
        return original_run(label,command,*args,**kwargs)
    c.run = routed
    return previous.main()


ORIGINAL_CAPTURE = previous.capture
if __name__ == '__main__':
    sys.exit(main())
