"""Semiconductor wait-result v90: patch hygiene, mapping behavior, producer publication.

Compiles the real patched duct-tape semaphore translation with controlled stubs
and asserts the XNU wait-result contract: 0..3 map exactly, a destroyed
semaphore is reported as a distinct terminated result (no longer aliased to an
interrupt), a timed-out wait is reported instead of masked as an error, and the
simple wrapper bails on interrupted/terminated while keeping its panic for
genuinely unknown values. Source assertions pin the converter diagnostic and
the two wait-publication fixes (thread_release and Thread::terminate).

The SupervisedControlTests cover the runner's supervised diagnostic-server
launch offline with a synthetic host process (rule 10 signal shape), both
console streams, PID/start/exe identity, signal-exit decoding and the refusal
of ambiguous pre-existing or identity-mismatched servers.
"""
from contextlib import contextmanager
from pathlib import Path
import json
import shutil
import subprocess
import tarfile
import tempfile
import textwrap
import unittest
from unittest.mock import patch

from tools import build_semaphore_wait_result_v90_server as builder
from tools import run_semaphore_wait_result_v90 as runner

ROOT = Path(__file__).resolve().parents[1]


PATCHED_FILES = ['duct-tape/include/darlingserver/duct-tape.h',
                 'duct-tape/include/darlingserver/duct-tape/types.h',
                 'duct-tape/src/semaphore.c',
                 'duct-tape/src/thread.c',
                 'duct-tape/xnu/osfmk/kern/sync_sema.c',
                 'src/thread.cpp']


def patched_sources(names):
    """Extract the v89 sources the patch touches and apply the committed v90 patch."""
    work = Path(tempfile.mkdtemp(dir=ROOT / '.cache/large', prefix='v90-test-'))
    (work / 'src').mkdir()
    with tarfile.open(builder.BASE / 'server-source.tar.gz') as archive:
        for name in PATCHED_FILES:
            destination = work / 'src' / name
            destination.parent.mkdir(parents=True, exist_ok=True)
            destination.write_text(archive.extractfile('source/darlingserver/' + name).read().decode())
    subprocess.run(['patch', '--batch', '--fuzz=0', '--no-backup-if-mismatch', '-p1', '-d',
                    str(work / 'src'), '-i',
                    str(ROOT / 'native/patches/darlingserver-semaphore-wait-result-v90.patch')],
                   check=True, capture_output=True)
    # The stub tree reuses the patched header so the harness compiles the real
    # enum (including the new terminated/timed_out values).
    types_dir = work / 'stub' / 'darlingserver' / 'duct-tape'
    types_dir.mkdir(parents=True, exist_ok=True)
    types_dir.joinpath('types.h').write_text((work / 'src' / 'duct-tape/include/darlingserver/duct-tape/types.h').read_text())
    return work, {name: (work / 'src' / name).read_text() for name in names}


