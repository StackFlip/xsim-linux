"""Offline fragment checks and an exact-script signal/fault/detach qualification.

XSIM_SESSION_LOCK_SCRIPT selects the final external rendered bytes. Its path is
never rewritten. XSIM_SESSION_LOCK_GDB selects the pinned host GDB wrapper.
XSIM_SESSION_LOCK_TEST_ROOT places all qualification artifacts directly on DATA.
"""
import importlib.util
import json
import os
from pathlib import Path
import shutil
import signal
import subprocess
import tempfile
import time
import unittest

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location('session_lock_observer', ROOT / 'tools/observe_launchservices_session_lock.py')
OBSERVER = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(OBSERVER)
PINNED_GDB = Path('/mnt/DATA/xsim-linux-cache/bootstrap-display-api-result-20261024-r28/observer-prep/bin/gdb')
FIXTURE = r'''
#define _GNU_SOURCE
#include <pthread.h>
#include <signal.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <sys/prctl.h>
#include <sys/resource.h>
#include <sys/syscall.h>
#include <unistd.h>
#include <asm/prctl.h>
#include <stdatomic.h>
static _Alignas(16) unsigned char main_identity[512], worker_identity[512];
static uint32_t session_lock[2] = {0x2802, 0};
static atomic_int worker_ready;
static void set_identity(unsigned char *p, uint32_t name, uint64_t tid) {
 *(uint64_t *)(p+0xd8)=tid; *(uintptr_t *)(p+0xe0)=(uintptr_t)p;
 *(uint32_t *)(p+0xf8)=name;
 if(syscall(SYS_arch_prctl, ARCH_SET_GS, p+0xe0)) _exit(7);
}
static void *worker(void *unused) {
 (void)unused; set_identity(worker_identity, 0x2803, 2002);
 atomic_store(&worker_ready, 1); for(;;) usleep(10000); return 0;
}
static void handler(int sig) { if(sig==SIGTRAP) write(1,"trap\n",5); else write(1,"rt\n",3); }
int main(int argc,char **argv) {
 struct rlimit core_limit={0,0}; setrlimit(RLIMIT_CORE,&core_limit);
 if(argc!=3) return 2;
 prctl(PR_SET_PTRACER, PR_SET_PTRACER_ANY, 0,0,0);
 signal(SIGRTMIN+1,handler); signal(SIGTRAP,handler);
 pthread_t t; if(pthread_create(&t,0,worker,0)) return 3;
 while(!atomic_load(&worker_ready)) usleep(1000);
 set_identity(main_identity,0x507,1001);
 FILE *f=fopen(argv[1],"w"); if(!f) return 4;
 fprintf(f,"{\"pid\":%d,\"lock_address\":%llu}\n",getpid(),(unsigned long long)(uintptr_t)session_lock); fclose(f);
 while(access(argv[2],F_OK)) usleep(1000);
 raise(SIGRTMIN+1); __asm__ volatile("int3"); *(volatile int *)0=1; return 5;
}
'''


