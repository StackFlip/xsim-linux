"""Named-workloop thread lifecycle: parked workers and managers (host fixture).

Compiles native/workloop.c, as the adapter build does for its sync-IPC
configuration, against tests/workloop_lifecycle_fixture.c and runs it. The
fixture replaces only Mach semaphores, the kqueue engine and Darwin pthread
SPI; threads, nice values, signal masks, fork and clocks are real Linux.
"""
from pathlib import Path
import subprocess
import os
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
FLAGS = ['-O2', '-Wall', '-Wextra', '-Werror', '-fno-stack-protector', '-I', str(ROOT / 'native')]


class WorkloopLifecycleTests(unittest.TestCase):
    def test_reuse_retirement_nice_mask_fork_and_park_limit(self):
        with tempfile.TemporaryDirectory(dir=ROOT / '.cache/large') as tmp:
            tmp = Path(tmp)
            subprocess.run(['clang-19', '-std=c11', '-ffreestanding', *FLAGS, *os.environ.get('XSIM_WORKLOOP_TEST_FLAGS','').split(), '-DXSIM_SYNC_IPC_VALIDATION',
                            '-DXSIM_SYNC_IPC_BACKEND', '-c', str(ROOT / 'native/workloop.c'),
                            '-o', str(tmp / 'workloop.o')], check=True)
            subprocess.run(['clang-19', '-std=gnu11', *FLAGS, '-c', str(ROOT / 'tests/workloop_lifecycle_fixture.c'),
                            '-o', str(tmp / 'fixture.o')], check=True)
            subprocess.run(['clang-19', str(tmp / 'fixture.o'), str(tmp / 'workloop.o'), '-lpthread',
                            '-o', str(tmp / 'fixture')], check=True)
            result = subprocess.run([str(tmp / 'fixture')], capture_output=True, text=True, timeout=55)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            for line in ('persistent_note deliveries=20 worker_threads=1 managers=1 added_threads=2',
                         'signal_mask same_worker=1 next_usr1_blocked=0',
                         'transient_loops cycles=20 recreated=19 managers=1 workers=1',
                         'concurrency cross_loop_overlap=1 distinct_workers=1 same_loop_serial=1',
                         'fork_in_callback child_status=0x0 parent_next_same_worker=1',
                         'parked_threads=8', 'lifecycle_fixture_passed=1'):
                self.assertIn(line, result.stdout)


if __name__ == '__main__':
    unittest.main()
