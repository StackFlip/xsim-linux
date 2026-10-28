#!/usr/bin/env python3
"""Opt-in, buffered timing for authored fixture workers only.

No timing I/O occurs until uninstall/process exit. This observes Python calls,
not kernel syscall completion. Pair it with the passive per-thread sampler.
"""
import atexit
import json
import os
from pathlib import Path
import sys
import threading
import time

FILES = {'controller.py', 'observe_parent_startup.py', 'observe_parent_unload.py',
         'test_bootstrap_helper_authentication.py', 'test_server_signal_count.py',
         'bootstrap_parent_signal_note.py', 'bootstrap_parent_shutdown.py', 'bootstrap_service_stop.py',
         'bootstrap_shutdown_lifecycle.py', 'pathlib.py'}
FUNCTIONS = {'launch_observer', 'after_attach', 'publish', 'emit', 'flush', 'save',
             'resume', 'stop_all', 'event', 'consume_event', 'ptrace', 'registers',
             'authentic', 'advance', 'program', 'wait', 'check', 'child_check', 'write_text', 'read_text', 'open'}
C_CALLS = {'fsync', 'write', 'flush', 'close', 'replace', 'rename', 'link', 'open', 'waitpid', '__exit__'}
_active = None


class Recorder:
    def __init__(self, output):
        self.output = Path(output)
        self.pid = os.getpid()
        self.rows = []
        self.truncated = False

    def profile(self, frame, event, arg):
        if os.getpid() != self.pid:
            return
        name = frame.f_code.co_name
        filename = frame.f_code.co_filename
        if filename.rsplit('/', 1)[-1] not in FILES:
            return
        c_event = event.startswith('c_')
        if (c_event and getattr(arg, '__name__', '') not in C_CALLS) or (not c_event and name not in FUNCTIONS):
            return
        if len(self.rows) >= 200000:
            self.truncated = True
            return
        row = dict(monotonic_ns=time.monotonic_ns(), pid=self.pid,
                   native_tid=threading.get_native_id(), event=event,
                   file=filename, function=name, line=frame.f_lineno)
        if c_event:
            row['operation'] = getattr(arg, '__name__', '')
        local = frame.f_locals
        for key in ('tid', 'status', 'request', 'data', 'address', 'signo', 'kind', 'name', 'path', 'created', 'temporary'):
            value = local.get(key)
            if isinstance(value, (str, int, Path)):
                row[key] = str(value) if isinstance(value, Path) else value
        owner = local.get('self')
        if owner is not None and hasattr(owner, 'phase'):
            row.update(phase=owner.phase, stopped=sorted(owner.stopped), threads=sorted(owner.threads))
        if name == 'registers' and event == 'return' and isinstance(arg, dict):
            row['registers'] = arg
        self.rows.append(row)

    def trace(self, frame, event, arg):
        if frame.f_code.co_name != 'publish' or frame.f_code.co_filename.rsplit('/',1)[-1] != 'controller.py':
            return None
        if event == 'line':
            self.profile(frame, 'line', None)
        return self.trace

    def close(self):
        if os.getpid() != self.pid:
            return
        sys.setprofile(None)
        sys.settrace(None)
        self.output.mkdir(parents=True, exist_ok=True)
        (self.output / ('operations-%d.json' % self.pid)).write_text(json.dumps(
            dict(pid=self.pid, truncated=self.truncated, rows=self.rows,
                 limitation='buffered Python/C call timings; not syscall tracing'), indent=2)+'\n')


def install_from_environment():
    global _active
    output = os.environ.get('XSIM_FIXTURE_ARMING_DIAGNOSTICS')
    if not output or _active is not None:
        return _active
    if sys.getprofile() is not None or sys.gettrace() is not None:
        raise RuntimeError('refusing to replace another profiler')
    _active = Recorder(output)
    atexit.register(_active.close)
    sys.setprofile(_active.profile)
    if os.environ.get('XSIM_FIXTURE_ARMING_LINE_TRACE') == '1':
        sys.settrace(_active.trace)
    return _active


