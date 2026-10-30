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

class TransactionLiveTests(unittest.TestCase):
    def test_selected_task_process_and_kmsg_real_signals_fault_and_timeout(self):
        import os, signal
        source = r'''
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <unistd.h>
#include <sys/prctl.h>
struct token {unsigned val[8];};
struct task {token audit_token;};
struct dtape_task {void *context;unsigned saved_pid;task xnu_task;};
namespace DarlingServer {struct Process {int _pid,_nspid;dtape_task *_dtapeTask;};}
struct ipc_space {task *is_task;};
struct header {unsigned msgh_bits,msgh_size,msgh_remote_port,msgh_local_port,msgh_voucher_port,msgh_id;};
struct ipc_kmsg {header *ikm_header;};
static volatile sig_atomic_t handled;
static void handler(int s){handled++;}
extern "C" __attribute__((noinline)) void copyin(ipc_kmsg*k,ipc_space*s){asm volatile("nop");}
extern "C" __attribute__((noinline)) void send(void*q,ipc_kmsg*k){asm volatile("nop");}
int main(int argc,char**argv){
 alarm(20);prctl(PR_SET_PTRACER,PR_SET_PTRACER_ANY,0,0,0);
 signal(SIGRTMIN+1,handler);signal(SIGTRAP,handler);
 dtape_task dt={};DarlingServer::Process p={getpid(),125,&dt};dt.context=&p;dt.saved_pid=125;dt.xnu_task.audit_token.val[5]=125;dt.xnu_task.audit_token.val[7]=169;
 ipc_space space={&dt.xnu_task};header h={0,24,0,0,0,0x40000324};ipc_kmsg k={&h};
 FILE*f=fopen(argv[1],"w");fprintf(f,"%d",getpid());fclose(f);
 while(access(argv[2],F_OK))usleep(1000);
 raise(SIGRTMIN+1);asm volatile("int3");copyin(&k,&space);send(0,&k);
 printf("handled=%d\n",handled);fflush(stdout);
 if(argv[3][0]=='s')while(1)pause();
 *(volatile int*)0=1;
}
'''
        for mode in ('fault','stay'):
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
                subprocess.run(['c++','-g','-O0','-static',str(d/'fixture.cpp'),'-o',str(d/'fixture')],check=True,capture_output=True)
                symbols={l.split()[2]:int(l.split()[0],16) for l in subprocess.check_output(['nm',str(d/'fixture')],text=True).splitlines() if len(l.split())==3}
                (d/'symbols.json').write_text(json.dumps(symbols))
            child=subprocess.Popen([str(d/'fixture'),str(d/'ready'),str(d/'go'),mode],stdout=subprocess.PIPE,stderr=subprocess.PIPE)
            try:
                deadline=time.monotonic()+5
                while not (d/'ready').exists() and time.monotonic()<deadline:time.sleep(.01)
                birth=identity(child.pid)['birth']
                selected=dict(pid=child.pid,birth=birth,pid_namespace=Path('/proc/%d/ns/pid'%child.pid).readlink().as_posix())
                (d/'selected-send.json').write_text(json.dumps(selected))
                c=owner.transaction_config(d/'selected-send.json')
                c.update(image=str(d/'fixture'),sha256=hashlib.sha256((d/'fixture').read_bytes()).hexdigest(),text_vm=0x400000,release_path=str(d/'go'))
                for kind in ('copyin','send'):c['stages'][kind]['vm']=symbols[kind]
                code='import json,sys;from tools.observe_display_container_error import attach;attach(int(sys.argv[1]),sys.argv[2],3,sys.argv[3],config_override=json.loads(sys.argv[4]))'
                run=subprocess.run([sys.executable,'-c',code,str(child.pid),str(d),birth,json.dumps(c)],capture_output=True,text=True,timeout=20)
                self.assertEqual(run.returncode,0,run.stderr)
                lines=(d/'gdb.stdout').read_text().splitlines()
                events=[json.loads(l.split(' ',1)[1]) for l in lines if l.startswith('XSIM_REGISTRATION_EVENT ')]
                result=[json.loads(l.split(' ',1)[1]) for l in lines if l.startswith('XSIM_REGISTRATION_RESULT ')][0]
                self.assertIsNone(result['error']);self.assertIn('detach',result)
                self.assertEqual(len(result['traps']),1)
                events=[e for e in events if e['kind'] in ('copyin','send')]
                self.assertEqual([e['kind'] for e in events],['copyin','send'])
                a,b=[e['owner'] for e in events]
                self.assertEqual(a['kmsg_pointer'],b['kmsg_pointer'])
                self.assertTrue(a['sender_process']['reciprocal'])
                self.assertEqual(a['sender_process']['birth'],birth)
                self.assertEqual(a['sender_process']['audit'][5::2],[125,169])
                if mode=='stay':
                    self.assertIsNone(child.poll());child.terminate()
                out,err=child.communicate(timeout=5)
                (d/'fixture.stdout').write_bytes(out);(d/'fixture.stderr').write_bytes(err)
                self.assertIn(b'handled=2',out)
                if mode=='fault':self.assertEqual(child.returncode,-signal.SIGSEGV)
            finally:
                if child.poll() is None:child.kill()
                child.communicate()
