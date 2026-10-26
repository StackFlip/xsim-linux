import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import tempfile
import time
import unittest
from tools import observe_mapdb_carrier_consume as observer
from tests.test_mapdb_carrier_receive_observer import CODE

FIXTURE = r'''
#define _GNU_SOURCE
#include <dlfcn.h>
#include <signal.h>
#include <stdint.h>
#include <sys/prctl.h>
#include <sys/resource.h>
#include <sys/socket.h>
#include <pthread.h>
#include <stdio.h>
#include <unistd.h>
static int handled;
static void handler(int n){handled++;}
struct event {uint64_t ident;int16_t filter;uint16_t flags;int qos;uint64_t udata;unsigned fflags,xflags;int64_t data;uint64_t ext[4];};
static void *lib;
__attribute__((noinline)) long upper(unsigned long id,struct event*in,int n,struct event*out,int cap,void*data,unsigned long*available,unsigned flags){if(cap)out[0]=(struct event){334,-8,0x181,0,0x123,0,0,333,{0,0,0,0}};return cap?1:-45;}
__attribute__((noinline)) void drain(struct event *event){
 void (*send)(int,struct msghdr*)=dlsym(lib,"rpc_send");
 void (*recv)(struct msghdr*,long)=dlsym(lib,"rpc_receive");
 uint32_t request[]={38,123,456,2,0,0,2,0,4096,333,0,0,0,0,0};
 struct iovec iov={request,sizeof(request)};struct msghdr msg={.msg_iov=&iov,.msg_iovlen=1};send(9,&msg);
 int reply[]={38,0x10004003};iov.iov_base=reply;iov.iov_len=sizeof(reply);recv(&msg,sizeof(reply));
}
__attribute__((noinline)) void callback(unsigned long *id,struct event **events,int *count){drain(*events);}
__attribute__((noinline)) long route_leaf(long n){asm volatile("nop");return n+1;}
__attribute__((noinline)) long route_path(long n){long v=0;while(n>0){v+=route_leaf(n--);}long (*volatile fn)(long)=route_leaf;return fn(v);}
static void *run(void *p){struct event out;upper(1,0,0,&out,1,0,0,0x401);upper(1,0,0,0,0,0,0,0x403);drain(&out);return 0;}
__attribute__((noinline)) void unused_site(void){asm volatile("nop");}
int main(int n,char **v){
 struct rlimit r={0,0};setrlimit(RLIMIT_CORE,&r);prctl(PR_SET_PTRACER,PR_SET_PTRACER_ANY,0,0,0);
 signal(SIGRTMIN+1,handler);signal(SIGTRAP,handler);lib=dlopen(v[1],RTLD_NOW);if(!lib)return 81;
 FILE*f=fopen(v[2],"wx");fprintf(f,"%d",getpid());fclose(f);
 while(access(v[3],F_OK))usleep(1000);
 raise(SIGRTMIN+1);asm volatile("int3");
 pthread_t t;pthread_create(&t,0,run,0);pthread_join(t,0);
 // In the fault test no selected callback runs. The fault is delivered while traced.
 if(v[5][0]=='s'){struct event out={333,-8,0x181,0,0x123,0,0,333,{0,0,0,0}},*ptr=&out;int count=1;unsigned long id=42;callback(&id,&ptr,&count);}
 if(v[5][0]=='r'){route_path(3);route_path(0);}
 pthread_create(&t,0,run,0);pthread_join(t,0);usleep(100000);raise(SIGRTMIN+1);asm volatile("int3");
 f=fopen(v[4],"wx");fprintf(f,"%d",handled);fclose(f);
 *(volatile int*)0=1;return 0;
}
'''


