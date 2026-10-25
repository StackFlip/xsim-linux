"""Qualify exact signal/exit collector bytes using authored Linux children."""
import hashlib
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'tools'))
from observe_parent_unload import identity
import bootstrap_shutdown_tail as tail
SOURCE = ROOT/'tools/bootstrap_shutdown_tail.py'
CODE = r'''
#define _GNU_SOURCE
#include <sys/prctl.h>
#include <sys/resource.h>
#include <signal.h>
#include <stdio.h>
#include <unistd.h>
static volatile sig_atomic_t seen;
static void handler(int n){seen++;}
__attribute__((noinline)) void site(void){__asm__ volatile("nop");}
int main(int argc,char**argv){
 struct rlimit r={0,0};setrlimit(RLIMIT_CORE,&r);
 prctl(PR_SET_PTRACER,PR_SET_PTRACER_ANY,0,0,0);
 signal(SIGRTMIN+1,handler);signal(SIGTRAP,handler);signal(SIGTERM,handler);
 FILE*f=fopen(argv[1],"w");fputs("ready",f);fclose(f);
 while(access(argv[2],F_OK))usleep(1000);
 raise(SIGRTMIN+1);__asm__ volatile("int3");raise(SIGTERM);
 if(seen!=3)return 71;
 if(argv[3][0]=='f')*(volatile int*)0=7;
 if(argv[3][0]=='k')raise(SIGKILL);
 if(argv[3][0]=='e')return 23;
 while(1)pause();
}
'''

