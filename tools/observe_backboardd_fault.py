"""Attach the exception and fault observer to original backboardd in our container."""
import argparse
import hashlib
import json
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
BASE = Path('/mnt/DATA/xsim-linux-cache')
sys.path.insert(0, str(ROOT))
from tools.run_simulator_bootstrap import Recorder, container_python

SCAN=r'''import json,pathlib
out=[]
for p in pathlib.Path('/proc').iterdir():
 if not p.name.isdigit():continue
 try:
  maps=(p/'maps').read_text()
  if not any(l.endswith('/RuntimeRoot/usr/libexec/backboardd') for l in maps.splitlines()):continue
  if not any(l.endswith('/usr/lib/system/libdispatch.dylib') and 'r-xp' in l for l in maps.splitlines()):continue
  if not any(l.endswith('/usr/lib/system/libsystem_kernel.dylib') and 'r-xp' in l for l in maps.splitlines()):continue
  s=(p/'stat').read_text();f=s[s.rindex(')')+2:].split();status=(p/'status').read_text()
  if next(l.split()[1] for l in status.splitlines() if l.startswith('TracerPid:'))!='0':continue
  out.append(dict(pid=int(p.name),starttime=f[19],state=f[0],maps=maps,status=status))
 except OSError:pass
print(json.dumps(out))'''

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--evidence', type=Path, required=True)
    parser.add_argument('--provider-snapshot', type=Path, required=True)
    parser.add_argument('--trace-linux-syscalls', action='store_true', help='Opt into broad ptrace tracing; measured to prevent capture in a bounded original replay')
    parser.add_argument('--trace-kevents', action='store_true', help='Record named workloop changes and original Mach event delivery')
    args = parser.parse_args()
    evidence = args.evidence.absolute()
    assert evidence.parent == ROOT / '.cache/evidence' and not evidence.exists()
    storage = BASE / ('evidence-' + evidence.name)
    storage.mkdir()
    evidence.symlink_to(storage, target_is_directory=True)
    recorder = Recorder(evidence)
    started = time.monotonic()
    report = dict(runtime_apple_files_modified=False, breakpoints_used=True,
                  provider_snapshot_sha256=hashlib.sha256((args.provider_snapshot / 'snapshot.json').read_bytes()).hexdigest())
    try:
        target = None
        while time.monotonic() - started < 120:
            rows = container_python(recorder, 'find-original-backboardd', SCAN)
            if rows:
                target = rows[0]
                break
            time.sleep(.25)
        assert target, 'No untraced original backboardd within 120 seconds'
        report['target'] = target
        script = evidence / 'observe.gdb'
        script.write_bytes(Path(__file__).with_name('bootstrap_backboardd_observer.gdb.in').read_bytes())
        # Identity is checked in the debugger before continuing the attached task.
        guard = "python import pathlib; p=pathlib.Path('/proc/%d/stat'); s=p.read_text(); assert s[s.rindex(')')+2:].split()[19] == %r" % (target['pid'], target['starttime'])
        result = recorder.run('original-backboardd-first-fault', [
            'docker', 'exec', '--user', 'root', '--env',
            'XSIM_OBSERVER_SYSCALL_TRACE=' + ('1' if args.trace_linux_syscalls else '0'),
            '--env', 'XSIM_OBSERVER_KEVENT_TRACE=' + ('1' if args.trace_kevents else '0'),
            'xsim-bootstrap', 'timeout', '--signal=INT', '--kill-after=60', '220',
            'gdb', '-q', '-nx', '-batch', '-iex', 'set non-stop off',
            '-p', str(target['pid']), '-ex', guard, '-x', str(script.resolve())], timeout=290)
        report['observer_exit_code'] = result['exit_code']
        records = [json.loads(line.removeprefix('XSIM_FAULT_RESULT ')) for line in result['stdout'].splitlines() if line.startswith('XSIM_FAULT_RESULT ')]
        report['observation'] = records[-1] if records else dict(outcome='incomplete', reason='missing-result')
    except Exception as error:
        report['error'] = repr(error)
    report['elapsed_seconds'] = time.monotonic() - started
    (evidence / 'verification.json').write_text(json.dumps(report, indent=2) + '\n')
    return 0 if report.get('observation', {}).get('outcome') in ('fault-observed','stall-observed') else 1


if __name__ == '__main__':
    sys.exit(main())
