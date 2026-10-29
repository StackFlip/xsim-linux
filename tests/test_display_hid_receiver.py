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
