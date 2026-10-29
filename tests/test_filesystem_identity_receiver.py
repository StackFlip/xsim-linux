"""Exercise the server observer with real signals, rights and copy-out."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile
import time
import unittest

class ReceiverTests(unittest.TestCase):
    def test_identity_delivery_signals_fault(self):
        with tempfile.TemporaryDirectory(dir='/mnt/DATA/xsim-linux-cache') as d:
            out=Path(d);src=out/'fixture.c';binary=out/'fixture'
            src.write_text(r'''
#include <stdint.h>
#include <signal.h>
#include <stdio.h>
#include <unistd.h>
#include <sys/prctl.h>
struct task {struct {unsigned val[8];} audit_token;};
struct dtape_task; namespace DarlingServer {struct Process {int _pid;int _nspid;struct dtape_task *_dtapeTask;};}
struct ipc_entry {void *ie_object;unsigned ie_bits;};
struct ipc_space {struct task *is_task;unsigned is_table_size;struct ipc_entry *is_table;};
struct ipc_port {int ip_object;struct {struct {struct {unsigned receiver_name;} port;} data;} ip_messages;struct {struct ipc_space *receiver;} data;};
typedef struct dtape_task {void *context;struct task xnu_task;} dtape_task_t;
struct header {unsigned long msgh_remote_port;int msgh_id;unsigned msgh_size;};
struct ipc_kmsg {struct header *ikm_header;};
__attribute__((noinline)) int ipc_kmsg_copyin(struct ipc_kmsg*k,struct ipc_space*s){return 0;}
__attribute__((noinline)) int ipc_mqueue_send(void*q,struct ipc_kmsg*k){return 0;}
__attribute__((noinline)) int ipc_kmsg_copyout(struct ipc_kmsg*k,struct ipc_space*s){return 0;}
volatile sig_atomic_t count;void h(int s){count++;}
int main(int c,char**v){prctl(PR_SET_PTRACER,PR_SET_PTRACER_ANY,0,0,0);signal(SIGRTMIN+1,h);signal(SIGTRAP,h);FILE*f=fopen(v[1],"w");fclose(f);while(access(v[2],F_OK))usleep(1000);
dtape_task_t dt={0};DarlingServer::Process process={getpid(),777,&dt};dt.context=&process;struct task &t=dt.xnu_task;t.audit_token.val[5]=777;struct ipc_entry e[8]={0};struct ipc_space s={&t,8,e};struct ipc_port p={0};p.data.receiver=&s;p.ip_messages.data.port.receiver_name=513;e[2].ie_object=&p;e[2].ie_bits=0x10000;
struct header header={513,404,sizeof(header)};struct ipc_kmsg k={&header};ipc_kmsg_copyin(&k,&s);header.msgh_remote_port=(unsigned long)&p;ipc_mqueue_send(&p.ip_messages,&k);ipc_kmsg_copyout(&k,&s);raise(SIGRTMIN+1);__asm__ volatile("int3");printf("handled=%d\n",count);fflush(stdout);*(volatile int*)0=1;}
''')
            subprocess.run(['g++','-g','-O0','-no-pie',str(src),'-o',str(binary)],check=True,capture_output=True)
            p=subprocess.Popen([str(binary),str(out/'ready'),str(out/'go')],stdout=subprocess.PIPE,stderr=subprocess.PIPE)
            try:
                deadline=time.monotonic()+5
                while not (out/'ready').exists() and time.monotonic()<deadline:time.sleep(.01)
                stat=Path('/proc',str(p.pid),'stat').read_text()
                config=dict(directory=d,starttime=stat[stat.rindex(')')+2:].split()[19],sha256=hashlib.sha256(binary.read_bytes()).hexdigest(),seconds=5,fixture_go=str(out/'go'))
                r=subprocess.run(['gdb','-q','-nx','-batch','-p',str(p.pid),'-x',str(Path(__file__).resolve().parents[1]/'tools/observe_filesystem_identity_receiver.py')],env={**os.environ,'XSIM_RECEIVER_CONFIG':json.dumps(config)},capture_output=True,text=True,timeout=15)
                rows=[json.loads(l) for l in (out/'events.jsonl').read_text().splitlines()]
                self.assertFalse([r for r in rows if r['kind']=='error'],str(rows)+r.stderr)
                for kind in ['copyin','copyin_return','send','copyout','copyout_return','detach']:self.assertIn(kind,[r['kind'] for r in rows])
                send=next(r['entry'] for r in rows if r['kind']=='send')
                self.assertEqual(send['port'],send['copyin']['right']['object'])
                self.assertEqual(send['receiver']['audit'][5],777)
                self.assertEqual(send['receiver']['linux_pid'],p.pid)
                self.assertEqual([r['signal'] for r in rows if r['kind']=='signal'],[5,11])
                stdout,stderr=p.communicate(timeout=5);self.assertEqual(p.returncode,-11);self.assertIn(b'handled=2',stdout)
            finally:
                if p.poll() is None:p.kill();p.wait()
