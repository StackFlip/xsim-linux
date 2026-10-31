#!/usr/bin/env python3
"""Observer: original backboardd unote lifetime and HID release through teardown.

Questions (docs/metrics/held-blockers.md rows `udata` and `hidwake`):
1. Does original backboardd keep the unote owner word through kevent deletion,
   terminal delivery/acknowledgement and the consuming receive?
2. At teardown, does original backboardd call IOHIDEventSystemClose (which
   passes the never-assigned port field to IONotificationPortSetDispatchQueue
   and faulted at 0x18), or a different release path?

The r3 observer (tools/observe_backboardd_unote_lifetime.py) detached at its
240-second bound before unregister/unload, so neither a teardown-time delete
nor the HID release path could be sampled. This controller reuses r3's
renderer, decoder, joiner and authentication unchanged, adds entry sites on
the original IOKit release functions, and keeps the debugger attached while
the parent job is unregistered and unloaded until the original exits.
"""
import argparse
import contextlib
import json
import os
from pathlib import Path
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tools import observe_backboardd_unote_lifetime as r3
from tools import run_bootstrap_lsd_user_container as base
from tools import run_bootstrap_unote_lifetime as replay

NAME = 'bootstrap-udata-hidwake-verify-20261030-r1'
STORAGE = Path('/mnt/DATA/xsim-linux-cache') / NAME
EVIDENCE = ROOT / '.cache/evidence' / NAME
STARTUP_SECONDS = 260
TEARDOWN_SECONDS = 150
OBSERVE_SECONDS = STARTUP_SECONDS + TEARDOWN_SECONDS + 30

# Original IOKit 4cac30af (UUID 1bf481cd...), unslid symbol values; see
# .cache/evidence/display-hid-close-field-v1/result.json static_cause.
IOKIT = dict(suffix='/System/Library/Frameworks/IOKit.framework/Versions/A/IOKit',
             sha256='4cac30afd2948d5841b41dee2fc4d9cda63b670efaaee20e98dfc5f2eba9081f',
             port_field=0x60,
             sites={'_IOHIDEventSystemCreate': 'hid-create',
                    '_IOHIDEventSystemClose': 'hid-close',
                    '___IOHIDEventSystemRelease': 'hid-release',
                    '_IONotificationPortSetDispatchQueue': 'port-set-queue',
                    '_IONotificationPortDestroy': 'port-destroy'})
FIXTURE_SITES = {'xsim_fixture_hid_create': 'hid-create',
                 'xsim_fixture_hid_close': 'hid-close',
                 'xsim_fixture_hid_release': 'hid-release',
                 'xsim_fixture_port_set_queue': 'port-set-queue',
                 'xsim_fixture_port_destroy': 'port-destroy'}
HID_KINDS = sorted(set(IOKIT['sites'].values()))


def _inject(text, anchor, addition, before=False):
    if text.count(anchor) != 1:
        raise ValueError('renderer anchor not unique: ' + anchor)
    return text.replace(anchor, addition + anchor if before else anchor + addition)


