"""Receiver qualification and failure-preserving observer checks."""
import sys
import unittest
from unittest.mock import patch
from tools import observe_display_bootstrap_owner as owner
from tools.observe_display_container_error import render
import contextlib, hashlib, json, subprocess, tempfile, time
from pathlib import Path
from tools import observe_display_identity_backend as observer
from tools.run_display_owned_server import identity
from tests.test_lsd_registration_observer import SOURCE

class OwnerTests(unittest.TestCase):
    def test_receive_contract(self):
        args=[0x80000000,0x703,0,16,0x03020000,1234,1234]
        self.assertTrue(owner.receive_valid(*args))
        for index,value in [(0,0),(1,0),(2,0x40000000),(3,2),(4,0x04020000),(4,0x03010000),(5,999)]:
            bad=args.copy();bad[index]=value
            self.assertFalse(owner.receive_valid(*bad),(index,value))

    def test_bad_header_retains_arguments_and_error(self):
        class Fake:
            @staticmethod
            def Value(a): raise RuntimeError('missing type')
        # A failed type cast must also preserve the independent input fields.
        with patch.dict(sys.modules,{'gdb':Fake}):
            # The actual header access failure is tested after a successful cast.
            Fake.Value=lambda a:type('V',(),{'cast':lambda self,t:self,'__getitem__':lambda self,k: (_ for _ in ()).throw(RuntimeError('bad header'))})()
            Fake.lookup_type=lambda n:type('T',(),{'pointer':lambda self:self})()
            r=owner.snapshot('send',101,202)
        self.assertEqual((r['first'],r['second']),(101,202))
        self.assertIn('header_address',r['errors']);self.assertFalse(r['receiver_valid'])

    def test_render_uses_qualified_helpers(self):
        s=render(owner.config('/tmp/fixture'))
        self.assertIn('owner_snapshot=snapshot',s)
        self.assertIn("values.get('owner') is None",s)
        self.assertNotIn('gdb.execute("call ',s)

    def test_missing_message_id_preserves_partial_header(self):
        class Header:
            def __int__(self): return 4096
            def __getitem__(self, name): raise RuntimeError('unavailable message id')
        class Value:
            def cast(self, kind): return self
            def __getitem__(self, name): return Header()
        class Type:
            def pointer(self): return self
        class Fake:
            @staticmethod
            def Value(address): return Value()
            @staticmethod
            def lookup_type(name): return Type()
        with patch.dict(sys.modules, {'gdb': Fake}):
            row = owner.snapshot('send', 101, 202)
        self.assertEqual((row['first'], row['second']), (101, 202))
        self.assertEqual(row['header_address'], 4096)
        self.assertIn('message_id', row['errors'])
        self.assertFalse(row['receiver_valid'])

