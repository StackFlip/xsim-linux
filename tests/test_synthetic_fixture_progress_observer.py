"""The passive sampler must preserve ordinary signals and a real fault."""
from pathlib import Path
import json
import os
import signal
import subprocess
import sys
import tempfile
import unittest


class SyntheticProgressTests(unittest.TestCase):
    def test_signals_fault_and_pipe_context(self):
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / 'capture'
            command = [sys.executable, '-B', 'tools/observe_synthetic_fixture_progress.py', '--output', str(output), '--marker', tmp, '--', sys.executable, '-c',
                       'import signal,time,os,resource;resource.setrlimit(resource.RLIMIT_CORE,(0,0));signal.signal(signal.SIGRTMIN+1,lambda *a:print("rt",flush=True));signal.signal(signal.SIGTRAP,lambda *a:print("trap",flush=True));os.kill(os.getpid(),signal.SIGRTMIN+1);os.kill(os.getpid(),signal.SIGTRAP);os.pipe();time.sleep(.3);os.kill(os.getpid(),signal.SIGSEGV)']
            ran = subprocess.run(command, capture_output=True, text=True, timeout=10)
            self.assertEqual(ran.returncode, 256-signal.SIGSEGV, ran.stderr)
            self.assertEqual((output/'stdout').read_text(), 'rt\ntrap\n')
            receipt = json.loads((output/'receipt.json').read_text())
            self.assertEqual(receipt['exit_code'], -signal.SIGSEGV)
            rows = [p for line in (output/'processes.jsonl').read_text().splitlines() for p in json.loads(line)['processes']]
            self.assertTrue(any(any(fd.get('target','').startswith('pipe:') for fd in p['fds'].values()) for p in rows))

            self.assertTrue(any(p.get('tasks') for p in rows))
            self.assertTrue(any('syscall' in t for p in rows for t in p.get('tasks', {}).values()))
