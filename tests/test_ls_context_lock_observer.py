"""Exercise the exact GDB observer before it sees an original Apple task."""
import hashlib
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
FIXTURE = r'''
#define _GNU_SOURCE
#include <pthread.h>
#include <signal.h>
#include <stdatomic.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <sys/prctl.h>
#include <sys/resource.h>
#include <sys/syscall.h>
#include <unistd.h>
#include <asm/prctl.h>
static unsigned char main_tls[512], owner_tls[512], xpc[512], connection[128], service[32];
static uint32_t lockword[2]={0x2802,0};
static atomic_int ready, waiting;
static int err=17, caught;
static void identity(unsigned char *p,uint32_t name,uint64_t tid) {
 *(uint64_t*)(p+0xd8)=tid; *(uintptr_t*)(p+0xe0)=(uintptr_t)p;
 *(uintptr_t*)(p+0xe8)=(uintptr_t)&err; *(uint32_t*)(p+0xf8)=name;
 syscall(SYS_arch_prctl,ARCH_SET_GS,p+0xe0);
}
static void handler(int s){(void)s;caught++;}
__attribute__((noinline)) int wait_call(uint32_t op,void *addr,uint64_t value,uint32_t timeout) {
 (void)op;(void)timeout;atomic_store(&waiting,1);
 /* Force a delay longer than the old owner's sleep before entering futex. */
 usleep(750000);
 return syscall(SYS_futex,addr,128,value,0,0,0);
}
__attribute__((noinline)) int wake_call(uint32_t op,void *addr,uint64_t value) {
 (void)op;(void)value;return syscall(SYS_futex,addr,129,1,0,0,0);
}
__attribute__((noinline)) void request_call(void *self,void *inv,const char *sel,void *proxy,void *block) {
 (void)self;(void)inv;(void)sel;(void)proxy;(void)block;__asm__ volatile("":::"memory");
}
__attribute__((noinline)) int mach_call(void *data,uint32_t options,uint32_t send,uint32_t receive,uint32_t name,uint32_t timeout) {
 (void)data;(void)options;(void)send;(void)receive;(void)name;(void)timeout;
 __asm__ volatile("":::"memory");return 0;
}
static void *owner(void *unused) {
 (void)unused;identity(owner_tls,0x2803,2002);atomic_store(&ready,1);
 while(!atomic_load(&waiting))usleep(1000);
 /* A debugger may stop us between wait_call entry and the kernel wait.
    Publish exactly one wake only after the main thread is actually waiting. */
 char path[128], state[128];
 snprintf(path,sizeof(path),"/proc/self/task/%d/wchan",getpid());
 for(;;){
  FILE *f=fopen(path,"r");state[0]=0;
  if(f){fgets(state,sizeof(state),f);fclose(f);}
  if(strstr(state,"futex"))break;
  usleep(1000);
 }
 wake_call(0x1000002,lockword,0);
 for(;;)usleep(10000);return 0;
}
int main(int argc,char **argv) {
 (void)argc;struct rlimit r={0,0};setrlimit(RLIMIT_CORE,&r);
 prctl(PR_SET_PTRACER,PR_SET_PTRACER_ANY);signal(SIGRTMIN+1,handler);signal(SIGTRAP,handler);
 identity(main_tls,0x507,1001);pthread_t t;pthread_create(&t,0,owner,0);
 while(!atomic_load(&ready))usleep(1000);
 char pending[4096];snprintf(pending,sizeof(pending),"%s.pending",argv[1]);
 FILE *f=fopen(pending,"w");fprintf(f,"{\"pid\":%d,\"lock_address\":%llu}",getpid(),(unsigned long long)(uintptr_t)lockword);fclose(f);rename(pending,argv[1]);
 while(access(argv[2],F_OK))usleep(1000);
 raise(SIGRTMIN+1);__asm__ volatile("int3");
 *(uintptr_t*)(connection+8)=(uintptr_t)xpc;
 *(uintptr_t*)(connection+0x68)=(uintptr_t)service;
 request_call(connection,0,"getServerStoreNonBlockingWithCompletionHandler:",0,0);
 uint32_t msg[6]={0x1513,24,0x123,0x456,0,9};mach_call(msg,1,24,0,0,0);
 int result=wait_call(0x1040002,lockword,0x2802,0);
 printf("signals=%d result=%d errno=%d\n",caught,result,err);fflush(stdout);
 lockword[0]=0x2802;*(volatile int*)0=1;return 5;
}
'''


