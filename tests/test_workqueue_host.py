from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]

class WorkqueueHostTests(unittest.TestCase):
    def test_real_backend_scheduling(self):
        with tempfile.TemporaryDirectory() as tmp:
            exe = str(Path(tmp) / 'workqueue')
            subprocess.run(['cc', '-std=c11', '-O2', '-pthread', '-I', str(ROOT / 'native'),
                            '-DXSIM_WORKQUEUE_LOCAL_EVENT_LOCK', str(ROOT / 'tests/workqueue_host.c'), '-o', exe], check=True,
                           capture_output=True, text=True)
            for case in ('blocked', 'constrained', 'idle', 'pool', 'wakeups', 'fork', 'aborts'):
                with self.subTest(case=case):
                    subprocess.run([exe, case], check=True, timeout=30)
