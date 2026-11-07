"""Compile the real blocker and callback; replay unrelated scheduler resumes."""
from pathlib import Path
import os
import shutil
import subprocess
import tempfile
import unittest

from tests.test_semaphore_wait_result_v90 import patched_sources

ROOT = Path(__file__).resolve().parents[1]


def function(text, signature):
    start = text.index(signature)
    brace = text.index('{', start)
    depth = 1
    end = brace + 1
    while depth:
        depth += (text[end] == '{') - (text[end] == '}')
        end += 1
    return text[start:end]


class WaitGateTests(unittest.TestCase):
    def test_unrelated_resume_requires_real_wait_completion(self):
        self.check_wait_gate(False)

    def test_scheduler_entry_preserves_registered_wait(self):
        self.check_wait_gate(True)

    def check_wait_gate(self, scheduler_entry):
        work, sources = patched_sources(['duct-tape/src/thread.c'])
        self.addCleanup(shutil.rmtree, work)
        old = sources['duct-tape/src/thread.c']
        # Apply the cumulative v91 patch to the same pristine six-file input.
        subprocess.run(['patch', '-R', '--batch', '--fuzz=0', '-p1', '-d', str(work / 'src'),
                        '-i', str(ROOT / 'native/patches/darlingserver-semaphore-wait-result-v90.patch')],
                       check=True, capture_output=True)
        subprocess.run(['patch', '--batch', '--fuzz=0', '-p1', '-d', str(work / 'src'),
                        '-i', str(ROOT / 'native/patches/darlingserver-semaphore-wait-gate-v91.patch')],
                       check=True, capture_output=True)
        new = (work / 'src/duct-tape/src/thread.c').read_text()
        labels = ('v90', 'v91')
        if scheduler_entry:
            old = new
            subprocess.run(['patch', '-R', '--batch', '--fuzz=0', '-p1', '-d', str(work / 'src'),
                            '-i', str(ROOT / 'native/patches/darlingserver-semaphore-wait-gate-v91.patch')],
                           check=True, capture_output=True)
            subprocess.run(['patch', '--batch', '--fuzz=0', '-p1', '-d', str(work / 'src'),
                            '-i', str(ROOT / 'native/patches/darlingserver-semaphore-entry-wait-v92.patch')],
                           check=True, capture_output=True)
            new = (work / 'src/duct-tape/src/thread.c').read_text()
            labels = ('v91', 'v92')
        env_key = 'XSIM_V92_THREAD_SOURCE' if scheduler_entry else 'XSIM_V91_THREAD_SOURCE'
        if source_path := os.environ.get(env_key):
            actual = Path(source_path).read_text()
            self.assertEqual(new, actual, 'built server differs from qualified v91 source')
            new = actual
        harness = r'''
#include <stdbool.h>
#include <stddef.h>
#include <stdlib.h>
#include <setjmp.h>
typedef int wait_result_t;
typedef void (*thread_continue_t)(void*, wait_result_t);
#define kThreadWaitNone 0
#define TH_WAIT 1
#define TH_RUN 2
#define TH_UNINT 4
#define TH_WAIT_REPORT 8
#define THREAD_WAITING -1
#define TRUE true
#define FALSE false
typedef struct { int held; } lock_t;
struct xthread { int block_hint, state, wait_result, wait_timer_is_set, wait_timer_active, wait_timer;
 thread_continue_t continuation; void* parameter; };
typedef struct xthread* thread_t;
typedef struct { struct xthread xnu_thread; lock_t wait_publication_lock; void* context; } dtape_thread_t;
static dtape_thread_t self;
static int locked, resumes, wake_after, final_result, callback_result, callback_count;
static jmp_buf done;
static void check(int b) { if (!b) exit(90); }
static void thread_lock(thread_t t) { (void)t; check(!locked); locked=1; }
static void thread_unlock(thread_t t) { (void)t; check(locked); locked=0; }
static void libsimple_lock_lock(lock_t* l) { check(!l->held); l->held=1; }
static void libsimple_lock_unlock(lock_t* l) { check(l->held); l->held=0; }
static bool timer_call_cancel(int* t) { (void)t; return true; }
static dtape_thread_t* dtape_thread_for_xnu_thread(thread_t t) { (void)t; return &self; }
static void resume(void* p) { (void)p; }
static dtape_thread_t* current(void) { return &self; }
static void suspend_thread(void*, void(*)(void*), void*, lock_t*);
static struct { dtape_thread_t* (*current_thread)(void); void (*thread_suspend)(void*,void(*)(void*),void*,lock_t*); void (*thread_resume)(void*); } hooks = {current, suspend_thread, resume}, *dtape_hooks=&hooks;
static void thread_terminate_self(void) { exit(91); }
wait_result_t thread_block_parameter(thread_continue_t, void*);
'''
        trailer = r'''
static void suspend_thread(void* p, void(*cb)(void*), void* a, lock_t* l) {
 (void)p; (void)cb; (void)a; check(!locked && l->held);
 libsimple_lock_unlock(l); /* scheduler publishes the park before unlocking */
 resumes++;
 if (resumes == wake_after) {
  thread_lock(&self.xnu_thread); thread_unblock(&self.xnu_thread, final_result); thread_unlock(&self.xnu_thread);
 } else { check(self.xnu_thread.wait_result == THREAD_WAITING); }
 check(resumes <= wake_after); /* no spin after the actual wake */
}
static void continuation(void* p, wait_result_t r) {
 check(p == &self); callback_result=r; callback_count++; longjmp(done,1);
}
static void setup(int result, int count) {
 self=(dtape_thread_t){.xnu_thread={.state=TH_WAIT,.wait_result=THREAD_WAITING,.wait_timer_is_set=1,.wait_timer_active=1}};
 locked=resumes=callback_count=0; final_result=result; wake_after=count;
}
int main(int argc, char** argv) {
 int mode=argc>1 ? atoi(argv[1]) : 0;
 for(int result=0; result<=3; result++) {
  for(int count=1; count<=4; count++) {
   setup(result,count);
   if (!mode) {
   int r=thread_block_parameter(NULL,NULL);
   if(r!=result || resumes!=count) return 1;
   check(!self.xnu_thread.wait_timer_is_set && !self.xnu_thread.wait_timer_active);
   } else {
   setup(result,count);
   self.xnu_thread.continuation=continuation; self.xnu_thread.parameter=&self;
   if(!setjmp(done)) thread_continuation_callback(&self);
   if(callback_result!=result || callback_count!=1 || resumes!=count) return 2;
   }
  }
  setup(result,0); self.xnu_thread.state=TH_RUN; self.xnu_thread.wait_result=result;
  if(thread_block_parameter(NULL,NULL)!=result || resumes) return 3;
 }
 return 0;
}
'''
        if scheduler_entry:
            trailer = trailer.replace(' resumes++;', ' dtape_thread_entering(&self); resumes++;')
        for label, source in zip(labels, (old, new)):
            parts = [function(source, s) for s in (
                'static void thread_continuation_callback(',
                'wait_result_t thread_block_parameter(',
                'boolean_t thread_unblock(')]
            if scheduler_entry:
                parts.insert(0, function(source, 'void dtape_thread_entering('))
            # Match the upstream boolean_t alias in the harness.
            code = harness + '\ntypedef bool boolean_t;\n' + '\n'.join(parts) + trailer
            path = work / (label + '.c')
            path.write_text(code)
            exe = work / label
            compiled = subprocess.run(['cc', '-std=c11', '-Wall', '-Wextra', '-Werror', str(path), '-o', str(exe)],
                                      capture_output=True, text=True)
            self.assertEqual(compiled.returncode, 0, compiled.stderr)
            for mode in ('0', '1'):
                with self.subTest(version=label, continuation=mode):
                    result = subprocess.run([str(exe), mode], timeout=5)
                    self.assertEqual(result.returncode,
                                     (1 if mode == '0' else 2) if label == labels[0] else 0)

    def test_smoke_refuses_other_owner_before_any_io(self):
        from tools.build_semaphore_wait_gate_v91_server import smoke
        with self.assertRaisesRegex(ValueError, 'only to xsim-native'):
            smoke(Path('/missing'), Path('/missing'), Path('/missing'), 'xsim-display')

    def test_smoke_cleanup_selects_only_new_exact_prefix_child(self):
        from tools.build_semaphore_wait_gate_v91_server import launchd_candidates
        baseline = '10 S vchroot /owned /sbin/launchd\n'
        census = baseline + '11 S vchroot /other /sbin/launchd\n12 S vchroot /owned /sbin/launchd\n13 S vchroot /owned /bin/test\n'
        self.assertEqual(launchd_candidates(census, '/owned', baseline), [12])
