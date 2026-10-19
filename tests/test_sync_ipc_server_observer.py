"""Rule-10 fixture for the read-only owned-server IPC state observer."""
import json
import os
from pathlib import Path
import shutil
import signal
import subprocess
import tempfile
import time
import unittest

ROOT=Path(__file__).resolve().parents[1]

class SyncIpcServerObserverTests(unittest.TestCase):
    def test_real_return_state_ordinary_signals_trap_fault_and_detach(self):
        self.run_fixture(False)

    def test_bounded_interrupt_is_not_reported_as_a_server_fault(self):
        self.run_fixture(True)

    def run_fixture(self,bounded):
        local_gdb=bool(shutil.which('gdb'))
        with tempfile.TemporaryDirectory(dir=ROOT/'.cache/large',prefix='sync-ipc-observer-') as tmp:
            directory=Path(tmp).resolve();source=directory/'fixture.c';binary=directory/'fixture';go=directory/'go';ready=directory/'ready'
            source.write_text(r'''
#include <signal.h>
#include <stdint.h>
#include <stdio.h>
#include <sys/prctl.h>
#include <unistd.h>
static volatile sig_atomic_t handled;
static void handler(int signal) {(void)signal;handled++;}
typedef struct {void *context;uint32_t saved_pid;} dtape_task_t;
__attribute__((noinline)) int dtape_workloop_sync_ipc_validate(dtape_task_t *task,uint32_t name,uint64_t *state) {
    (void)task;*state=name==123?0x40000ULL:0x10400040000ULL;return name==123?-2:-45;
}
int main(int argc,char **argv) {
    (void)argc;prctl(PR_SET_PTRACER,PR_SET_PTRACER_ANY,0,0,0);signal(SIGRTMIN+1,handler);
    FILE *f=fopen(argv[1],"w");fprintf(f,"%d",getpid());fclose(f);
    while(access(argv[2],F_OK))usleep(1000);
    raise(SIGRTMIN+1);raise(SIGRTMIN+1);__asm__ volatile("int3");
    dtape_task_t first={(void *)0x1234,101},second={(void *)0x5678,202};
    uint64_t state;int a=dtape_workloop_sync_ipc_validate(&first,123,&state);
    int b=dtape_workloop_sync_ipc_validate(&second,456,&state);
    printf("handled=%d first=%d second=%d survived_int3=1\n",handled,a,b);fflush(stdout);
    if(argc>3)sleep(3);
    __asm__ volatile("movl $1, 0" ::: "memory");return 0;
}
''')
            subprocess.run(['gcc','-g','-O0','-static','-Wall','-Wextra','-Werror',str(source),'-o',str(binary)],check=True)
            observer=directory/'observe.gdb'
            observer.write_bytes((ROOT/'tools/sync_ipc_server_observer.gdb.in').read_bytes())
            container=os.environ.get('XSIM_OBSERVER_TEST_CONTAINER','xsim-native')
            target_prefix=[] if local_gdb else ['docker','exec','--user','root',container]
            target=subprocess.Popen([*target_prefix,str(binary),str(ready),str(go),*(['bounded'] if bounded else [])],stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
            try:
                deadline=time.monotonic()+5
                while not ready.exists() and time.monotonic()<deadline:time.sleep(.01)
                self.assertTrue(ready.exists())
                env=dict(os.environ,XSIM_SYNC_OBSERVER_GO=str(go))
                prefix=[] if local_gdb else ['docker','exec','--user','root','--env','XSIM_SYNC_OBSERVER_GO='+str(go),container]
                bound=['timeout','--signal=INT','--kill-after=3','1'] if bounded else []
                result=subprocess.run([*prefix,*bound,'gdb','-q','-nx','-batch','-p',ready.read_text(),'-x',str(observer)],capture_output=True,text=True,env=env,timeout=15)
                self.assertEqual(result.returncode,124 if bounded else 0,result.stdout+result.stderr)
                stdout,stderr=target.communicate(timeout=5)
                rows=[json.loads(line.removeprefix('XSIM_SYNC_IPC_SERVER_RESULT ')) for line in result.stdout.splitlines() if line.startswith('XSIM_SYNC_IPC_SERVER_RESULT ')]
                self.assertEqual(len(rows),1,result.stdout+result.stderr)
                row=rows[0];self.assertEqual(row['outcome'],'bounded-interrupt' if bounded else 'fault-observed');self.assertTrue(row['detached'])
                self.assertEqual(row['signal'],'2' if bounded else '11')
                self.assertEqual([(x['name'],x['state'],x['result']) for x in row['observations']],[(123,0x40000,-2),(456,0x10400040000,-45)])
                self.assertEqual([x['task_saved_pid'] for x in row['observations']],[101,202])
                self.assertEqual([x['task_context'] for x in row['observations']],['0x1234','0x5678'])
                self.assertIn('handled=2 first=-2 second=-45 survived_int3=1',stdout,stderr)
                self.assertEqual(target.returncode,-signal.SIGSEGV if local_gdb else 128+signal.SIGSEGV)
            finally:
                if target.poll() is None:
                    if not local_gdb and ready.exists():
                        subprocess.run([*target_prefix,'kill','-KILL',ready.read_text()],capture_output=True)
                    target.kill();target.communicate()
                target.stdout.close();target.stderr.close()
