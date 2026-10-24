"""Observe original backboardd CA startup using the existing qualified observer.

Only the owning container operator runs this command. It records original
registers and returned check-in rights without inferior calls or memory writes.
The generic capture named ca-server-lookup has the same three-argument ABI as
bootstrap_check_in; server_lookup in its output therefore means check-in here.
"""
import argparse
import hashlib
import json
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tools.observe_logger_reader import render_script
from tools.observe_original_startup_fault import SCAN, QUARTZCORE, DISPLAY_IMAGES
from tools.run_simulator_bootstrap import Recorder

ORIGINAL_SHA256 = 'f4e3c56c8368e2903fcb032197252e238a0670c716aadc50911b4bd4b0c5a64f'
PROGRAM = 'usr/libexec/backboardd'


def site(vm, *captures):
    return [['image', QUARTZCORE, vm, 0, 16384], list(captures)]


# Checked original x86_64 disassembly in display-carenderserver-contract-v1
# and display-cadisplay-main-v1. Return sites precede the caller's next test.
# display-ca-startup-site-correction-20261024-r1 authenticates the selector:
# _detectSimDisplays call 0x268273 returns to testb %al,%al at 0x268279.
# The former 0x2682ac site is a shared join after the empty _detectDisplays.
SITES = {
    'shared_server_init_entry': site(0x268177),
    'render_thread_start_return': site(0x2681f7),
    'detect_sim_displays_entry': site(0x25c1d0),
    'sfb_connection_create_return': site(0x25c215),
    'sfb_connection_connect_return': site(0x25c239),
    'sfb_copy_displays_return': site(0x25c252),
    'sfb_display_count_return': site(0x25c266),
    'sim_display_info_return': site(0x25c385),
    'detect_sim_displays_return': site(0x268279),
    'register_name_entry': site(0x1671d0),
    'ca_checkin_entry': site(0x16721d, 'ca-server-lookup-entry'),
    'ca_checkin_result': site(0x167222, 'ca-server-lookup-result'),
    'ca_checkin_invalid_bootstrap': site(0x167297),
    'ca_move_member_return': site(0x1672e9),
    'register_name_return': site(0x2684a1),
}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--evidence', type=Path, required=True)
    parser.add_argument('--provider-snapshot', type=Path, required=True)
    parser.add_argument('--container', choices=('xsim-bootstrap', 'xsim-display'), default='xsim-bootstrap')
    parser.add_argument('--bound-seconds', type=int, default=390)
    args = parser.parse_args()
    assert 1 <= args.bound_seconds <= 600
    evidence = args.evidence.absolute()
    assert evidence.parent == ROOT / '.cache/evidence' and not evidence.exists()
    storage = ROOT / '.cache/large' / ('evidence-' + evidence.name)
    storage.mkdir()
    evidence.symlink_to(storage.resolve(), target_is_directory=True)
    recorder = Recorder(evidence)
    started = time.monotonic()
    report = dict(runtime_apple_files_modified=False, original_sha256=ORIGINAL_SHA256,
                  provider_snapshot_sha256=hashlib.sha256((args.provider_snapshot / 'snapshot.json').read_bytes()).hexdigest(),
                  container=args.container, sites=SITES, simulator_acceptance=False,
                  capture_abi='server_lookup records bootstrap_check_in arguments and results')
    try:
        target = None
        while time.monotonic() - started < 180:
            found = recorder.run('find-original-backboardd', [
                'docker', 'exec', '--user', 'root', args.container, 'python3', '-c', SCAN,
                PROGRAM, json.dumps([QUARTZCORE])])
            assert found['exit_code'] == 0, 'container scan failed'
            rows = json.loads(found['stdout'])
            if rows:
                target = rows[0]
                break
            time.sleep(.25)
        assert target, 'No untraced original backboardd within 180 seconds'
        report['target'] = target
        identity = dict(original_path=target['original_path'], original_sha256=ORIGINAL_SHA256,
                        text_vm=0x100000000, text_file_offset=0, fat_offset=16384,
                        map_suffix='/RuntimeRoot/' + PROGRAM,
                        image_sha256={QUARTZCORE: DISPLAY_IMAGES[QUARTZCORE]})
        script = evidence / 'observe.gdb'
        render_script(script, SITES, {}, identity)
        report['rendered_observer_sha256'] = hashlib.sha256(script.read_bytes()).hexdigest()
        source = Path(__file__).with_name('bootstrap_logger_observer.gdb.in')
        report['observer_source_sha256'] = hashlib.sha256(source.read_bytes()).hexdigest()
        guard = ("python import pathlib; p=pathlib.Path('/proc/%d'); s=(p/'stat').read_text(); "
                 "assert s[s.rindex(')')+2:].split()[19] == %r" % (target['pid'], target['starttime']))
        result = recorder.run('original-backboardd-ca-startup-observer', [
            'docker', 'exec', '--user', 'root', args.container, 'timeout', '--signal=INT',
            '--kill-after=15', str(args.bound_seconds), 'gdb', '-q', '-nx', '-batch',
            '-iex', 'set non-stop off', '-p', str(target['pid']), '-ex', guard,
            '-x', str(script.resolve())], timeout=args.bound_seconds + 45)
        report['observer_exit_code'] = result['exit_code']
        marker = 'XSIM_LOGGER_RESULT '
        records = [json.loads(line.removeprefix(marker)) for line in result['stdout'].splitlines()
                   if line.startswith(marker)]
        report['observation'] = records[-1] if records else dict(outcome='incomplete', reason='missing-result')
    except Exception as error:
        report['error'] = repr(error)
    report['elapsed_seconds'] = time.monotonic() - started
    (evidence / 'verification.json').write_text(json.dumps(report, indent=2) + '\n')
    return 0 if report.get('observation', {}).get('outcome') in ('fault-observed', 'stall-observed') else 1


if __name__ == '__main__':
    sys.exit(main())
