"""Qualify the preference write observer and the passive fanotify recorder on a synthetic host process.

The fixture raises SIGRTMIN+1, executes int3, runs one create/resolve/Sandbox/delete request and then faults.
Every case runs inside the owner's container as root, never selects a runtime process and records its exact bytes.
"""
import hashlib
import json
import os
from pathlib import Path
import signal
import subprocess
import tempfile
import time
import unittest

from observer_fixture import observer_prefix, observer_path, signal_status, uses_container

ROOT = Path(__file__).resolve().parents[1]
NAME = 'com.apple.example.plist'
SITES = dict(select='select_site', create_join='create_join', getpath_return='getpath_return',
             sandbox_entry='sandbox_entry', sandbox_return='sandbox_return', cf_sandbox_return='cf_sandbox_return',
             reply_error='reply_error', cleanup_unlink_return='cleanup_unlink_return')
FRAME = dict(path=0x440, basename=0x850, dirname=0xc60, for_writing=0x1138, did_create=0x1134, resolved=0x1070)


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


class PreferenceWriteObserverTests(unittest.TestCase):
    def test_create_delete_cycle_signals_fanotify_and_fault(self):
        if not uses_container():
            effective = next(line.split()[1] for line in Path('/proc/self/status').read_text().splitlines()
                             if line.startswith('CapEff:'))
            if not int(effective, 16) & (1 << 21):
                self.skipTest('fanotify actor PID qualification requires CAP_SYS_ADMIN; unprivileged fanotify reports PID 0')
        self.qualify('fault')

    def test_detach_after_cycle_preserves_following_fault(self):
        self.qualify('detach')

    def test_successful_sandbox_then_downstream_failure(self):
        self.qualify('success')

    def test_timeout_interrupt_detaches_before_request(self):
        self.qualify('timeout')

    def test_extended_validation_snapshots_and_complete_request(self):
        self.qualify('extended')

    def test_persisting_request_completes_after_write_fsync_rename(self):
        self.qualify('persist')

    def qualify(self, case):
        base = Path(os.environ.get('XSIM_OBSERVER_FIXTURE_EVIDENCE', ROOT / '.cache/large')).resolve()
        saved = Path(tempfile.mkdtemp(prefix='prefwrite-' + case + '-', dir=base))
        source = ROOT / 'tests/preference_write_fixture.c'
        observer = ROOT / 'tools/preference_write_observer.py'
        watcher = ROOT / 'tools/preference_fanotify_watch.py'
        helper = ROOT / 'tools/observer_mapped_image.py'
        subject_helper = ROOT / 'tools/preference_subject_snapshot.py'
        binary, ready, go, go2 = saved / 'fixture', saved / 'ready', saved / 'go', saved / 'go2'
        parent = saved / 'Preferences'
        parent.mkdir()
        build = ['gcc', '-static', '-g', '-O0', '-fno-omit-frame-pointer', '-no-pie', '-o', str(binary), str(source)]
        compiled = subprocess.run(build, capture_output=True, text=True, timeout=30)
        (saved / 'compile.json').write_text(json.dumps(dict(command=build, exit_code=compiled.returncode,
                                                            stdout=compiled.stdout, stderr=compiled.stderr), indent=2) + '\n')
        self.assertEqual(compiled.returncode, 0, compiled.stderr)
        symbols = {p[2]: int(p[0], 16) for l in subprocess.check_output(['nm', str(binary)], text=True).splitlines()
                   if len(p := l.split()) == 3}
        prefix = observer_prefix()
        mode = 'wait' if case == 'timeout' else case if case in ('success', 'persist') else 'immediate'
        run_command = prefix + [str(binary), str(ready), str(go), str(parent), mode] + ([str(go2)] if mode == 'wait' else [])
        record = dict(case=case, observer_sha256=sha(observer), watcher_sha256=sha(watcher), helper_sha256=sha(helper),
                      subject_helper_sha256=sha(subject_helper),
                      fixture_source_sha256=sha(source), test_sha256=sha(Path(__file__)),
                      observer_fixture_sha256=sha(Path(__file__).with_name('observer_fixture.py')))
        events_file, stop = saved / 'fanotify.jsonl', saved / 'fanotify.stop'
        watch = None
        if case == 'fault':
            watch_command = prefix + ['python3', '-I', '-B', observer_path('tools/preference_fanotify_watch.py'), str(parent),
                                      str(events_file), str(stop), '30']
            with (saved / 'fanotify.stdout').open('w') as out, (saved / 'fanotify.stderr').open('w') as err:
                watch = subprocess.Popen(watch_command, stdout=out, stderr=err)
            record['watch_command'] = watch_command
            deadline = time.monotonic() + 8
            while not (events_file.exists() and events_file.read_text().strip()) and time.monotonic() < deadline:
                time.sleep(.02)
            self.assertTrue(events_file.exists(), (saved / 'fanotify.stderr').read_text())
        with (saved / 'fixture.stdout').open('w') as out, (saved / 'fixture.stderr').open('w') as err:
            process = subprocess.Popen(run_command, stdout=out, stderr=err)
        try:
            deadline = time.monotonic() + 8
            while not ready.exists() and time.monotonic() < deadline:
                time.sleep(.02)
            self.assertTrue(ready.exists())
            pid = int(ready.read_text())
            inspect = "from pathlib import Path; p=Path('/proc/%d');s=(p/'stat').read_text();print(s[s.rindex(')')+2:].split()[19])" % pid
            start = subprocess.check_output(prefix + ['python3', '-c', inspect], text=True, timeout=5).strip()
            image = dict(suffix=str(binary), sha256=sha(binary), text_vm=0x400000, fat_offset=0, aliases=[])
            config = dict(starttime=start, images=dict(cf=image, kernel=image),
                          sites={k: ['cf' if k not in ('sandbox_entry', 'sandbox_return') else 'kernel', symbols[v]]
                                 for k, v in SITES.items()},
                          frame=FRAME, path_contains=str(parent) + '/', max_cycles=1, cycle_seconds=10,
                          max_seconds=30, detach_after_cycles=case != 'fault', rpc_only_during_sandbox=True)
            config['accept_message_return'] = symbols['accept_message_return']
            config['downstream_sites'] = ['post_cache','access_return']
            config['downstream_source_register'] = 'rbx'
            config['sites'].update({n:['cf',symbols[n]] for n in config['downstream_sites']})
            if case in ('extended', 'persist'):
                config.update(extended_cycles=True, downstream_sites=['post_cache'])
                config['sites'].update(cache_entry=['cf', symbols['request']],
                    idle_accept=['cf', symbols['idle_accept_fixture']],
                    request_complete=['cf', symbols['request_complete']])
                config['snapshots'] = dict(post_cache=dict(euid="int32(reg('rbx') + 0x74)",
                    egid="int32(reg('rbx') + 0x78)", mode="384", fileUID="501"),
                    access_return=dict(result="signed(reg('rax'), 32)"))
                config['transitions'] = dict(post_cache=dict(arm=['access_return']),
                    access_return=dict(arm=['request_complete']), request_complete=dict(close=True))
            bound = '4' if case == 'timeout' else '25'
            command = observer_prefix(environment=dict(XSIM_PREFWRITE_CONFIG=json.dumps(config))) + [
                'timeout', '--signal=INT', '--kill-after=8', bound, 'gdb', '-q', '-nx', '-batch', '-p', str(pid),
                '-ex', 'shell touch ' + str(go), '-x', observer_path('tools/preference_write_observer.py')]
            tick = time.monotonic()
            observed = subprocess.run(command, capture_output=True, text=True, timeout=45)
            (saved / 'gdb.stdout').write_text(observed.stdout)
            (saved / 'gdb.stderr').write_text(observed.stderr)
            record.update(command=command, exit_code=observed.returncode, elapsed_seconds=time.monotonic() - tick, config=config)
            (saved / 'command.json').write_text(json.dumps(record, indent=2) + '\n')
            result = json.loads(next(l.removeprefix('XSIM_PREFWRITE_RESULT ') for l in observed.stdout.splitlines()
                                     if l.startswith('XSIM_PREFWRITE_RESULT ')))
            status = subprocess.run(prefix + ['sh', '-c', 'grep TracerPid /proc/%d/status || true' % pid],
                                    capture_output=True, text=True, timeout=5).stdout
            record['tracer_after_observer'] = status.strip()
            if process.poll() is None:
                self.assertIn('TracerPid:\t0', status)
            if case == 'timeout':
                self.assertEqual(observed.returncode, 124, observed.stdout + observed.stderr)
                self.assertEqual(result['outcome'], 'bounded-interrupt', result)
                self.assertEqual([r['signal'] for r in result['signals']], ['SIGTRAP', 'SIGINT'])
                self.assertEqual(result['cycles'], [])
                go2.touch()
            else:
                self.assertEqual(observed.returncode, 0, observed.stdout + observed.stderr)
                self.assertEqual(result['outcome'], 'fault-observed' if case == 'fault' else 'cycles-observed', result)
                self.assertEqual([r['signal'] for r in result['signals']],
                                 ['SIGTRAP', 'SIGSEGV'] if case == 'fault' else ['SIGTRAP'])
                if case == 'persist':
                    self.assertEqual(result['cycles'][0]['closed'], 'request-complete')
                    calls = [(r['entry']['name'], r['result']) for r in result['syscalls']]
                    self.assertIn(('write', 4), calls)
                    self.assertIn(('fsync', 0), calls)
                    self.assertIn(('renameat', 0), calls)
                    self.assertFalse(any(n == 'unlinkat' for n, _ in calls))
                    content = subprocess.check_output(prefix + ['python3', '-c',
                        'import pathlib,sys;sys.stdout.buffer.write(pathlib.Path(sys.argv[1]).read_bytes())', str(parent / NAME)], timeout=5)
                    self.assertEqual(content, b'data')
                else:
                    self.check_cycle(result, parent, success=case == 'success', extended=case == 'extended')
                if case == 'extended':
                    events = {r['name']: r for r in result['events']}
                    self.assertEqual(events['select']['cache_call_arguments'],
                        dict(source=result['cycles'][0]['source'], for_writing=events['select']['cache_call_arguments']['for_writing'], euid=501, egid=20))
                    self.assertEqual([events['post_cache'][k] for k in ('euid', 'egid', 'fileUID', 'mode')], [501, 20, 501, 384])
            process.wait(timeout=15)
            self.assertEqual(process.returncode, signal_status(signal.SIGSEGV))
            output = (saved / 'fixture.stdout').read_text()
            self.assertIn('handled=2 actual=%s/%s reply=No write access to parent directory (fixture) exists=%d'
                          % (parent, NAME, int(case == 'persist')), output)
            if watch is not None:
                stop.touch()
                watch.wait(timeout=10)
                self.assertEqual(watch.returncode, 0)
                record['fanotify'] = self.check_fanotify(events_file, pid, start)
            (saved / 'qualification.json').write_text(json.dumps(dict(passed=True, **record, fixture_exit_code=process.returncode,
                                                                       signals_preserved=True), indent=2) + '\n')
            print('PREFWRITE_QUALIFICATION ' + str(saved), flush=True)
        finally:
            if process.poll() is None:
                # Fixture only; never select or signal any runtime process.
                if ready.exists():
                    subprocess.run(prefix + ['kill', '-KILL', ready.read_text().strip()], capture_output=True, timeout=5)
                process.wait(timeout=5)
            if watch is not None and watch.poll() is None:
                stop.touch()
                try:
                    watch.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    watch.kill()
            (saved / 'fixture-exit.json').write_text(json.dumps(dict(command=run_command, exit_code=process.returncode)) + '\n')

    def check_cycle(self, result, parent, success=False, extended=False):
        plist = '%s/%s' % (parent, NAME)
        self.assertEqual(len(result['cycles']), 1, result['cycles'])
        cycle = result['cycles'][0]
        self.assertEqual(cycle['closed'], 'cleanup-observed')
        self.assertEqual(cycle['unlink_result'], 0)
        events = {r['name']: r for r in result['events']}
        self.assertEqual(sorted(events), sorted([*SITES, 'post_cache', 'access_return', *(['request_complete'] if extended else [])]))
        self.assertTrue(all(r['thread'] == cycle['thread'] for r in result['events']))
        self.assertTrue(events['select']['path'].endswith('/' + NAME))
        self.assertEqual((events['select']['for_writing'], events['select']['dirfd_target']), (1, str(parent)))
        context = events['select']['accept_message_context']
        self.assertTrue(context['source_matches'])
        self.assertEqual(context['saved_message'], 0x1234)
        self.assertEqual(context['connection'], 0x5678)
        self.assertEqual(context['audit_token_hex'], b''.join(i.to_bytes(8, 'little') for i in (1, 2, 3, 4)).hex())
        self.assertEqual(events['select']['source_credentials_metadata'], dict(euid=501, egid=20))
        fd = events['create_join']['fd']
        self.assertEqual((events['create_join']['created'], events['create_join']['fd_target']), (1, plist))
        self.assertEqual((events['getpath_return']['result'], events['getpath_return']['resolved']), (0, plist))
        entry = events['sandbox_entry']
        self.assertEqual((entry['policy'], entry['request'], entry['argument_fd'], entry['argument_mode'],
                          entry['argument_fd_target']), ('Sandbox', 12, fd, 0x102, plist))
        self.assertEqual(entry['argument_hex'], fd.to_bytes(8, 'little').hex() + (0x102).to_bytes(8, 'little').hex())
        subject = entry['subject']
        self.assertEqual((subject['pid'], subject['tid']), tuple(cycle['thread'][:2]))
        self.assertTrue(subject['identity_stable'])
        self.assertEqual(len(subject['credentials']['Uid']), 4)
        self.assertEqual(len(subject['credentials']['Gid']), 4)
        objects = entry['objects']
        self.assertTrue(objects['pins_released'])
        self.assertTrue(objects['identity_stable'])
        self.assertTrue(objects['parent_entry_matches_pinned_file'])
        self.assertTrue(objects['file']['binding_stable'])
        self.assertTrue(objects['parent']['binding_stable'])
        self.assertEqual(objects['file']['pinned_stat']['size'], 0)
        self.assertTrue(all(t['stopped'] for t in entry['gdb_threads']))
        messages = [r for r in result['syscalls'] if r['entry'].get('sandbox_open')]
        self.assertFalse([r for r in result['syscalls'] if r['entry']['name'] in
                          ('sendmsg', 'recvmsg', 'sendto', 'recvfrom') and not r['entry'].get('sandbox_open')])
        sent = [r['entry']['message_entry'] for r in messages if r['entry']['name'] == 'sendmsg']
        received = [r['message_return'] for r in messages if r['entry']['name'] == 'recvmsg' and r['result'] >= 0]
        self.assertEqual([r['total_iov_bytes'] for r in sent], [64, 16])
        self.assertEqual([len(bytes.fromhex(r['payload_hex'])) for r in received], [64, 16])
        self.assertEqual([r['payload_hex'] for r in sent], [r['payload_hex'] for r in received])
        self.assertTrue(all(r['complete'] for r in sent + received))
        self.assertEqual((events['sandbox_return']['raw_result'], events['sandbox_return']['darwin_errno']), (0, None) if success else (-38, 38))
        returned = events['cf_sandbox_return']
        self.assertEqual((returned['result'], returned['fd'], returned['actual_path'], returned['source_basename'],
                          returned['source_dirfd']), (0 if success else -1, fd, plist, NAME, events['select']['dirfd']))
        self.assertEqual(events['post_cache']['result'], 0 if success else -1)
        self.assertEqual(events['access_return']['result'], -1)
        self.assertEqual(events['reply_error']['error'], 'No write access to parent directory (fixture)')
        self.assertEqual(events['cleanup_unlink_return']['result'], 0)
        calls = [(r['entry']['name'], r['entry'].get('path'), r['result']) for r in result['syscalls']]
        opens = [c for c in calls if c[0] == 'openat' and c[1] == NAME]
        self.assertEqual([c[2] for c in opens], [-2, fd], calls)
        created = next(r for r in result['syscalls'] if r['entry']['name'] == 'openat' and r['result'] == fd)
        self.assertTrue(created['entry']['flags'] & os.O_CREAT)
        self.assertEqual(created['entry']['dirfd_target'], str(parent))
        links = [r for r in result['syscalls'] if r['entry']['name'] in ('readlink', 'readlinkat')]
        self.assertEqual([(r['entry']['path'], r['resolved_path']) for r in links], [('/proc/self/fd/%d' % fd, plist)])
        self.assertIn(('close', None, 0), calls)
        self.assertIn(('newfstatat', NAME, 0), calls)
        self.assertEqual([c for c in calls if c[0] == 'unlinkat'], [('unlinkat', NAME, 0)])

    def check_fanotify(self, events_file, pid, start):
        rows = [json.loads(l) for l in events_file.read_text().splitlines()]
        self.assertEqual((rows[0]['k'], rows[-1]['k']), ('start', 'end'))
        named = [r for r in rows if r['k'] == 'event' and NAME in r['names']]
        kinds = [tuple(f for f in r['flags'] if f != 'ONDIR') for r in named]
        self.assertEqual({r['pid'] for r in named}, {pid}, named)
        # The kernel may merge queued events for one name, so check the union and the first positions.
        union = {f for k in kinds for f in k}
        self.assertTrue({'CREATE', 'OPEN', 'CLOSE_NOWRITE', 'DELETE'} <= union, kinds)
        first = lambda flag: next(i for i, k in enumerate(kinds) if flag in k)
        self.assertLessEqual(first('CREATE'), first('DELETE'))
        actor = next(r for r in rows if r['k'] == 'actor' and r['pid'] == pid)
        self.assertEqual(actor['starttime'], start)
        self.assertFalse(union & {'MODIFY', 'CLOSE_WRITE', 'MOVED_TO'}, kinds)
        return dict(events=len(rows), named=kinds, actor=actor)


if __name__ == '__main__':
    unittest.main()
