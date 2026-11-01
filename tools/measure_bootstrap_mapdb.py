"""One bootstrap-owned R13 lifecycle, using the qualified registration engine."""
import json
import sys
import time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tools import receive_bootstrap_volume_attributes as receiver
from tools import observe_bootstrap_volume_attributes as observer
from tools.observe_lsd_registration import render as engine_render

ROOT = receiver.c.ROOT
LARGE = receiver.DATA
OUT = LARGE / 'bootstrap-lsd-mapdb-measured-20261102-r1'
SELF = '/workspace/tools/measure_bootstrap_mapdb.py'
FLAGS = ['--descriptor-identity', '--binding-repair', '--covered-mounts', '--stat-route', '--canonical-receiving', '--mixed-fullpath', '--post-canonical']


def render(config, source_root=None):
    # Same engine and expressions are exercised by the synthetic signal test.
    from copy import deepcopy
    config = deepcopy(config)
    for stage in config['stages'].values():
        stage.setdefault('capture', {}).update(stack='opaque(rsp,8192)', frame='rbp')
    return engine_render(config, source_root)


def configure(original, prepared):
    from copy import deepcopy
    cfg = deepcopy(original)
    signed = '(rax & 0xffffffff)-0x100000000 if rax & 0x80000000 else rax & 0xffffffff'
    def stage(vm, capture=None, **kw):
        return dict(vm=vm, capture=capture or {}, **kw)
    cfg['images'] = dict(cf=dict(image='/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation', sha256='ec19d9e032c9bb066183cdcc90b40b1519002f5eaf62d264685f423932ecfbc9', text_vm=0, fat_offset=16384))
    cfg.update(max_events=256, initial=['registration_return', 'runloop', 'listener'], stages=dict(
        registration_return=stage(0xabfe0, dict(status=signed, node='opaque(rbx,256)'), static_add=['registration_log']),
        registration_log=stage(0xac01d, dict(status='rdi & 0xffffffff', path='string(rsi)')),
        runloop=stage(0x170a74, select_thread=True, static_add=['receive', 'read_request']),
        listener=stage(0xf7e3c, dict(connection='rdx'), next_address='word(rsp)', add=['listener_return']),
        listener_return=stage(0, dict(accepted='rax & 255')),
        read_request=stage(0xf0a3a, dict(client='rdi', completion='rdx'), next_address='word(rsp)', add=['read_return']),
        read_return=stage(0, dict(result='rax')),
        receive=stage(0x930b5, dict(port='rdi & 0xffffffff', buffer_slot='rsi', output_port='rdx', timeout='rcx & 0xffffffff'), image='cf', selected_only=True, remember=True, next_address='word(rsp)', add=['receive_return']),
        receive_return=stage(0, dict(result='rax & 255', entry="saved['receive']", header="opaque(word(saved['receive']['buffer_slot']),64)", received_port="opaque(saved['receive']['output_port'],4)"), selected_only=True, static_add=['receive'])
    ))
    return cfg


def setup():
    c = receiver.c
    OUT.mkdir(exist_ok=True)
    c.OUT = OUT
    c.run('archive-marker', c.inner('archive-marker'))
    power = LARGE/'bootstrap-lsd-user-container-20261028-r1/power.sock'
    c.run('power-listener', ['ss','-xlpn'])
    if not power.exists():
        c.run('power-start', ['systemd-run','--user','--unit=xsim-bootstrap-mapdb-20261102','--property=KillMode=process',str(LARGE/'native-iokit-power-v68-provider-r1/production/iokit_power_bridge'),'--socket',str(power),'--log',str(OUT/'power.jsonl'),'--owner','bootstrap'])
        time.sleep(1)
    c.run('accepted-start', ['python3',str(ROOT/'tools/start_bootstrap_native.py'),'--state',str(c.STATE/'recovered-state.json'),'--evidence',str(OUT/'accepted-start'),'--log',str(OUT/'accepted-server.log'),'--iokit-power-bridge',str(power)])
    for label, args in [('stop-system',['stop','com.apple.launchctl.System']), ('unload-iokitd',['unload','/System/Library/LaunchDaemons/org.darlinghq.iokitd.plist'])]:
        c.run(label,c.DOCKER+['env','DPREFIX='+str(LARGE/'bootstrap-r45-prefix'),'timeout','30','darling','shell','/bin/launchctl']+args,45,False)
    c.run('settled', c.inner('inspect'))