def run_diagnosis(work):
    """One pinned targeted replay on host and aux; always restore stopped aux."""
    import hashlib
    import shutil
    import subprocess
    root = Path(__file__).resolve().parents[1]
    previous = Path('/mnt/DATA/xsim-linux-cache/ff1s')
    work = Path(work).resolve()
    if not work.is_relative_to(Path('/mnt/DATA/xsim-linux-cache')):
        raise ValueError('DATA work root required')
    work.mkdir(exist_ok=False)
    def sha(p):
        return hashlib.sha256(p.read_bytes()).hexdigest()
    original = json.loads((previous/'pins-before.json').read_text())
    mismatch = [n for n,h in original.items() if sha(previous/'source'/n)!=h]
    if mismatch:
        raise ValueError('prior pins changed: '+repr(mismatch))
    source = work/'source'
    shutil.copytree(previous/'source',source,symlinks=True)
    shutil.copytree(previous/'cache-large',work/'cache-large',symlinks=True)
    (source/'.cache/large').unlink()
    (source/'.cache/large').symlink_to(work/'cache-large')
    relocations = {}
    for p in (source/'.cache/evidence').rglob('*.json'):
        old=p.read_text();new=old.replace(str(previous),str(work))
        if new!=old:
            p.chmod(0o644);p.write_text(new);relocations[str(p.relative_to(source))]=sha(p)
    overrides = ['tools/diagnose_fixture_arming.py','tests/test_fixture_arming_diagnosis.py',
                 'tools/observe_synthetic_fixture_progress.py','tests/test_synthetic_fixture_progress_observer.py',
                 'tools/observe_parent_startup.py','tests/test_bootstrap_helper_authentication.py']
    for name in overrides:
        shutil.copyfile(root/name,source/name)
    sys.path.insert(0, str(source))
    from tools.run_native_test_suite import manifest
    def save(name,value):
        (work/name).write_text(json.dumps(value,indent=2)+'\n')
    pins=manifest(source);save('pins-before.json',pins)
    save('derivation.json',dict(parent=str(previous),parent_pins_sha256=sha(previous/'pins-before.json'),
                               parent_verified=len(original),relocations=relocations,
                               overrides={n:sha(source/n) for n in overrides}))
    env=json.loads((previous/'environment.json').read_text())
    env={k:v.replace(str(previous),str(work)) for k,v in env.items()}
    env['XSIM_FIXTURE_ARMING_DIAGNOSTICS']=str(work/'operations')
    for k,v in env.items():
        if k.startswith('XSIM_') and ('ROOT' in k or k.endswith('EVIDENCE')):
            Path(v).mkdir(parents=True,exist_ok=True)
    for leaf in ['bin','fixtures','operations','startup']:
        (work/leaf).mkdir(exist_ok=True)
    (work/'bin/docker').symlink_to(source/'tools/run_native_test_suite.py')
    (work/'bin/gdb').symlink_to(source/'tools/run_native_test_suite.py')
    py='/mnt/DATA/xsim-linux-cache/python/cpython-3.12.13-linux-x86_64-gnu/bin/python3'
    def run(label,cmd,environment=env):
        started=time.monotonic()
        with (work/(label+'.stdout')).open('wb') as out,(work/(label+'.stderr')).open('wb') as err:
            result=subprocess.run(cmd,cwd=source,env=environment,stdout=out,stderr=err)
        save(label+'.json',dict(command=cmd,environment=environment,cwd=str(source),exit_code=result.returncode,
                               elapsed_seconds=time.monotonic()-started,apple_image_sha256=None,
                               provider_snapshot_sha256='252b3db0759f1df9747014d0e942d255d38ef1700a98c84dc0c3d3d1e7e487c8'))
        return result.returncode
    run('qualification',[py,'-B','-m','unittest','-v','test_fixture_arming_diagnosis','test_synthetic_fixture_progress_observer'])
    run('host-attempt-1',[py,'-B',str(source/'tools/observe_synthetic_fixture_progress.py'),
        '--output',str(work/'host-sampler'),'--marker',str(work),'--',py,'-B','-m','unittest','-v',
        'test_server_signal_count.ServerSignalCountTests.test_exact_composed_observer_signals_trap_then_fault',
        'test_server_signal_count.ServerSignalCountTests.test_exact_composed_observer_bounded_detach'])
    state=['/usr/bin/docker','inspect','-f','{{.State.Status}}','xsim-native-aux']
    run('initial-state',state)
    if (work/'initial-state.stdout').read_text().strip()!='exited':
        raise ValueError('aux must initially be stopped')
    owner=['/usr/bin/docker','exec','--user','root','xsim-native-aux',py,'-B','-c',
           'import sys,json;sys.path.insert(0,'+repr(str(source))+');from tools.run_native_lsd_resource_identifier import retained;print(json.dumps(retained(),sort_keys=True))']
    run('aux-start',['/usr/bin/docker','start','xsim-native-aux'])
    try:
        assert run('owner-before',owner)==0
        baseline=json.loads((previous/'aux-attempt-3/owner-before.stdout').read_text())
        before=json.loads((work/'owner-before.stdout').read_text())
        assert before['providers']==baseline['providers'] and before['retained_state']==baseline['retained_state']
        monitor_command=['/usr/bin/docker','exec','--user','root','xsim-native-aux',py,'-B',
                         str(source/'tools/observe_synthetic_fixture_progress.py'),'--output',str(work/'aux-root-sampler'),
                         '--marker',str(work),'--','/usr/bin/sleep','15']
        save('monitor-command.json',monitor_command)
        monitor_started=time.monotonic()
        monitor_out=(work/'monitor.stdout').open('wb');monitor_err=(work/'monitor.stderr').open('wb')
        monitor=subprocess.Popen(monitor_command,stdout=monitor_out,stderr=monitor_err)
        run('aux-attempt-1',[py,'-B',str(source/'tools/observe_synthetic_fixture_progress.py'),
            '--output',str(work/'aux-sampler'),'--marker',str(work),'--',py,'-B','-m','unittest','-v',
            'test_bootstrap_helper_authentication.NestedNamespacePrerequisiteTests.test_nested_contract_requires_ambiguous_mount_refusal',
            'test_bootstrap_helper_authentication.OwnedNestedPrelookupTests.test_failed_postattach_owner_guard_detaches_without_arming'])
    finally:
        if 'monitor' in locals():
            monitor.wait(timeout=30);monitor_out.close();monitor_err.close()
            save('monitor-receipt.json',dict(command=monitor_command,exit_code=monitor.returncode,
                 elapsed_seconds=time.monotonic()-monitor_started))
        run('owner-after',owner)
        run('aux-stop',['/usr/bin/docker','stop','xsim-native-aux'])
        run('final-state',state)
        after=json.loads((work/'owner-after.stdout').read_text())
        save('restoration.json',dict(providers_identical=before['providers']==after['providers'],
            retained_metadata_identical=before['retained_state']==after['retained_state'],
            processes=after['processes'],stopped=(work/'final-state.stdout').read_text().strip()=='exited'))
        afterpins=manifest(source)
        save('integrity.json',dict(changed=[n for n,h in pins.items() if afterpins.get(n)!=h],
             parent_changed=[n for n,h in original.items() if sha(previous/'source'/n)!=h]))


