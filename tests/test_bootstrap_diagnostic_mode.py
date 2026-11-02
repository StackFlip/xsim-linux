"""Qualify the reused stage renderer and the round's lifetime settings."""
import unittest
from unittest.mock import patch
from tools import measure_bootstrap_diagnostic_mode as controller
render = controller.render
from tests import test_lsd_registration_observer as engine

class DiagnosticModeTests(unittest.TestCase):
    def test_cancellation_before_discovery_records_lsd_without_attaching(self):
        from pathlib import Path
        import tempfile
        import json
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp)
            (output/'observer-stop-request.json').write_text('{}')
            with patch.object(controller.c, "OUT", output), self.assertRaises(RuntimeError):
                controller.capture(output)
            result = json.loads((output/'dual-observer.json').read_text())
            self.assertEqual([row['role'] for row in result['errors']], ['lsd'])
            self.assertIn('before lsd discovery', result['errors'][0]['error'])
            self.assertFalse((output/'lsd.gdb').exists())

    def test_engine_passes_rt_trap_fault_and_detaches(self):
        with patch.object(engine, 'render', render):
            engine.RegistrationObserverTests().capture('fault')

    def test_periodic_samples_before_fault(self):
        from pathlib import Path
        import tempfile
        import json
        with tempfile.TemporaryDirectory(dir='/mnt/DATA/xsim-linux-cache') as saved:
            def periodic(cfg):
                cfg['sample_interval'] = .05
                return controller.render(cfg)
            source = engine.SOURCE.replace('*(volatile int*)0=1;', 'usleep(220000); *(volatile int*)0=1;')
            with patch.object(engine, 'SOURCE', source), patch.object(engine, 'render', periodic), patch.dict('os.environ', XSIM_CONTAINER_REPLY_FIXTURE_ROOT=saved):
                engine.RegistrationObserverTests().capture('fault')
            rows = [json.loads(line.split(' ', 1)[1]) for line in next(Path(saved).glob('*/gdb.stdout')).read_text().splitlines() if line.startswith('XSIM_PROFILE ')]
            self.assertGreaterEqual(len(rows), 2)

    def test_stop_request_detaches_and_preserves_later_fault(self):
        from pathlib import Path
        import tempfile, json, subprocess, time, hashlib, signal, shutil
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp)
            source = engine.SOURCE.replace('*(volatile int*)0=1;', 'usleep(500000); *(volatile int*)0=1;')
            (d/'fixture.c').write_text(source)
            subprocess.run(['cc', '-static', '-O0', '-o', str(d/'fixture'), str(d/'fixture.c')], check=True)
            (d/'stop').touch()
            cfg = dict(image=str(d/'fixture'), sha256=hashlib.sha256((d/'fixture').read_bytes()).hexdigest(), text_vm=0x400000,
                       fat_offset=0, initial=[], stages={}, release_path=str(d/'go'), stop_path=str(d/'stop'),
                       sample_interval=.1, profile_seconds=5)
            (d/'observer.gdb').write_text(controller.render(cfg))
            child = subprocess.Popen([str(d/'fixture'), str(d/'ready'), str(d/'go'), 'fault'], stdout=subprocess.PIPE)
            try:
                deadline = time.monotonic()+5
                while not (d/'ready').exists() and time.monotonic()<deadline: time.sleep(.01)
                result = subprocess.run([shutil.which('gdb'), '-q', '-nx', '-batch', '-p', str(child.pid), '-x', str(d/'observer.gdb')], capture_output=True, text=True, timeout=10)
                self.assertEqual(result.returncode, 0, result.stderr)
                row = json.loads(next(l.split(' ', 1)[1] for l in result.stdout.splitlines() if l.startswith('XSIM_REGISTRATION_RESULT ')))
                self.assertEqual(row['outcome'], 'bounded')
                self.assertIsNone(row['error'])
                self.assertEqual(len(row['traps']), 1)
                self.assertIn('detached', row['detach'])
                out, _ = child.communicate(timeout=3)
                self.assertEqual(child.returncode, -signal.SIGSEGV)
                self.assertEqual(out, b'handled=2\n')
            finally:
                if child.poll() is None: child.kill(); child.wait()

    def test_uses_received_prefix_and_twenty_minute_observer(self):
        cfg = controller.configuration(dict(pid=1, start='2'))
        self.assertEqual(cfg['observer_seconds'], 1200)
        self.assertFalse(cfg['stages']['registration_return']['finish'])
        self.assertEqual(cfg['stages']['registration_return']['static_add'], ['registration_log', 'runloop', 'listener'])
        self.assertEqual(cfg['initial'], ['registration_entry', 'registration_return'])
        self.assertEqual(cfg['stages']['registration_entry']['static_add'], ['prewarm'])
        self.assertEqual(str(controller.prior.PREFIX), '/mnt/DATA/xsim-linux-cache/bsv84p')
