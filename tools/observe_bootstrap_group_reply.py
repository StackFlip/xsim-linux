#!/usr/bin/env python3
"""One v89 client GETGROUPS exchange; server identity/selection remain unproved.

Static prerequisites: bootstrap-group-reply-observer-prep-20261104-r1's Ghidra
0x11d00/0x111a0 and bootstrap-lsd-group-publisher-static-20261104-r1's bounded
client/server disassembly. Only the exact hashes below select these addresses.
Request: rbp-128 at mach_msg 0x11dad; post-transport: 0x11db2; actual helper
result: 0x11e20, before its epilogue. Validation 0x11dd9..0x11dfe either selects
result/value at 0x11e00 or destroys the malformed reply at 0x11e10 and returns
-45. Those two branch sites are armed after the transport snapshot. No server site
is armed: entry 0x1db010 and locked selection 0x1db69e do not themselves supply
an authenticated registered guest identity or the external request sequence.

The existing hardware/signal/detach renderer is reused without modifying it.
No discovery, inferior calls, memory writes, provider or guest-state changes.
Wrap the capture CLI in launch_qualified_observer.py suite-v1; see the evidence
integration recipe. A new owner capture is required; the old round is exhausted.
"""

import argparse
import hashlib
import json
import math
from pathlib import Path
import shutil
import signal
import subprocess
import sys
import tempfile
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tools import credential_reply_receipt as wire
from tools import observe_lsd_registration as engine


BASE_SHA = '6a5cbe94bcf000a47ab83a51f934d9894cdf5b1771630572d23380ace4983f98'
TOP_SHA = 'c7d2c1d5e2090931a1fac9aa394aee6e631a2c4ec839f4d0394734dcf0fb1040'
SERVER_SHA = '99d0e2e48cbc35a1257d6a7c4e557799c208aa4057a8326a27a323471cfa46d7'
LSD_SHA = 'c80519c237800dbb3e5c06a19f2c8dcd354cff96799ff1166ebf149d95eb66a1'
PROVIDER_SHA = '270792d13b1e06c0563ed63b885240b73708369b33d9d65d50ac08a278bf2b3e'
MISSING_SERVER_JOIN = (
    'No measured binding from this client host PID/start/TID/thread-start to '
    'the current registered server guest PID/TID/audit generation and this '
    'external request sequence. The wire has no sequence; Linux server TID, '
    'nearby time, matching arguments or supplied equal keys cannot establish it. '
    'No selected credential, task-active or process flags are captured.')
FRAME_KEYS = ('host_pid', 'host_start', 'host_tid', 'thread_start', 'boot_id',
              'pid_namespace', 'sequence', 'rbp', 'rsp', 'caller', 'buffer')


def paired_frame(requests, current):
    """Narrow stopped-client frame join, deliberately not a guest/server join."""
    if any(current.get(k) is None for k in FRAME_KEYS):
        return dict(status='unproved', reason='incomplete_current_frame')
    matches = [r for r in requests if all(r.get(k) is not None and r[k] == current[k]
                                         for k in FRAME_KEYS)]
    if len(matches) != 1:
        return dict(status='unproved', reason='ambiguous_frame' if len(matches) > 1
                    else 'missing_or_mismatched_frame')
    return dict(status='paired_stopped_client_frame', reason=None)