def renderer():
    """r3's tested renderer plus HID release entry sites and exit recording."""
    text = r3.RENDERER
    text = _inject(text, "LIMIT = 2000\n", '''HID = json.loads(os.environ.get('XSIM_TEARDOWN_HID', '{}'))
HID_LIMIT = 200
state['exit'] = None
def exited(event):
    item = dict(unix_time=time.time())
    if hasattr(event, 'exit_code'):
        item['exit_code'] = event.exit_code
    for name in ('_exitcode', '_exitsignal'):
        try:
            value = gdb.convenience_variable(name)
            item[name] = None if value is None else int(value)
        except Exception as error:
            item[name] = str(error)
    state['exit'] = item
    emit('EXIT', item)
gdb.events.exited.connect(exited)
''')
    text = _inject(text, "    arm()\n", "    state['initial_maps'] = maps()\n", before=True)
    # HID entry records share r3's ordered sequence with the kevent records.
    text = _inject(text, "            append(item)\n        except Exception as error:\n"
                         "            state['exceptions'].append(dict(stage=self.kind",
                   '''            elif self.kind in HID.get('kinds', []):
                if sum(1 for r in state['kevents'] if r.get('kind') == self.kind) >= HID_LIMIT:
                    state['dropped'] += 1
                    return False
                item.update(argument=regs['rdi'], second=regs['rsi'], return_address=word(regs['rsp']),
                            frames=frames())
                if self.kind in ('hid-close', 'hid-release') and regs['rdi'] > 4096:
                    item['port_field'] = safe_bytes(regs['rdi'] + HID['port_field'], 8)
                if self.kind == 'port-set-queue':
                    item['null_port'] = regs['rdi'] == 0
''', before=True)
    anchor = "                       ('xsim_fixture_mach_receive', 'mach-receive')):"
    assert text.count(anchor) == 1
    text = text.replace(anchor, "                       ('xsim_fixture_mach_receive', 'mach-receive'),\n"
                                "                       *HID.get('fixture', {}).items()):")
    text = _inject(text, "        is_dispatch = path.endswith('/libdispatch.dylib')\n",
                   "        is_iokit = bool(HID.get('suffix')) and path.endswith(HID['suffix'])\n")
    anchor = "        if not is_engine and not is_dispatch:\n"
    assert text.count(anchor) == 1
    text = text.replace(anchor, "        if not is_engine and not is_dispatch and not is_iokit:\n")
    text = _inject(text, "            if is_dispatch:\n                record['receive_entry_bytes']",
                   '''            if is_iokit:
                record['expected_sha256'] = HID['sha256']
                if record['sha256'] != HID['sha256']:
                    note_arm(dict(kind='hid', refused=True, path=path, observed=record['sha256']))
                else:
                    for symbol, kind in HID['sites'].items():
                        if symbol in image.symbols:
                            address = slide + image.symbols[symbol]
                            Site(kind, address, 'image:' + symbol)
                            note_arm(dict(kind=kind, address=address, source='image:' + symbol + '@' + path))
                        else:
                            note_arm(dict(kind=kind, refused=True, missing=symbol))
''', before=True)
    # GDB may raise while completing a continue after the last thread exits.
    text = text.replace("        gdb.execute(command)\n", """        try:
            gdb.execute(command)
        except gdb.error:
            if state.get('exit') is None:
                raise
        if state.get('exit') is not None:
            break
""")
    text = text.replace("    if gdb.selected_inferior().pid:\n",
                        "    if gdb.selected_inferior().pid and state.get('exit') is None:\n")
    return text


def hid_spec(fixture=False):
    spec = dict(IOKIT, kinds=HID_KINDS)
    if fixture:
        spec['fixture'] = FIXTURE_SITES
    return spec


def teardown_boundary_sequence(records, boundary_unix):
    """First record sequence at or after the unregister/unload boundary."""
    return next((r['sequence'] for r in records if r.get('unix_time', 0) >= boundary_unix), None)


def classify_hidwake(records, final, boundary_unix):
    armed = {a.get('kind') for a in final.get('armed', []) if not a.get('refused')}
    missing = sorted(set(HID_KINDS) - armed)
    hid = [r for r in records if r.get('kind') in HID_KINDS]
    after = [r for r in hid if boundary_unix is not None and r.get('unix_time', 0) >= boundary_unix]
    close = [r for r in hid if r['kind'] == 'hid-close']
    null_set = [r for r in hid if r['kind'] == 'port-set-queue' and r.get('null_port')]
    exit_record = final.get('exit')
    exited_after = bool(exit_record and boundary_unix is not None
                        and exit_record.get('unix_time', 0) >= boundary_unix)
    result = dict(armed_missing=missing, counts={k: sum(1 for r in hid if r['kind'] == k) for k in HID_KINDS},
                  teardown_counts={k: sum(1 for r in after if r['kind'] == k) for k in HID_KINDS},
                  close_calls=close, null_port_set_queue=null_set, exit=exit_record,
                  exit_observed_after_teardown_boundary=exited_after,
                  outcome=final.get('outcome'), fault_rip=final.get('rip'))
    if close or null_set:
        result['verdict'] = 'fails'
        result['reason'] = 'original backboardd entered IOHIDEventSystemClose or passed a NULL port'
    elif missing or final.get('exceptions'):
        result['verdict'] = 'unobserved'
        result['reason'] = 'IOKit entry sites not all armed or renderer exceptions'
    elif not exited_after:
        result['verdict'] = 'unobserved'
        result['reason'] = 'original did not exit while attached after the teardown boundary'
    else:
        result['verdict'] = 'verified'
        result['reason'] = ('original exited under observation after unregister/unload without '
                            'entering IOHIDEventSystemClose or passing a NULL port to '
                            'IONotificationPortSetDispatchQueue')
    return result


