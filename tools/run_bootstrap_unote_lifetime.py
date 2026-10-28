#!/usr/bin/env python3
"""Passive, bounded accepted-bootstrap UI replay for the deferred unote question."""
import argparse
import contextlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tools import run_bootstrap_lsd_user_container as base

OUT = Path('/mnt/DATA/xsim-linux-cache/bootstrap-backboardd-unote-20261028-r1')
SOURCE = Path('/mnt/DATA/xsim-linux-cache/bootstrap-sqlite-delete-20261025-r40/replay-2/configuration-numeric')
PINS = {'sbin/launchd_sim': '8ec3fd5577d59c4b44a0b18c3b60790ea5834ec99a8751254eb94f8e4b7a34c3',
        'usr/libexec/xpcproxy_sim': '196575f63b6e79d56228f93f795c1b2e351d59de29625faefa044ec351fb8d36',
        'usr/libexec/backboardd': 'f4e3c56c8368e2903fcb032197252e238a0670c716aadc50911b4bd4b0c5a64f',
        'usr/lib/system/libdispatch.dylib': 'c8916ca8cc53d106df692b89a087324a6ce0b7b74e0772d95b6f1fbf3351c459'}


def bridge_plan(prefix, out):
    path = Path('/mnt/DATA/xsim-linux-cache/bootstrap-w40-prefix-display-launch-plan.json')
    text = path.read_text().replace('/mnt/DATA/xsim-linux-cache/bootstrap-w40-prefix', prefix)
    plan = json.loads(text)['launch_plan']['host_processes_in_order']
    paths = {'<linux frame socket>': str(out/'f.sock'), '<linux input socket>': str(out/'i.sock'),
             '<darwin frame socket>': '/Volumes/SystemRoot'+str(out/'f.sock'),
             '<darwin input socket>': '/Volumes/SystemRoot'+str(out/'i.sock'),
             '<png>': str(out/'frame.png'), '<json>': str(out/'frame.json')}
    assert max(len(paths[k]) for k in ('<darwin frame socket>', '<darwin input socket>')) < 104
    return plan, paths


def host_job(item, prefix, out, paths):
    label = 'org.xsim.unote.'+item['name']
    guest = '/Volumes/SystemRoot'
    helper = guest+prefix+'-bridge/launchctl-context'
    command = [helper, 'submit', '-l', label, '-o', guest+str(out/(item['name']+'.log')),
               '-e', guest+str(out/(item['name']+'.log')), '--', '/usr/bin/env']
    command += [key+'='+value for key, value in item['environment'].items()]
    command += [paths.get(arg, arg) for arg in item['arguments']]
    return command, [helper, 'remove', label]


def stage(source, target, prefix):
    """Only relocate authored configuration paths and the accepted prefix."""
    target.mkdir()
    pins = {}
    for path in source.rglob('*'):
        relative = path.relative_to(source)
        dest = target / relative
        if path.is_symlink():
            raise ValueError('configuration symlink refused')
        if path.is_dir():
            dest.mkdir()
        else:
            pins[str(relative)] = base.sha(path)
            data = path.read_text().replace(str(source), str(target))
            data = data.replace('/mnt/DATA/xsim-linux-cache/bootstrap-w40-prefix', prefix)
            dest.write_text(data)
    return pins


def lifetime(process):
    return process['pid'], process['start']


def power_identity():
    socket = '/mnt/DATA/xsim-linux-cache/bootstrap-lsd-user-container-20261028-r1/power.sock'
    rows = [p for p in base.census() if socket in p['argv'] and
            p['argv'][0].endswith('/iokit_power_bridge') and p['state'] != 'Z']
    assert len(rows) == 1
    process = rows[0]
    st = Path(socket).stat()
    return dict(pid=process['pid'],start=process['start'],argv=process['argv'],
                executable_sha256=base.sha(Path('/proc',str(process['pid']),'exe')),
                socket_device=st.st_dev,socket_inode=st.st_ino)


