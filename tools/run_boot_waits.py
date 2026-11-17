"""Measurement-only round-six lifetime, using the round-five frozen bundle."""
import json
from pathlib import Path
import subprocess
import time
from tools import run_image_cache_lifetime as common
from tools.run_server_hash_perf import home_recognized
from tools import cache_disk_gate as disk
from tools.qualify_container_perf import group
from tools.qualify_boot_waits import helper, EVIDENCE

BASE = Path('/mnt/DATA/xsim-linux-cache')
ROOT = BASE/'pf6/r1'
CONTAINER = 'xsim-clean-pf6'


def run(name="r1", traced=True):
    global ROOT
    ROOT = BASE/"pf6"/name
    common.EVIDENCE = EVIDENCE
    # Do not inspect or operate on another owner's containers.
    common.lane = lambda label: common.note(label + ': pressure check only; other owners untouched')
    common.BUILD = BASE/'pf5/bundle-ab'
    if not (EVIDENCE/'synthetic-qualified.json').exists():
        raise ValueError('qualification required')
    if ROOT.exists():
        raise ValueError('fresh root required')
    names = subprocess.check_output(['docker', 'ps', '-a', '--format', '{{.Names}}'], text=True).splitlines()
    if CONTAINER in names:
        owned = {json.loads(receipt.read_text())['stdout'].strip() for receipt in EVIDENCE.glob('*-create.json')} 
        state = json.loads(subprocess.check_output(['docker','inspect',CONTAINER]))[0]
        if state['Id'] not in owned or state['State']['Running']:
            raise ValueError('existing container is not this round stopped container')
        common.command(name+'-remove', ['docker','rm',CONTAINER])
    disk.gate(EVIDENCE/'disk-busy.jsonl', 'before-preparation')
    ROOT.parent.mkdir(exist_ok=True)
    spec = json.loads((EVIDENCE.parent/'20261117-server-thread-r5/r2-container/container-create.json').read_text())
    argv = [CONTAINER if a == 'xsim-clean-boot' else a for a in spec['command']]
    common.command(name+'-create', argv)
    common.command(name+'-start', ['docker','start',CONTAINER])
    common.command(name+'-mount', ['docker','exec','--user','root',CONTAINER,'sh','-c','mkdir -p /ios-mount-root; /usr/local/bin/apfs-fuse -o ro,allow_other /runtime-image.dmg /ios-mount-root'])
    common.command(name+'-prepare', ['docker','exec','--user','root','-e','XSIM_DISPLAY_CONTAINER='+CONTAINER,'--workdir','/workspace',CONTAINER,'python3','-B','-m','tools.prepare_clean_boot',str(common.BUILD),str(ROOT)])
    disk.gate(EVIDENCE/'disk-busy.jsonl', 'before-lifetime', group(CONTAINER))
    common.command(name+'-floor-launch', ['python3', 'tools/disk_floor.py'])
    scope = group(CONTAINER)
    stop = EVIDENCE/(name+'-stop')
    trace = '/tmp/xsim-pf6-'+name+'.trace'
    children = []
    try:
        observers = [('cpu', ['tools.observe_container_cpu', scope, str(EVIDENCE/(name+'-cpu.jsonl')), str(stop)])]
        if traced:
            observers.insert(0, ('trace', ['tools.observe_boot_waits', scope, trace, str(stop)]))
        for label, args in observers:
            cmd = helper('xsim-pf6-'+label) + ['python3', '-m'] + args
            common.note(f'Launching {cmd}')
            log = (EVIDENCE/f'{name}-{label}.stderr').open('w')
            children.append((subprocess.Popen(cmd, stderr=log, stdout=log), log))
        deadline = time.monotonic()+40
        while traced and (not Path(trace).exists() or 'READY' not in Path(trace).read_text()):
            if time.monotonic()>deadline or any(p.poll() is not None for p,_ in children):
                raise RuntimeError('observer readiness failed')
            time.sleep(.2)
        common.command(name+'-launch', ['python3', '-B', '-m', 'tools.run_display_fixedroot', 'detach'], env={**common.environment(ROOT), 'XSIM_DISPLAY_CONTAINER': CONTAINER}, cwd=BASE/'pf4/controlbuild/controller')
        tracing = True
        disk_before = disk.reading()
        last_disk = time.monotonic()
        while not (ROOT/'fixedroot-result.json').exists():
            time.sleep(10)
            if time.monotonic() - last_disk >= 20:
                disk_after = disk.reading(disk_before['device'])
                disk.record(disk_before, disk_after, EVIDENCE/'disk-busy.jsonl', 'during', scope)
                disk_before = disk_after
                last_disk = time.monotonic()
            common.note('r1 running; '+Path('/proc/pressure/io').read_text().splitlines()[1])
            home = ROOT/'home-recognition.jsonl'
            if tracing and home.exists() and home_recognized(home.read_text()):
                stop.touch(); tracing=False
                common.note('Home recognition seen; stopping trace/sampler')
            if tracing and any(p.poll() is not None for p,_ in children):
                raise RuntimeError('observer failed')
        common.note('Controller result '+(ROOT/'fixedroot-result.json').read_text())
    finally:
        stop.touch()
        for child, log in children:
            child.wait(timeout=40); log.close()
        disk.gate(EVIDENCE/'disk-busy.jsonl', 'after-lifetime', scope)
        common.command(name+'-stop', ['docker', 'stop', '-t', '30', CONTAINER], check=False)


if __name__ == '__main__':
    import sys
    run(sys.argv[1] if len(sys.argv)>1 else 'r1', traced='--untraced' not in sys.argv)
