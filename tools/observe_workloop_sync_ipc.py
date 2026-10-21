"""Capture original SYNC_IPC requests through the existing qualified tuple observer.

Run from the project directory in the target container owner's new capture
round. This reads adapter state and original call results. It neither installs
providers nor changes Apple files, and a capture is not Simulator acceptance.
"""
import argparse
import json
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tools.observe_original_startup_fault import SCAN, TARGETS as STARTUP_TARGETS
# The measured original runningboardd image (bootstrap-ownership-v62-r1).
TARGETS = dict(STARTUP_TARGETS, runningboardd=(
    'usr/libexec/runningboardd', '808ddfa7f8e255655ed1d6a0ff8e24ba8c6d602715b3117c3ce2238cb4579592'))
from tools.run_simulator_bootstrap import Recorder, sha256, verify_snapshot
from xsim.macho import MachO


def resolve_entry(image, maps):
    candidates = [line.split(maxsplit=5) for line in maps.splitlines()
                  if line.endswith('/usr/lib/system/libxsim_kernel.dylib') and 'r-xp' in line]
    if len(candidates) != 1:
        raise ValueError('Expected exactly one executable libxsim_kernel mapping')
    mapped = candidates[0]
    offset = int(mapped[2], 16)
    segment = next((segment for segment in image.segments
                    if segment.file_offset <= offset < segment.file_offset + segment.file_size), None)
    if segment is None:
        raise ValueError('Adapter mapping offset is outside its file-backed segments')
    vm = image.symbols['_workloop_change']
    start, end = [int(part, 16) for part in mapped[0].split('-')]
    address = start - (segment.address + offset - segment.file_offset) + vm
    if not start <= address < end or address + 16 > end:
        raise ValueError('workloop_change is outside the executable adapter mapping')
    result = dict(address=address, vm=vm, adapter_path=mapped[5],
                  code=image.data[image.file_offset(vm):image.file_offset(vm) + 16].hex())
    # Same slide for every segment: the adapter's sync-IPC refusal record.
    record_vm = image.symbols.get('_xsim_workloop_sync_ipc_refusal')
    if record_vm is not None:
        result.update(record_vm=record_vm, record_address=address - vm + record_vm)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--evidence', required=True, type=Path)
    parser.add_argument('--provider-snapshot', required=True, type=Path)
    parser.add_argument('--container', required=True,
                        choices=('xsim-native', 'xsim-native-aux', 'xsim-bootstrap', 'xsim-display'))
    parser.add_argument('--target', required=True, choices=TARGETS)
    parser.add_argument('--bound-seconds', type=int, default=390)
    parser.add_argument('--record-only', action='store_true',
                        help='Set no breakpoint; read only the adapter refusal record at the fault or bound')
    parser.add_argument('--max-observations', type=int, default=128,
                        help='Retain this many recent requests while following returns until error45')
    args = parser.parse_args()
    assert 1 <= args.bound_seconds <= 600 and 1 <= args.max_observations <= 1024
    evidence = args.evidence.absolute()
    assert evidence.parent == Path.cwd() / '.cache/evidence' and not evidence.exists()
    storage = Path('/mnt/DATA/xsim-linux-cache') / ('evidence-' + evidence.name)
    storage.mkdir()
    evidence.symlink_to(storage, target_is_directory=True)
    recorder = Recorder(evidence)
    started = time.monotonic()
    program, original_hash = TARGETS[args.target]
    report = dict(runtime_apple_files_modified=False, simulator_acceptance=False,
                  container=args.container, target_name=args.target, original_sha256=original_hash,
                  stop_after_result=45, max_total_requests=4096)
    try:
        snapshot = args.provider_snapshot.resolve()
        verify_snapshot(snapshot)
        adapter = snapshot / 'libxsim_kernel_sim.dylib'
        image = MachO(adapter.read_bytes())
        report.update(provider_snapshot_sha256=sha256(snapshot / 'snapshot.json'),
                      adapter_sha256=sha256(adapter))
        target = None
        while time.monotonic() - started < 180:
            found = recorder.run('find-original-' + args.target, [
                'docker', 'exec', '--user', 'root', args.container, 'python3', '-c',
                SCAN, program, '[]'])
            assert found['exit_code'] == 0, 'Original process scan failed'
            rows = json.loads(found['stdout'])
            for row in rows:
                if any(line.endswith('/usr/lib/system/libxsim_kernel.dylib') and 'r-xp' in line
                       for line in row['maps'].splitlines()):
                    target = row
                    break
            if target:
                break
            time.sleep(.25)
        assert target, 'No untraced original target with its adapter within 180 seconds'
        entry = resolve_entry(image, target['maps'])
        report.update(target=target, entry=entry)
        source = Path(__file__).with_name('workloop_sync_ipc_observer.gdb.in')
        script = evidence / 'observe.gdb'
        config = dict(entry='*' + hex(entry['address']), stop_after_result=45,
                      max_observations=args.max_observations, max_total_requests=4096,
                      record_address=entry.get('record_address'))
        if args.record_only:
            assert entry.get('record_address'), 'Adapter has no refusal record'
            config['entry'] = None
        script.write_text(source.read_text().replace('OBSERVER_CONFIG', repr(config)))
        report.update(observer_source_sha256=sha256(source), rendered_observer_sha256=sha256(script))
        guard = ("python import pathlib,hashlib; p=pathlib.Path('/proc/%d'); "
                 "s=(p/'stat').read_text(); assert s[s.rindex(')')+2:].split()[19]==%r; "
                 "assert %r in (p/'maps').read_text(); "
                 "assert hashlib.sha256(pathlib.Path(%r).read_bytes()).hexdigest()==%r; "
                 "assert hashlib.sha256(pathlib.Path(%r).read_bytes()).hexdigest()==%r; "
                 "assert bytes(gdb.selected_inferior().read_memory(%d,16)).hex()==%r" %
                 (target['pid'], target['starttime'], target['original_path'],
                  target['original_path'], original_hash, entry['adapter_path'],
                  sha256(adapter), entry['address'], entry['code']))
        result = recorder.run('original-' + args.target + '-workloop-sync-ipc', [
            'docker', 'exec', '--user', 'root', args.container, 'timeout', '--signal=INT',
            '--kill-after=15', str(args.bound_seconds), 'gdb', '-q', '-nx', '-batch',
            '-iex', 'set non-stop off', '-p', str(target['pid']), '-ex', guard,
            '-x', str(script.resolve())], timeout=args.bound_seconds + 45)
        report['observer_exit_code'] = result['exit_code']
        rows = [json.loads(line.removeprefix('XSIM_SYNC_LOOP_RESULT '))
                for line in result['stdout'].splitlines() if line.startswith('XSIM_SYNC_LOOP_RESULT ')]
        report['observation'] = rows[-1] if rows else None
        report['refusal_observed'] = bool(rows and any(item.get('result') == 45
                                            for item in rows[-1]['observations']))
        record = rows[-1].get('refusal_record') if rows else None
        report['refusal_record'] = record
        if args.record_only:
            report['refusal_observed'] = bool(record and record.get('fields', {}).get('count'))
    except Exception as error:
        report['error'] = repr(error)
    report['elapsed_seconds'] = time.monotonic() - started
    (evidence / 'verification.json').write_text(json.dumps(report, indent=2) + '\n')
    return 0 if report.get('refusal_observed') else 1


if __name__ == '__main__':
    sys.exit(main())
