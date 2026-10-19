"""Rule-10 fixture for the actual adapter workloop tuple observer."""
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


class WorkloopSyncIpcObserverTests(unittest.TestCase):
    def test_request_tuple_through_signals_and_fault(self):
        self.run_fixture(False)

    def test_timeout_interrupt_detaches(self):
        self.run_fixture(True)

    def run_fixture(self, bounded):
        local = bool(shutil.which('gdb'))
        container = os.environ.get('XSIM_OBSERVER_TEST_CONTAINER', 'xsim-bootstrap')
        prefix = [] if local else ['docker', 'exec', '--user', 'root', container]
        with tempfile.TemporaryDirectory(dir=ROOT / '.cache/large', prefix='sync-loop-observer-') as tmp:
            directory = Path(tmp).resolve()
            source, binary, ready, go = [directory / name for name in ('fixture.c', 'fixture', 'ready', 'go')]
            source.write_text(r'''
#include <signal.h>
#include <stdint.h>
#include <stdio.h>
#include <sys/prctl.h>
#include <sys/syscall.h>
#include <unistd.h>
static volatile sig_atomic_t handled;
static void handler(int signal) {(void)signal;handled++;}
struct event {uint64_t ident;int16_t filter;uint16_t flags;int32_t qos;uint64_t udata;uint32_t fflags,xflags;int64_t data;uint64_t ext[4];};
struct loop {uint64_t id;int descriptor,error,stopping,active,request_pending;uint32_t wake,owner,servicer,references,callbacks;int ctl_retained,sched_priority;};
__attribute__((noinline)) int workloop_change(struct loop *loop,struct event *event) {
    __asm__ volatile("" : : "r"(loop), "r"(event) : "memory");return 45;
}
int main(int argc,char **argv) {
    prctl(PR_SET_PTRACER,PR_SET_PTRACER_ANY,0,0,0);signal(SIGRTMIN+1,handler);
    unsigned char pthread[0x100]={0};*(uint32_t *)(pthread+0xf8)=0x3303;
    void *gs[1]={pthread};if(syscall(SYS_arch_prctl,0x1001,gs))return 19;
    FILE *f=fopen(argv[1],"w");fprintf(f,"%d",getpid());fclose(f);
    while(access(argv[2],F_OK))usleep(1000);
    raise(SIGRTMIN+1);raise(SIGRTMIN+1);__asm__ volatile("int3");
    uint64_t value=0x1234567890;
    struct loop loop={.id=0x1234,.descriptor=7,.active=1,.request_pending=2,.wake=0x103,.owner=0x203,.servicer=0x303,.references=4,.callbacks=5,.ctl_retained=1,.sched_priority=63};
    struct event event={.ident=0xe6a0f,.filter=-17,.flags=9,.udata=0x5678,.fflags=1};
    workloop_change(&loop,&event);
    event.fflags=0x80000100;event.ext[1]=(uintptr_t)&value;event.ext[2]=UINT64_MAX;event.ext[3]=value;
    int result=workloop_change(&loop,&event);
    printf("handled=%d survived_int3=1 result=%d\n",handled,result);fflush(stdout);
    if(argc>3)sleep(3);
    __asm__ volatile("movl $1, 0" ::: "memory");return 0;
}
''')
            subprocess.run(['gcc', '-g', '-O0', '-static', '-Wall', '-Wextra', '-Werror', str(source), '-o', str(binary)], check=True)
            script = directory / 'observe.gdb'
            script.write_text((ROOT / 'tools/workloop_sync_ipc_observer.gdb.in').read_text().replace(
                'OBSERVER_CONFIG', repr({'entry': 'workloop_change'})))
            target = subprocess.Popen([*prefix, str(binary), str(ready), str(go), *(['bounded'] if bounded else [])],
                                      stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
            try:
                deadline = time.monotonic() + 5
                while not ready.exists() and time.monotonic() < deadline:
                    time.sleep(.01)
                self.assertTrue(ready.exists())
                observer_prefix = [] if local else ['docker', 'exec', '--user', 'root', '--env', 'XSIM_SYNC_LOOP_GO=' + str(go), container]
                bound = ['timeout', '--signal=INT', '--kill-after=3', '1'] if bounded else []
                observed = subprocess.run([*observer_prefix, *bound, 'gdb', '-q', '-nx', '-batch', '-p', ready.read_text(), '-x', str(script)],
                                          capture_output=True, text=True, env=dict(os.environ, XSIM_SYNC_LOOP_GO=str(go)), timeout=15)
                self.assertEqual(observed.returncode, 124 if bounded else 0, observed.stdout + observed.stderr)
                stdout, stderr = target.communicate(timeout=5)
                rows = [json.loads(line.removeprefix('XSIM_SYNC_LOOP_RESULT ')) for line in observed.stdout.splitlines()
                        if line.startswith('XSIM_SYNC_LOOP_RESULT ')]
                self.assertEqual(len(rows), 1, observed.stdout + observed.stderr)
                row = rows[0]
                self.assertEqual(row['outcome'], 'bounded-interrupt' if bounded else 'fault-observed')
                self.assertTrue(row['detached'])
                self.assertEqual(row['signal'], 2 if bounded else 11)
                self.assertEqual(len(row['observations']), 1, observed.stdout)
                request = row['observations'][0]
                self.assertEqual(request['loop'], dict(id=0x1234,descriptor=7,error=0,stopping=0,active=1,request_pending=2,
                                                      wake=0x103,owner=0x203,servicer=0x303,references=4,callbacks=5,
                                                      ctl_retained=1,sched_priority=63))
                self.assertEqual(request['event']['ident'], 0xe6a0f)
                self.assertEqual(request['event']['fflags'], 0x80000100)
                self.assertEqual(len(bytes.fromhex(request['event_bytes'])), 72)
                self.assertEqual(request['debounce']['actual'], 0x1234567890)
                self.assertTrue(request['debounce']['matches'])
                self.assertEqual(request['pthread']['mach_thread'], 0x3303)
                self.assertEqual(request['thread'][0], target.pid if local else int(ready.read_text()))
                self.assertIn('handled=2 survived_int3=1 result=45', stdout, stderr)
                self.assertEqual(target.returncode, -signal.SIGSEGV if local else 128 + signal.SIGSEGV)
            finally:
                if target.poll() is None:
                    if not local and ready.exists():
                        subprocess.run([*prefix, 'kill', '-KILL', ready.read_text()], capture_output=True)
                    target.kill()
                    target.communicate()
                target.stdout.close()
                target.stderr.close()