class SemaphoreWaitResultV90Tests(unittest.TestCase):
    def test_builder_pins_are_intact(self):
        self.assertEqual(builder.sha(builder.BASE / 'snapshot.json'), builder.BASE_PIN)
        self.assertEqual(builder.sha(builder.BASE / 'server-source.tar.gz'), builder.ARCHIVE_PIN)

    def test_diagnostic_patch_is_strict_subset_of_v90(self):
        diagnostic = ROOT / 'native/patches/darlingserver-semaphore-panic-diagnostic-v90-r1.patch'
        v90 = (ROOT / 'native/patches/darlingserver-semaphore-wait-result-v90.patch').read_text()
        added = [line[1:] for line in diagnostic.read_text().splitlines()
                 if line.startswith('+') and not line.startswith('+++')]
        self.assertTrue(added)
        missing = [line for line in added if line not in v90]
        self.assertEqual(missing, [])

    def test_patched_down_mapping_matches_xnu_contract(self):
        work, _ = patched_sources(['duct-tape/src/semaphore.c'])
        stub = work / 'stub'
        (stub / 'mach').mkdir(parents=True)
        (stub / 'kern').mkdir(parents=True)
        (stub / 'mach' / 'semaphore.h').write_text(textwrap.dedent('''
            #ifndef STUB_MACH_SEMAPHORE_H
            #define STUB_MACH_SEMAPHORE_H
            #include <stdint.h>
            typedef int kern_return_t;
            #define KERN_SUCCESS 0
            #define KERN_ABORTED 14
            #define KERN_TERMINATED 37
            #define KERN_OPERATION_TIMED_OUT 49
            #define KERN_INVALID_ARGUMENT 4
            #define KERN_INVALID_TASK 5
            struct semaphore; typedef struct semaphore *semaphore_t;
            struct task; typedef struct task *task_t;
            #endif
        '''))
        (stub / 'mach' / 'task.h').write_text('#ifndef STUB_MACH_TASK_H\n#define STUB_MACH_TASK_H\n#include "mach/semaphore.h"\n#endif\n')
        (stub / 'kern' / 'task.h').write_text(textwrap.dedent('''
            #ifndef STUB_KERN_TASK_H
            #define STUB_KERN_TASK_H
            #include <stdint.h>
            #include "mach/semaphore.h"
            #define TASK_NULL ((task_t)0)
            void task_lock(task_t);
            void task_unlock(task_t);
            #endif
        '''))
        (stub / 'darlingserver' / 'duct-tape' / 'semaphore.h').write_text(textwrap.dedent('''
            #include <darlingserver/duct-tape/types.h>
        '''))
        (stub / 'darlingserver' / 'duct-tape' / 'task.h').write_text(textwrap.dedent('''
            #include <stdint.h>
            typedef struct { int active; } xnu_task_dummy_t;
        '''))
        harness = work / 'harness.c'
        harness.write_text(textwrap.dedent('''
            #include <stdio.h>
            #include <stdlib.h>
            #include <stdint.h>
            #include "stub/mach/semaphore.h"
            #include "stub/kern/task.h"

            /* Controlled stubs: the wait result is injected per call. */
            static kern_return_t injected_wait;
            static int panic_calls;
            struct task { int active; };
            struct dtape_task { int active; struct task xnu_task; };
            struct dtape_semaphore { struct dtape_task *owning_task; semaphore_t xnu_semaphore; };
            kern_return_t semaphore_wait(semaphore_t s) { (void)s; return injected_wait; }
            kern_return_t semaphore_create(task_t t, semaphore_t *s, int p, int v) { (void)t;(void)p;(void)v; *s = (semaphore_t)1; return KERN_SUCCESS; }
            kern_return_t semaphore_destroy(task_t t, semaphore_t s) { (void)t; (void)s; return KERN_SUCCESS; }
            kern_return_t semaphore_signal(semaphore_t s) { (void)s; return KERN_SUCCESS; }
            void task_lock(task_t t) { (void)t; }
            void task_unlock(task_t t) { (void)t; }
            void panic(const char *format, ...) { (void)format; panic_calls++; __builtin_unreachable(); }
            void dtape_task_retain(struct dtape_task *t) { (void)t; }
            void dtape_task_release(struct dtape_task *t) { (void)t; }

            #include "src/duct-tape/src/semaphore.c"

            int main(void) {
                struct dtape_task task = {1, {1}};
                struct dtape_semaphore semaphore = {&task, (semaphore_t)1};
                kern_return_t cases[] = {KERN_SUCCESS, KERN_ABORTED, KERN_TERMINATED, KERN_OPERATION_TIMED_OUT, 6 /* unknown */};
                const char *names[] = {"ok", "interrupted", "terminated", "timed_out", "error"};
                for (unsigned i = 0; i < sizeof(cases) / sizeof(cases[0]); ++i) {
                    injected_wait = cases[i];
                    dtape_semaphore_wait_result_t result = dtape_semaphore_down(&semaphore);
                    printf("%s=%d\\n", names[i], (int)result);
                }
                /* down_simple: ok -> true; interrupted and terminated -> false without panic;
                 * timed_out -> panic (no internal waiter arms a deadline). */
                int before = panic_calls;
                injected_wait = KERN_SUCCESS;      printf("simple_ok=%d\\n", dtape_semaphore_down_simple(&semaphore));
                injected_wait = KERN_ABORTED;      printf("simple_interrupted=%d\\n", dtape_semaphore_down_simple(&semaphore));
                injected_wait = KERN_TERMINATED;   printf("simple_terminated=%d\\n", dtape_semaphore_down_simple(&semaphore));
                printf("simple_panics=%d\\n", panic_calls - before);
                return 0;
            }
        '''))
        binary = work / 'harness'
        subprocess.run(['clang', '-std=c11', '-Wall', '-Wextra', '-Wno-unused-parameter',
                        '-I', str(work), '-I', str(work / 'stub'),
                        str(harness), '-o', str(binary)], check=True, capture_output=True)
        output = subprocess.run([str(binary)], check=True, capture_output=True, text=True).stdout
        expected = {
            'ok=0': 'KERN_SUCCESS maps to ok',
            'interrupted=1': 'KERN_ABORTED maps to interrupted',
            'terminated=2': 'KERN_TERMINATED is its own distinct result',
            'timed_out=3': 'KERN_OPERATION_TIMED_OUT is reported, not masked',
            'error=-1': 'unknown values stay errors',
            'simple_ok=1': 'simple ok returns true',
            'simple_interrupted=0': 'interrupted bails without panic',
            'simple_terminated=0': 'destroyed-under-waiter bails without panic',
            'simple_panics=0': 'no panic from the non-timeout cases',
        }
        for marker, meaning in expected.items():
            self.assertIn(marker, output, meaning + ' -- output: ' + output.replace('\n', ' '))

    def test_converter_names_out_of_range_values_before_its_panic(self):
        _, sources = patched_sources(['duct-tape/xnu/osfmk/kern/sync_sema.c'])
        text = sources['duct-tape/xnu/osfmk/kern/sync_sema.c']
        for site in ('"continuation"', '"signal-semaphore-died"', '"blocking-handoff"'):
            self.assertIn(site, text, 'conversion site tag missing: ' + site)
        self.assertIn('XSIM_SEMAPHORE_WAIT_RESULT_V90 raw=%d site=%s semaphore=%p', text)
        default = text[text.index('default:'):]
        log_first = default.index('dtape_log_error') < default.index('panic("semaphore_block')
        self.assertTrue(log_first, 'the diagnostic must log before the panic')

    def test_release_and_terminate_publish_interrupted_for_parked_waiters(self):
        _, sources = patched_sources(['duct-tape/src/thread.c', 'src/thread.cpp'])
        thread_c = sources['duct-tape/src/thread.c']
        release = thread_c[thread_c.index('void thread_release'):thread_c.index('void thread_wait')]
        self.assertIn('xthread->state & TH_WAIT', release)
        self.assertIn('THREAD_INTERRUPTED', release)
        self.assertIn('clear_wait_internal', release)
        self.assertIn('dtape_thread_abort_wait', thread_c)
        abort = thread_c[thread_c.index('void dtape_thread_abort_wait'):]
        self.assertIn('state & TH_WAIT', abort)
        thread_cpp = sources['src/thread.cpp']
        terminate = thread_cpp[thread_cpp.index('void DarlingServer::Thread::terminate'):
                               thread_cpp.index('std::shared_ptr<DarlingServer::Thread> DarlingServer::Thread::currentThread')]
        self.assertIn('dtape_thread_abort_wait', terminate)
        self.assertIn('resume()', terminate)