class BootstrapShutdownTailTests(unittest.TestCase):
    def test_exact_signals_trap_fault_and_terminal_wait(self):
        self.qualify('fault', signal.SIGSEGV)

    def test_exact_sigkill_terminal_wait(self):
        self.qualify('killed', signal.SIGKILL)

    def test_exact_exit_code_and_bounded_detach(self):
        self.qualify('exit', 23 << 8)
        self.qualify('bound', None)

    def test_kernel_collector_refuses_unjoined_targets(self):
        for targets in ([], [0], ['123'], [True]):
            with self.subTest(targets=targets), self.assertRaisesRegex(ValueError, 'joined host PIDs'):
                tail.kernel_signals(dict(target_host_pids=targets), '/unopened', '/unopened', 1)

    def qualify(self, mode, expected, kernel=False):
        base = Path(os.environ.get('XSIM_PARENT_STARTUP_TEST_ROOT', '/mnt/DATA/xsim-linux-cache/bootstrap-shutdown-tail-tests'))
        base.mkdir(parents=True, exist_ok=True)
        saved = Path(tempfile.mkdtemp(prefix='tail-'+mode+'-', dir=base))
        (saved/'fixture.c').write_text(CODE)
        cc = ['cc','-g','-O0','-no-pie',str(saved/'fixture.c'),'-o',str(saved/'fixture')]
        compiled = subprocess.run(cc, capture_output=True, text=True)
        self.assertEqual(compiled.returncode,0,compiled.stderr)
        symbols = subprocess.check_output(['nm','-n',str(saved/'fixture')],text=True)
        address = int(next(l.split()[0] for l in symbols.splitlines() if l.endswith(' site')),16)
        streams = [(saved/n).open('w') for n in ['fixture.stdout','fixture.stderr','observer.stdout','observer.stderr']]
        parent = subprocess.Popen([str(saved/'fixture'),str(saved/'ready'),str(saved/'go'),mode], stdout=streams[0],stderr=streams[1])
        observer = None
        commands = [dict(command=cc,exit_code=compiled.returncode,stdout=compiled.stdout,stderr=compiled.stderr)]
        start = time.monotonic()
        try:
            while not (saved/'ready').exists() and time.monotonic()-start<5:time.sleep(.002)
            raw = Path('/proc',str(parent.pid),'stat').read_text()
            state = identity(parent.pid,raw[raw.rindex(')')+2:].split()[19])
            target = dict(state,site=dict(name='fixture',image='fixture',address=address,vm_address=address),images={'fixture':dict(suffix=str(saved/'fixture'),sha256=hashlib.sha256((saved/'fixture').read_bytes()).hexdigest())})
            (saved/'config.json').write_text(json.dumps(dict(targets=[target],runtime_image_sha256='N/A authored fixture',provider_snapshot_sha256='N/A authored fixture')))
            command = [sys.executable,'-B',str(SOURCE),'--config',str(saved/'config.json'),'--output',str(saved/'capture'),'--seconds','1' if expected is None else '5']
            if kernel:
                self.assertEqual(expected, signal.SIGSEGV)
                config = dict(target_host_pids=[parent.pid], stop_file=str(saved/'stop'),
                              runtime_image_sha256='N/A authored fixture', provider_snapshot_sha256='N/A authored fixture')
                (saved/'config.json').write_text(json.dumps(config))
                command = ['docker','exec','--user','root',os.environ.get('XSIM_OBSERVER_TEST_CONTAINER','xsim-bootstrap'),
                           'python3','-B','/workspace/tools/bootstrap_shutdown_tail.py','--config',str(saved/'config.json'),
                           '--output',str(saved/'capture'),'--seconds','5','--tracefs',os.environ['XSIM_SIGNAL_TRACEFS']]
            observer = subprocess.Popen(command,stdout=streams[2],stderr=streams[3])
            while not (saved/'capture/armed.json').exists() and observer.poll() is None and time.monotonic()-start<5:time.sleep(.002)
            self.assertTrue((saved/'capture/armed.json').exists())
            (saved/'go').touch()
            if kernel:
                self.assertEqual(parent.wait(timeout=3), -signal.SIGSEGV)
                (saved/'stop').touch()
            self.assertEqual(observer.wait(timeout=9),0)
            record = json.loads((saved/'capture/observation.json').read_text())
            if kernel:
                self.assertEqual(record['outcome'], 'captured')
                self.assertTrue(record['instance_removed'])
                trace = (saved/'capture/trace.txt').read_text()
                for signo in (signal.SIGRTMIN+1, signal.SIGTRAP, signal.SIGTERM, signal.SIGSEGV):
                    self.assertRegex(trace, r'signal_generate: sig='+str(signo)+r' .*pid='+str(parent.pid)+r' ')
                self.assertIn('sys_tgkill(tgid:', trace)
                self.assertIn('sys_tgkill -> 0x0', trace)
                commands.append(dict(command=command,exit_code=observer.returncode))
                return
            self.assertEqual(record['remaining_traced_pids'],[])
            self.assertEqual([r['signal'] for r in record['events'] if r['kind']=='signal'],[signal.SIGRTMIN+1,signal.SIGTRAP,signal.SIGTERM]+([signal.SIGSEGV] if mode=='fault' else []))
            if expected is None:
                self.assertEqual(record['terminal_waits'],{})
                self.assertEqual(record['outcome'],'bounded-detach')
                self.assertIsNone(parent.poll())
                self.assertIn('TracerPid:\t0\n',Path('/proc',str(parent.pid),'status').read_text())
            else:
                # The fault's core bit is a real Linux wait property.
                terminal=record['terminal_waits'][str(parent.pid)]
                self.assertEqual(terminal & ~0x80, expected)
                self.assertEqual([r['raw_status'] for r in record['events'] if r['kind']=='exit-event'],[terminal])
                self.assertEqual(record['outcome'],'all-terminal-waits')
            commands.append(dict(command=command,exit_code=observer.returncode))
        finally:
            for process in [observer,parent]:
                if process is not None:
                    if process.poll() is None:process.kill()
                    process.wait(timeout=5)
            for stream in streams:stream.close()
            (saved/'receipt.json').write_text(json.dumps(dict(commands=commands,elapsed_seconds=time.monotonic()-start,source_sha256=hashlib.sha256(SOURCE.read_bytes()).hexdigest()),indent=2))
            print('SHUTDOWN_TAIL_QUALIFICATION '+str(saved),flush=True)

