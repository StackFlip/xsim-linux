"""Only host fixture bytes are built. No native provider code is imported."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import unittest


ROOT = Path(__file__).resolve().parents[1]
OBSERVER = ROOT / 'tools/task_creation_observer.py'


class TaskCreationObserverTests(unittest.TestCase):
    def exercise(self, detached):
        base = Path(os.environ.get('XSIM_TASK_OBSERVER_TEST_ROOT', '/mnt/DATA/xsim-linux-cache'))
        case = Path(tempfile.mkdtemp(prefix='bootstrap-task-observer-fixture-', dir=base))
        self.addCleanup(lambda: shutil.rmtree(case) if 'XSIM_TASK_OBSERVER_TEST_ROOT' not in os.environ else None)
        command = ['cc', '-O0', '-g', '-fno-omit-frame-pointer', '-fno-pie', '-no-pie',
                   '-pthread', str(ROOT / 'tests/task_creation_fixture.c'), '-o', str(case / 'fixture')]
        built = subprocess.run(command, capture_output=True, text=True, timeout=20)
        (case / 'build.json').write_text(json.dumps(dict(command=command, exit_code=built.returncode,
                                                       stdout=built.stdout, stderr=built.stderr)))
        self.assertEqual(built.returncode, 0, built.stderr)
        output = (case / 'fixture.stdout').open('w')
        errors = (case / 'fixture.stderr').open('w')
        fixture = subprocess.Popen([str(case / 'fixture'), str(case)], stdout=output, stderr=errors)
        observer = None
        try:
            end = time.monotonic() + 5
            while not (case / 'fixture.stdout').read_text().startswith('ready '):
                self.assertIsNone(fixture.poll())
                self.assertLess(time.monotonic(), end)
                time.sleep(.01)
            raw = Path('/proc/%d/stat' % fixture.pid).read_text()
            start = raw[raw.rindex(')') + 2:].split()[19]
            command = [sys.executable, '-I', '-B', str(OBSERVER), '--pid', str(fixture.pid),
                       '--start', start, '--duration', '0.8' if detached else '4',
                       '--image-suffix', str(case / 'fixture'),
                       '--frame-bytes', str(case / 'fixture') + ':*:-256:256',
                       '--output', str(case / 'capture')]
            observer = subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            end = time.monotonic() + 5
            while not (case / 'capture/ready.json').exists():
                self.assertIsNone(observer.poll(), str(case))
                self.assertLess(time.monotonic(), end)
                time.sleep(.01)
            (case / 'go').touch()
            end = time.monotonic() + 4
            while 'signals 1 1' not in (case / 'fixture.stdout').read_text():
                self.assertIsNone(fixture.poll(), (case / 'fixture.stdout').read_text())
                self.assertLess(time.monotonic(), end)
                time.sleep(.01)
            if detached:
                out, err = observer.communicate(timeout=7)
                self.assertEqual(observer.returncode, 0, (out, err, case))
                self.assertIn('TracerPid:\t0', Path('/proc/%d/status' % fixture.pid).read_text())
            (case / 'fault').touch()
            self.assertEqual(fixture.wait(timeout=5), -signal.SIGSEGV)
            out, err = observer.communicate(timeout=7)
            (case / 'observer-command.json').write_text(json.dumps(dict(command=command,
                exit_code=observer.returncode, stdout=out.decode(), stderr=err.decode(),
                source_sha256=hashlib.sha256(OBSERVER.read_bytes()).hexdigest())))
            self.assertEqual(observer.returncode, 0, (out, err, case))
            result = json.loads((case / 'capture/result.json').read_text())
            self.assertIsNone(result['error'], (result, case))
            self.assertEqual(result['remaining_traced'], [])
            events = [json.loads(l) for l in (case / 'capture/events.jsonl').read_text().splitlines()]
            creates = [e for e in events if e['event'] == 'creation']
            self.assertEqual(len(creates), 4, (creates, case))
            self.assertEqual(sum(e['same_process'] for e in creates), 3)
            self.assertEqual(sum(e['event'] == 'process-child-detached' for e in events), 1)
            self.assertTrue(all(e['child']['start_ticks'] for e in creates))
            self.assertTrue(all(e['handling_seconds_before_emit'] >= 0 for e in creates))
            self.assertEqual(result['creation_stop_seconds']['count'], len(creates))
            self.assertGreater(result['creation_stop_seconds']['total'], 0)
            self.assertTrue(all(e['clone_flags'] & 0x10000 for e in creates if e['same_process']))
            self.assertTrue(all(not e['clone_flags'] & 0x10000 for e in creates if not e['same_process']))
            self.assertTrue(all(any(f.get('bytes_match') for f in e['stack']['frames']) for e in creates))
            images = json.loads((case / 'capture/images.json').read_text())
            binary = next(v for v in images.values() if v['mapping']['path'] == str(case / 'fixture'))
            self.assertEqual(binary['sha256'], hashlib.sha256((case / 'fixture').read_bytes()).hexdigest())
            self.assertTrue(binary['text_bytes_match'])
            self.assertEqual(binary['authenticated_while'], 'before-seize')
            frames = [f for e in creates for f in e['stack']['frames']]
            marker = b'xsim-frame-context-marker'.hex()
            self.assertTrue(any(marker in f.get('context', {}).get('bytes', '') for f in frames))
            self.assertTrue(any(f.get('file_bytes_source') == 'cached' for f in frames))
            self.assertTrue(all(f['bytes_match'] for f in frames if 'bytes_match' in f))
            after = json.loads((case / 'capture/images-after.json').read_text())
            if detached:
                self.assertEqual(set(after), set(images))
                self.assertTrue(all(v['sha256_unchanged'] and v['live_text_unchanged']
                                    and v['live_head_unchanged'] for v in after.values()))
            else:
                # The faulted fixture is gone, or an unreaped zombie without mappings.
                self.assertTrue('error' in after or all(v.get('error') == 'mapping no longer present'
                                                        for v in after.values()), after)
            self.assertTrue(all(any(f['kind'] == 'frame-pointer-return' and
                                     f.get('mapping', {}).get('path') == str(case / 'fixture')
                                     for f in e['stack']['frames']) for e in creates))
            deliveries = [e['signal'] for e in events if e['event'] == 'signal-delivery']
            self.assertIn(signal.SIGRTMIN + 1, deliveries)
            self.assertIn(signal.SIGTRAP, deliveries)
            if not detached:
                self.assertIn(signal.SIGSEGV, deliveries)
                self.assertTrue(any(e['event'] == 'wait-exit' and e['signal'] == signal.SIGSEGV for e in events))
            print('qualified fixture ' + str(case), flush=True)
        finally:
            if observer and observer.poll() is None:
                observer.terminate()
                try:
                    observer.communicate(timeout=7)
                except subprocess.TimeoutExpired:
                    observer.kill()
                    observer.communicate(timeout=3)
            if fixture.poll() is None:
                fixture.kill()
                fixture.wait(timeout=3)
            output.close()
            errors.close()

    def test_signals_creation_stacks_and_fault(self):
        self.exercise(False)

    def test_signals_creation_and_bounded_detach_before_fault(self):
        self.exercise(True)

    def test_malformed_frame_bytes_refused_before_attach(self):
        base = Path(os.environ.get('XSIM_TASK_OBSERVER_TEST_ROOT', '/mnt/DATA/xsim-linux-cache'))
        output = Path(tempfile.mkdtemp(prefix='bootstrap-task-observer-refusal-', dir=base)) / 'capture'
        self.addCleanup(lambda: shutil.rmtree(output.parent))
        for spec in ('libx.dylib:0xc3d4:-0x8980', 'libx.dylib:0xc3d4:-0x8980:8192', ':*:0:16'):
            done = subprocess.run([sys.executable, '-I', '-B', str(OBSERVER), '--pid', str(os.getpid()),
                                   '--start', '0', '--duration', '1', '--image-suffix', 'x',
                                   '--frame-bytes', spec, '--output', str(output)],
                                  capture_output=True, text=True, timeout=10)
            self.assertEqual(done.returncode, 2, (spec, done.stderr))
            self.assertIn('bad --frame-bytes', done.stderr)
            self.assertFalse(output.exists())


if __name__ == '__main__':
    unittest.main()
