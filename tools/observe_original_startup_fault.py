"""Observe fatal signals without arming breakpoints in original startup code."""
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
from tools.observe_logger_reader import render_script

BASEBOARD = '/RuntimeRoot/System/Library/PrivateFrameworks/BaseBoard.framework/BaseBoard'
SECURITY = '/RuntimeRoot/System/Library/Frameworks/Security.framework/Security'
SPRINGBOARD_UI = '/RuntimeRoot/System/Library/PrivateFrameworks/SpringBoardUI.framework/SpringBoardUI'
SIM_KERNEL = '/RuntimeRoot/usr/lib/system/libsystem_sim_kernel.dylib'
ENTITLEMENT_IMAGES = {
    BASEBOARD: '9e4418b0654caae10395e37a38e937c98fe0183e50673842a96dcecce2d01699',
    SECURITY: '2d25b6ffb0649130c361c5094e0931d282e414df96465e8216399bc38b30fc38',
    SPRINGBOARD_UI: 'f2baae09fbdf6605cf52cd44dd5f20c2fe65690c1467bc1fc2e32f9e37dabdd7',
    SIM_KERNEL: '2bac7f99c83be29142ce410d34ffb168f880891a47feccc844c5386991c7d7fe',
}
ENTITLEMENT_SITES = {
    'self_entitlement_entry': [['image', BASEBOARD, 0x44c7f, 0, 16384]],
    'self_entitlement_result': [['image', BASEBOARD, 0x44ccb, 0, 16384]],
    'security_task_created': [['image', BASEBOARD, 0x6e395, 0, 16384]],
    'security_csops_entry': [['image', SECURITY, 0x14cf00, 0, 16384], ['security-csops-frame']],
    'security_csops_result': [['image', SECURITY, 0x14cf19, 0, 16384], ['security-csops-frame']],
    'ui_entitlement_result': [['image', SPRINGBOARD_UI, 0x14682, 0, 16384]],
    'simulator_entitlement_errno_store': [['image', SIM_KERNEL, 0xedf, 0, 16384], ['remember-errno-rax']],
    'simulator_entitlement_after_free': [['image', SIM_KERNEL, 0xf22, 0, 16384], ['saved-errno']],
    'simulator_entitlement_after_close': [['image', SIM_KERNEL, 0xf2a, 0, 16384], ['saved-errno']],
}