class OwnerLiveTests(unittest.TestCase):
    def test_multithread_signals_trap_fault_wait_and_detach(self):
        with contextlib.nullcontext(tempfile.mkdtemp(prefix='display-identity-backend-',dir='/mnt/DATA/xsim-linux-cache/r53-fixtures')) as tmp:
            print('qualification fixture: '+tmp,file=sys.stderr)
            d=Path(tmp)
            source=SOURCE.replace('#include <signal.h>','#include <signal.h>\n#include <pthread.h>\nstatic void* worker(void*x){while(1)usleep(1000);return 0;}')
            source=source.replace('alarm(20);','pthread_t t;pthread_create(&t,0,worker,0);alarm(20);')
            (d/'fixture.c').write_text(source)
            subprocess.run(['cc','-static','-pthread','-g','-O0',str(d/'fixture.c'),'-o',str(d/'fixture')],check=True,capture_output=True)
            symbols={l.split()[2]:int(l.split()[0],16) for l in subprocess.check_output(['nm',str(d/'fixture')],text=True).splitlines() if len(l.split())==3}
            c=dict(bootstrap_owner=True,image=str(d/'fixture'),sha256=hashlib.sha256((d/'fixture').read_bytes()).hexdigest(),text_vm=0x400000,fat_offset=0,initial=['path'],stages=dict(path=dict(vm=symbols['fixture_path'],once=False,capture=dict(path='string(rdx)',owner="owner_snapshot('send',rdi,rsi)"))),release_path=str(d/'go'))
            child=subprocess.Popen([str(d/'fixture'),str(d/'ready'),str(d/'go'),'fault'],stdout=subprocess.PIPE,stderr=subprocess.PIPE)
            try:
                deadline=time.monotonic()+5
                while not (d/'ready').exists() and time.monotonic()<deadline:time.sleep(.01)
                self.assertGreaterEqual(len(list(Path('/proc',str(child.pid),'task').iterdir())),2)
                code='import json,sys;sys.path.insert(0,sys.argv[5]);from tools.observe_display_container_error import attach;attach(int(sys.argv[1]),sys.argv[2],10,sys.argv[3],config_override=json.loads(sys.argv[4]))'
                run=subprocess.run([sys.executable,'-c',code,str(child.pid),str(d),identity(child.pid)['birth'],json.dumps(c),str(Path(observer.__file__).parent)],capture_output=True,text=True,timeout=25)
                self.assertEqual(run.returncode,0,run.stdout+run.stderr)
                stdout,stderr=child.communicate(timeout=5)
                (d/'fixture.stdout').write_bytes(stdout);(d/'fixture.stderr').write_bytes(stderr)
                self.assertEqual(child.returncode,-11);self.assertIn(b'handled=2',stdout)
                row=json.loads((d/'command.json').read_text());self.assertTrue(row['echild'])
                result=[json.loads(l.split(' ',1)[1]) for l in (d/'gdb.stdout').read_text().splitlines() if l.startswith('XSIM_REGISTRATION_RESULT ')][0]
                self.assertIsNone(result['error']);self.assertEqual(len(result['traps']),1)
                self.assertIn('detach',result);self.assertEqual(result['outcome'],'fault')
                self.assertTrue((d/'ready.json').exists())
            finally:
                if child.poll() is None:child.kill()
                child.communicate()

class TransferTests(unittest.TestCase):
    def test_only_actual_kernel_complex_send_descriptor_is_decoded(self):
        raw=bytearray(52);raw[:4]=(0x80000012).to_bytes(4,'little');raw[28:32]=(504).to_bytes(4,'little');raw[32:36]=(1).to_bytes(4,'little');raw[36:44]=(0x1234567890).to_bytes(8,'little');raw[46]=17
        self.assertEqual(owner.transferred_port(raw.hex()),0x1234567890)
        raw[46]=19;self.assertIsNone(owner.transferred_port(raw.hex()))
        self.assertIsNone(owner.transferred_port('00'))

def fill_return_site(binary):
    lines=subprocess.check_output(['objdump','-d','--no-show-raw-insn',str(binary)],text=True).splitlines()
    calls=[i for i,l in enumerate(lines) if 'call' in l and '<dtape_kqchan_mach_port_fill>' in l]
    assert len(calls)==1,calls
    return int(lines[calls[0]+1].split(':')[0],16)