def client_receipt(request, reply, result):
    join = paired_frame([request['context']], reply['context'])
    final_join = paired_frame([request['context']], result['context'])
    if join['status'] == 'unproved' or final_join['status'] == 'unproved':
        raise ValueError('unproved client frame pairing')
    # Guest identity is absent. Never complete it from other metadata or let
    # stopped-client frame equality masquerade as an authenticated server join.
    def context(row):
        c = row['context']
        return dict(sequence=c['sequence'], identity={k: c.get(k) if k.startswith('host_') else None
                                                     for k in wire.IDENTITY_FIELDS})
    decoded = wire.credential_receipt(bytes.fromhex(request['raw']), bytes.fromhex(reply['raw']),
        mach_msg_status=reply['transport_status'], request_context=context(request),
        reply_context=context(reply), output_before=bytes.fromhex(request['output']['bytes'])
        if 'bytes' in request['output'] else None, output_after=bytes.fromhex(reply['output']['bytes'])
        if 'bytes' in reply['output'] else None)
    actual = result['signed_return']
    actual_validation = result['validation_branch']
    predicted = decoded['reply']['validation']
    return dict(schema='bootstrap-group-reply-v1', client_frame_join=join,
                helper_frame_join=final_join, actual_send_thread_return=actual,
                actual_validation_branch=actual_validation,
                agrees_with_pinned_client=actual == decoded['reply']['send_thread_return']
                and actual_validation == predicted,
                decoded=decoded, server_join=dict(status='unproved', reason=MISSING_SERVER_JOIN))


def configuration(process, sequence, seconds=60):
    if (type(process['pid']) is not int or process['pid'] <= 0
            or not str(process['start']).isdigit() or int(process['start']) <= 0
            or type(sequence) is not int or sequence < 0
            or not math.isfinite(seconds) or not 0 < seconds <= 600):
        raise ValueError('explicit positive PID/start, external sequence and bounded seconds required')
    # The received overlay installs the _sim payload under this unsuffixed name.
    return dict(image='/libxsim_kernel_base.dylib', sha256=BASE_SHA,
        text_vm=0, fat_offset=0, pid=process['pid'], start_ticks=str(process['start']),
        main_image=dict(suffix='/RuntimeRoot/usr/libexec/lsd', sha256=LSD_SHA),
        extra_images=[dict(image='/libxsim_kernel.dylib', sha256=TOP_SHA)],
        sequence=sequence, seconds=seconds, caller_vm=0x111e8, max_events=4,
        initial=['group_request'], stages=dict(
            group_request=dict(vm=0x11dad, accept='group_request_ok(r)',
                remember=True, capture=dict(capture='group_request(r)'),
                static_add=['group_reply', 'group_result']),
            group_reply=dict(vm=0x11db2, accept='group_frame_ok(r)',
                remember=True, capture=dict(capture='group_reply(r)'),
                static_add=['group_accepted','group_rejected']),
            group_accepted=dict(vm=0x11e00, accept='group_frame_ok(r)', remember=True,
                capture=dict(context='group_context(r)'), remove=['group_accepted','group_rejected']),
            group_rejected=dict(vm=0x11e10, accept='group_frame_ok(r)', remember=True,
                capture=dict(context='group_context(r)'), remove=['group_accepted','group_rejected']),
            group_result=dict(vm=0x11e20, accept="'group_reply' in saved and group_frame_ok(r)",
                # Keep the final hardware site until detach. Deleting the last
                # site before continuing can make GDB treat a later fault as a
                # delayed hardware trap (see offline infrun receipt).
                once=False, capture=dict(capture='group_result(r)'), finish=True)))


