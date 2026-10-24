"""Exact observer qualification on a standalone signal, request/reply, fault fixture."""
import hashlib
import json
import os
from pathlib import Path
import signal
import subprocess
import tempfile
import time
import unittest

ROOT = Path(__file__).resolve().parents[1]


class MigrationCompletionObserverTests(unittest.TestCase):
    def test_fault_during_request_is_observed_and_delivered(self):
        self.qualify('fault')

    def test_completion_bounded_detach(self):
        self.qualify('result')

    def test_timeout_detach_then_preserved_fault(self):
        self.qualify('timeout')

    def qualify(self, mode):
        saved = Path(tempfile.mkdtemp(prefix='migration-completion-', dir=os.environ.get(
            'XSIM_OBSERVER_FIXTURE_EVIDENCE', ROOT / '.cache/large'))).resolve()
        source = ROOT / 'tests/migration_completion_fixture.c'
        observer = ROOT / 'tools/migration_completion_observer.py'
        binary, ready, go = [saved / name for name in ('fixture', 'ready', 'go')]
        build = ['gcc', '-static', '-g', '-O0', '-fno-omit-frame-pointer', '-no-pie',
                 '-o', str(binary), str(source)]
        compiled = subprocess.run(build, capture_output=True, text=True, timeout=20)
        (saved / 'compile.json').write_text(json.dumps(dict(command=build, exit_code=compiled.returncode,
            stdout=compiled.stdout, stderr=compiled.stderr), indent=2) + '\n')
        self.assertEqual(compiled.returncode, 0, compiled.stderr)
        symbols = {p[2]: int(p[0], 16) for line in subprocess.check_output(['nm', str(binary)], text=True).splitlines()
                   if len(p := line.split()) == 3}
        prefix = ['docker', 'exec', '--user', 'root',
                  os.environ.get('XSIM_OBSERVER_TEST_CONTAINER', 'xsim-bootstrap')]
        command = prefix + [str(binary), str(ready), str(go), str({'result': 0, 'timeout': 1, 'fault': 2}[mode])]
        with (saved / 'fixture.stdout').open('w') as out, (saved / 'fixture.stderr').open('w') as err:
            process = subprocess.Popen(command, stdout=out, stderr=err)
        try:
            deadline = time.monotonic() + 8
            while not ready.exists() and time.monotonic() < deadline:
                time.sleep(.02)
            self.assertTrue(ready.exists())
            pid = int(ready.read_text())
            inspect = "from pathlib import Path;p=Path('/proc/%d');s=(p/'stat').read_text();print(s[s.rindex(')')+2:].split()[19])" % pid
            start = subprocess.check_output(prefix + ['python3', '-B', '-c', inspect], text=True, timeout=5).strip()
            image = dict(suffix=str(binary), sha256=hashlib.sha256(binary.read_bytes()).hexdigest(),
                         text_vm=0x400000, fat_offset=0, aliases=[str(binary)])
            names = ('completion_entry', 'set_call', 'set_return', 'send_call', 'send_reply',
                     'error_type', 'error_description', 'sync_call', 'source_flags', 'sync_return')
            config = dict(images=dict(host=image, cf=image), sites={n: ['cf', symbols[n]] for n in names},
                          starttime=start)
            traced = prefix[:-1] + ['--env', 'XSIM_MIGRATION_CONFIG=' + json.dumps(config), prefix[-1]]
            if mode == 'timeout':
                traced += ['timeout', '--signal=INT', '--kill-after=3', '2']
            traced += ['gdb', '-q', '-nx', '-batch', '-p', str(pid), '-ex', 'shell touch ' + str(go),
                       '-x', '/workspace/tools/migration_completion_observer.py']
            tick = time.monotonic()
            observed = subprocess.run(traced, capture_output=True, text=True, timeout=15)
            (saved / 'gdb.stdout').write_text(observed.stdout)
            (saved / 'gdb.stderr').write_text(observed.stderr)
            record = dict(command=traced, exit_code=observed.returncode, elapsed_seconds=time.monotonic() - tick,
                          mode=mode, config=config, sources={str(p.relative_to(ROOT)): hashlib.sha256(p.read_bytes()).hexdigest()
                          for p in (observer, source, Path(__file__), ROOT / 'tools/observer_mapped_image.py')})
            (saved / 'command.json').write_text(json.dumps(record, indent=2) + '\n')
            self.assertEqual(observed.returncode, 124 if mode == 'timeout' else 0, observed.stdout + observed.stderr)
            result = json.loads(next(line.removeprefix('XSIM_MIGRATION_RESULT ') for line in observed.stdout.splitlines()
                                     if line.startswith('XSIM_MIGRATION_RESULT ')))
            self.assertEqual(result['outcome'], {'fault': 'fault-observed', 'result': 'completion-observed',
                                                'timeout': 'bounded-interrupt'}[mode], result)
            self.assertIn('detached', result['detach'])
            events = {r['name']: r for r in result['events']}
            if mode != 'timeout':
                self.assertEqual(events['set_call']['key']['constant_ascii'], 'LastSystemVersion')
                self.assertEqual(events['set_call']['domain']['constant_ascii'], 'com.apple.migration')
            if mode == 'result':
                self.assertTrue(events['send_reply']['same_frame'])
                self.assertEqual(events['send_reply']['request_join']['request'], events['send_call']['request']['pointer'])
                self.assertEqual(events['error_type']['original_error_type'], 7)
                self.assertEqual(events['error_description']['original_description'], 'fixture write rejected')
                self.assertEqual(events['sync_return']['original_synchronize_boolean'], 0)
            elif mode == 'timeout':
                self.assertEqual(events, {})
                self.assertLess(record['elapsed_seconds'], 5)
            expected_signals = ['SIGTRAP', 'SIGSEGV'] if mode == 'fault' else ['SIGTRAP', 'SIGINT'] if mode == 'timeout' else ['SIGTRAP']
            self.assertEqual([r['signal'] for r in result['signals']], expected_signals)
            process.wait(timeout=8)
            self.assertEqual(process.returncode, 128 + signal.SIGSEGV)
            self.assertIn('handled=2', (saved / 'fixture.stdout').read_text())
            (saved / 'qualification.json').write_text(json.dumps(dict(passed=True, **record,
                fixture_exit_code=process.returncode, signals_preserved=True), indent=2) + '\n')
            print('MIGRATION_QUALIFICATION ' + str(saved), flush=True)
        finally:
            if process.poll() is None:
                if ready.exists():
                    subprocess.run(prefix + ['kill', '-KILL', ready.read_text().strip()], capture_output=True, timeout=5)
                process.wait(timeout=5)
            (saved / 'fixture-exit.json').write_text(json.dumps(dict(command=command, exit_code=process.returncode)) + '\n')


if __name__ == '__main__':
    unittest.main()
