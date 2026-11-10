"""Run the production microthread dispatcher against an overlapping host client."""
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
BASE = Path('/mnt/DATA/xsim-linux-cache/kernel-combined-20261110-r1/source/darlingserver')
PATCH = ROOT / 'native/patches/darlingserver-pending-continuation.patch'


def function(source, signature):
    start = source.index(signature)
    brace = source.index('{', start)
    while ';' in source[start:brace]:
        start = source.index(signature, start + len(signature))
        brace = source.index('{', start)
    depth, end = 1, brace + 1
    while depth:
        depth += (source[end] == '{') - (source[end] == '}')
        end += 1
    return source[start:end]


class PendingContinuationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.tmp.cleanup)
        work = Path(cls.tmp.name)
        target = work / 'src/thread.cpp'
        target.parent.mkdir()
        target.write_bytes((BASE / 'src/thread.cpp').read_bytes())
        if not os.environ.get('XSIM_PENDING_CONTINUATION_BASELINE'):
            subprocess.run(['patch', '--batch', '--fuzz=0', '-p1', '-d', str(work),
                            '-i', str(PATCH)], check=True, capture_output=True)
        source = target.read_text()
        signatures = ('void DarlingServer::Thread::setPendingCall(',
                      'void DarlingServer::Thread::makePendingCallActive(',
                      'void DarlingServer::Thread::microthreadWorker(',
                      'void DarlingServer::Thread::microthreadContinuation(',
                      'void DarlingServer::Thread::doWork(',
                      'void DarlingServer::Thread::suspend(',
                      'void DarlingServer::Thread::resume(')
        actual = '\n\n'.join(function(source, name) for name in signatures)
        waits = (BASE / 'duct-tape/src/thread.c').read_text()
        semaphore = (BASE / 'duct-tape/xnu/osfmk/kern/sync_sema.c').read_text()
        gate = '\n\n'.join((
            function(waits, 'static void thread_continuation_callback('),
            function(waits, 'wait_result_t thread_block_parameter('),
            function(semaphore, 'kern_return_t\nsemaphore_convert_wait_result(')))
        # The C functions are compiled beside the C++ dispatcher; only the
        # implicit C void-pointer conversion needs an explicit C++ cast.
        gate = gate.replace('dtape_thread_t* thread = context;',
                            'dtape_thread_t* thread = static_cast<dtape_thread_t*>(context);')
        fixture = (ROOT / 'tests/fixtures/pending_continuation_host.cpp').read_text()
        (work / 'test.cpp').write_text(fixture.replace('/* PRODUCTION */', actual)
                                     .replace('/* WAIT_GATE */', gate))
        cls.binary = work / 'test'
        built = subprocess.run(['clang++-18', '-std=c++17', '-O1', '-g', '-pthread',
                                '-Wall', '-Wextra', '-Werror', '-fsanitize=undefined',
                                '-I', str(ROOT / 'tools'), str(work / 'test.cpp'),
                                '-o', str(cls.binary)], capture_output=True, text=True)
        if built.returncode:
            raise AssertionError(built.stderr)

    def run_case(self, name):
        ran = subprocess.run([str(self.binary), name], capture_output=True,
                             text=True, timeout=10)
        self.assertEqual(ran.returncode, 0, ran.stdout + ran.stderr)
        print(ran.stdout, end='')

    def test_new_call_waits_for_real_timeout(self):
        self.run_case('timeout')

    def test_new_call_waits_for_real_signal_wake(self):
        self.run_case('signal')

    def test_new_call_waits_for_stack_preserving_repark(self):
        self.run_case('repark')

    def test_interrupt_enter_still_preempts_the_wait(self):
        self.run_case('interrupt')

    def test_ordinary_sequential_calls(self):
        self.run_case('sequential')

    def test_new_call_after_reply_before_worker_exit_is_rescheduled(self):
        self.run_case('reply-race')


if __name__ == '__main__':
    unittest.main()