class TransactionLiveTests(unittest.TestCase):
    def test_selected_task_process_and_kmsg_real_signals_fault_and_timeout(self):
        import os, signal
        source = r'''
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <unistd.h>
#include <sys/prctl.h>
#include <memory>
#include <string.h>
struct token {unsigned val[8];};
struct task {token audit_token;};
struct dtape_task {void *context;unsigned saved_pid;task xnu_task;};
namespace DarlingServer {struct Process {int _pid,_nspid;dtape_task *_dtapeTask;};}
struct ipc_space {task *is_task;};
struct header {unsigned msgh_bits,msgh_size,msgh_remote_port,msgh_local_port,msgh_voucher_port,msgh_id;};
struct ipc_kmsg {header *ikm_header;};
namespace DarlingServer {
struct Thread;
struct Call {std::weak_ptr<Thread> _thread;struct MachMsgOverwrite;};
struct Call::MachMsgOverwrite:Call {struct {unsigned long msg;int option;unsigned send_size,rcv_size,rcv_name;unsigned long rcv_msg;} _body;};
struct Thread {int _tid;std::shared_ptr<Process> _process;std::shared_ptr<Call> _activeCall;std::shared_ptr<Thread> _impersonating;};
}
thread_local std::shared_ptr<DarlingServer::Thread> currentThreadVar;
extern "C" __attribute__((noinline)) int copyoutmsg(void*s,unsigned long d,unsigned n){memmove((void*)d,s,n);return 0;}
extern "C" __attribute__((noinline)) void put(ipc_kmsg*k,int options,unsigned long destination){copyoutmsg(k->ikm_header,destination,48);}
extern "C" __attribute__((noinline)) void dequeue(void*q,ipc_kmsg*k){asm volatile("nop");}
extern "C" __attribute__((noinline)) void retire(ipc_kmsg*k){asm volatile("nop");}
static volatile sig_atomic_t handled;
static void handler(int s){handled++;}
extern "C" __attribute__((noinline)) void copyin(ipc_kmsg*k,ipc_space*s){asm volatile("nop");}
extern "C" __attribute__((noinline)) void send(void*q,ipc_kmsg*k){asm volatile("nop");}
struct kevent_qos_s {unsigned long ident;short filter;unsigned short flags;unsigned fflags;long data;unsigned long udata,ext[4];};
struct dserver_kqchan_reply_mach_port_read_t {struct {unsigned number,code;} header;kevent_qos_s kev;};
static char fixture_mode;
struct channel {dtape_task*task;struct {struct {unsigned long kei_ext[4];} kn_kevent;} knote;};
extern "C" __attribute__((noinline)) bool dtape_kqchan_mach_port_fill(channel*kqchan,dserver_kqchan_reply_mach_port_read_t*reply,unsigned long default_buffer,unsigned long default_buffer_size,ipc_kmsg*k){
 if(k){put(k,0,default_buffer);retire(k);}if(k&&fixture_mode=='h'){auto w=currentThreadVar;w->_impersonating=std::make_shared<DarlingServer::Thread>(*w->_impersonating);w->_impersonating->_activeCall.reset();}reply->kev.ext[0]=default_buffer;reply->kev.ext[1]=48;return true;
}
extern "C" __attribute__((noinline)) bool kqchan_read(channel*ch,dserver_kqchan_reply_mach_port_read_t*reply,unsigned long buffer,unsigned long size,ipc_kmsg*k){
 return dtape_kqchan_mach_port_fill(ch,reply,buffer,size,k);
}
int main(int argc,char**argv){
 fixture_mode=argv[3][0];alarm(20);prctl(PR_SET_PTRACER,PR_SET_PTRACER_ANY,0,0,0);
 signal(SIGRTMIN+1,handler);signal(SIGTRAP,handler);
 dtape_task dt={};DarlingServer::Process p={getpid(),125,&dt};dt.context=&p;dt.saved_pid=125;dt.xnu_task.audit_token.val[5]=125;dt.xnu_task.audit_token.val[7]=169;
 ipc_space space={&dt.xnu_task};struct {header h;char name[24];} message={{0,48,0,0,0,0x40000324},"com.apple.diagnosticd"};ipc_kmsg k={&message.h};
 auto t=std::make_shared<DarlingServer::Thread>();auto c=std::make_shared<DarlingServer::Call::MachMsgOverwrite>();
 t->_tid=getpid();t->_process=std::make_shared<DarlingServer::Process>(p);t->_activeCall=c;c->_thread=t;c->_body.msg=123;c->_body.send_size=48;currentThreadVar=t;
 FILE*f=fopen(argv[1],"w");fprintf(f,"%d",getpid());fclose(f);
 while(access(argv[2],F_OK))usleep(1000);
 raise(SIGRTMIN+1);asm volatile("int3");copyin(&k,&space);send(0,&k);dequeue(0,&k);auto w=std::make_shared<DarlingServer::Thread>();w->_tid=-1;w->_process=std::make_shared<DarlingServer::Process>(p);w->_process->_pid=-1;w->_impersonating=t;currentThreadVar=w;dt.context=t->_process.get();char destination[128]={};channel ch={&dt,{}};dtape_task wrong={};if(fixture_mode=='w')ch.task=&wrong;dserver_kqchan_reply_mach_port_read_t reply={};kqchan_read(&ch,&reply,(unsigned long)destination,sizeof(destination),&k);auto other=std::make_shared<DarlingServer::Thread>(*t);w->_impersonating=other;kqchan_read(&ch,&reply,(unsigned long)destination,sizeof(destination),nullptr);w->_impersonating=t;kqchan_read(&ch,&reply,(unsigned long)destination,sizeof(destination),nullptr);memset(destination,0,sizeof(destination));copyin(&k,&space);send(0,&k);dequeue(0,&k);t->_process->_pid=-1;put(&k,0,(unsigned long)destination);
 printf("handled=%d\n",handled);fflush(stdout);
 if(argv[3][0]=='s')while(1)pause();
 *(volatile int*)0=1;
}
'''
        for mode in ('fault','stay','wrong','handoff'):
            d=Path(tempfile.mkdtemp(prefix='transaction-',dir='/mnt/DATA/xsim-linux-cache/r53-fixtures'))
            print('transaction fixture: '+str(d),file=sys.stderr)
            (d/'fixture.cpp').write_text(source)
            if os.environ.get('XSIM_TRANSACTION_FIXTURE'):
                import shutil
                cached=Path(os.environ['XSIM_TRANSACTION_FIXTURE'])
                self.assertEqual((cached/'fixture.cpp').read_text(),source)
                shutil.copy2(cached/'fixture',d/'fixture')
                symbols=json.loads((cached/'symbols.json').read_text())
            else:
                subprocess.run(['c++','-g','-O0','-no-pie',str(d/'fixture.cpp'),'-o',str(d/'fixture')],check=True,capture_output=True)
                symbols={l.split()[2]:int(l.split()[0],16) for l in subprocess.check_output(['nm',str(d/'fixture')],text=True).splitlines() if len(l.split())==3}
                # The installed server has one fill call; the fixture's single
                # call in kqchan_read supplies the same static return site.
                symbols['fill_return_site']=fill_return_site(d/'fixture')
                (d/'symbols.json').write_text(json.dumps(symbols))
            child=subprocess.Popen([str(d/'fixture'),str(d/'ready'),str(d/'go'),mode],stdout=subprocess.PIPE,stderr=subprocess.PIPE)
            try:
                deadline=time.monotonic()+5
                while not (d/'ready').exists() and time.monotonic()<deadline:time.sleep(.01)
                birth=identity(child.pid)['birth']
                selected=dict(pid=child.pid,birth=birth,pid_namespace=Path('/proc/%d/ns/pid'%child.pid).readlink().as_posix(),thread=[child.pid,child.pid,0],selected=dict(message=123,send_size=48))
                (d/'selected-send.json').write_text(json.dumps(selected))
                c=owner.transaction_config(d/'selected-send.json')
                c.update(image=str(d/'fixture'),sha256=hashlib.sha256((d/'fixture').read_bytes()).hexdigest(),text_vm=0x400000,release_path=str(d/'go'))
                for kind in ('copyin','send','put','free','dequeue','copyout'):c['stages'][kind]['vm']=symbols['retire' if kind=='free' else 'copyoutmsg' if kind=='copyout' else kind]
                c['stages']['fill_return']['vm']=symbols['fill_return_site']
                code='import json,sys;from tools.observe_display_container_error import attach;attach(int(sys.argv[1]),sys.argv[2],3,sys.argv[3],config_override=json.loads(sys.argv[4]))'
                run=subprocess.run([sys.executable,'-c',code,str(child.pid),str(d),birth,json.dumps(c)],capture_output=True,text=True,timeout=20)
                self.assertEqual(run.returncode,1 if mode in ('wrong','handoff') else 0,run.stderr)
                lines=(d/'gdb.stdout').read_text().splitlines()
                events=[json.loads(l.split(' ',1)[1]) for l in lines if l.startswith('XSIM_REGISTRATION_EVENT ')]
                result=[json.loads(l.split(' ',1)[1]) for l in lines if l.startswith('XSIM_REGISTRATION_RESULT ')][0]
                if mode in ('wrong','handoff'):
                    self.assertIn('wrong task owner' if mode=='wrong' else 'changed receiver owner',result['error'])
                    self.assertIn('detach',result)
                    out,err=child.communicate(timeout=5)
                    (d/'fixture.stdout').write_bytes(out);(d/'fixture.stderr').write_bytes(err)
                    self.assertEqual(child.returncode,-signal.SIGSEGV)
                    self.assertIn(b'handled=2',out)
                    continue
                self.assertIsNone(result['error']);self.assertIn('detach',result)
                self.assertEqual(len(result['traps']),1)
                events=[e for e in events if e['kind'] in ('copyin','send','put','free','dequeue','copyout','copyout_return','fill_return')]
                self.assertEqual([e['kind'] for e in events],['copyin','send','dequeue','put','copyout','copyout_return','free','fill_return','fill_return'])
                self.assertEqual(events[7]['owner']['kind'],'fill_return')
                self.assertTrue(events[7]['owner']['reply_matches_fill'])
                self.assertTrue(events[4]['owner']['fill']['contained'])
                # The wrong-owner fill is ignored; the same owner's later fill is a refill candidate.
                self.assertEqual(events[8]['owner']['kind'],'owner_fill')
                self.assertEqual(events[8]['owner']['ext'][0],events[4]['owner']['copyout']['destination'])
                self.assertEqual(events[8]['owner']['owner']['tid'],child.pid)
                self.assertTrue(events[4]['owner']['copyout']['source_bytes'].startswith('00000000300000'))
                a,b=[e['owner'] for e in events[:2]]
                self.assertEqual(a['kmsg_pointer'],b['kmsg_pointer'])
                self.assertEqual(a['call_context']['birth'],birth)
                self.assertGreater(events[3]['owner']['destination'],0)
                self.assertEqual(events[3]['owner']['delivery_context']['pid'],-1)
                self.assertEqual(events[3]['owner']['receiver_owner']['pid'],child.pid)
                self.assertEqual(events[5]['owner']['status'],0)
                self.assertEqual(events[4]['owner']['copyout']['destination'],events[7]['owner']['ext'][0])
                self.assertFalse(events[7]['owner']['kmsg_live'])
                self.assertEqual(events[7]['owner']['status'],1)
                self.assertFalse(events[6]['owner']['lifetime']['live'])
                if mode=='stay':
                    self.assertIsNone(child.poll());child.terminate()
                out,err=child.communicate(timeout=5)
                (d/'fixture.stdout').write_bytes(out);(d/'fixture.stderr').write_bytes(err)
                self.assertIn(b'handled=2',out)
                if mode=='fault':self.assertEqual(child.returncode,-signal.SIGSEGV)
            finally:
                if child.poll() is None:child.kill()
                child.communicate()