def replay_hook_export(previous, work, checkpoint_observer=False, profile=True):
    """Profile one retained hook workload without changing its bounds or inputs."""
    import hashlib
    import shutil
    import subprocess
    previous, work = Path(previous).resolve(), Path(work).resolve()
    if not work.is_relative_to(Path('/mnt/DATA/xsim-linux-cache')):
        raise ValueError('DATA work root required')
    parent = json.loads((previous/'receipt.json').read_text())
    work.mkdir(exist_ok=False)
    source = work/'tree'
    shutil.copytree(previous/'tree', source, symlinks=True)
    shutil.copytree(previous/'bin', work/'bin', symlinks=True)
    def pins(root):
        return {str(p.relative_to(root)):hashlib.sha256(p.read_bytes()).hexdigest()
                for leaf in ('tools','tests') for p in (root/leaf).rglob('*') if p.is_file()}
    original = pins(previous/'tree')
    for p in (work/'bin').iterdir():
        p.write_text(p.read_text().replace(str(previous), str(work)))
    env = {k:v.replace(str(previous),str(work)) for k,v in parent['environment'].items()}
    operations = work/'operations'
    operations.mkdir(mode=0o1777)
    operations.chmod(0o1777)  # Root/container and host observers share unique PID files.
    if profile:
        env['XSIM_FIXTURE_ARMING_DIAGNOSTICS'] = str(operations)
    else:
        env.pop('XSIM_FIXTURE_ARMING_DIAGNOSTICS', None)
    for k,v in env.items():
        if k.startswith('XSIM_') and ('ROOT' in k or k.endswith('EVIDENCE')) and str(work) in v:
            if k != 'XSIM_SEMAPHORE_OBSERVER_EVIDENCE':
                Path(v).mkdir(parents=True,exist_ok=True)
    profiler = Path(__file__).resolve()
    shutil.copyfile(profiler,source/'tools/diagnose_fixture_arming.py')
    if checkpoint_observer:
        for name in ('tools/observe_parent_startup.py','tests/test_parent_startup_observer.py'):
            shutil.copyfile(profiler.parents[1]/name,source/name)
    before=pins(source)
    def save(name, value):
        (work/name).write_text(json.dumps(value,indent=2)+'\n')
    save('pins-before.json',before)
    save('derivation.json',dict(parent=str(previous),parent_pins=original,
         overrides={n:before[n] for n in before if before[n]!=original.get(n)}))
    command=[sys.executable,'-B',str(source/'tools/observe_synthetic_fixture_progress.py'),
             '--output',str(work/'sampler'),'--marker',str(work),'--',
             sys.executable,'-B',str(source/'tools/check_observers.py'),'--run',*parent['modules']]
    started=time.monotonic()
    with (work/'stdout').open('wb') as out,(work/'stderr').open('wb') as err:
        result=subprocess.run(command,cwd=source,env=env,stdout=out,stderr=err)
    save('receipt.json',dict(command=command,environment=env,exit_code=result.returncode,
         elapsed_seconds=time.monotonic()-started,apple_image_sha256=None,provider_snapshot_sha256=None))
    after, parent_after = pins(source), pins(previous/'tree')
    save('integrity.json',dict(derived_changed=[n for n,h in before.items() if after.get(n)!=h],
         parent_changed=[n for n,h in original.items() if parent_after.get(n)!=h]))
    return result.returncode


if __name__ == '__main__':
    import argparse
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--work',required=True)
    parser.add_argument('--hook-export')
    parser.add_argument('--checkpoint-observer',action='store_true')
    parser.add_argument('--without-profiler',action='store_true')
    args=parser.parse_args()
    if args.hook_export:
        raise SystemExit(replay_hook_export(args.hook_export,args.work,args.checkpoint_observer,not args.without_profiler))
    run_diagnosis(args.work)