def classify_udata(records, final):
    kevent_rows = [r for r in records if r.get('kind') not in HID_KINDS]
    extracted = r3.extract_unote_lifetime(kevent_rows, dict(outcome=final.get('outcome'),
                                                            rip=final.get('rip'), reason=final.get('reason')))
    base_class = r3.classification(extracted, final)
    selected = extracted.get('selected')
    result = dict(r3_classification=base_class, extracted_gaps=extracted['gaps'],
                  candidate_count=len(extracted['candidates']),
                  receives=sum(1 for r in kevent_rows if r.get('kind') == 'mach-receive'),
                  deletes=[dict(sequence=r['sequence'], flags=[hex(e.get('flags', 0)) for e in r.get('changes', [])
                                                              if e.get('flags', 0) & 2])
                           for r in kevent_rows if r.get('kind') == 'kevent-entry'
                           and any(e.get('flags', 0) & 2 for e in r.get('changes', []))])
    stages = ('delete_result', 'delivery', 'receive', 'acknowledgement')
    if not selected:
        result.update(verdict='unobserved', reason='no single disabled DISPATCH2 delete (flags 0x182 without EV_ENABLE) sampled')
        return result
    owner_delete = base_class['raw_owner_at_delete']
    owner_receive = base_class['raw_owner_before_consumption']
    if 'receive' in selected and (owner_receive == 0 or final.get('outcome') == 'fault-observed'):
        result.update(verdict='fails', reason='owner word zero at consuming receive or fault after the joined delete')
    elif all(s in selected for s in stages) and not selected['intervening_lifecycle_change'] \
            and owner_delete and owner_receive == owner_delete:
        result.update(verdict='verified', reason='raw owner word unchanged from delete through receive; acknowledgement joined')
    else:
        result.update(verdict='unobserved', reason='delete sampled but tuple incomplete: ' +
                      ', '.join(s for s in stages if s not in selected))
    return result


def require_qualification(receipt='qualification.json'):
    from tools.launch_qualified_observer import validate
    validate('suite-v1', STORAGE / receipt, [Path(__file__)], [Path(r3.__file__)],
             tests=[ROOT / 'tests/test_backboardd_teardown_observer.py'])


