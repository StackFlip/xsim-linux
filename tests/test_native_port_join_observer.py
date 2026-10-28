"""Run the actual object-reading expressions on a synthetic signal/trap/fault host."""
import hashlib,json,signal,subprocess,tempfile,time,unittest
from pathlib import Path
from tools.observe_native_port_join import configure,render

class PortJoinTests(unittest.TestCase):
    def test_pinned_installed_binary_needs_no_container_nm(self):
        from unittest.mock import patch
        from tools.observe_native_port_join import SERVER_SHA
        image=Path('/mnt/DATA/xsim-linux-cache/native-getattrlist-common-20261026-r1/revision-2/provider/darlingserver')
        self.assertEqual(hashlib.sha256(image.read_bytes()).hexdigest(),SERVER_SHA)
        with patch('tools.observe_native_port_join.subprocess.check_output',side_effect=AssertionError('runtime nm')):
            config=configure(image)
        self.assertEqual(config['stages']['send']['vm'],0x18d620)
        self.assertEqual(config['stages']['copyin']['vm'],0x188fa0)

    def test_object_resolution_receiver_queue_and_generation(self):self.capture(False)

    def test_null_thread_list_retains_object_and_receiver_fields(self):self.capture(True)

    def capture(self,null_head):
        root=Path('/mnt/DATA/xsim-linux-cache/port-join-qualification');root.mkdir(exist_ok=True)
        d=Path(tempfile.mkdtemp(dir=root))
        source=r'''
#define _GNU_SOURCE
#include <stdint.h>
#include <signal.h>
#include <stdio.h>
#include <unistd.h>
#include <sys/prctl.h>
struct link {struct link*next,*prev;};
struct thread {struct link wait_links; uint64_t wait_event;void*waitq;int saved;struct link task_threads;};
struct task {struct {unsigned val[8];} audit_token;struct link threads;};
struct ipc_entry {void*ie_object;unsigned ie_bits;};
struct ipc_space {unsigned is_table_size;struct ipc_entry*is_table;struct task*is_task;};
struct ipc_mqueue {union {struct {unsigned receiver_name;unsigned msgcount;}port;}data;};
struct ipc_port {unsigned ip_object;struct ipc_mqueue ip_messages;union{struct ipc_space*receiver;}data;};
struct header {unsigned msgh_bits,msgh_size;uintptr_t msgh_remote_port;unsigned msgh_local_port,msgh_voucher_port;int msgh_id;};
struct ipc_kmsg {struct header*ikm_header;};
__attribute__((noinline)) void ipc_kmsg_copyin(struct ipc_kmsg*k,struct ipc_space*s){}
__attribute__((noinline)) void ipc_mqueue_send(struct ipc_mqueue*q,struct ipc_kmsg*k){}
static void handler(int s){}
int main(int argc,char**argv){prctl(PR_SET_PTRACER,PR_SET_PTRACER_ANY);alarm(15);signal(SIGRTMIN+1,handler);signal(SIGTRAP,handler);
struct task task={.audit_token={{0,0,0,0,0,19,0,33}}};struct thread th={0};task.threads.next=task.threads.prev=&th.task_threads;th.task_threads.next=th.task_threads.prev=&task.threads;
struct ipc_entry table[32]={0};struct ipc_space space={32,table,&task};struct ipc_port port={1,{{{4867,0}}},{&space}};table[20].ie_object=&port;table[19].ie_object=&port;if(argc>3)task.threads.next=0;
struct header h={0,32,5123,1543,0,704};struct ipc_kmsg k={&h};
FILE*f=fopen(argv[1],"w");fclose(f);while(access(argv[2],F_OK))usleep(1000);raise(SIGRTMIN+1);__asm__ volatile("int3");ipc_kmsg_copyin(&k,&space);h.msgh_remote_port=(uintptr_t)&port;ipc_mqueue_send(&port.ip_messages,&k);*(volatile int*)0=1;}
'''
        (d/'fixture.c').write_text(source)
        subprocess.run(['cc','-static','-g','-O0','-o',str(d/'fixture'),str(d/'fixture.c')],capture_output=True,check=True)
        config=configure(d/'fixture');config.update(text_vm=0x400000,release_path=str(d/'go'))
        (d/'observer.gdb').write_text(render(config))
        child=subprocess.Popen([str(d/'fixture'),str(d/'ready'),str(d/'go'),*(['null-head'] if null_head else [])])
        try:
            deadline=time.monotonic()+4
            while not (d/'ready').exists() and time.monotonic()<deadline:time.sleep(.01)
            result=subprocess.run(['gdb','-q','-nx','-batch',str(d/'fixture'),'-p',str(child.pid),'-x',str(d/'observer.gdb')],capture_output=True,text=True,timeout=15)
            (d/'stdout').write_text(result.stdout);(d/'stderr').write_text(result.stderr)
            rows=[json.loads(l.removeprefix('XSIM_REGISTRATION_RESULT ')) for l in result.stdout.splitlines() if l.startswith('XSIM_REGISTRATION_RESULT ')]
            self.assertEqual(len(rows),1,result.stdout+result.stderr);record=rows[0]
            self.assertIsNone(record['error'],result.stdout+result.stderr);self.assertEqual(record['outcome'],'fault');self.assertEqual(len(record['traps']),1)
            copy,send=[e['state'] for e in record['events'] if 'state' in e]
            self.assertEqual(copy['name'],5123);self.assertEqual(send['receiver_name'],4867)
            self.assertIn(hex(send['port']),copy['entry']);self.assertIn('33',send['receiver_audit'])
            self.assertEqual(send['receiver_thread_list_uninitialized'],null_head)
            self.assertEqual(len(send['receiver_threads']),0 if null_head else 1)
            self.assertIn('detached',record['detach'].lower());child.wait(timeout=3);self.assertEqual(child.returncode,-signal.SIGSEGV)
        finally:
            if child.poll() is None:child.kill()
            child.wait()