def sample(out, known):
    rows = base.census()
    lookup = {p['pid']: p for p in rows}
    result = []
    for p in rows:
        if p['comm'] != 'mldr' or p['state'] == 'Z':
            continue
        proc = Path('/proc', str(p['pid']))
        try:
            maps = (proc/'maps').read_text()
            if '/RuntimeRoot/' not in maps:
                continue
            key = lifetime(p)
            if key not in known:
                chain = [p]
                while chain[-1]['ppid'] in lookup and len(chain) < 20:
                    chain.append(lookup[chain[-1]['ppid']])
                server = next(r for r in chain if r['comm'] == 'darlingserver')
                state = base.owned_state('accepted')
                assert server['argv'][1] == state['names']['prefix']
                assert base.sha(Path('/proc', str(server['pid']), 'exe')) == state['providers']['darlingserver']
                proofs = {}
                for image, pin in PINS.items():
                    suffix = '/RuntimeRoot/' + image
                    if any('r-x' in l and l.endswith(suffix) for l in maps.splitlines()):
                        proofs[image] = base.authenticate_original(p, maps, suffix, pin)
                        if image.endswith('/libdispatch.dylib'):
                            from tools.observer_mapped_image import checked_image_site
                            mapping = proofs[image]['mapping'].split()
                            start = int(mapping[0].split('-')[0],16)
                            fd = os.open(proc/'mem',os.O_RDONLY)
                            try:
                                for vm in (0x26b63,0x26b9b):
                                    proofs[hex(vm)] = checked_image_site(p['pid'],maps,suffix,start+vm,pin,
                                        lambda address,size:os.pread(fd,size,address))
                            finally:os.close(fd)
                known[key] = dict(process=p, ancestry=chain, proofs=proofs, maps=maps, unix_time=time.time())
                base.save(out/('identity-%d-%s.json' % key), known[key])
            tasks = []
            for task in (proc/'task').iterdir():
                try:
                    tasks.append(dict(tid=int(task.name), syscall=(task/'syscall').read_text(), wchan=(task/'wchan').read_text()))
                except OSError:
                    pass
            result.append(dict(process=p, tasks=tasks))
        except (OSError, StopIteration) as error:
            result.append(dict(process=p, error=repr(error)))
    return dict(unix_time=time.time(), processes=result)


def run_inner():
    base.OUT = OUT
    state = base.owned_state('accepted')
    prefix = state['names']['prefix']
    with (OUT/'owner-before.json').open('x') as stream, contextlib.redirect_stdout(stream):
        base.inspect('accepted')
    base.save(OUT/'original-pins.json', dict(provider_snapshot_sha256=state['source_snapshot_sha256'],
              runtime_dmg_sha256=base.sha('/runtime-image.dmg'),
              images={p: base.sha(base.RT/p) for p in PINS}))
    target = OUT/'configuration'
    base.save(OUT/'configuration-source-pins.json', stage(SOURCE, target, prefix))
    parent = '/Volumes/SystemRoot' + str(target/'parent-job.plist')
    caller = ['env', 'DPREFIX='+prefix, 'timeout', '--kill-after=5', '120', 'darling', 'shell']
    rendezvous = caller + ['/usr/bin/env', 'XSIM_BOOTSTRAP_REGISTRAR_EUID=1000',
        '/Volumes/SystemRoot/mnt/DATA/xsim-linux-cache/bootstrap-host-rendezvous-numeric-v53-v2/bootstrap-host-rendezvous']
    tail = [json.loads((target/'manifest.json').read_text())['darwin_runtime_root']+'/usr/lib/system/host/liblaunch_sim.dylib',
            json.loads((target/'manifest.json').read_text())['parent_service']]
    log = Path(prefix)/'private/var/log/dserver.log'
    offset = log.stat().st_size
    known = {}; loaded = registered = False
    hosts = []
    try:
        if OUT.name == 'attempt2':
            plan, paths = bridge_plan(prefix, OUT.parent)
            for item in plan:
                if item['side'] != 'darwin-host' or item['name'] == 'indigo-host-probe':continue
                command, remove = host_job(item, prefix, OUT, paths)
                hosts.append(remove)
                base.run('submit-'+item['name'], caller+command, 130)
                deadline = time.monotonic()+30
                logfile = OUT/(item['name']+'.log')
                while not logfile.exists() or item['ready_marker'] not in logfile.read_text(errors='replace'):
                    if time.monotonic() >= deadline:raise RuntimeError('host not ready: '+item['name'])
                    time.sleep(.1)
        loaded = True
        base.run('load-original', caller+['/bin/launchctl', 'load', parent], 130)
        registered = True
        base.run('register-parent', rendezvous+['register-parent']+tail, 130)
        deadline = time.monotonic()+120
        with (OUT/'startup-samples.jsonl').open('x') as stream:
            while time.monotonic() < deadline:
                stream.write(json.dumps(sample(OUT, known))+'\n'); stream.flush()
                time.sleep(1)
    finally:
        base.save(OUT/'explicit-cleanup-boundary.json', dict(unix_time=time.time(), known_lifetimes=list(known)))
        if registered:
            base.run('unregister-parent', rendezvous+['unregister-parent']+tail, 130, False)
        if loaded:
            base.run('unload-original', caller+['/bin/launchctl', 'unload', parent], 130, False)
        deadline = time.monotonic()+45
        with (OUT/'cleanup-samples.jsonl').open('x') as stream:
            while True:
                row=sample(OUT, known);stream.write(json.dumps(row)+'\n');stream.flush()
                if not row['processes'] or time.monotonic() >= deadline:break
                time.sleep(1)
        cleanup=[]
        for p in base.census():
            if lifetime(p) in known and p['state']!='Z':
                # Signal only a still-authenticated original lifetime after unload.
                assert lifetime(p)==lifetime(next(r for r in base.census() if r['pid']==p['pid']))
                os.kill(p['pid'], 9);cleanup.append(p)
        base.save(OUT/'cleanup-signals.json', dict(explicit_cleanup_sigkill=cleanup, unix_time=time.time()))
        for index, remove in enumerate(reversed(hosts)):
            base.run('remove-host-'+str(index), caller+remove, 130, False)
        with log.open('rb') as src, (OUT/'dserver.log').open('xb') as dest:
            src.seek(offset);shutil.copyfileobj(src,dest)
        logs=Path('/mnt/DATA/xsim-linux-cache/device26-bootstrap-ui-replay-v42/data/Library/Logs')
        shutil.copytree(logs,OUT/'original-logs',symlinks=True)
        base.run('mach-list',caller+['/bin/launchctl','list'],130,False)
        # Membership can settle after the launchctl response.
        time.sleep(5)
        with (OUT/'owner-after.json').open('x') as stream, contextlib.redirect_stdout(stream):
            base.inspect('accepted')
    base.save(OUT/'classification.json',dict(classification='Unverified',
        reason='Passive replay does not capture the exact disabled-DISPATCH2 delete, terminal acknowledgement and owner-before-consumption generation.',
        observed_lifetimes=list(known), debugger_attached=False, provider_changed=False))


