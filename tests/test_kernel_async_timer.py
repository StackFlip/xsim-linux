"""Exercise the real timer queue, timerfd bridge and kernelAsync dispatcher."""
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

from test_timer_rearm import FILES, fixture_source

ROOT = Path(__file__).resolve().parents[1]
BASE = Path('/mnt/DATA/xsim-linux-cache/kernel-combined-20261110-r1/source/darlingserver')
PATCH = ROOT / 'native/patches/darlingserver-kernel-async-backlog.patch'


class KernelAsyncTimerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.tmp.cleanup)
        work = Path(cls.tmp.name)
        thread = work / 'src/thread.cpp'
        thread.parent.mkdir()
        thread.write_bytes((BASE / 'src/thread.cpp').read_bytes())
        if not os.environ.get('XSIM_KERNEL_ASYNC_BASELINE'):
            subprocess.run(['patch', '--batch', '--fuzz=0', '-p1', '-d', str(work),
                            '-i', str(PATCH)], check=True, capture_output=True)
        source = thread.read_text()
        pool = source[source.index('static std::queue<std::function<void()>> kernelAsyncRunnerQueue;'):
                      source.index('void DarlingServer::Thread::kernelSync(')]
        timer = fixture_source({name: (BASE / name).read_text() for name in FILES})
        timer = timer[:timer.index('static void run_case(')]
        host = (ROOT / 'tests/fixtures/kernel_async_timer_host.cpp').read_text()
        prelude, cases = host.split('/* TIMER_HARNESS */')
        stub = ('struct Thread {\n'
                '    static void kernelAsync(void (*callback)()) { callback(); }\n'
                '};')
        if timer.count(stub) != 1:
            raise AssertionError('timer fixture dispatcher seam changed')
        timer = timer.replace(stub, prelude + '\n' + pool)
        (work / 'test.cpp').write_text(timer + cases)
        cls.binary = work / 'test'
        built = subprocess.run([
            'clang++-18', '-std=c++17', '-O1', '-g', '-pthread', '-Wall', '-Wextra',
            '-Werror', '-Wno-unused-parameter', '-Wno-unused-function',
            '-Wno-unused-variable', '-Wno-sign-compare', '-fsanitize=undefined',
            str(work / 'test.cpp'), '-o', str(cls.binary)], capture_output=True, text=True)
        if built.returncode:
            raise AssertionError(built.stderr)

    def run_case(self, mode):
        result = subprocess.run([str(self.binary), mode], capture_output=True,
                                text=True, timeout=10)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        print(result.stdout, end='')

    def test_idle_timed_clients(self):
        self.run_case('idle')

    def test_timers_queued_behind_reserved_worker(self):
        self.run_case('backlog')


if __name__ == '__main__':
    unittest.main()