SYNTHETIC_SUPERVISED_FIXTURE = '''
#include <fcntl.h>
#include <signal.h>
#include <stdio.h>
#include <sys/prctl.h>
#include <sys/resource.h>
#include <unistd.h>
static volatile sig_atomic_t handled = 0;
static void handler(int s) { (void)s; handled++; }
int main(int argc, char **argv) {
    struct rlimit core_limit = {0, 0};
    setrlimit(RLIMIT_CORE, &core_limit);
    prctl(PR_SET_PTRACER, PR_SET_PTRACER_ANY);
    signal(SIGRTMIN + 1, handler);
    signal(SIGTRAP, handler);
    /* readiness byte: the wrapper's fd-4 protocol kept in a file */
    int fd = open(argv[1], O_WRONLY | O_CREAT | O_TRUNC, 0644);
    if (fd < 0 || write(fd, ".", 1) != 1) return 2;
    close(fd);
    /* the run's ordinary signals: SIGRTMIN+1, then a breakpoint trap */
    raise(SIGRTMIN + 1);
    __asm__ volatile("int3");
    printf("duct-tape panic: synthetic handled=%d\\n", (int)handled);
    fflush(stdout);
    fprintf(stderr, "XSIM_SEMAPHORE_WAIT_RESULT_V90 synthetic stderr\\n");
    fflush(stderr);
    /* the probe arms the fault, as the live control provokes the server */
    while (access(argv[2], F_OK)) usleep(1000);
    *(volatile int *)0 = 1;
    return 0;
}
'''