class SessionLockObserverTests(unittest.TestCase):
    def test_render_keeps_primary_policy_and_includes_fragment_once(self):
        rendered = OBSERVER.render_gdb()
        self.assertEqual(rendered.count("state['session_lock'] = snapshot(gdb, config['session_lock'])"), 1)
        self.assertEqual(rendered.count('handle all nostop noprint pass'), 1)
        self.assertNotIn('gdb.execute', rendered.split('# Rendering boundary.')[0].split('import gdb')[0])
        compile(rendered, 'rendered-session-lock', 'exec')

    def test_helper_rejects_running_thread_before_memory(self):
        class Thread:
            def is_stopped(self): return False
        class Inferior:
            pid = 123
            def threads(self): return [Thread()]
            def read_memory(self, *_): raise AssertionError('must not read memory')
        class Gdb:
            def selected_inferior(self): return Inferior()
            def selected_thread(self): return None
        with self.assertRaisesRegex(ValueError, 'every thread stopped'):
            OBSERVER.snapshot(Gdb(), {'expected_pid': 123, 'lock_address': 4096})

    def test_exact_selected_script_signals_fault_and_detach(self):
        gdb = os.environ.get('XSIM_SESSION_LOCK_GDB', str(PINNED_GDB) if PINNED_GDB.exists() else shutil.which('gdb'))
        cc = shutil.which('cc')
        if not gdb or not cc:
            self.skipTest('host GDB and C compiler required for offline qualification')
        parent = os.environ.get('XSIM_SESSION_LOCK_TEST_ROOT')
        with tempfile.TemporaryDirectory(prefix='session-lock-qualification-', dir=parent) as tmp:
            path = Path(tmp)
            (path/'fixture.c').write_text(FIXTURE)
            subprocess.run([cc, '-g', '-O0', '-pthread', str(path/'fixture.c'), '-o', str(path/'fixture')], check=True, capture_output=True)
            selected = os.environ.get('XSIM_SESSION_LOCK_SCRIPT')
            script = Path(selected).resolve() if selected else path/'selected-observer.py'
            if not selected:
                script.write_text(OBSERVER.render_gdb())
            before_bytes = script.read_bytes()
            output = path/'snapshot.json'
            with (path/'fixture.stdout').open('wb') as stdout, (path/'fixture.stderr').open('wb') as stderr:
                process = subprocess.Popen([str(path/'fixture'), str(path/'ready.json'), str(path/'go')], stdout=stdout, stderr=stderr)
                try:
                    deadline = time.monotonic()+5
                    while not (path/'ready.json').exists() and time.monotonic()<deadline and process.poll() is None:
                        time.sleep(.01)
                    ready = json.loads((path/'ready.json').read_text())
                    stat = Path('/proc', str(process.pid), 'stat').read_text()
                    starttime = stat[stat.rindex(')')+2:].split()[19]
                    config = dict(starttime=starttime, output=str(output), fixture_go=str(path/'go'), session_lock=dict(expected_pid=process.pid, lock_address=ready['lock_address'], guards=[dict(name='synthetic-read-guard', address=ready['lock_address'], hex='02280000')]))
                    command = [gdb, '-q', '-nx', '-batch', '-p', str(process.pid), '-x', str(script)]
                    env = dict(os.environ, XSIM_STACK_CONFIG=json.dumps(config))
                    start = time.monotonic()
                    run = subprocess.run(command, env=env, capture_output=True, timeout=15)
                    (path/'gdb.stdout').write_bytes(run.stdout); (path/'gdb.stderr').write_bytes(run.stderr)
                    self.assertEqual(run.returncode, 0, run.stdout.decode(errors='replace')+run.stderr.decode(errors='replace'))
                    state = json.loads(output.read_text())
                    self.assertEqual(state['outcome'], 'captured', state)
                    self.assertEqual(state['signals'], [signal.SIGTRAP, signal.SIGSEGV])
                    self.assertIn('detached', state['detach'])
                    lock = state['session_lock']
                    self.assertTrue(lock['snapshot_consistent'])
                    self.assertEqual(lock['guards_passed'], 1)
                    self.assertEqual(lock['lock_word'], 0x2802)
                    self.assertEqual(lock['encoded_owner_name'], 0x2803)
                    self.assertEqual(lock['owner_status'], 'unique-same-task-TLS-match')
                    owner = next(t for t in lock['threads'] if t['ptid'] in lock['matching_ptids'])
                    self.assertNotEqual(owner['ptid'][1], process.pid)
                    self.assertEqual(owner['darwin_thread_id'], 2002)
                    self.assertEqual(next(t for t in lock['threads'] if t['ptid'][1]==process.pid)['mach_thread_name'], 0x507)
                    self.assertEqual(process.wait(timeout=5), -signal.SIGSEGV)
                    text = (path/'fixture.stdout').read_text()
                    self.assertIn('rt\n', text); self.assertIn('trap\n', text)
                    self.assertEqual(script.read_bytes(), before_bytes)
                    result = dict(command=command, exit_code=run.returncode, elapsed_seconds=time.monotonic()-start, fixture_exit=-signal.SIGSEGV, selected_script=str(script), script_sha256=__import__('hashlib').sha256(before_bytes).hexdigest(), signals=state['signals'], owner_status=lock['owner_status'], detach=state['detach'])
                    saved = os.environ.get('XSIM_SESSION_LOCK_QUALIFICATION_OUTPUT')
                    if saved:
                        dest = Path(saved); dest.mkdir(parents=True, exist_ok=True)
                        for name in ['fixture.c','fixture.stdout','fixture.stderr','gdb.stdout','gdb.stderr','snapshot.json']:
                            shutil.copyfile(path/name, dest/name)
                        (dest/'qualification.json').write_text(json.dumps(result,indent=2)+'\n')
                finally:
                    if process.poll() is None:
                        process.kill(); process.wait(timeout=5)


if __name__ == '__main__':
    unittest.main()