class SelectedOwnershipRefusals(unittest.TestCase):
    def test_wrong_call_birth_and_same_payload_occurrences(self):
        import copy
        selected=dict(pid=1,birth='2',pid_namespace='ns',thread=[1,3,0],selected=dict(message=4,send_size=5))
        context=dict(pid=1,birth='2',pid_namespace='ns',tid=3,body=dict(msg=4,send_size=5),call_thread=6,thread=6,call=7)
        self.assertTrue(owner.selected_call(context,selected))
        for key,value in [('birth','9'),('tid',9),('call_thread',9)]:
            wrong=copy.deepcopy(context);wrong[key]=value
            self.assertFalse(owner.selected_call(wrong,selected))
        wrong=copy.deepcopy(context);wrong['body']['msg']=9
        self.assertFalse(owner.selected_call(wrong,selected))
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'selection.json';path.write_text(json.dumps(selected))
            row=dict(header_bytes=b'com.apple.diagnosticd\0'.hex())
            previous=owner._transaction
            try:
                owner._transaction=None
                with patch.dict(sys.modules,{'gdb':object()}), patch.object(owner,'snapshot',return_value=row), patch.object(owner,'call_context',return_value=context):
                    owner.transaction_snapshot('copyin',100,200,path)
                    with self.assertRaisesRegex(ValueError,'ambiguous'):
                        owner.transaction_snapshot('copyin',101,200,path)
                    with patch.object(owner,'call_context',return_value=dict(context,call=99)):
                        with self.assertRaisesRegex(ValueError,'wrong Call'):
                            owner.transaction_snapshot('send',0,100,path)
                    owner.transaction_snapshot('free',100,0,path)
                    # Address reuse cannot revive the retired message.
                    self.assertIsNone(owner.transaction_snapshot('send',0,100,path))
                    self.assertIsNone(owner.transaction_snapshot('put',100,0,path))
            finally: owner._transaction=previous