class SupervisedControlTests(unittest.TestCase):
    """Offline supervision of the diagnostic server launch.

    A synthetic host process raises the run's ordinary signals (SIGRTMIN+1, a
    breakpoint trap) and then faults. The supervisor must own its launch,
    capture stdout and stderr separately, record its /proc PID/start/exe
    identity, and join his signal exit with the probe's own ending, while
    ambiguous pre-existing servers and identity mismatches are refused before
    any measurement.
    """

    @classmethod
    def setUpClass(cls):
        cls.root = Path(tempfile.mkdtemp(dir=ROOT / '.cache/large', prefix='v90-supervised-'))
        source = cls.root / 'fixture.c'
        source.write_text(textwrap.dedent(SYNTHETIC_SUPERVISED_FIXTURE))
        cls.fixture = cls.root / 'darlingserver'
        subprocess.run(['clang', '-Wall', '-Wextra', '-Wno-unused-parameter',
                        str(source), '-o', str(cls.fixture)], check=True, capture_output=True)
        cls.expected_sha = builder.sha(cls.fixture)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.root, ignore_errors=True)

    def attempt(self, name):
        return self.root / (name + '-evidence') / ('diagnostic-supervised-' + name)

    def fixture_census_command(self):
        # The unique executable path bounds the offline supervisor's domain,
        # just as the owned container bounds the production census. Keep real
        # ps rows so pre-existing fixture servers still reach the refusal.
        return ['python3', '-c', textwrap.dedent('''
            import subprocess
            import sys

            census = subprocess.run(['ps', '-eo', 'pid=,stat=,args='],
                                    check=True, capture_output=True, text=True)
            for line in census.stdout.splitlines():
                fields = line.split(None, 2)
                if len(fields) == 3 and fields[2].split(None, 1)[0] == sys.argv[1]:
                    print(line)
        '''), str(self.fixture)]

    @contextmanager
    def running_fixture(self, executable, name):
        ready, go = self.root / (name + '-ready.marker'), self.root / (name + '-go')
        proc = subprocess.Popen([str(executable), str(ready), str(go)],
                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            self.assertTrue(runner._wait_ready(ready, proc, 30.))
            yield proc
        finally:
            if proc.poll() is None:
                proc.terminate()
            proc.wait(timeout=15.)

    def supervised(self, name, **kwargs):
        ready, go = self.root / (name + '-ready.marker'), self.root / (name + '-go')
        self.root.joinpath(name + '-dserver.log').write_text(
            'ordinary kmsg debug line\n'
            '(dtape, Error) XSIM_SEMAPHORE_WAIT_RESULT_V90 raw=9 site=test semaphore=0x1\n')
        arguments = dict(
            ps_command=self.fixture_census_command(),
            launch_command=[str(self.fixture), str(ready), str(go)],
            launch_match=str(self.fixture),
            identity_command=['python3', '-c', runner.PROC_IDENTITY],
            stop_command=['kill'],
            probe_command=['sh', '-c', 'touch ' + str(go)
                           + '; printf "semaphore_timedwait failed (internally): -111\\n"'],
            dserver_log=self.root / (name + '-dserver.log'),
            ready_marker=ready, ready_timeout=30., exit_grace=15.,
            expected_exe_sha256=self.expected_sha)
        arguments.update(kwargs)
        with patch.object(runner, 'EVIDENCE', self.root / (name + '-evidence')), \
             patch.object(runner, 'installed', lambda output, label, receipt: None):
            verdict = runner.supervised_control(name, **arguments)
        return verdict

    def test_decode_wait_code_and_census_selection(self):
        self.assertEqual(runner.decode_wait_code(-11),
                         dict(raw=-11, kind='signal', signal='SIGSEGV', exit_code=None))
        self.assertEqual(runner.decode_wait_code(134),
                         dict(raw=134, kind='signal', signal='SIGABRT', exit_code=None))
        self.assertEqual(runner.decode_wait_code(0), dict(raw=0, kind='exit', signal=None, exit_code=0))
        self.assertEqual(runner.decode_wait_code(None)['kind'], 'alive')
        self.assertEqual(runner.decode_wait_code(255)['kind'], 'exit')
        ps = ('  20 ZN   [darlingserver] <defunct>\n'
              ' 944 SNl darlingserver /mnt/DATA/xsim-linux-cache/nswr90p 0 0 4 1\n'
              ' 945 SNl darlingserver /mnt/other-prefix 0 0 4 1\n'
              ' 946 SN  sleep infinity\n')
        self.assertEqual(len(runner._live_server_lines(ps)), 2)
        self.assertEqual(len(runner._live_server_lines(ps, '/mnt/DATA/xsim-linux-cache/nswr90p')), 1)
        with self.assertRaisesRegex(ValueError, 'ambiguous pre-existing'):
            runner.refuse_existing_servers(ps)
        runner.refuse_existing_servers('  20 ZN   [darlingserver] <defunct>\n')
        self.assertEqual(runner._find_launched_pid(ps, 'sleep infinity'), [946])
        self.assertEqual(runner._find_launched_pid(ps, 'never-matches'), [])

    def test_supervised_round_joins_console_streams_identity_and_signal_exit(self):
        name = 'synthetic-full'
        verdict = self.supervised(name)
        attempt = self.attempt(name)
        self.assertEqual(verdict['probe_exit'], 0)
        self.assertTrue(verdict['probe_reported_negative_111'])
        self.assertEqual(verdict['probe_missing_markers'], [])
        self.assertEqual(verdict['server']['wait'],
                         dict(raw=-11, kind='signal', signal='SIGSEGV', exit_code=None))
        identity = verdict['server']['identity']
        self.assertEqual(identity['exe_sha256'], self.expected_sha)
        self.assertIsInstance(identity['starttime'], int)
        self.assertIn(str(self.fixture), ' '.join(identity['argv']))
        self.assertFalse(verdict['server']['stopped_by_controller'])
        self.assertTrue(any('duct-tape panic: synthetic handled=2' in line
                            for line in verdict['console_stdout_panic_lines']),
                        verdict['console_stdout_panic_lines'])
        self.assertTrue(any('XSIM_SEMAPHORE_WAIT_RESULT_V90' in line and 'stderr' in line
                            for line in verdict['console_stderr_panic_lines']),
                        verdict['console_stderr_panic_lines'])
        self.assertTrue(any('XSIM_SEMAPHORE_WAIT_RESULT_V90' in line
                            for line in verdict['dserver']['marker_lines']))
        readiness = json.loads((attempt / 'server-readiness.json').read_text())
        self.assertTrue(readiness['ready'])
        self.assertEqual(readiness['marker_bytes_hex'], b'.'.hex())
        self.assertTrue((attempt / 'verdict.json').exists())
        self.assertFalse((attempt / 'server-stop.json').exists())
        launch_wait = json.loads((attempt / 'launch-wait.json').read_text())
        self.assertEqual(launch_wait['wait']['signal'], 'SIGSEGV')
        self.assertFalse(launch_wait['stopped_by_controller'])
        console_stdout = (attempt / 'server-console.stdout').read_text()
        console_stderr = (attempt / 'server-console.stderr').read_text()
        self.assertIn('duct-tape panic: synthetic handled=2', console_stdout)
        self.assertNotIn('XSIM_SEMAPHORE_WAIT_RESULT_V90 synthetic stderr', console_stdout)
        self.assertIn('XSIM_SEMAPHORE_WAIT_RESULT_V90 synthetic stderr', console_stderr)
        self.assertNotIn('duct-tape panic', console_stderr)

    def test_fixture_census_isolates_unrelated_server_but_refuses_measured_server(self):
        unrelated = self.root / 'unrelated' / 'darlingserver'
        unrelated.parent.mkdir()
        shutil.copy2(self.fixture, unrelated)
        with self.running_fixture(unrelated, 'unrelated') as outside:
            host = subprocess.run(['ps', '-eo', 'pid=,stat=,args='],
                                  check=True, capture_output=True, text=True)
            self.assertIn(outside.pid, runner._find_launched_pid(host.stdout, str(unrelated)))
            measured = subprocess.run(self.fixture_census_command(),
                                      check=True, capture_output=True, text=True)
            self.assertNotIn(outside.pid,
                             runner._find_launched_pid(measured.stdout, str(unrelated)))
            verdict = self.supervised('unrelated-host-server')
            self.assertEqual(verdict['server']['wait']['signal'], 'SIGSEGV')
            with self.running_fixture(self.fixture, 'measured') as inside:
                measured = subprocess.run(self.fixture_census_command(),
                                          check=True, capture_output=True, text=True)
                self.assertIn(inside.pid,
                              runner._find_launched_pid(measured.stdout, str(self.fixture)))
                with self.assertRaisesRegex(ValueError, 'ambiguous pre-existing'):
                    self.supervised('measured-preexisting')
                self.assertFalse((self.attempt('measured-preexisting') /
                                  'server-console.stdout').exists())

    def test_supervised_control_refuses_ambiguous_preexisting_server(self):
        name = 'preexisting'
        real_record = runner.record

        def census_with_live_server(output, label, command, timeout=180):
            if label == 'server-census-before':
                result = subprocess.CompletedProcess(command, 0)
                result.stdout = (b'  944 SNl darlingserver '
                                 b'/mnt/DATA/xsim-linux-cache/nswr90p 0 0 4 1\n')
                result.stderr = b''
                return result
            return real_record(output, label, command, timeout)

        with patch.object(runner, 'EVIDENCE', self.root / (name + '-evidence')), \
             patch.object(runner, 'installed', lambda output, label, receipt: None), \
             patch.object(runner, 'record', side_effect=census_with_live_server):
            with self.assertRaisesRegex(ValueError, 'ambiguous pre-existing'):
                runner.supervised_control(name)
        attempt = self.attempt(name)
        # The refusal happened before the launch: no console streams were ever
        # opened and no post-launch census receipt exists.
        self.assertFalse((attempt / 'server-console.stdout').exists())
        self.assertFalse((attempt / 'server-console.stderr').exists())
        self.assertFalse((attempt / 'server-processes-launched.json').exists())
        self.assertFalse((attempt / 'launch-wait.json').exists())

    def test_supervised_control_refuses_identity_mismatch_and_stops_launch(self):
        name = 'mismatch'
        ready, go = self.root / (name + '-ready.marker'), self.root / (name + '-go')
        with patch.object(runner, 'EVIDENCE', self.root / (name + '-evidence')), \
             patch.object(runner, 'installed', lambda output, label, receipt: None):
            with self.assertRaisesRegex(ValueError, 'differs from the pinned server'):
                runner.supervised_control(
                    name,
                    ps_command=self.fixture_census_command(),
                    launch_command=[str(self.fixture), str(ready), str(go)],
                    launch_match=str(self.fixture),
                    identity_command=['python3', '-c', runner.PROC_IDENTITY],
                    stop_command=['kill'],
                    ready_marker=ready, ready_timeout=30.,
                    expected_exe_sha256='0' * 64)
        attempt = self.attempt(name)
        stop = json.loads((attempt / 'server-stop.json').read_text())
        self.assertEqual(stop['exit_code'], 0)
        self.assertTrue((attempt / 'server-identity.stdout').exists())
        self.assertFalse((attempt / 'verdict.json').exists())
        # The refused launch's own wait status is still recorded.
        launch_wait = json.loads((attempt / 'launch-wait.json').read_text())
        self.assertEqual(launch_wait['wait']['signal'], 'SIGTERM')
        self.assertTrue(launch_wait['stopped_by_controller'])


if __name__ == '__main__':
    unittest.main()