class ContextLockObserverTests(unittest.TestCase):
    def test_exact_engine_wait_wake_mach_tls_signals_fault_detach(self):
        gdb = os.environ.get('XSIM_CONTEXT_GDB', os.environ.get('XSIM_BUSY_GDB', shutil.which('gdb')))
        if not gdb or not shutil.which('cc'):
            self.skipTest('GDB and C compiler required')
        parent = Path(os.environ.get('XSIM_CONTEXT_TEST_ROOT', '/dev/shm'))
        with tempfile.TemporaryDirectory(dir=parent, prefix='ls-context-fixture-') as tmp:
            d = Path(tmp)
            (d/'fixture.c').write_text(FIXTURE)
            subprocess.run(['cc', '-g', '-O0', '-fno-omit-frame-pointer', '-no-pie', '-pthread',
                            str(d/'fixture.c'), '-o', str(d/'fixture')], check=True, capture_output=True)
            symbols = {line.split()[2]: int(line.split()[0], 16) for line in subprocess.check_output(
                ['nm', str(d/'fixture')], text=True).splitlines() if len(line.split()) == 3}
            with (d/'fixture.stdout').open('w') as out, (d/'fixture.stderr').open('w') as err:
                p = subprocess.Popen([str(d/'fixture'), str(d/'ready'), str(d/'go')], stdout=out, stderr=err)
                try:
                    until = time.monotonic() + 5
                    while not (d/'ready').exists() and time.monotonic() < until:
                        time.sleep(.01)
                    info = json.loads((d/'ready').read_text())
                    raw = Path('/proc', str(p.pid), 'stat').read_text()
                    config = dict(output=str(d/'result.json'), starttime=raw[raw.rindex(')')+2:].split()[19],
                                  fixture_go=str(d/'go'), lock_address=info['lock_address'],
                                  service_offset=0x68, service_constants={str(symbols['service']): 'synthetic.mapdb'},
                                  sites={n: symbols[n+'_call'] for n in ('wait', 'wake', 'mach', 'request')})
                    script = Path(os.environ.get('XSIM_CONTEXT_SCRIPT', ROOT/'tools/observe_ls_context_lock.py'))
                    before = script.read_bytes()
                    command = [gdb, '-q', '-nx', '-batch', '-iex', 'set auto-load off', '-p', str(p.pid),
                               '-ex', "python import sys; sys.path.insert(0, %r)" % str(ROOT), '-x', str(script)]
                    started = time.monotonic()
                    run = subprocess.run(command, env=dict(os.environ, XSIM_CONTEXT_CONFIG=json.dumps(config)),
                                         capture_output=True, text=True, timeout=20)
                    (d/'gdb.stdout').write_text(run.stdout)
                    (d/'gdb.stderr').write_text(run.stderr)
                    self.assertEqual(run.returncode, 0, run.stdout+run.stderr)
                    result = json.loads((d/'result.json').read_text())
                    self.assertEqual(result['errors'], [], run.stdout+run.stderr)
                    self.assertEqual(result['outcome'], 'fault-observed')
                    self.assertEqual(result['signals'], [5, 11])
                    self.assertEqual(len(result['calls']), 2)
                    wait, wake = sorted(result['calls'], key=lambda x: x['id'])
                    self.assertEqual((wait['operation'], wait['timeout'], wait['result']), ('wait', 0, 0))
                    self.assertEqual((wake['operation'], wake['result']), ('wake', 1))
                    self.assertEqual(wait['errno_after']['value'], 17)
                    self.assertEqual(wake['errno_after']['value'], 17)
                    self.assertEqual(result['pending_call_ids'], [])
                    self.assertEqual(result['request']['selector'], 'getServerStoreNonBlockingWithCompletionHandler:')
                    self.assertEqual(result['request']['service'], 'synthetic.mapdb')
                    mach = next(e for e in result['events'] if e['kind'] == 'mach_trap_entry')
                    self.assertEqual(mach['header'][2], 0x123)
                    snap = result['final_snapshot']
                    self.assertEqual(snap['owner_status'], 'unique-same-task-TLS-match')
                    self.assertEqual(snap['encoded_owner_name'], 0x2803)
                    self.assertTrue(all(t['starttime'] and t['frames'] for t in snap['threads']))
                    self.assertTrue(all(t['stack_hex'] for t in snap['threads']))
                    self.assertIn('detached', result['detach'])
                    self.assertEqual(p.wait(timeout=5), -signal.SIGSEGV)
                    self.assertIn('signals=2 result=0 errno=17', (d/'fixture.stdout').read_text())
                    self.assertEqual(script.read_bytes(), before)
                    dest = os.environ.get('XSIM_CONTEXT_QUALIFICATION_OUTPUT')
                    if dest:
                        dest = Path(dest)
                        dest.mkdir(parents=True, exist_ok=True)
                        for name in ('fixture.c', 'fixture.stdout', 'fixture.stderr', 'gdb.stdout', 'gdb.stderr', 'result.json'):
                            shutil.copyfile(d/name, dest/name)
                        (dest/'receipt.json').write_text(json.dumps(dict(command=command, exit_code=run.returncode,
                            elapsed_seconds=time.monotonic()-started, observer_sha256=hashlib.sha256(before).hexdigest(),
                            fixture_exit=-signal.SIGSEGV), indent=2)+'\n')
                finally:
                    if p.poll() is None:
                        p.kill()
                        p.wait()


if __name__ == '__main__':
    unittest.main()