TARGETS = {
    'launchd': ('sbin/launchd_sim', '8ec3fd5577d59c4b44a0b18c3b60790ea5834ec99a8751254eb94f8e4b7a34c3'),
    'springboard': ('System/Library/CoreServices/SpringBoard.app/SpringBoard',
                    'e16fd0529d4bc80fe5a8180e8274a6704167cfe241583f6495f0aef5b612aadb'),
}
SCAN = r'''
import json,pathlib,sys
suffix='/RuntimeRoot/'+sys.argv[1];required=json.loads(sys.argv[2]);out=[]
for p in pathlib.Path('/proc').iterdir():
 if not p.name.isdigit():continue
 try:
  maps=(p/'maps').read_text()
  matching=[l.split(maxsplit=5)[5] for l in maps.splitlines() if l.endswith(suffix)]
  if not matching:continue
  if any(not any(l.endswith(name) and 'r-xp' in l for l in maps.splitlines()) for name in required):continue
  if not any(l.endswith('/usr/lib/system/libsystem_kernel.dylib') and 'r-xp' in l for l in maps.splitlines()):continue
  s=(p/'stat').read_text();f=s[s.rindex(')')+2:].split();status=(p/'status').read_text()
  if next(l.split()[1] for l in status.splitlines() if l.startswith('TracerPid:'))!='0':continue
  out.append(dict(pid=int(p.name),starttime=f[19],state=f[0],maps=maps,status=status,original_path=matching[0]))
 except OSError:pass
print(json.dumps(out))
'''


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--evidence', type=Path, required=True)
    parser.add_argument('--provider-snapshot', type=Path, required=True)
    parser.add_argument('--target', choices=TARGETS, required=True)
    parser.add_argument('--bound-seconds', type=int, default=360)
    parser.add_argument('--trace-entitlements', action='store_true',
                        help='Record the checked SpringBoardUI/BaseBoard/Security call sites')
    args = parser.parse_args()
    assert 1 <= args.bound_seconds <= 600
    assert not args.trace_entitlements or args.target == 'springboard'
    evidence = args.evidence.absolute()
    assert evidence.parent == ROOT / '.cache/evidence' and not evidence.exists()
    storage = BASE / ('evidence-' + evidence.name)
    storage.mkdir()
    evidence.symlink_to(storage, target_is_directory=True)
    recorder = Recorder(evidence)
    started = time.monotonic()
    program, image_hash = TARGETS[args.target]
    report = dict(runtime_apple_files_modified=False, breakpoints_used=args.trace_entitlements,
                  target_name=args.target, original_sha256=image_hash,
                  provider_snapshot_sha256=hashlib.sha256((args.provider_snapshot / 'snapshot.json').read_bytes()).hexdigest())
    try:
        target = None
        while time.monotonic() - started < 180:
            required = list(ENTITLEMENT_IMAGES) if args.trace_entitlements else []
            rows = container_python(recorder, 'find-original-' + args.target, SCAN, program, json.dumps(required))
            if rows:
                target = rows[0]
                break
            time.sleep(.25)
        assert target, 'No untraced original %s within 180 seconds' % args.target
        report['target'] = target
        script = evidence / 'observe.gdb'
        if args.trace_entitlements:
            source = Path(__file__).with_name('bootstrap_logger_observer.gdb.in')
            identity = dict(original_path=target['original_path'], original_sha256=image_hash,
                            text_vm=0x100000000, text_file_offset=0, fat_offset=16384,
                            map_suffix='/RuntimeRoot/' + program, image_sha256=ENTITLEMENT_IMAGES)
            render_script(script, ENTITLEMENT_SITES, {}, identity)
        else:
            source = Path(__file__).with_name('bootstrap_backboardd_observer.gdb.in')
            script.write_bytes(source.read_bytes())
        report['observer_source_sha256'] = hashlib.sha256(source.read_bytes()).hexdigest()
        guard = ("python import pathlib,hashlib; p=pathlib.Path('/proc/%d'); "
                 "s=(p/'stat').read_text(); assert s[s.rindex(')')+2:].split()[19] == %r; "
                 "assert %r in (p/'maps').read_text(); "
                 "assert hashlib.sha256(pathlib.Path(%r).read_bytes()).hexdigest() == %r" %
                 (target['pid'], target['starttime'], target['original_path'], target['original_path'], image_hash))
        result = recorder.run('original-' + args.target + '-signal-observer', [
            'docker', 'exec', '--user', 'root', '--env', 'XSIM_OBSERVER_SIGNALS_ONLY=1',
            '--env', 'XSIM_OBSERVER_SYSCALL_TRACE=0', '--env', 'XSIM_OBSERVER_KEVENT_TRACE=0',
            'xsim-bootstrap', 'timeout', '--signal=INT', '--kill-after=15', str(args.bound_seconds),
            'gdb', '-q', '-nx', '-batch', '-iex', 'set non-stop off',
            '-p', str(target['pid']), '-ex', guard, '-x', str(script.resolve())],
            timeout=args.bound_seconds + 45)
        report['observer_exit_code'] = result['exit_code']
        marker = 'XSIM_LOGGER_RESULT ' if args.trace_entitlements else 'XSIM_FAULT_RESULT '
        records = [json.loads(line.removeprefix(marker)) for line in result['stdout'].splitlines()
                   if line.startswith(marker)]
        report['observation'] = records[-1] if records else dict(outcome='incomplete', reason='missing-result')
        if records and not args.trace_entitlements:
            assert records[-1]['signals_only'] and records[-1]['armed_breakpoint_count'] == 0
    except Exception as error:
        report['error'] = repr(error)
    report['elapsed_seconds'] = time.monotonic() - started
    (evidence / 'verification.json').write_text(json.dumps(report, indent=2) + '\n')
    return 0 if report.get('observation', {}).get('outcome') in ('fault-observed', 'stall-observed') else 1


if __name__ == '__main__':
    sys.exit(main())
