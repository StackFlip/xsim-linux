"""Exercise the production queue/bridge with real timerfds and host threads."""
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
BASE = Path('/mnt/DATA/xsim-linux-cache/kernel-sigterm-dirty-control-20261110-r1/source')
PATCH = ROOT / 'native/patches/darlingserver-timer-rearm.patch'
FILES = ('duct-tape/src/timer.c', 'duct-tape/xnu/osfmk/kern/timer_call.c',
         'duct-tape/xnu/osfmk/kern/timer_queue.h', 'src/server.cpp')


def function(source, signature):
    start = source.index(signature)
    brace = source.index('{', start)
    depth, end = 1, brace + 1
    while depth:
        depth += (source[end] == '{') - (source[end] == '}')
        end += 1
    return source[start:end]


def fixture_source(sources):
    timer, calls, header, server = (sources[name] for name in FILES)
    macros = calls[calls.index('#define timer_queue_lock_spin'):calls.index('/*\n * The longterm timer')]
    declarations = header[header.index('/* Request an expiration'):header.index('/* Return a pointer')]
    declarations = declarations[:declarations.index('extern uint64_t')] + declarations[declarations.index('/* Cancel an associated'):]
    if 'extern void timer_queue_rearm_locked' in header:
        start = header.index('#ifdef __DARLING__\n/* Publish')
        declarations += header[start:header.index('#endif', start) + len('#endif')]
    # Keep the production publication, entry locking, cancellation and expiry code.
    queue_code = calls[calls.index('static mpqueue_head_t*\nmpqueue_for_timer_call'):calls.index('uint64_t\ntimer_call_past_deadline')]
    enter = function(calls, 'static boolean_t\ntimer_call_enter_internal(')
    cancel = function(calls, 'boolean_t\ntimer_call_cancel(')
    expire = function(calls, 'uint64_t\ntimer_queue_expire_with_options(')
    expire += '\n' + function(calls, 'uint64_t\ntimer_queue_expire(')
    bridge = timer[timer.index('void dtape_timer_fired'):timer.index('mpqueue_head_t* timer_queue_cpu')]
    hook = function(server, 'static void dtape_hook_timer_arm(')
    consume = server[server.index('std::unique_lock lock(_timerLock);'):server.index('Thread::kernelAsync(dtape_timer_fired);') + len('Thread::kernelAsync(dtape_timer_fired);')]
    fixture = (ROOT / 'tests/fixtures/timer_rearm_host.cpp').read_text()
    return (fixture.replace('/* DECLARATIONS */', declarations)
            .replace('/* QUEUE_MACROS */', macros)
            .replace('/* QUEUE_CODE */', queue_code + '\n' + enter + '\n' + cancel + '\n' + expire)
            .replace('/* BRIDGE */', bridge)
            .replace('/* ARM_HOOK */', hook)
            .replace('/* CONSUME */', consume))


class TimerRearmTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.tmp.cleanup)
        work = Path(cls.tmp.name)
        for name in FILES:
            dest = work / 'darlingserver' / name
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(BASE / 'darlingserver' / name, dest)
        if not os.environ.get('XSIM_TIMER_BASELINE'):
            subprocess.run(['patch', '--batch', '--forward', '--fuzz=0', '-p1', '-d', str(work), '-i', str(PATCH)],
                           check=True, capture_output=True, text=True)
        sources = {name: (work / 'darlingserver' / name).read_text() for name in FILES}
        source = work / 'timer.cpp'
        source.write_text(fixture_source(sources))
        cls.exe = work / 'timer'
        result = subprocess.run(['clang++-18', '-std=gnu++17', '-g', '-Wall', '-Wextra', '-Werror',
                                 '-Wno-unused-parameter', '-Wno-unused-function', '-Wno-unused-variable',
                                 '-Wno-sign-compare', '-fsanitize=undefined', '-pthread',
                                 str(source), '-o', str(cls.exe)], capture_output=True, text=True)
        if result.returncode:
            raise AssertionError(result.stderr)

    def run_case(self, name):
        result = subprocess.run([str(self.exe), name], capture_output=True, text=True, timeout=20)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        print(result.stdout, end='')

    def test_earlier_timer_under_contention(self):
        self.run_case('contention')

    def test_expiry_cannot_overwrite_new_earlier_deadline(self):
        self.run_case('stale-expiry')

    def test_empty_expiry_cannot_disarm_new_timer(self):
        self.run_case('stale-disarm')

    def test_arm_waits_for_queue_publication(self):
        self.run_case('publication')

    def test_cancel_rearm_and_empty_queue_disarm(self):
        self.run_case('cancel')

    def test_expired_deadline_cache_is_invalidated(self):
        self.run_case('consumed')

    def test_callback_can_rearm_itself_and_cancel_another_timer(self):
        self.run_case('callback')

    def test_old_readiness_after_rearm_preserves_new_deadline(self):
        self.run_case('spurious')


if __name__ == '__main__':
    unittest.main()