class CopyoutRefusals(unittest.TestCase):
    def test_wrong_owner_and_retired_destination(self):
        previous=owner._transaction
        try:
            owner._transaction=dict(live=True,put=True,worker=1,destination=2,receiver_owner={'thread':3})
            with patch.dict(sys.modules,{'gdb':object()}), patch.object(owner,'delivery_context',return_value={'thread':1}), patch.object(owner,'impersonated_owner',return_value={'thread':4}):
                with self.assertRaisesRegex(ValueError,'owner changed'):
                    owner.copyout_snapshot('copyout',10,2,48)
            owner._transaction['live']=False
            with patch.dict(sys.modules,{'gdb':object()}):
                self.assertIsNone(owner.copyout_snapshot('copyout',10,2,48))
        finally: owner._transaction=previous

class FillReturnRefusals(unittest.TestCase):
    def fake(self, worker, impersonating, rsp):
        class V(dict):
            def __int__(self): return self['_value']
            def __getitem__(self, k): return dict.__getitem__(self, k)
        thread=V(_value=worker,_impersonating=V(_M_ptr=V(_value=impersonating)))
        values={'currentThreadVar':V(_M_ptr=thread),'$rsp':rsp}
        return type('G',(),{'parse_and_eval':staticmethod(lambda e: values[e])})
    def test_thread_handoff_wrong_owner_and_recycled_fill(self):
        previous=owner._transaction
        receiver={'thread':3,'pid':5,'tid':6,'birth':'7','thread_birth':'8'}
        try:
            # Before copyout return no fill can be the selected one.
            owner._transaction=dict(fill={'cfa':9},worker=1,receiver_owner=receiver,live=False)
            with patch.dict(sys.modules,{'gdb':self.fake(1,3,9)}):
                self.assertIsNone(owner.fill_return_snapshot(1))
            owner._transaction['copyout_status']=0
            # Another worker or another activation is not the selected fill return.
            for worker,rsp in ((2,9),(1,10)):
                with patch.dict(sys.modules,{'gdb':self.fake(worker,3,rsp)}):
                    self.assertIsNone(owner.fill_return_snapshot(1))
            # The selected activation returning with a changed owner refuses.
            with patch.dict(sys.modules,{'gdb':self.fake(1,3,9)}),patch.object(owner,'impersonated_owner',return_value=dict(receiver,thread=4)):
                with self.assertRaisesRegex(ValueError,'thread'):
                    owner.fill_return_snapshot(1)
            # After retirement, other impersonated Threads and same-pointer recycled
            # Threads of another Linux thread are not refill candidates; the bound holds.
            owner._transaction.update(fill_retired=True,owner_fills=[])
            with patch.dict(sys.modules,{'gdb':self.fake(2,4,0)}):
                self.assertIsNone(owner.fill_return_snapshot(1))
            with patch.dict(sys.modules,{'gdb':self.fake(2,3,0)}),patch.object(owner,'impersonated_owner',return_value=dict(receiver,tid=60,thread_birth='80')):
                self.assertIsNone(owner.fill_return_snapshot(1))
            owner._transaction['owner_fills']=[{}]*4
            with patch.dict(sys.modules,{'gdb':self.fake(2,3,0)}):
                self.assertIsNone(owner.fill_return_snapshot(1))
        finally: owner._transaction=previous