def run_inner(attempt):
    require_qualification('qualification-container-%d.json' % attempt)
    out = STORAGE / ('attempt-%d' % attempt)
    out.mkdir()
    base.OUT = out
    dependencies = {str(path): base.sha(path) for path in (Path(__file__), Path(r3.__file__),
        Path(base.__file__), Path(replay.__file__), ROOT / 'tools/observer_mapped_image.py',
        ROOT / 'tools/replay_ui_snapshot.py', ROOT / 'xsim/macho.py')}
    base.save(out / 'dependency-pins.json', dependencies)
    state = base.owned_state('accepted')
    prefix = state['names']['prefix']
    with (out / 'owner-before.json').open('x') as stream, contextlib.redirect_stdout(stream):
        base.inspect('accepted')
    base.save(out / 'original-pins.json', dict(
        provider_snapshot_sha256=state['source_snapshot_sha256'],
        runtime_dmg_sha256=base.sha('/runtime-image.dmg'),
        images={p: base.sha(base.RT / p) for p in list(replay.PINS) + [IOKIT['suffix'].lstrip('/')]},
        debugger=dict(path=str(r3.DEBUGGER), sha256=base.sha(r3.DEBUGGER), expected=r3.DEBUGGER_SHA)))
    assert base.sha(r3.DEBUGGER) == r3.DEBUGGER_SHA
    assert base.sha(base.RT / IOKIT['suffix'].lstrip('/')) == IOKIT['sha256']
    script = out / 'observe.gdb'
    script.write_text(renderer())
    base.save(out / 'renderer-pin.json', dict(path=str(script), sha256=base.sha(script),
                                              deliver_site=r3.deliver_site_spec(), hid=hid_spec()))
    target = out / 'configuration'
    base.save(out / 'configuration-source-pins.json', replay.stage(replay.SOURCE, target, prefix))
    parent = '/Volumes/SystemRoot' + str(target / 'parent-job.plist')
    caller = ['env', 'DPREFIX=' + prefix, 'timeout', '--kill-after=5', '120', 'darling', 'shell']
    rendezvous = caller + ['/usr/bin/env', 'XSIM_BOOTSTRAP_REGISTRAR_EUID=1000',
        '/Volumes/SystemRoot/mnt/DATA/xsim-linux-cache/bootstrap-host-rendezvous-numeric-v53-v2/bootstrap-host-rendezvous']
    manifest = json.loads((target / 'manifest.json').read_text())
    tail = [manifest['darwin_runtime_root'] + '/usr/lib/system/host/liblaunch_sim.dylib',
            manifest['parent_service']]
    log = Path(prefix) / 'private/var/log/dserver.log'
    log_offset = log.stat().st_size
    base.save(out / 'dserver-log-offset.json', dict(path=str(log), offset=log_offset, unix_time=time.time()))
    known = {}
    loaded = registered = False
    hosts = []
    debugger = None
    observation = dict(attempt=attempt)
    try:
        plan, paths = replay.bridge_plan(prefix, STORAGE)
        for item in plan:
            if item['side'] != 'darwin-host' or item['name'] == 'indigo-host-probe':
                continue
            command, remove = replay.host_job(item, prefix, STORAGE, paths)
            hosts.append(remove)
            base.run('submit-' + item['name'], caller + command, 130)
            deadline = time.monotonic() + 30
            logfile = STORAGE / (item['name'] + '.log')
            while not logfile.exists() or item['ready_marker'] not in logfile.read_text(errors='replace'):
                if time.monotonic() >= deadline:
                    raise RuntimeError('host not ready: ' + item['name'])
                time.sleep(.1)
        base.run('disk-floor', ['python3', '/workspace/tools/disk_floor.py'])
        loaded = True
        base.run('load-original', caller + ['/bin/launchctl', 'load', parent], 130)
        registered = True
        base.run('register-parent', rendezvous + ['register-parent'] + tail, 130)
        deadline = time.monotonic() + 180
        target_row = None
        while time.monotonic() < deadline and not target_row:
            target_row = r3.scan_target()
            if not target_row:
                time.sleep(.25)
        if not target_row:
            raise RuntimeError('no untraced original backboardd within 180 seconds')
        base.save(out / 'pre-auth-target.json', target_row)
        known[(target_row['pid'], target_row['start'])] = target_row
        proofs = r3.authenticate_target(target_row, out / ('identity-%d-%s.json' % (
            target_row['pid'], target_row['start'])))
        assert proofs['usr/libexec/backboardd']
        assert proofs['deliver-site']['verified']
        guard = ("python import pathlib; s=pathlib.Path('/proc/%d/stat').read_text(); "
                 "assert s[s.rindex(')')+2:].split()[19] == %r" % (target_row['pid'], target_row['start']))
        command = ['env', 'PYTHONPATH=/workspace', 'PYTHONDONTWRITEBYTECODE=1',
                   'XSIM_UNOTE_DELIVER_SITE=' + json.dumps(r3.deliver_site_spec()),
                   'XSIM_TEARDOWN_HID=' + json.dumps(hid_spec()),
                   'timeout', '--signal=INT', '--kill-after=60', str(OBSERVE_SECONDS),
                   str(r3.DEBUGGER), '-q', '-nx', '-batch', '-iex', 'set non-stop off',
                   '-p', str(target_row['pid']), '-ex', guard, '-x', str(script)]
        assert all(base.sha(Path(p)) == pin for p, pin in dependencies.items()), 'capture dependency drift'
        observation.update(command=command, target=dict(pid=target_row['pid'], start=target_row['start']))
        started = time.time()
        with (out / 'observe.stdout').open('x') as stdout, (out / 'observe.stderr').open('x') as stderr:
            debugger = subprocess.Popen(command, stdout=stdout, stderr=stderr)
            observation['started_unix'] = started
            # Startup window with the observer attached; it ends early if the
            # original exits or the observer stops on its own.
            deadline = time.monotonic() + STARTUP_SECONDS
            while time.monotonic() < deadline and debugger.poll() is None:
                time.sleep(1)
            observation['teardown_boundary_unix'] = time.time()
            observation['observer_alive_at_boundary'] = debugger.poll() is None
            # Teardown while still attached: unregister, then unload the parent.
            base.run('unregister-parent', rendezvous + ['unregister-parent'] + tail, 130, False)
            registered = False
            base.run('unload-original', caller + ['/bin/launchctl', 'unload', parent], 130, False)
            loaded = False
            observation['unload_returned_unix'] = time.time()
            try:
                debugger.wait(timeout=max(1, started + OBSERVE_SECONDS + 70 - time.time()))
            except subprocess.TimeoutExpired:
                debugger.kill()
                debugger.wait()
        observation.update(exit_code=debugger.returncode, finished_unix=time.time(),
                           elapsed_seconds=time.time() - started)
        for name in ('stdout', 'stderr'):
            observation[name] = str(out / ('observe.' + name))
            observation[name + '_sha256'] = base.sha(out / ('observe.' + name))
        records, final = r3.parse_renderer_output((out / 'observe.stdout').read_text())
        final = final or dict(outcome='observer-incomplete', reason='missing-final-result', kevents=records)
        records = final.get('kevents', records)
        observation.update(record_count=len(records), outcome=final.get('outcome'), reason=final.get('reason'),
                           exit=final.get('exit'), signals=final.get('signals', []))
        boundary = observation['teardown_boundary_unix']
        observation['teardown_first_sequence'] = teardown_boundary_sequence(records, boundary)
        base.save(out / 'observer-run.json', observation)
        base.save(out / 'timeline.json', dict(records=records, armed=final.get('armed', []),
                  images=final.get('images', {}), initial_maps=final.get('initial_maps'), truncated=final.get('truncated'),
                  dropped=final.get('dropped'), exceptions=final.get('exceptions', []),
                  outcome=final.get('outcome'), reason=final.get('reason'), fault_rip=final.get('rip'),
                  exit=final.get('exit'), detach=final.get('detach')))
        base.save(out / 'udata.json', classify_udata(records, final))
        base.save(out / 'hidwake.json', classify_hidwake(records, final, boundary))
    finally:
        if debugger and debugger.poll() is None:
            debugger.kill()
            debugger.wait()
        base.save(out / 'cleanup-boundary.json', dict(unix_time=time.time(), known_lifetimes=list(known)))
        if registered:
            base.run('unregister-parent-cleanup', rendezvous + ['unregister-parent'] + tail, 130, False)
        if loaded:
            base.run('unload-original-cleanup', caller + ['/bin/launchctl', 'unload', parent], 130, False)
        deadline = time.monotonic() + 45
        with (out / 'cleanup-samples.jsonl').open('x') as stream:
            while True:
                row = r3.scan_target()
                stream.write(json.dumps(dict(unix_time=time.time(), found=bool(row))) + '\n')
                stream.flush()
                if not row or time.monotonic() >= deadline:
                    break
                time.sleep(1)
        cleanup = []
        for pid, start in list(known):
            try:
                raw = Path('/proc', str(pid), 'stat').read_text()
                fields = raw[raw.rindex(')') + 2:].split()
            except OSError:
                continue
            if fields[0] != 'Z' and fields[19] == start:
                os.kill(pid, 9)
                cleanup.append(dict(pid=pid, start=start))
        base.save(out / 'cleanup-signals.json', dict(explicit_cleanup_sigkill=cleanup, unix_time=time.time()))
        for index, remove in enumerate(reversed(hosts)):
            base.run('remove-host-%d' % index, caller + remove, 130, False)
        window = r3.bounded_window(log, log_offset)
        (out / 'dserver-window.log').write_bytes(window.pop('data'))
        base.save(out / 'dserver-window.json', window)
        base.save(out / 'dependency-final.json', {p: base.sha(Path(p)) for p in dependencies})
        base.run('mach-list', caller + ['/bin/launchctl', 'list'], 130, False)
        time.sleep(5)
        with (out / 'owner-after.json').open('x') as stream, contextlib.redirect_stdout(stream):
            base.inspect('accepted')
    return observation


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--inner', type=int, dest='attempt', help='run one attempt inside the container')
    parser.add_argument('--attempt', type=int, dest='outer_attempt', default=1)
    args = parser.parse_args()
    if args.attempt is not None:
        run_inner(args.attempt)
        return 0
    if not 1 <= args.outer_attempt <= 3:
        parser.error('at most three attempts')
    require_qualification('qualification-host-%d.json' % args.outer_attempt)
    STORAGE.mkdir(exist_ok=True)
    if not EVIDENCE.exists():
        EVIDENCE.symlink_to(STORAGE, target_is_directory=True)
    base.OUT = STORAGE
    attempt = args.outer_attempt
    viewer = None
    power = replay.power_identity()
    base.save(STORAGE / ('power-before-%d.json' % attempt), power)
    try:
        state = base.owned_state('accepted')
        plan, paths = replay.bridge_plan(state['names']['prefix'], STORAGE)
        for stale in ('f.sock', 'i.sock'):
            if (STORAGE / stale).exists():
                (STORAGE / stale).unlink()
        command = [paths.get(arg, arg) for arg in plan[0]['command']] + ['--timeout', '900']
        with (STORAGE / ('viewer-%d.stdout' % attempt)).open('x') as stream:
            viewer = subprocess.Popen(command, stdout=stream, stderr=subprocess.STDOUT,
                                      env=dict(os.environ, QT_QPA_PLATFORM='offscreen'))
        base.save(STORAGE / ('viewer-command-%d.json' % attempt), dict(command=command, pid=viewer.pid))
        deadline = time.monotonic() + 15
        while not (STORAGE / 'f.sock').exists():
            if viewer.poll() is not None or time.monotonic() >= deadline:
                raise RuntimeError('viewer socket absent')
            time.sleep(.1)
        base.run('original-controller-%d' % attempt, base.DOCKER + [
            'env', 'PYTHONPATH=/workspace', 'PYTHONDONTWRITEBYTECODE=1', 'python3', '-B',
            '/workspace/tools/launch_qualified_observer.py', '--contract', 'suite-v1', '--qualify',
            '--receipt', str(STORAGE / ('qualification-container-%d.json' % attempt)),
            '--observer', '/workspace/tools/observe_backboardd_teardown.py',
            '--dependency', '/workspace/tools/observe_backboardd_unote_lifetime.py',
            '--test', '/workspace/tests/test_backboardd_teardown_observer.py', '--',
            'python3', '-B', '/workspace/tools/observe_backboardd_teardown.py', '--inner', str(attempt)],
            OBSERVE_SECONDS + 900, False)
    finally:
        if viewer:
            viewer.terminate()
            viewer.wait(timeout=10)
            base.save(STORAGE / ('viewer-exit-%d.json' % attempt), dict(returncode=viewer.returncode))
        after = replay.power_identity()
        base.save(STORAGE / ('power-after-%d.json' % attempt), after)
        assert power == after
    return 0


if __name__ == '__main__':
    sys.exit(main())