def strace_command(output, target):
    return ['strace', '-f', '-ttt', '-s', '512', '-e', 'trace=%file', '-o', str(output)] + target


def original_with_captures():
    import subprocess
    import threading
    import signal
    c = receiver.c
    state = c.owned_state('candidate')
    server = json.loads((c.OUT/'candidate-owner.stdout').read_text())['server'][0]
    tracecmd = strace_command(c.OUT/'filesystem.strace', ['-p', str(server['pid'])])
    c.save(c.OUT/'filesystem-command.json', dict(command=tracecmd, started_unix=time.time()))
    trace = subprocess.Popen(tracecmd, stdout=(c.OUT/'strace.stdout').open('w'), stderr=(c.OUT/'strace.stderr').open('w'))
    failures = []
    def client():
        try:
            end=time.monotonic()+520
            while time.monotonic()<end:
                p=c.OUT/'user-resource.stdout'
                if p.exists() and '\"kind\": \"receive\"'.replace('\\','') in p.read_text(): break
                time.sleep(.5)
            else: raise RuntimeError('no main runloop receive before client deadline')
            c.run('existing-client', ['python3', '/workspace/tools/run_bootstrap_existing_ls_client.py', str(c.OUT)], 180, False)
        except BaseException as error: failures.append(repr(error))
    worker=threading.Thread(target=client);worker.start()
    try: ORIGINAL_RUN()
    finally:
        worker.join(160)
        trace.send_signal(signal.SIGINT)
        code=trace.wait(timeout=20)
        c.save(c.OUT/'filesystem-result.json',dict(exit_code=code, finished_unix=time.time(), errors=failures, client_thread_alive=worker.is_alive()))

ORIGINAL_RUN = receiver.c.original_run


def main():
    if '--setup' in sys.argv:
        return setup()
    receiver.c.original_run = original_with_captures
    receiver.POST_CANONICAL_OUT = OUT/'artifacts'
    receiver.POST_CANONICAL_OUT.mkdir(parents=True, exist_ok=True)
    # Route all recursive controller calls through this file so output paths
    # and the observer remain identical inside the container.
    oldrun = receiver.c.run
    def run(label, command, *args, **kw):
        command = [(SELF if command[0]=='docker' else str(ROOT/'tools/measure_bootstrap_mapdb.py')) if str(v) in ('/workspace/tools/receive_bootstrap_volume_attributes.py', str(ROOT/'tools/receive_bootstrap_volume_attributes.py')) else str(v) for v in command]
        if '/workspace/tools/observe_bootstrap_stat_route.py' in command:
            command[command.index('/workspace/tools/observe_bootstrap_stat_route.py')] = SELF
            command.insert(command.index(SELF)+1, '--observe')
        return oldrun(label, command, *args, **kw)
    receiver.c.run = run
    if '--observe' in sys.argv:
        output = sys.argv[sys.argv.index('--observe')+1]
        observer.configure = configure
        observer.render = render
        return observer.capture(output)
    oldmarker = receiver.candidate_marker_lifetime
    def marker(output, prepared, prefix):
        try: return oldmarker(output, prepared, prefix)
        except AssertionError:
            row=json.loads((LARGE/'bootstrap-post-canonical-registration-20261030-r13/continuation-20261101/artifacts/run2/candidate-owner.stdout').read_text())['server'][0]
            assert row['argv'][1]==prefix and int((Path(prefix)/'.init.pid').read_text())==row['pid']
            return row
    receiver.candidate_marker_lifetime = marker
    receiver.main()

if __name__ == '__main__':
    main()