ATTACHED_CODE = r'''
#define _GNU_SOURCE
#include <pthread.h>
#include <sys/prctl.h>
#include <sys/resource.h>
#include <sys/wait.h>
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <unistd.h>
static volatile sig_atomic_t seen;
static void handler(int n){seen++;}
static void*worker(void*p){while(1)usleep(1000);return 0;}
extern int traced_kill(int,int);
extern int traced_wait(int,int*,int);
__asm__(".text\n.global traced_kill,send_site,send_return,traced_wait,wait_call,wait_result\n"
"traced_kill:\n push %rbp\n mov %rsp,%rbp\n send_site:\n call kill@PLT\n send_return:\n leave\n ret\n"
"traced_wait:\n push %rbp\n mov %rsp,%rbp\n wait_call:\n call waitpid@PLT\n wait_result:\n leave\n ret\n");
int main(int argc,char**argv){
 struct rlimit r={0,0};setrlimit(RLIMIT_CORE,&r);
 prctl(PR_SET_PTRACER,PR_SET_PTRACER_ANY,0,0,0);
 signal(SIGRTMIN+1,handler);signal(SIGTRAP,handler);signal(SIGTERM,handler);
 int child=fork();if(!child){signal(SIGTERM,SIG_DFL);while(1)pause();}
 pthread_t t;pthread_create(&t,0,worker,0);
 FILE*f=fopen(argv[1],"w");fprintf(f,"%d",child);fclose(f);
 while(access(argv[2],F_OK))usleep(1000);
 pthread_create(&t,0,worker,0);
 raise(SIGRTMIN+1);__asm__ volatile("int3");raise(SIGTERM);
 if(seen!=3)return 71;
 int result=traced_kill(child,SIGTERM),status=-1;int got=traced_wait(child,&status,0);
 f=fopen(argv[3],"w");fprintf(f,"%d %d %d",result,got,status);fclose(f);
 if(argv[4][0]=='k')raise(SIGKILL);
 *(volatile int*)0=7;
}
'''

