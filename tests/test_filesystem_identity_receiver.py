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
    def test_minimal_rpc_signals_fault(self):
        self.test_identity_delivery_signals_fault(minimal_rpc=True)

    def test_queue_budget_reopens_at_focus(self):
        from tools.observe_filesystem_identity_receiver import retain_queue_event
        counts={}
        self.assertEqual([retain_queue_event((1,2),counts,False) for _ in range(6)],[True]*4+[False]*2)
        self.assertTrue(retain_queue_event((1,2),counts,True))
        self.assertTrue(retain_queue_event((3,4),counts,False))

    def test_route_excludes_unrelated_nonzero_receives(self):
        from tools.observe_filesystem_identity_receiver import route_matches
        self.assertFalse(route_matches(99,0,{10,20}))
        self.assertTrue(route_matches(10,0,{10,20}))
        self.assertTrue(route_matches(99,20,{10,20}))

    def test_identity_delivery_signals_fault(self,minimal_rpc=False):
        with tempfile.TemporaryDirectory(dir='/mnt/DATA/xsim-linux-cache') as d:
            out=Path(d);src=out/'fixture.c';binary=out/'fixture'
            src.write_text(r'''
#include <stdint.h>
#include <signal.h>
#include <stdio.h>
#include <unistd.h>
#include <sys/prctl.h>
struct ipc_space; struct task {struct {unsigned val[8];} audit_token;struct ipc_space *itk_space;};
struct dtape_task; namespace DarlingServer {struct Process {int _pid;int _nspid;struct dtape_task *_dtapeTask;};}
struct ipc_entry {void *ie_object;unsigned ie_bits;};
struct ipc_space {struct task *is_task;unsigned is_table_size;struct ipc_entry *is_table;};
struct waitq {uint64_t waitq_set_id;};
struct waitq_set {uint64_t wqset_id;};
struct ipc_mqueue {union {struct {struct waitq waitq;unsigned receiver_name;} port;struct {struct waitq_set setq;} pset;} data;};
struct ipc_pset {struct ipc_mqueue ips_messages;};
struct ipc_object {unsigned io_bits;};
struct ipc_port {struct ipc_object ip_object;struct ipc_mqueue ip_messages;struct {struct ipc_space *receiver;} data;};
struct lt_elem {struct {uint64_t id;} lt_id;unsigned lt_bits;};
struct waitq_link {struct lt_elem wqte;union {struct {struct waitq_set *wql_set;} wql_wqs;struct {uint64_t left_setid,right_setid;} wql_link;};};
struct link_table {struct lt_elem **table;unsigned nelem,elem_sz,slab_shift,slab_msk;} g_wqlinktable;
struct thread {struct task *task;struct {struct {unsigned state;void*kmsg;} receive;} saved;};
__attribute__((noinline)) int ipc_mqueue_add(struct ipc_mqueue*q,struct ipc_mqueue*s,void*a,void*b){q->data.port.waitq.waitq_set_id=(1ull<<18)|1;return 0;}
__attribute__((noinline)) int ipc_mqueue_remove(struct ipc_mqueue*q,struct ipc_mqueue*s){q->data.port.waitq.waitq_set_id=0;return 0;}
__attribute__((noinline)) int ipc_mqueue_receive_on_thread(struct ipc_mqueue*q,unsigned option,unsigned size,unsigned timeout,int intr,struct thread*t){t->saved.receive.state=7;return 3;}
__attribute__((noinline)) void ipc_mqueue_select_on_thread(struct ipc_mqueue*q,struct ipc_mqueue*s,unsigned option,unsigned size,struct thread*t){t->saved.receive.state=0;}

typedef struct dtape_task {void *context;struct task xnu_task;} dtape_task_t;
struct header {unsigned long msgh_remote_port;int msgh_id;unsigned msgh_size;};
struct ipc_kmsg {struct header *ikm_header;};
__attribute__((noinline)) int ipc_port_alloc(struct ipc_space*s,unsigned flags,unsigned*name,struct ipc_port**port){*name=513;*port=(struct ipc_port*)s->is_table[2].ie_object;return 0;}
__attribute__((noinline)) int ipc_object_copyout(struct ipc_space*s,void*object,unsigned type,unsigned flags,void*ctx,void*guard,unsigned*name){*name=513;return 0;}
__attribute__((noinline)) int ipc_right_copyin(struct ipc_space*s,unsigned name,void*e,unsigned type,unsigned flags,void**object){*object=s->is_table[2].ie_object;return 0;}
__attribute__((noinline)) int ipc_kmsg_copyin(struct ipc_kmsg*k,struct ipc_space*s){return 0;}
__attribute__((noinline)) int ipc_mqueue_send(void*q,struct ipc_kmsg*k){return 0;}
__attribute__((noinline)) int ipc_kmsg_copyout(struct ipc_kmsg*k,struct ipc_space*s){return 0;}
namespace DarlingServer {
struct Thread {struct {Process *_M_ptr;} _process;int _nstid;};
struct Call {struct MachMsgOverwrite {struct {Thread *_M_ptr;} _thread;struct {int number,pid,tid,architecture;} _header;struct {uint64_t msg;int option;unsigned send_size,rcv_size,rcv_name,timeout,priority;uint64_t rcv_msg;} _body;
__attribute__((noinline)) void processCall(){asm volatile("" ::: "memory");}
__attribute__((noinline)) void _sendReply(int result){asm volatile("" ::: "memory");}
};};}
volatile sig_atomic_t count;void h(int s){count++;}
int main(int c,char**v){prctl(PR_SET_PTRACER,PR_SET_PTRACER_ANY,0,0,0);signal(SIGRTMIN+1,h);signal(SIGTRAP,h);FILE*f=fopen(v[1],"w");fclose(f);while(access(v[2],F_OK))usleep(1000);
dtape_task_t dt={0};DarlingServer::Process process={getpid(),777,&dt};dt.context=&process;DarlingServer::Thread rt={{&process},777};DarlingServer::Call::MachMsgOverwrite call={{&rt},{38,777,777,1},{123,3,24,4096,513,0,0,0}};struct task &t=dt.xnu_task;t.audit_token.val[5]=777;struct ipc_entry e[8]={0};struct ipc_space s={&t,8,e};struct ipc_pset ps={};ps.ips_messages.data.pset.setq.wqset_id=(1ull<<18)|1;struct waitq_link links[2]={};links[1].wqte.lt_id.id=(1ull<<18)|1;links[1].wqte.lt_bits=(1u<<31)|(1u<<29)|1;links[1].wql_wqs.wql_set=&ps.ips_messages.data.pset.setq;struct lt_elem*slab=(struct lt_elem*)links;g_wqlinktable={&slab,2,sizeof(struct waitq_link),12,4095};t.itk_space=&s;struct thread th={&t,{}};struct ipc_port p={0};p.data.receiver=&s;p.ip_messages.data.port.receiver_name=513;e[2].ie_object=&p;e[2].ie_bits=0x20000;
call._body.rcv_size=0;call.processCall();unsigned name;struct ipc_port*allocated;void*object;ipc_port_alloc(&s,0,&name,&allocated);ipc_object_copyout(&s,&p,16,0,0,0,&name);ipc_right_copyin(&s,513,&e[2],16,0,&object);
call._body.msg=(uint64_t)&p;call._body.rcv_msg=(uint64_t)&p;call._body.rcv_size=sizeof(p);call.processCall();call._sendReply(0);
ipc_mqueue_add(&p.ip_messages,&ps.ips_messages,0,0);int mids[]={404,404,418,504,518,704,705,804,805};int ordinal=0;for(int mid:mids){ordinal++;p.ip_messages.data.port.receiver_name=512+ordinal;e[2].ie_bits=(ordinal<<24)|0x20000;struct header header={513,mid,sizeof(header)};struct ipc_kmsg k={&header};ipc_kmsg_copyin(&k,&s);header.msgh_remote_port=(unsigned long)&p;ipc_mqueue_send(&p.ip_messages,&k);ipc_mqueue_add(&p.ip_messages,&ps.ips_messages,0,0);ipc_mqueue_receive_on_thread(&ps.ips_messages,2,0,0,0,&th);ipc_mqueue_select_on_thread(&p.ip_messages,&ps.ips_messages,2,0,&th);ipc_kmsg_copyout(&k,&s);}ipc_mqueue_remove(&p.ip_messages,&ps.ips_messages);raise(SIGRTMIN+1);__asm__ volatile("int3");printf("handled=%d\n",count);fflush(stdout);*(volatile int*)0=1;}
''')
            subprocess.run(['g++','-g','-O0','-no-pie',str(src),'-o',str(binary)],check=True,capture_output=True)
            p=subprocess.Popen([str(binary),str(out/'ready'),str(out/'go')],stdout=subprocess.PIPE,stderr=subprocess.PIPE)
            try:
                deadline=time.monotonic()+5
                while not (out/'ready').exists() and time.monotonic()<deadline:time.sleep(.01)
                stat=Path('/proc',str(p.pid),'stat').read_text()
                config=dict(retained_schema=str(out/'retained-schema.json'),right_history=minimal_rpc,minimal_rpc=minimal_rpc,rpc_suffix='/fixture',directory=d,starttime=stat[stat.rindex(')')+2:].split()[19],sha256=hashlib.sha256(binary.read_bytes()).hexdigest(),seconds=5,helper_suffix='/fixture',fixture_go=str(out/'go'))
                r=subprocess.run(['gdb','-q','-nx','-batch','-p',str(p.pid),'-x',str(Path(__file__).resolve().parents[1]/'tools/observe_filesystem_identity_receiver.py')],env={**os.environ,'XSIM_RECEIVER_CONFIG':json.dumps(config)},capture_output=True,text=True,timeout=15)
                rows=[json.loads(l) for l in (out/'events.jsonl').read_text().splitlines()]
                self.assertFalse([r for r in rows if r['kind']=='error'],str(rows)+r.stderr)
                kinds=['copyin','copyin_return','send','copyout','copyout_return','detach','observer_costs']+(['rpc_entry','rpc_reply'] if minimal_rpc else ['add_return','remove_return','receive_return','select_return'])
                for kind in kinds:self.assertIn(kind,[r['kind'] for r in rows])
                costs=next(r['costs'] for r in rows if r['kind']=='observer_costs')
                self.assertGreater(costs['copyin']['stops'],0)
                if minimal_rpc:
                    rpc=next(r for r in rows if r['kind']=='rpc_entry' and r.get('receive_queue'));reply=next(r for r in rows if r['kind']=='rpc_reply')
                    self.assertEqual(rpc['pid'],p.pid);self.assertEqual(rpc['guest_tid'],777)
                    self.assertEqual(rpc['call'],reply['call']);self.assertEqual(reply['result'],0)
                    self.assertEqual(rpc['receive_right']['object'],next(r['right_after']['object'] for r in rows if r['kind']=='port_alloc_return'))
                    self.assertEqual(rpc['receive_space'],next(r['entry']['task']['space'] for r in rows if r['kind']=='right_copyout'))
                    self.assertTrue(reply['received_mach_bytes'])
                    for kind in ['port_alloc_return','right_copyout_return','right_copyin_return']:self.assertIn(kind,[r['kind'] for r in rows])
                schema=json.loads((out/'retained-schema.json').read_text())
                self.assertEqual(schema['owner']['linux_pid'],p.pid)
                self.assertEqual(schema['selection']['id'],705)
                self.assertGreater(schema['table_pointer'],0)
                copies=[r['entry'] for r in rows if r['kind']=='copyout']
                self.assertEqual([v['send_join']['copyin_ordinal'] for v in copies],list(range(1,10)))
                sends=[r['entry'] for r in rows if r['kind']=='send' and r['entry']['id']==404]
                self.assertEqual(len(sends),2)
                self.assertEqual(sends[0]['kmsg'],sends[1]['kmsg'])
                self.assertNotEqual(sends[0]['copyin']['copyin_ordinal'],sends[1]['copyin']['copyin_ordinal'])
                self.assertNotEqual(sends[0]['receiver_right']['generation'],sends[1]['receiver_right']['generation'])
                send=next(r['entry'] for r in rows if r['kind']=='send')
                self.assertEqual(send['membership']['nodes'][0]['actual_id'],(1<<18)|1)
                self.assertFalse(send['membership']['nodes'][0].get('stale'))
                if not minimal_rpc:
                    receive=next(r for r in rows if r['kind']=='receive_return')
                    self.assertEqual(receive['result'],3)
                    self.assertEqual(receive['entry']['args']['rdx'],0)
                    self.assertNotEqual(bytes.fromhex(send['receiver']['process']['cmdline']).split(b'\0')[0],b'/sbin/launchd')
                    self.assertIn('return_backtrace',receive)
                    self.assertIn('ipc_mqueue_receive_on_thread',receive['entry']['backtrace'])
                    selection=next(r for r in rows if r['kind']=='select_return')
                    self.assertIsNone(selection['result'])
                    self.assertEqual(selection['queue_after']['root'],(1<<18)|1)
                    self.assertIn('state = 7',receive['state_after']['saved'])
                    if not minimal_rpc:self.assertEqual(next(r for r in rows if r['kind']=='remove_return')['membership_after']['root'],0)
                self.assertEqual(send['port'],send['copyin']['right']['object'])
                self.assertEqual(send['receiver']['audit'][5],777)
                self.assertEqual(send['receiver']['linux_pid'],p.pid)
                self.assertEqual({r['entry']['id'] for r in rows if r['kind']=='copyout_return'},{404,418,504,518,704,705,804,805})
                self.assertIn('NSpid:',send['receiver']['process']['status'])
                self.assertEqual(send['receiver']['process']['pid_namespace'],os.readlink('/proc/self/ns/pid'))
                self.assertEqual(send['receiver']['process']['exe_sha256'],hashlib.sha256(binary.read_bytes()).hexdigest())
                self.assertEqual([r['signal'] for r in rows if r['kind']=='signal'],[5,11])
                stdout,stderr=p.communicate(timeout=5);self.assertEqual(p.returncode,-11);self.assertIn(b'handled=2',stdout)
            finally:
                if p.poll() is None:p.kill();p.wait()

    def test_retained_right_actual_storage_and_owner_refusals(self):
        import ctypes
        from tools.observe_filesystem_identity_receiver import sample_retained_right
        class Entry(ctypes.Structure):
            _fields_=[('object',ctypes.c_uint64),('bits',ctypes.c_uint32)]
        active=ctypes.c_uint32(0x80000000);table=(Entry*3)();table[2].object=ctypes.addressof(active);table[2].bits=0x01010003
        pointer=ctypes.c_uint64(ctypes.addressof(table));count=ctypes.c_uint32(3)
        stat=Path('/proc/self/stat').read_text();birth=stat[stat.rindex(')')+2:].split()[19]
        schema=dict(owner=dict(linux_pid=os.getpid(),process=dict(stat=stat)),server_pid=os.getpid(),server_birth=birth,
                    server_sha256=hashlib.sha256(Path('/proc/self/exe').read_bytes()).hexdigest(),selection=dict(copyin_ordinal=1),
                    table_pointer=ctypes.addressof(pointer),table_size=ctypes.addressof(count),entry_size=ctypes.sizeof(Entry),
                    object_offset=Entry.object.offset,bits_offset=Entry.bits.offset,active_offset=0)
        result=sample_retained_right(schema,513,os.getpid(),birth)['sample']
        self.assertEqual((result['generation'],result['name_generation'],result['right_type'],result['urefs']),(1,1,1,3))
        self.assertTrue(result['object_active']);self.assertEqual(result['object'],ctypes.addressof(active))
        self.assertTrue(result['generation_matches_name']);self.assertFalse(result['selected_send_once_live'])
        table[2].bits=0x01040001
        result=sample_retained_right(schema,513,os.getpid(),birth)['sample']
        self.assertEqual((result['generation'],result['name_generation'],result['right_type'],result['urefs']),(1,1,4,1))
        self.assertTrue(result['generation_matches_name']);self.assertTrue(result['selected_send_once_live'])
        table[2].bits=0x02040001
        result=sample_retained_right(schema,513,os.getpid(),birth)['sample']
        self.assertEqual((result['generation'],result['name_generation'],result['bits']),(2,1,0x02040001))
        self.assertTrue(result['object_active']);self.assertEqual(result['object'],ctypes.addressof(active))
        self.assertFalse(result['generation_matches_name']);self.assertFalse(result['selected_send_once_live'])
        table[2].bits=0x01040001
        active.value=0
        self.assertFalse(sample_retained_right(schema,513,os.getpid(),birth)['sample']['object_active'])
        self.assertFalse(sample_retained_right(schema,513,os.getpid(),birth)['sample']['selected_send_once_live'])
        with self.assertRaisesRegex(ValueError,'owner lifetime'):sample_retained_right(schema,513,os.getpid()+1,birth)
        with self.assertRaisesRegex(ValueError,'server lifetime'):sample_retained_right({**schema,'server_birth':'0'},513,os.getpid(),birth)
        with self.assertRaisesRegex(ValueError,'table bound'):sample_retained_right(schema,4097,os.getpid(),birth)
        with self.assertRaisesRegex(ValueError,'table bound'):sample_retained_right(schema,-1,os.getpid(),birth)
