"""Measure the actual idle manager's lock contention (FIFO control)."""
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
ROOT=Path(__file__).resolve().parents[1]
class StarvationTests(unittest.TestCase):
    def test_fifo_control(self):
        with tempfile.TemporaryDirectory() as tmp:
            exe=Path(tmp)/'control'
            subprocess.run(['cc','-std=c11','-O2','-pthread','-I',str(ROOT/'native'),str(ROOT/'tests/workqueue_starvation.c'),'-o',str(exe)],check=True)
            p=subprocess.run([str(exe)],capture_output=True,text=True,timeout=20)
            self.assertEqual(p.returncode,0,p.stderr)
            self.assertIn('close_ms=',p.stdout)

    def test_event_queue(self):
        with tempfile.TemporaryDirectory() as tmp:
            exe=Path(tmp)/'event'
            subprocess.run(['cc','-std=c11','-O2','-pthread','-DXSIM_WORKQUEUE_EVENT_WAIT','-I',str(ROOT/'native'),str(ROOT/'tests/workqueue_event_host.c'),'-o',str(exe)],check=True)
            p=subprocess.run([str(exe)],capture_output=True,text=True,timeout=20)
            self.assertEqual(p.returncode,0,p.stdout+p.stderr)
            self.assertIn('unannounced=0',p.stdout)

    def test_filtered_batch_and_random_producers(self):
        with tempfile.TemporaryDirectory() as tmp:
            exe=Path(tmp)/'stress'
            subprocess.run(['cc','-std=c11','-O2','-pthread','-DXSIM_WORKQUEUE_EVENT_WAIT','-I',str(ROOT/'native'),str(ROOT/'tests/workqueue_stress_host.c'),'-o',str(exe)],check=True)
            p=subprocess.run([str(exe)],capture_output=True,text=True,timeout=35)
            self.assertEqual(p.returncode,0,p.stdout+p.stderr)
            self.assertIn('unannounced=0',p.stdout)

    def test_cooperative_workqueue_dispatch(self):
        with tempfile.TemporaryDirectory() as tmp:
            exe=Path(tmp)/'workqueue_host'
            subprocess.run(['cc','-std=c11','-O2','-pthread','-I',str(ROOT/'native'),str(ROOT/'tests/workqueue_host.c'),'-o',str(exe)],check=True)
            for mode in ('b','c','i','a','k'):
                p=subprocess.run([str(exe),mode],capture_output=True,text=True,timeout=30)
                self.assertEqual(p.returncode,0,f"mode={mode}: {p.stdout}\n{p.stderr}")
                self.assertIn(f'PASS {mode}',p.stdout)