class ConsumeObserverTests(unittest.TestCase):
    def test_import_stub_and_service_launch_keep_actual_return_pair(self):
        tables = {'parent': {0x1000199d6: {}, 0x10003c8b8: {}}}
        self.assertFalse(observer.follow_call(dict(image='parent', vm_address=0x100042d3c), 'call', tables))
        self.assertFalse(observer.follow_call(dict(image='parent', vm_address=0x1000199d6), 'call', tables))
        self.assertTrue(observer.follow_call(dict(image='parent', vm_address=0x10003c8b8), 'indirect-call', tables))

    def test_imported_tail_call_pairs_original_caller_stack(self):
        obj = observer.Observer.__new__(observer.Observer)
        pair = dict(pc=0x1234, rsp=0x2010)
        obj.routes = {7: dict(calls=[pair])}
        obj.word = lambda address: 0x1234
        armed = []
        obj.route_arm = lambda tid, pcs: armed.append((tid, pcs))
        obj.route_return(7, dict(rsp=0x2008))
        self.assertEqual(obj.routes[7]['paired_return'], pair)
        self.assertEqual(armed, [(7, [0x1234])])
        obj.routes[7]['calls'] = [pair]
        with self.assertRaisesRegex(ValueError, 'return operand mismatch'):
            obj.route_return(7, dict(rsp=0x2000))

    def test_service_label_and_pid_witness_are_bounded(self):
        obj = observer.Observer.__new__(observer.Observer)
        raw = b'com.apple.lsd\0'
        class Capture:
            def read(self, address, size):
                self.assert_size = size
                return raw[address - 0x1480:address - 0x1480 + size]
        obj.capture = Capture()
        obj.word = lambda address, size: {0x1128: 0, 0x13a0: 193}[address]
        self.assertEqual(obj.service_state(0x1000), dict(service=0x1000, label='com.apple.lsd',
                         label_hex=b'com.apple.lsd'.hex(), pid_128=0, pid_3a0=193))
        raw = b'x' * 257
        with self.assertRaisesRegex(ValueError, 'bounded original layout'):
            obj.service_state(0x1000)

    def test_production_refuses_missing_fresh_join(self):
        with self.assertRaises((KeyError, ValueError)):
            observer.validate(dict(pid=1, start_ticks=1, association_evidence='x', exec_argv=['x'],
                                   phases=[dict(name='mapped', sites=[dict(name='x', vm_address=1)])],
                                   images={}, wrapper_images={}))

    def test_unrelated_rpc_volume_is_counted_without_records(self):
        class Capture:
            def message(self, pointer):return (58).to_bytes(4, 'little') + b'\0' * 20
            def hit(self, *args):raise AssertionError('unrelated RPC must not consume recorder capacity')
        obj=observer.Observer.__new__(observer.Observer)
        obj.config=dict(receive_name=333);obj.counts={};obj.suppressed_rpcs={};obj.capture=Capture()
        for _ in range(10000):obj.hit('rpc-send',1,dict(rsi=123))
        self.assertEqual(obj.suppressed_rpcs,{'rpc-send:58':10000})

    def exercise(self, mode='fault', limit=8192):
        root = Path('/mnt/DATA/xsim-linux-cache/bootstrap-mapdb-carrier-handler-20261025-r50/qualification')
        root.mkdir(parents=True, exist_ok=True)
        saved = Path(tempfile.mkdtemp(prefix='consume-', dir=root))
        commands=[]
        def run(argv):
            t=time.monotonic();p=subprocess.run(argv,capture_output=True,text=True,timeout=20)
            commands.append(dict(command=argv,exit_code=p.returncode,stdout=p.stdout,stderr=p.stderr,elapsed_seconds=time.monotonic()-t))
            self.assertEqual(p.returncode,0,p.stderr);return p.stdout
        (saved/'fixture.c').write_text(FIXTURE);(saved/'code.S').write_text(CODE)
        run(['cc','-g','-O0','-fno-omit-frame-pointer','-fcf-protection=none','-no-pie','-pthread',str(saved/'fixture.c'),'-ldl','-o',str(saved/'fixture')])
        run(['cc','-nostdlib','-shared',str(saved/'code.S'),'-o',str(saved/'code.so')])
        def symbols(path):return {a[2]:int(a[0],16)for line in run(['nm','-n',str(path)]).splitlines()if len(a:=line.split())==3 and a[1].lower()=='t'}
        fs,ss=symbols(saved/'fixture'),symbols(saved/'code.so')
        argv=[str(saved/'fixture'),str(saved/'code.so'),str(saved/'ready'),str(saved/'gate'),str(saved/'signals'),mode]
        parent=driver=None
        try:
            parent=subprocess.Popen(argv)
            deadline=time.monotonic()+5
            while not (saved/'ready').exists() and time.monotonic()<deadline:time.sleep(.01)
            self.assertTrue((saved/'ready').exists())
            raw=Path('/proc',str(parent.pid),'stat').read_text()
            # A real synchronous upper event switches to its caller. For this
            # fixture use a different selected name until the explicit callback.
            cfg=dict(qualification_only=True,pid=parent.pid,start_ticks=raw[raw.rindex(')')+2:].split()[19],
                     association_evidence='same Popen birth after real dlopen',exec_argv=argv,
                     images={'fixture':dict(suffix=str(saved/'fixture'),sha256=observer.sha256(saved/'fixture')),
                             'rpc':dict(suffix=str(saved/'code.so'),sha256=observer.sha256(saved/'code.so'))},
                     wrapper_images={},receive_name=333 if mode.startswith('selected') else 444,record_limit=limit,max_events=4096,
                     phases=[dict(name='mapped',sites=[dict(name=n,image='fixture',vm_address=fs[s])for n,s in
                         [('upper-id','upper'),('callback','callback'),('lower-after','unused_site')]])],
                     focus_sites=[dict(name='drain',image='fixture',vm_address=fs['drain']),
                                  dict(name='rpc-send',image='rpc',vm_address=ss['rpc_send']),
                                  dict(name='rpc-recv',image='rpc',vm_address=ss['rpc_recv'])])
            # Authenticate rpc text before a dynamic callback phase.
            cfg['phases'][0]['sites'].append(dict(name='upper-qos',image='rpc',vm_address=ss['kevent_entry']))
            if mode=='selected-global':
                cfg.update(qualification_followup=True, global_sites=[*cfg['focus_sites'][1:],dict(name='callback',image='fixture',vm_address=fs['callback'])])
            if mode=='route':
                disassembly=run(['objdump','-d','--insn-width=16',str(saved/'fixture')])
                (saved/'disassembly').write_text(disassembly)
                cfg['route_tables']={'fixture':dict(path=str(saved/'disassembly'),sha256=observer.sha256(saved/'disassembly'))}
                cfg['phases'][0]['sites']=[dict(name='qualification-route',image='fixture',vm_address=fs['route_path']),*cfg['focus_sites'][1:]]
            observer.validate(cfg);(saved/'config.json').write_text(json.dumps(cfg))
            command=[sys.executable,'-B',str(Path(observer.__file__).resolve()),'--config',str(saved/'config.json'),'--output',str(saved/'capture'),'--seconds','8']
            with (saved/'stdout').open('w') as out,(saved/'stderr').open('w') as err:
                t=time.monotonic();driver=subprocess.Popen(command,stdout=out,stderr=err)
                deadline=time.monotonic()+5
                while not (saved/'capture/mapped-armed').exists() and driver.poll() is None and time.monotonic()<deadline:time.sleep(.01)
                self.assertTrue((saved/'capture/mapped-armed').exists(),(saved/'stderr').read_text())
                (saved/'gate').touch()
                code=driver.wait(timeout=12)
                commands.append(dict(command=command,exit_code=code,elapsed_seconds=time.monotonic()-t))
            self.assertEqual(code,1 if limit<8192 else 0,(saved/'capture/observation.json').read_text())
            self.assertEqual(parent.wait(timeout=5),-signal.SIGSEGV)
            state=json.loads((saved/'capture/observation.json').read_text())
            self.assertEqual(state['remaining_traced_tids'],[])
            self.assertNotIn('stop_all_error',state);self.assertNotIn('detach_errors',state)
            self.assertEqual((saved/'signals').read_text(),'4')
            if limit<8192:
                self.assertTrue(state['censored']);self.assertIn('record cap',state['error']);return
            self.assertEqual(state['pre_mapping_syscall_stops'],0)
            self.assertTrue(any(e['kind']=='clone'for e in state['events']))
            rows=[json.loads(line)for line in (saved/'capture/consume.jsonl').read_text().splitlines()]
            if mode=='route':
                self.assertEqual(sum(r['kind']=='route-completed' for r in rows),2)
                self.assertTrue(any(r['kind']=='route-branch-outcome' for r in rows))
                self.assertTrue(any(r['kind']=='route-call-return' for r in rows))
                self.assertTrue(any(r['kind']=='route-indirect-operand' for r in rows))
            else:
                self.assertTrue(any(r['kind']=='upper-return' and r['result']==-45 for r in rows))
            if mode=='selected-global':
                self.assertEqual(state['outcome'],'fault-detach')
                self.assertTrue(any(r['kind']=='global-receive-arm'for r in rows))
                self.assertGreaterEqual(len({r['tid']for r in rows if r['kind']=='rpc-send'}),2)
            if mode=='selected':
                self.assertEqual(state['outcome'],'selected-continuation-return-detach')
                self.assertTrue(any(r['kind']=='rpc-recv' and r.get('code')==0x10004003 for r in rows))
                self.assertTrue(any(r['kind']=='dispatch-drain-return' for r in rows))
            if mode=='fault':
                self.assertEqual(state['outcome'],'fault-detach')
                self.assertEqual([e['signal']for e in state['events']if e['kind']=='signal'],[signal.SIGRTMIN+1,signal.SIGTRAP,signal.SIGRTMIN+1,signal.SIGTRAP,signal.SIGSEGV])
        finally:
            for p in (driver,parent):
                if p and p.poll() is None:p.kill();p.wait(timeout=5)
            (saved/'commands.json').write_text(json.dumps(commands,indent=2)+'\n')

    def test_mapped_clone_signals_trap_fault_detach(self):self.exercise()
    def test_bounded_exhaustion_detaches(self):self.exercise(limit=1)

    def test_selected_callback_paired_rpc_and_actual_return(self):self.exercise(mode="selected")

    def test_global_receive_threads_and_continuation_boundary(self):self.exercise(mode="selected-global")
    def test_global_arm_exhaustion_detaches(self):self.exercise(mode="selected-global",limit=6)

    def test_original_instruction_routes_and_dynamic_returns_before_fault(self):self.exercise(mode='route')

    def test_selected_request_result_ends_after_retaining_pair(self):
        obj=observer.Observer.__new__(observer.Observer)
        obj.config=dict(receive_name=333);obj.route_tables={'fixture':{}};obj.selected_calls=set();obj.record={}
        rows=[];obj.row=lambda kind,**fields:rows.append(dict(kind=kind,**fields))
        obj.append_capture('rpc-send',call_id=7,request=dict(number=38,arguments=dict(option=2,rcv_name=334)))
        obj.append_capture('rpc-recv',call_id=7,code=0)
        self.assertEqual(obj.selected_calls,set())
        obj.append_capture('rpc-send',call_id=8,request=dict(number=38,arguments=dict(option=2,rcv_name=333)))
        with self.assertRaises(InterruptedError):obj.append_capture('rpc-recv',call_id=8,code=0x10004003)
        self.assertEqual([r['kind']for r in rows[-2:]],['rpc-recv','selected-consuming-result'])
        self.assertEqual(obj.record['outcome'],'selected-consuming-result-detach')