class AttachedShutdownTailTests(unittest.TestCase):
    def test_exact_graph_handoff_signals_trap_wait_and_fault(self):
        self.qualify('fault', graph=True)
    def test_exact_attached_signals_trap_child_wait_and_fault(self):
        self.qualify('fault')

    def test_exact_attached_group_kill_keeps_final_main_wait(self):
        self.qualify('killed')

    def qualify(self, mode, graph=False):
        base=Path(os.environ.get('XSIM_PARENT_STARTUP_TEST_ROOT','/mnt/DATA/xsim-linux-cache/bootstrap-shutdown-tail-tests'))
        base.mkdir(parents=True,exist_ok=True)
        saved=Path(tempfile.mkdtemp(prefix='attached-'+mode+'-',dir=base));(saved/'fixture.c').write_text(ATTACHED_CODE)
        command=['cc','-g','-O0','-no-pie','-pthread',str(saved/'fixture.c'),'-o',str(saved/'fixture')]
        compiled=subprocess.run(command,capture_output=True,text=True);self.assertEqual(compiled.returncode,0,compiled.stderr)
        symbols={l.split()[2]:int(l.split()[0],16)for l in subprocess.check_output(['nm','-n',str(saved/'fixture')],text=True).splitlines()if len(l.split())==3 and l.split()[1].lower()=='t'}
        streams=[(saved/n).open('w')for n in ['fixture.stdout','fixture.stderr','observer.stdout','observer.stderr']]
        parent=subprocess.Popen([str(saved/'fixture'),str(saved/'ready'),str(saved/'go'),str(saved/'result'),mode],stdout=streams[0],stderr=streams[1]);observer=None;child=None;started=time.monotonic()
        try:
            while not(saved/'ready').exists()and time.monotonic()-started<3:time.sleep(.002)
            child=int((saved/'ready').read_text());raw=Path('/proc',str(parent.pid),'stat').read_text();ticks=raw[raw.rindex(')')+2:].split()[19]
            names=['send_site','send_return','wait_call','wait_result']
            sites=[dict(name=n,image='fixture',vm_address=symbols[n],**({'role':'send'}if n=='send_site'else{'role':'return'}if n=='send_return'else{}))for n in names]
            config=dict(attached_tail=True,qualification_only=True,pid=parent.pid,start_ticks=ticks,association_evidence='authored host fixture',exec_argv=['fixture'],wrapper_images={},images={'fixture':dict(suffix=str(saved/'fixture'),sha256=hashlib.sha256((saved/'fixture').read_bytes()).hexdigest())},phases=[dict(name='shutdown-tail',sites=sites)],send=dict(operation='kill',target_register='rdi',signal_register='rsi',return_register='rax'))
            if graph:config['attached_graph_tail']=True
            (saved/'config.json').write_text(json.dumps(config));argv=[sys.executable,'-B',str(SOURCE),'--config',str(saved/'config.json'),'--output',str(saved/'capture'),'--seconds','6']
            observer=subprocess.Popen(argv,stdout=streams[2],stderr=streams[3])
            while not(saved/'capture/tail-armed').exists()and observer.poll()is None and time.monotonic()-started<4:time.sleep(.002)
            self.assertTrue((saved/'capture/tail-armed').exists())
            (saved/'go').touch();self.assertEqual(observer.wait(timeout=10),0)
            d=json.loads((saved/'capture/observation.json').read_text());self.assertEqual(d['remaining_traced_tids'],[])
            hits=[e for e in d['events']if e['kind']=='hardware'];self.assertEqual([e['name']for e in hits],names)
            wait=hits[-1]['service_stop'];self.assertTrue(wait['paired']);self.assertEqual(wait['result_signed32'],child);self.assertEqual(wait['wait_status'],15)
            sent=next(e for e in d['events']if e['kind']=='return');self.assertEqual(sent['target'],child);self.assertEqual(sent['result_signed32'],0)
            signals=[e['signal']for e in d['events']if e['kind']=='signal'];self.assertIn(signal.SIGRTMIN+1,signals);self.assertIn(signal.SIGTRAP,signals);self.assertIn(signal.SIGTERM,signals)
            if mode=='fault':self.assertIn(signal.SIGSEGV,signals);self.assertEqual(d['outcome'],'fault-detach')
            else:
                terminal=[e for e in d['events']if e['kind']=='terminal'and e['tid']==parent.pid];self.assertEqual([e['raw_status']for e in terminal],[9]);self.assertEqual(d['outcome'],'parent-exited')
            self.assertEqual(parent.wait(timeout=3),-signal.SIGKILL if mode=='killed'else-signal.SIGSEGV)
        finally:
            for process in [observer,parent]:
                if process is not None:
                    if process.poll()is None:process.kill()
                    process.wait(timeout=5)
            if child:
                try:os.kill(child,signal.SIGKILL)
                except ProcessLookupError:pass
            for stream in streams:stream.close()
            (saved/'receipt.json').write_text(json.dumps(dict(compile_command=command,compile_exit=compiled.returncode,observer_command=argv if observer else None,observer_exit=observer.returncode if observer else None,elapsed_seconds=time.monotonic()-started,source_sha256=hashlib.sha256(SOURCE.read_bytes()).hexdigest()),indent=2))
            print('ATTACHED_TAIL_QUALIFICATION '+str(saved),flush=True)


class FullGraphTailTests(unittest.TestCase):
    def test_startup_syscall_volume_does_not_expand_shutdown_snapshots(self):
        observer=tail.GraphTail.__new__(tail.GraphTail)
        observer.record={'observed_pause_intervals':[]}
        observer.observed_stops={}
        observer.phase=-1
        with patch.object(tail.startup.Observer,'resume'):
            for _ in range(10000):
                observer.observed_stops[123]=time.monotonic_ns()
                observer.resume(123)
            self.assertLess(len(json.dumps(observer.record)),2048)
            observer.phase=4
            observer.observed_stops[123]=time.monotonic_ns()
            observer.resume(123)
        self.assertEqual(len(observer.record['observed_pause_intervals']),1)
        self.assertEqual(observer.record['observed_pause_intervals'][0]['tid'],123)

    def qualify(self, mode, operation='kill'):
        import test_parent_startup_observer as fixture
        with patch.object(fixture, 'SOURCE', SOURCE):
            fixture.ParentStartupObserverTests().qualify(mode, operation)

    def test_exact_full_observer_signals_trap_and_fault(self):
        self.qualify('fault', 'service_proc_terminate')

    def test_exact_full_observer_bounded_detach(self):
        self.qualify('bound')

    def test_exact_full_observer_main_terminal_sigkill(self):
        self.qualify('killed')
