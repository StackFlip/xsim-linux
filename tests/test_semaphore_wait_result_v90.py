"""Semiconductor wait-result v90: patch hygiene, mapping behavior, producer publication.

Compiles the real patched duct-tape semaphore translation with controlled stubs
and asserts the XNU wait-result contract: 0..3 map exactly, a destroyed
semaphore is reported as a distinct terminated result (no longer aliased to an
interrupt), a timed-out wait is reported instead of masked as an error, and the
simple wrapper bails on interrupted/terminated while keeping its panic for
genuinely unknown values. Source assertions pin the converter diagnostic and
the two wait-publication fixes (thread_release and Thread::terminate).
"""
from pathlib import Path
import subprocess
import tarfile
import tempfile
import textwrap
import unittest

from tools import build_semaphore_wait_result_v90_server as builder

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


if __name__ == '__main__':
    unittest.main()