HELPERS = r'''
import threading, signal
from tools import observe_bootstrap_group_reply as group
group_stop = threading.Event()
group_deadline = time.monotonic() + CONFIG['seconds']
def group_interrupt():
    if group_stop.is_set() or state['outcome'] != 'observing': return
    if time.monotonic() >= group_deadline:
        thread = gdb.selected_thread()
        if thread is not None and thread.is_running(): gdb.execute('interrupt')
def group_timer():
    signal.pthread_sigmask(signal.SIG_BLOCK, {signal.SIGINT})
    while not group_stop.wait(.05): gdb.post_event(group_interrupt)
def group_context(r):
    def start_at(path):
        raw = path.read_text()
        return raw[raw.rindex(')')+2:].split()[19]
    process = pathlib.Path('/proc/%d' % pid)
    tid = gdb.selected_thread().ptid[1]
    task = process / 'task' / str(tid)
    begin, birth = start_at(process/'stat'), start_at(task/'stat')
    if begin != start: raise ValueError('client lifetime changed')
    c = dict(host_pid=pid, host_start=begin, host_tid=tid, thread_start=birth,
        boot_id=pathlib.Path('/proc/sys/kernel/random/boot_id').read_text().strip(),
        pid_namespace=str((process/'ns/pid').readlink()), sequence=CONFIG['sequence'],
        rbp=r['rbp'], rsp=r['rsp'], caller=word(r['rbp']+8), buffer=r['rbp']-128)
    if start_at(process/'stat') != begin or start_at(task/'stat') != birth:
        raise ValueError('client/thread lifetime changed during observation')
    return c
def group_request_ok(r):
    raw = memory(r['rbp']-128,128)
    req = group.wire.decode_request(raw)
    return (req['getgroups_layout'] and req['first'] == 16 and req['second'] == 0
        and req['extra'] == 0 and req['address'] != 0
        and r['rdi'] == r['rbp']-128 and r['rdx'] == 60 and r['rcx'] == 128
        and word(r['rbp']+8) == slide+CONFIG['caller_vm'])
def group_request(r):
    raw = memory(r['rbp']-128,128)
    req = group.wire.decode_request(raw)
    return dict(context=group_context(r), raw=raw.hex(), output=opaque(req['address'],64),
        mach_arguments={n:r[n] for n in ('rdi','rsi','rdx','rcx','r8','r9')},
        seventh_argument=word(r['rsp']), monotonic_ns=time.monotonic_ns())
def group_frame_ok(r):
    req = saved.get('group_request')
    return req is not None and group.paired_frame([req['capture']['context']],
        group_context(r))['status'] == 'paired_stopped_client_frame'
def group_reply(r):
    req = saved['group_request']['capture']
    address = group.wire.decode_request(bytes.fromhex(req['raw']))['address']
    return dict(context=group_context(r), raw=memory(r['rbp']-128,128).hex(),
        transport_status=r['rax'] & 0xffffffff, output=opaque(address,64),
        monotonic_ns=time.monotonic_ns())
def group_result(r):
    actual = r['rax'] & 0xffffffffffffffff
    branch = ('accepted' if 'group_accepted' in saved else
              'rejected' if 'group_rejected' in saved else 'not_executed')
    result = dict(context=group_context(r), validation_branch=branch,
        signed_return=actual-(1<<64) if actual & (1<<63) else actual)
    return dict(result, receipt=group.client_receipt(saved['group_request']['capture'],
        saved['group_reply']['capture'], result))
def group_authenticate():
    state['fault_policy_at_arm'] = gdb.execute('info signals SIGSEGV',to_string=True)
    # More than one executable mapping with the chosen suffix is ambiguous.
    for image in [CONFIG, *CONFIG.get('extra_images',[])]:
        rows = [l.split(maxsplit=5) for l in maps.splitlines()
                if 'r-x' in l and l.endswith(image['image'])]
        if len(rows) != 1: raise ValueError('missing/ambiguous client provider mapping')
        address = int(rows[0][0].split('-')[0],16)
        state['validations'].append(dict(checked_image_site(pid,maps,image['image'],
            address,image['sha256'],memory),role='group-provider'))
    state['server_join'] = dict(status='unproved', reason=group.MISSING_SERVER_JOIN)
'''


def render(config, source_root=None):
    script = engine.render(config, source_root)
    edits = [
        ('def evaluate(expression, registers):', HELPERS+'\ndef evaluate(expression, registers):'),
        ('word=word, string=string,', 'group_request_ok=group_request_ok, group_request=group_request, '
         'group_frame_ok=group_frame_ok, group_context=group_context, group_reply=group_reply, '
         'group_result=group_result, word=word, string=string,'),
        ("            if spec.get('select_thread'):",
         "            if spec.get('accept') and not evaluate(spec['accept'],r): return False\n"
         "            if spec.get('select_thread'):"),
        ("    for name in CONFIG['initial']: add(name)",
         "    group_authenticate()\n    for name in CONFIG['initial']: add(name)"),
        ("    resume='continue'", "    group_worker=threading.Thread(target=group_timer,daemon=True)\n"
         "    group_worker.start()\n    resume='continue'"),
        ('finally:\n    for site', 'finally:\n    signal.signal(signal.SIGINT,signal.SIG_IGN)\n'
         '    group_stop.set()\n    if \'group_worker\' in globals(): group_worker.join()\n    for site')]
    for old, new in edits:
        if script.count(old) != 1:
            raise ValueError('incompatible qualified base renderer: '+old)
        script = script.replace(old, new, 1)
    return script


