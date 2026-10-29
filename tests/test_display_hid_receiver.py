import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'tools'))
import observe_display_hid_receiver as m

class Receiver(unittest.TestCase):
    def test_live_attachment_is_refused(self):
        with self.assertRaisesRegex(RuntimeError,"multithread signal qualification required"):
            m.attach(1,"unknown")

    def test_invalid_complete_receipt_never_attaches(self):
        from unittest.mock import patch
        with tempfile.TemporaryDirectory() as d:
            receipt=Path(d)/'receipt.json';receipt.write_text('{}')
            with patch.object(m.subprocess,'call') as call:
                with self.assertRaises((KeyError,ValueError)):
                    m.attach(1,'unknown',receipt,'untrusted-baseline')
                call.assert_not_called()

    def test_controller_authenticates_in_owned_container(self):
        from unittest.mock import patch
        import verify_display_backboardd_hid as controller
        baseline=controller.ROOT/'baseline.json'
        with patch.object(controller.subprocess,'check_output',return_value='[]') as call:
            self.assertEqual(controller.current_lifetimes(baseline),[])
            command=call.call_args.args[0]
            self.assertEqual(command[:len(controller.D)],controller.D)
            self.assertEqual(command[-2:],['--baseline','/workspace/baseline.json'])

    def test_server_message_signals_and_fault(self):
        with tempfile.TemporaryDirectory(dir='/mnt/DATA/xsim-linux-cache') as d:
            p=Path(d);src=p/'fixture.c';exe=p/'fixture'
            src.write_text('''#include <signal.h>
#include <unistd.h>
#include <sys/prctl.h>
#include <sys/resource.h>
#include <stdint.h>
struct task {struct {unsigned val[8];} audit_token;};
struct ipc_space {struct task *is_task;};
struct ipc_port {unsigned long ip_messages;union {struct ipc_space *receiver;} data;};
struct header {unsigned msgh_bits,msgh_size;uintptr_t msgh_remote_port;unsigned local,voucher;int msgh_id;};
struct ipc_kmsg {struct header *ikm_header;};
__attribute__((noinline)) void ipc_kmsg_send(struct ipc_kmsg *m){asm volatile(""::"r"(m):"memory");}
__attribute__((noinline)) void ipc_kmsg_copyout(struct ipc_kmsg *m,struct ipc_space *s){asm volatile(""::"r"(m),"r"(s):"memory");}
void h(int x){}
int main(){struct rlimit r={0,0};setrlimit(RLIMIT_CORE,&r);prctl(PR_SET_PTRACER,PR_SET_PTRACER_ANY);signal(SIGRTMIN+1,h);signal(SIGTRAP,h);write(1,"ready\\n",6);sleep(2);raise(SIGRTMIN+1);raise(SIGTRAP);struct task t={0};t.audit_token.val[5]=123;struct ipc_space s={&t};struct ipc_port port={0,{&s}};struct header head={19,sizeof(head),(uintptr_t)&port,0,0,702};struct ipc_kmsg msg={&head};ipc_kmsg_send(&msg);ipc_kmsg_copyout(&msg,&s);*(volatile int*)0=1;}
''')
            subprocess.run(['cc','-g','-no-pie',str(src),'-o',str(exe)],check=True)
            t=subprocess.Popen([str(exe)],stdout=subprocess.PIPE)
            try:
                self.assertEqual(t.stdout.readline(),b'ready\n')
                r=subprocess.run(m.command(t.pid),capture_output=True,text=True,timeout=20)
                self.assertEqual(r.returncode,0,r.stdout+r.stderr)
                self.assertIn('SIGSEGV',r.stdout);self.assertNotIn('SERVER_CAPTURE_ERROR',r.stdout)
                rows=[json.loads(l.split(' ',1)[1]) for l in r.stdout.splitlines() if l.startswith('SERVER_MESSAGE ')]
                self.assertEqual(len(rows),2,r.stdout)
                self.assertEqual(rows[0]['receiver_space'],rows[1]['copyout_space'])
                self.assertIn('123',rows[0]['task_audit_token']);self.assertTrue(rows[0]['proof'])
                self.assertEqual(t.wait(timeout=5),-11)
            finally:
                if t.poll() is None:t.kill();t.wait()
                t.stdout.close()

    def test_multithread_cli_signals_hooks_exit_and_fault(self):
        """Concurrent workers, post-attach creation/exit, real GDB resume/detach."""
        with tempfile.TemporaryDirectory(dir='/mnt/DATA/xsim-linux-cache') as d:
            p=Path(d); src=p/'pthread-fixture.c'; exe=p/'pthread-fixture'
            src.write_text(r'''
#include <signal.h>
#include <unistd.h>
#include <sys/prctl.h>
#include <sys/resource.h>
#include <stdint.h>
#include <pthread.h>
#include <stdatomic.h>
#include <stdio.h>
struct task {struct {unsigned val[8];} audit_token;};
struct ipc_space {struct task *is_task;};
struct ipc_port {unsigned long ip_messages;union {struct ipc_space *receiver;} data;};
struct header {unsigned msgh_bits,msgh_size;uintptr_t msgh_remote_port;unsigned local,voucher;int msgh_id;};
struct ipc_kmsg {struct header *ikm_header;};
__attribute__((noinline)) void ipc_kmsg_send(struct ipc_kmsg *m){asm volatile(""::"r"(m):"memory");}
__attribute__((noinline)) void ipc_kmsg_copyout(struct ipc_kmsg *m,struct ipc_space *s){asm volatile(""::"r"(m),"r"(s):"memory");}
static _Atomic int rt,trap;
static pthread_barrier_t barrier;
void h(int s){if(s==SIGTRAP)atomic_fetch_add(&trap,1);else atomic_fetch_add(&rt,1);}
void *keeper(void *x){sleep(3);return 0;}
void *worker(void *x){
 struct task t={0}; t.audit_token.val[5]=123;
 struct ipc_space s={&t}; struct ipc_port port={0,{&s}};
 struct header head={19,sizeof(head),(uintptr_t)&port,0,0,702};struct ipc_kmsg msg={&head};
 pthread_barrier_wait(&barrier);
 for(int i=0;i<2;i++){raise(SIGRTMIN+1);raise(SIGTRAP);ipc_kmsg_send(&msg);ipc_kmsg_copyout(&msg,&s);}
 return 0;
}
int main(){
 struct rlimit r={0,0};setrlimit(RLIMIT_CORE,&r);prctl(PR_SET_PTRACER,PR_SET_PTRACER_ANY);
 signal(SIGRTMIN+1,h);signal(SIGTRAP,h);pthread_t keep,a,b;
 pthread_create(&keep,0,keeper,0);puts("ready");fflush(stdout);sleep(2);
 pthread_barrier_init(&barrier,0,2);pthread_create(&a,0,worker,0);pthread_create(&b,0,worker,0);
 pthread_join(a,0);pthread_join(b,0);pthread_join(keep,0);
 printf("HANDLERS rt=%d trap=%d\n",rt,trap);fflush(stdout);
 if(rt!=4||trap!=4)return 42;
 *(volatile int*)0=1;
}
''')
            subprocess.run(['cc','-g','-O0','-no-pie','-pthread',str(src),'-o',str(exe)],check=True)
            result=subprocess.run([sys.executable,str(Path(m.__file__).resolve()),
                                   '--qualify-fixture',str(exe)],capture_output=True,text=True,timeout=35)
            print(result.stdout+result.stderr)
            self.assertEqual(result.returncode,0,result.stdout+result.stderr)
            terminal=[json.loads(l.split(' ',1)[1]) for l in result.stdout.splitlines() if l.startswith('FIXTURE_RESULT ')]
            self.assertEqual(terminal,[dict(observer_exit=0,fixture_exit=-11)],result.stdout)
            self.assertIn('HANDLERS rt=4 trap=4',result.stdout)
            self.assertIn('SIGSEGV',result.stdout)
            self.assertNotIn('SERVER_CAPTURE_ERROR',result.stdout)
            rows=[json.loads(l.split(' ',1)[1]) for l in result.stdout.splitlines() if l.startswith('SERVER_MESSAGE ')]
            self.assertEqual(len(rows),8,result.stdout)
            sends=[r for r in rows if r['operation']=='ipc_kmsg_send']
            copies=[r for r in rows if r['operation']=='ipc_kmsg_copyout']
            self.assertEqual(len(sends),4)
            from collections import Counter
            self.assertEqual(sorted(Counter(tuple(r['thread']) for r in rows).values()),[4,4])
            self.assertEqual(len([l for l in result.stdout.splitlines() if l.startswith('RECEIVER_USER_TRAP ')]),4)
            self.assertEqual(sorted(r['receiver_space'] for r in sends),sorted(r['copyout_space'] for r in copies))
            self.assertTrue(all(r['proof'] for r in rows))
            self.assertIn('New Thread',result.stdout)
            self.assertIn('exited',result.stdout)
            self.assertIn('detached',result.stdout)
