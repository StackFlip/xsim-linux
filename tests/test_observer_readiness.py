"""Exercise the real signal-note adapter's marker removal before polling."""
import copy
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'tools'))
import bootstrap_parent_signal_note as adapter
import observer_readiness as readiness

BASE = Path('/mnt/DATA/xsim-linux-cache/pacing-improvements-20261025-r1/tests')
SOURCE = ROOT/'tools/bootstrap_parent_signal_note.py'
FIXTURE = '''import os, signal, sys, time
pid = os.fork()
if not pid:
 time.sleep(30)
 os._exit(0)
print(pid, flush=True)
sys.stdin.readline()
os.kill(pid, signal.SIGTERM)
os.waitpid(pid, 0)
'''


class ObserverReadinessTests(unittest.TestCase):
    def setUp(self):
        BASE.mkdir(parents=True, exist_ok=True)
        self.temporary = tempfile.TemporaryDirectory(dir=BASE)
        self.addCleanup(self.temporary.cleanup)
        self.capture = Path(self.temporary.name)
        self.parent = subprocess.Popen([sys.executable, '-c', FIXTURE], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
        self.addCleanup(self.stop_fixture)
        self.child = int(self.parent.stdout.readline())
        def config(pid):
            raw = Path('/proc', str(pid), 'stat').read_text()
            return dict(pid=pid, start_ticks=raw[raw.rindex(')')+2:].split()[19])
        child_auth = dict(config=config(self.child), authentication={'fixture':True})
        self.record = dict(config=config(self.parent.pid), child_authentication=child_auth,
                           outcome='bounded-detach', remaining_traced_tids=[],
                           events=[dict(kind='unload-ready', child_authentication=child_auth)])
        self.driver = dict(exit_code=0, elapsed_seconds=1, source_sha256=readiness.digest(SOURCE))
        self.output = self.capture/'passive-release.json'
        self.save()

    def stop_fixture(self):
        self.parent.communicate('\n', timeout=5)

    def save(self):
        (self.capture/'observation.json').write_text(json.dumps(self.record))
        (self.capture/'driver.json').write_text(json.dumps(self.driver))

    def test_actual_adapter_removes_marker_before_passive_controller_poll(self):
        marker = self.capture/'unload-armed'
        marker.touch()
        observer = adapter.Observer.__new__(adapter.Observer)
        observer.output = self.capture
        with patch.object(adapter.startup.Observer, 'run', return_value=0):
            self.assertEqual(observer.run(), 0)
        self.assertFalse(marker.exists())
        result = readiness.passive_release(self.capture, SOURCE, self.output)
        self.assertEqual(result['mode'], 'passive-controller-release')
        self.assertIs(result['hardware_coverage'], False)
        self.assertTrue(self.output.exists())
        self.assertFalse(marker.exists())
        with self.assertRaises(FileExistsError):
            readiness.passive_release(self.capture, SOURCE, self.output)

    def test_missing_events_stale_identity_observer_errors_and_remaining_tracers_refuse(self):
        original = copy.deepcopy(self.record)
        variants = [dict(events=[]), dict(outcome='observer-error'), dict(remaining_traced_tids=[self.parent.pid])]
        variants += [{k:'failure'} for k in ('error', 'coverage_invalid', 'stop_all_error', 'detach_errors')]
        variants += [dict(config=dict(original['config'], start_ticks='0')),
                     dict(config=dict(original['config'], pid=True)),
                     dict(child_authentication=dict(config=dict(pid=self.child, start_ticks='0')))]
        for variant in variants:
            self.record = dict(original, **variant)
            self.save()
            with self.subTest(variant=variant), self.assertRaises(ValueError):
                readiness.passive_release(self.capture, SOURCE, self.output)
            self.assertFalse(self.output.exists())

    def test_driver_failure_missing_finalizer_success_and_source_mismatch_refuse(self):
        original = self.driver.copy()
        for variant in (dict(exit_code=False), dict(exit_code=1), dict(source_sha256='0'*64), dict(elapsed_seconds=True)):
            self.driver = dict(original, **variant)
            self.save()
            with self.assertRaises(ValueError):
                readiness.passive_release(self.capture, SOURCE, self.output)
        (self.capture/'driver.json').unlink()
        with self.assertRaises(FileNotFoundError):
            readiness.passive_release(self.capture, SOURCE, self.output)
        self.assertFalse(self.output.exists())

    def test_actual_task_status_with_residual_tracer_refuses(self):
        read = Path.read_text
        def status(path, *args, **kwargs):
            value = read(path, *args, **kwargs)
            if path.name == 'status':
                return value.replace('TracerPid:\t0', 'TracerPid:\t123')
            return value
        with patch.object(Path, 'read_text', status), self.assertRaisesRegex(ValueError, 'residual tracer'):
            readiness.passive_release(self.capture, SOURCE, self.output)
        self.assertFalse(self.output.exists())

    def test_marker_still_armed_refuses_passive_release(self):
        (self.capture/'unload-armed').touch()
        with self.assertRaisesRegex(ValueError, 'armed marker'):
            readiness.passive_release(self.capture, SOURCE, self.output)
