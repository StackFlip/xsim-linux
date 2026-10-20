"""Observe original modern bootstrap arguments, results and scoped Mach traffic.

This reads registers and memory only. Numeric Mach names are task-local;
request/receive contents and genuine audit trailers are separate evidence.
"""
import argparse
import hashlib
import json
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
BASE = Path('/mnt/DATA/xsim-linux-cache')
sys.path.insert(0, str(ROOT))
from tools.observe_logger_reader import render_script
from tools.observe_original_startup_fault import SCAN
from tools.run_simulator_bootstrap import Recorder, container_python, verify_snapshot
from xsim.macho import MachO

LIBXPC = '/RuntimeRoot/usr/lib/system/libxpc.dylib'
LIBXPC_SHA256 = 'e039e79b5d2ab833472a0c0b091117b83c8ce30104e83dc2e3d17dbbe4d3a313'
HOST_KERNEL = '/usr/lib/system/libsystem_kernel.dylib'
PROGRAMS = {
    'springboard': ('System/Library/CoreServices/SpringBoard.app/SpringBoard',
        'e16fd0529d4bc80fe5a8180e8274a6704167cfe241583f6495f0aef5b612aadb'),
    'runningboardd': ('usr/libexec/runningboardd',
        '808ddfa7f8e255655ed1d6a0ff8e24ba8c6d602715b3117c3ce2238cb4579592'),
}
SERVICE_NAMES = ['com.apple.runningboard', 'com.apple.runningboard.watchdog',
                 'com.apple.runningboard.resource_notify']
DEFINITIONS = {
    'checkin_entry': (LIBXPC, 0x15cdd, 'checkin-entry'),
    'checkin_port': (LIBXPC, 0x15d57, 'port-extracted'),
    'checkin_result': (LIBXPC, 0x15d87, 'checkin-result'),
    'lookup_entry': (LIBXPC, 0x3862, 'lookup-entry'),
    'lookup_port': (LIBXPC, 0x3986, 'port-extracted'),
    'lookup_result': (LIBXPC, 0x39c6, 'lookup-result'),
    'interface_entry': (LIBXPC, 0x3254, 'interface-entry'),
    'interface_pipe_call': (LIBXPC, 0x32db, 'interface-pipe-call'),
    'interface_pipe_result': (LIBXPC, 0x32e0, 'interface-pipe-result'),
    'interface_error_result': (LIBXPC, 0x3319, 'interface-error-result'),
    'interface_result': (LIBXPC, 0x333b, 'interface-result'),
    'mach_entry': (HOST_KERNEL, 0x68bb0, 'mach-entry'),
    'mach_result': (HOST_KERNEL, 0x68c93, 'mach-result'),
}


def metadata(snapshot, role):
    manifest = verify_snapshot(snapshot)
    image = (snapshot / 'libsystem_kernel.dylib').read_bytes()
    macho = MachO(image)
    assert macho.symbols['_mach_msg_overwrite_trap_impl'] == 0x68bb0
    assert macho.data[macho.file_offset(0x68c93):macho.file_offset(0x68c93)+6] == bytes.fromhex('4883c4405dc3')
    checked = {LIBXPC: dict(sha256=LIBXPC_SHA256), HOST_KERNEL: dict(
        sha256=manifest['files']['libsystem_kernel.dylib'],
        aliases=['/usr/libexec/darling/usr/lib/system/libsystem_kernel.dylib'])}
    sites = {name: [['image', image, vm, 0, 0 if image == HOST_KERNEL else 16384], []]
             for name, (image, vm, _) in DEFINITIONS.items()}
    capture = dict(service_names=SERVICE_NAMES,
        site_actions={name: action for name, (_, _, action) in DEFINITIONS.items()},
        observe_listener_receives=role == 'runningboardd', maximum_packet_bytes=2048)
    return sites, checked, capture


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--evidence', type=Path, required=True)
    p.add_argument('--provider-snapshot', type=Path, required=True)
    p.add_argument('--target', choices=PROGRAMS, required=True)
    p.add_argument('--bound-seconds', type=int, default=1050)
    args = p.parse_args()
    assert 1 <= args.bound_seconds <= 1500
    sites, checked, capture = metadata(args.provider_snapshot, args.target)
    evidence = args.evidence.absolute()
    assert evidence.parent == ROOT/'.cache/evidence' and not evidence.exists()
    storage = BASE / ('evidence-' + evidence.name)
    storage.mkdir(); evidence.symlink_to(storage, target_is_directory=True)
    rec = Recorder(evidence); started = time.monotonic()
    program, digest = PROGRAMS[args.target]
    report = dict(runtime_apple_files_modified=False, target_name=args.target,
        original_sha256=digest, provider_snapshot_sha256=hashlib.sha256(
            (args.provider_snapshot/'snapshot.json').read_bytes()).hexdigest(),
        source_sha256={name: hashlib.sha256((ROOT/name).read_bytes()).hexdigest() for name in (
            'tools/observe_original_bootstrap_ports.py', 'tools/bootstrap_port_capture.py',
            'tools/bootstrap_logger_observer.gdb.in', 'tools/observer_mapped_image.py')})
    try:
        target = None
        while time.monotonic()-started < 600:
            rows = container_python(rec, 'find-original-'+args.target, SCAN, program, json.dumps(list(checked)))
            if rows:
                target = rows[0]; break
            time.sleep(.5)
        assert target, 'No untraced original with required mappings within600s'
        report['target'] = target
        identity = dict(original_path=target['original_path'], original_sha256=digest,
            text_vm=0x100000000, text_file_offset=0, fat_offset=16384,
            map_suffix='/RuntimeRoot/'+program, preserve_sigtrap=True,
            selected_thread_only=True, checked_mapped_images=checked, bootstrap_ports=capture)
        script = evidence/'observe.gdb'; render_script(script, sites, {}, identity)
        guard = ("python import pathlib,hashlib; p=pathlib.Path('/proc/%d'); s=(p/'stat').read_text(); "
                 "assert s[s.rindex(')')+2:].split()[19]==%r; assert %r in (p/'maps').read_text(); "
                 "assert hashlib.sha256(pathlib.Path(%r).read_bytes()).hexdigest()==%r" %
                 (target['pid'],target['starttime'],target['original_path'],target['original_path'],digest))
        result = rec.run('original-'+args.target+'-bootstrap-observer',[
            'docker','exec','--user','root','xsim-bootstrap','timeout','--signal=INT','--kill-after=15',str(args.bound_seconds),
            'gdb','-q','-nx','-batch','-iex','set non-stop off','-p',str(target['pid']),'-ex',guard,
            '-ex','set logging file '+str((evidence/'observer-live.log').resolve()),
            '-ex','set logging overwrite on','-ex','set logging enabled on','-x',str(script.resolve())],
            timeout=args.bound_seconds+45)
        report['observer_exit_code'] = result['exit_code']
        records = [json.loads(line.removeprefix('XSIM_LOGGER_RESULT ')) for line in result['stdout'].splitlines()
                   if line.startswith('XSIM_LOGGER_RESULT ')]
        report['observation'] = records[-1] if records else dict(outcome='incomplete')
    except Exception as error:
        report['error'] = repr(error)
    report['elapsed_seconds'] = time.monotonic()-started
    (evidence/'verification.json').write_text(json.dumps(report,indent=2)+'\n')
    return 0 if report.get('observation',{}).get('outcome') in (
        'fault-observed','stall-observed','unhandled-trap-detached','trap-exit-observed') else 1


if __name__ == '__main__':
    sys.exit(main())
