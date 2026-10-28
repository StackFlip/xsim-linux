import json
import os
from pathlib import Path
import signal
import subprocess
import tempfile
import threading
import time
import unittest
from tools.observe_native_watchports import birth, task_sample, observe


class ObserverTests(unittest.TestCase):
    def test_real_blocked_read_and_lifetime(self):
        child = subprocess.Popen(['python3', '-c', 'import os; os.read(0, 1)'], stdin=subprocess.PIPE)
        try:
            time.sleep(.1)
            pid = Path('/proc') / str(child.pid)
            row = task_sample(pid, pid / 'task' / str(child.pid))
            self.assertEqual(row['birth'], birth(pid))
            self.assertEqual(row['syscall'].split()[0], '0')
            self.assertTrue(row['fd_target'].startswith('pipe:['))
            self.assertGreater(row['pc'], 0)
        finally:
            child.stdin.close()
            child.wait()

    def test_passive_signals_and_fault_are_unmodified(self):
        code = ('import signal,os,time; '
                'signal.signal(signal.SIGRTMIN+1, lambda *a: None); '
                'signal.signal(signal.SIGTRAP, lambda *a: None); '
                'os.kill(os.getpid(),signal.SIGRTMIN+1); '
                'os.kill(os.getpid(),signal.SIGTRAP); time.sleep(.1); '
                'os.kill(os.getpid(),signal.SIGSEGV)')
        child = subprocess.Popen(['python3', '-c', code])
        try:
            pid = Path('/proc') / str(child.pid)
            while child.poll() is None:
                try:
                    task_sample(pid, pid / 'task' / str(child.pid))
                except (OSError, ValueError):
                    pass
                time.sleep(.01)
            self.assertEqual(child.returncode, -signal.SIGSEGV)
        finally:
            child.wait()

    def test_empty_proc_finishes_without_attach(self):
        with tempfile.TemporaryDirectory() as directory:
            stop = threading.Event()
            stop.set()
            output = Path(directory) / 'out'
            observe(output, stop, proc=Path(directory))
            self.assertEqual(output.read_text(), '')