def main():
    global OUT
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--inner',action='store_true')
    parser.add_argument('--attempt2',action='store_true')
    args=parser.parse_args()
    if args.attempt2:OUT=OUT/'attempt2'
    if args.inner:return run_inner()
    OUT.mkdir(exist_ok=False)
    if not args.attempt2:
        evidence=Path(__file__).resolve().parents[1]/'.cache/evidence'/OUT.name
        evidence.symlink_to(OUT, target_is_directory=True)
    base.OUT=OUT
    viewer=None
    power=power_identity()
    base.save(OUT/'power-before.json',power)
    try:
        if args.attempt2:
            state=base.owned_state('accepted');plan,paths=bridge_plan(state['names']['prefix'],OUT.parent)
            command=[paths.get(arg,arg) for arg in plan[0]['command']]+['--timeout','600']
            with (OUT/'viewer.stdout').open('x') as stream:
                viewer=subprocess.Popen(command,stdout=stream,stderr=subprocess.STDOUT,env=dict(os.environ,QT_QPA_PLATFORM='offscreen'))
            base.save(OUT/'viewer-command.json',dict(command=command,pid=viewer.pid))
            deadline=time.monotonic()+15
            while not (OUT.parent/'f.sock').exists():
                if viewer.poll() is not None or time.monotonic()>=deadline:raise RuntimeError('viewer socket absent')
                time.sleep(.1)
        base.run('original-controller',base.DOCKER+['env','PYTHONPATH=/workspace','PYTHONDONTWRITEBYTECODE=1',
                 'python3','-B','/workspace/tools/run_bootstrap_unote_lifetime.py','--inner']+(['--attempt2'] if args.attempt2 else []),650)
    finally:
        if viewer:
            viewer.terminate();viewer.wait(timeout=10)
            base.save(OUT/'viewer-exit.json',dict(returncode=viewer.returncode))
        after=power_identity()
        base.save(OUT/'power-after.json',after)
        assert power == after


if __name__=='__main__':main()