def run_observer(config, output, debugger='gdb'):
    """Exact PID only. Caller owns qualification, container and original lifecycle."""
    output = Path(output)
    output.mkdir(exist_ok=False)
    config = dict(config)
    config.setdefault('release_path', str(output/'armed'))
    script = render(config)
    executable = shutil.which(debugger)
    if executable is None:
        raise ValueError('debugger executable unavailable')
    (output/'configuration.json').write_text(json.dumps(config, indent=2)+'\n')
    # Generated capture code is temporary; its source remains in this module.
    with tempfile.TemporaryDirectory(prefix='xsim-group-observer-') as temporary:
        path = Path(temporary)/'observer.gdb'
        path.write_text(script)
        argv = [executable, '-q', '-nx', '-batch', '-p', str(config['pid']), '-x', str(path)]
        started = time.time()
        child = subprocess.Popen(argv, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        watchdog = False
        try:
            stdout, stderr = child.communicate(timeout=config['seconds']+15)
        except subprocess.TimeoutExpired:
            watchdog = True
            child.send_signal(signal.SIGINT)
            try:
                stdout, stderr = child.communicate(timeout=5)
            except subprocess.TimeoutExpired:
                child.kill()
                stdout, stderr = child.communicate()
        finished = time.time()
    for name, data in [('stdout', stdout), ('stderr', stderr)]:
        (output/('gdb.'+name)).write_bytes(data)
    rows = [json.loads(l.split(' ',1)[1]) for l in stdout.decode(errors='replace').splitlines()
            if l.startswith('XSIM_REGISTRATION_RESULT ')]
    record = dict(command=argv, exit_code=child.returncode, started_unix_time=started,
        finished_unix_time=finished, elapsed_seconds=finished-started, watchdog=watchdog,
        debugger_sha256=hashlib.sha256(Path(executable).read_bytes()).hexdigest(),
        generated_observer_sha256=hashlib.sha256(script.encode()).hexdigest(),
        stdout_sha256=hashlib.sha256(stdout).hexdigest(), stderr_sha256=hashlib.sha256(stderr).hexdigest())
    (output/'command.json').write_text(json.dumps(record, indent=2)+'\n')
    if len(rows) != 1 or child.returncode or watchdog or rows[0]['error']:
        raise RuntimeError('observer did not finish cleanly; see '+str(output))
    result = rows[0]
    process = Path('/proc')/str(config['pid'])
    if process.exists():
        raw = (process/'stat').read_text()
        same = raw[raw.rindex(')')+2:].split()[19] == str(config['start_ticks'])
        if not same or '\nTracerPid:\t0\n' not in (process/'status').read_text():
            raise RuntimeError('client lifetime/detach validation failed')
    if not result.get('detach') and result['outcome'] != 'exited':
        raise RuntimeError('missing detach result')
    (output/'result.json').write_text(json.dumps(result, indent=2)+'\n')
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--pid', required=True, type=int)
    parser.add_argument('--start', required=True)
    parser.add_argument('--sequence', required=True, type=int)
    parser.add_argument('--seconds', type=float, default=60)
    parser.add_argument('--output', required=True)
    parser.add_argument('--gdb', default='gdb')
    args = parser.parse_args()
    result = run_observer(configuration(dict(pid=args.pid, start=args.start),
        args.sequence, args.seconds), args.output, args.gdb)
    return 0 if result['outcome'] == 'following-operation' else 1


if __name__ == '__main__':
    sys.exit(main())