class InstalledFillLayout(unittest.TestCase):
    def test_selected_channel_extent_field_without_attachment(self):
        command=['gdb','-q','-nx','-batch','/mnt/DATA/xsim-linux-cache/display-lsd-r10/capsule/darlingserver',
            '-ex','ptype ((struct knote*)0)->kn_kevent.kei_ext']
        # Loading the frozen debug ELF can exceed 10 seconds during full discovery.
        result=subprocess.run(command,capture_output=True,text=True,timeout=60)
        self.assertEqual(result.returncode,0,result.stdout+result.stderr)
        self.assertIn('[4]',result.stdout)

class HandoffJoin(unittest.TestCase):
    D=0x7a4100001000; DMSG=0x7f8c00002000
    def chain(self):
        owner=dict(pid=10,tid=11,birth='5',thread_birth='6',thread=1)
        wire='12110000ac000000'
        backend=[dict(kind='copyout',monotonic_ns=100,owner=dict(kind='copyout',owner=owner,copyout=dict(source=1,destination=self.D,size=240,source_bytes=wire+'ff'))),
                 dict(kind='copyout_return',monotonic_ns=110,owner=dict(kind='copyout_return',status=0)),
                 dict(kind='free',monotonic_ns=115,owner=dict(kind='free')),
                 dict(kind='fill_return',monotonic_ns=120,owner=dict(kind='fill_return',ext=[self.D,240,0,0]))]
        birth=dict(ptid=[10,11,0],start_ticks='6');handler=dict(ptid=[10,12,0],start_ticks='7')
        receiver=[dict(kind='diagnostic_merge',monotonic_ns=130,thread=[10,11,0],birth=birth,hdr=self.D,wire=dict(bytes=wire)),
                  dict(kind='diagnostic_created',monotonic_ns=131,thread=[10,11,0],birth=birth,hdr=self.D,dmsg=self.DMSG,destructor=0),
                  dict(kind='diagnostic_receive',monotonic_ns=140,thread=[10,12,0],receiver_birth=handler,dispatch_message=self.DMSG,wire=dict(address=self.DMSG+0x58)),
                  dict(kind='diagnostic_decoded',monotonic_ns=141,birth=handler,routine=804),
                  dict(kind='diagnostic_backend_error',monotonic_ns=142,birth=handler,error=3)]
        return backend,receiver
    def test_chain_joins_across_thread_handoff(self):
        r=owner.handoff_join(*self.chain())
        self.assertTrue(r['joined'],r);self.assertIsNone(r['missing_edge'])
    def failing(self,backend,receiver):
        return owner.handoff_join(backend,receiver)['missing_edge']
    def test_wrong_owner_thread(self):
        b,r=self.chain();r[0]=dict(r[0],thread=[10,13,0],birth=dict(ptid=[10,13,0],start_ticks='6'))
        r[1]=dict(r[1],birth=r[0]['birth'])
        self.assertEqual(self.failing(b,r),'merge_owner_thread')
    def test_recycled_copyout_buffer(self):
        b,r=self.chain();b.append(dict(kind='fill_return',monotonic_ns=125,owner=dict(kind='owner_fill',ext=[self.D+24,48,0,0])))
        self.assertEqual(self.failing(b,r),'no_refill_before_merge')
        b,r=self.chain();b.append(dict(kind='fill_return',monotonic_ns=135,owner=dict(kind='owner_fill',ext=[self.D,48,0,0])))
        self.assertTrue(owner.handoff_join(b,r)['joined'])
        b,r=self.chain();b+=[dict(kind='fill_return',monotonic_ns=121+n,owner=dict(kind='owner_fill',ext=[0x1000,48,0,0])) for n in range(4)]
        self.assertEqual(self.failing(b,r),'no_refill_before_merge')
    def test_recycled_message_object(self):
        b,r=self.chain();r.insert(2,dict(kind='diagnostic_dispose',monotonic_ns=135,dmsg=self.DMSG))
        self.assertEqual(self.failing(b,r),'object_live_until_handler')
    def test_handler_holds_another_object(self):
        b,r=self.chain();r[2]=dict(r[2],dispatch_message=self.DMSG+0x100,wire=dict(address=self.DMSG+0x158))
        self.assertEqual(self.failing(b,r),'handler_receives_object')
        b,r=self.chain();r[1]=dict(r[1],destructor=1)
        self.assertEqual(self.failing(b,r),'message_object_created')
    def test_merge_before_selected_reply_or_other_destination(self):
        b,r=self.chain();r[0]=dict(r[0],monotonic_ns=118)
        self.assertEqual(self.failing(b,r),'merge_after_selected_reply')
        b,r=self.chain();r[0]=dict(r[0],hdr=self.D+8);r[1]=dict(r[1],hdr=self.D+8)
        self.assertEqual(self.failing(b,r),'merge_reads_copyout_destination')
    def test_missing_reply_and_failed_copyout(self):
        b,r=self.chain();b.pop()
        self.assertEqual(self.failing(b,r),'selected_fill_reply')
        b,r=self.chain();b[1]['owner']['status']=5
        self.assertEqual(self.failing(b,r),'selected_copyout')
