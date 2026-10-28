"""Host-only exact same-PID FIFO -> exec -> manual text mmap qualification.

All fixtures are authored; no container or original Apple image is used.
Every attempt is retained on DATA. No broad suite is launched here.
"""
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT/'tools/observe_parent_startup.py'
SPEC = importlib.util.spec_from_file_location('startup_observer',SOURCE)
OBSERVER = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(OBSERVER)
BASE = '/mnt/DATA/xsim-linux-cache/native-signal-source-route-20261024-r4/observer-work/startup-qualification'
WRAPPER = r'''
#define _GNU_SOURCE
#include <sys/prctl.h>
#include <sys/stat.h>
#include <fcntl.h>
#include <stdio.h>
#include <string.h>
#include <unistd.h>
__attribute__((noinline)) void wrapper_site(void){__asm__ volatile("nop");}
int main(int argc,char **argv){
 if(argc>2&&!strcmp(argv[1],"--relay")){execv(argv[2],argv+2);return 81;}
 prctl(PR_SET_PTRACER,PR_SET_PTRACER_ANY,0,0,0);
 char ready[4096];snprintf(ready,sizeof(ready),"%s.pending",argv[1]);
 FILE *f=fopen(ready,"wx");fprintf(f,"%d",getpid());fclose(f);
 if(rename(ready,argv[1]))return 82;
 wrapper_site();int fd=open(argv[2],O_RDONLY);char value[22]={0};
 int count=0,n;while(count<21&&(n=read(fd,value+count,21-count))>0)count+=n;
 close(fd);if(strcmp(value,"XSIM_STARTUP_RELEASE\n"))return 79;
 execv(argv[3],argv+3);return 80;
}
'''
CODE = r'''
.text
.global fixture_entry,guard_site,signal_call,signal_return,create_call,create_return
.global handler_site,activation_site,activation_return,callback_site,send_site,send_return,worker_site,skip_site
.type fixture_entry,@function
fixture_entry:
 push %rbx
 mov %rdi,%rbx
 call *0(%rbx)
guard_site:
 nop
 cmpq $0,8(%rbx)
 je skip_site
 mov %rbx,%rdi
signal_call:
 call *16(%rbx)
signal_return:
 nop
create_call:
 call *24(%rbx)
create_return:
 nop
handler_site:
 nop
 call activation_helper
activation_return:
 nop
 jmp callback_site
skip_site:
 nop
 call *32(%rbx)
callback_site:
 nop
 mov 48(%rbx),%edi
 mov $15,%esi
send_site:
 call *40(%rbx)
send_return:
 nop
 pop %rbx
 ret
worker_site:
 nop
 ret
.rept 16
 nop
.endr
activation_helper:
activation_site:
 jmp *32(%rbx)
.rept 32
 nop
.endr
.section .note.GNU-stack,"",@progbits
'''
LOADER = r'''
#define _GNU_SOURCE
#include <elf.h>
#include <fcntl.h>
#include <pthread.h>
#include <signal.h>
#include <stdatomic.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <sys/prctl.h>
#include <sys/resource.h>
#include <sys/wait.h>
#include <unistd.h>
static int handled;
static volatile sig_atomic_t child_handled;
static char *stage,*go,*result,*mode;
static atomic_int worker_ready;
static void (*worker_probe)(void);
static void handler(int n){handled++;}
static void child_handler(int n){child_handled=1;}
static void *worker(void *p){worker_probe();atomic_store(&worker_ready,1);while(1)usleep(1000);return 0;}
static void signals(void){
 pthread_t thread;pthread_create(&thread,0,worker,0);
 while(!atomic_load(&worker_ready))usleep(1000);
 raise(SIGRTMIN+1);__asm__ volatile("int3");raise(SIGTERM);
}
static void fake_signal(void *p){__asm__ volatile("");}
static void *fake_create(void){return (void*)0x12345678;}
static void activate(void){FILE*f=fopen(stage,"w");fputs("active",f);fclose(f);while(access(go,F_OK))usleep(1000);}
__attribute__((noinline)) void child_site(void){__asm__ volatile("nop");}
struct context {void (*signals)(void);unsigned long guard;void (*set_signal)(void*);void *(*create)(void);void (*activate)(void);int (*send)(int,int);unsigned long pid;int output;};
static int service_terminate(int *pid,void *a,void *b,int*out){*out=-777;int r=kill(*pid,SIGTERM);if(!r)*out=SIGTERM;return r;}
int main(int argc,char **argv){
 struct rlimit limit={0,0};setrlimit(RLIMIT_CORE,&limit);
 prctl(PR_SET_PTRACER,PR_SET_PTRACER_ANY,0,0,0);
 mode=argv[2];stage=argv[3];go=argv[4];result=argv[5];
 signal(SIGRTMIN+1,handler);signal(SIGTRAP,handler);signal(SIGTERM,handler);
 signal(SIGCHLD,child_handler);
 int pid=fork();if(!pid){signal(SIGTERM,SIG_DFL);prctl(PR_SET_PTRACER,PR_SET_PTRACER_ANY,0,0,0);while(1)pause();}
 FILE*f=fopen(argv[6],"w");fprintf(f,"%d",pid);fclose(f);
 int fd=open(argv[1],O_RDONLY);Elf64_Ehdr h;pread(fd,&h,sizeof(h),0);
 Elf64_Phdr p;unsigned long entry=strtoul(argv[7],0,0);void*address=0;
 for(int i=0;i<h.e_phnum;i++){
  pread(fd,&p,sizeof(p),h.e_phoff+i*h.e_phentsize);
  if(p.p_type==PT_LOAD&&(p.p_flags&PF_X)){
   address=mmap(0,p.p_filesz,PROT_READ,MAP_PRIVATE,fd,p.p_offset);
   if(address==MAP_FAILED)return 81;
   if(mprotect(address,p.p_filesz,PROT_READ|PROT_EXEC))return 82;
   break;
  }
 }
 if(!address)return 83;close(fd);
 worker_probe=(void(*)(void))((char*)address+strtoul(argv[8],0,0)-p.p_vaddr);
 struct context ctx={signals,!strcmp(mode,"skip")?0:0x88776655,fake_signal,fake_create,activate,!strcmp(argv[9],"service_proc_terminate")?(int(*)(int,int))service_terminate:kill,(unsigned long)pid,-999};
 ((void(*)(struct context*))((char*)address+entry-p.p_vaddr))(&ctx);
 int status=-1;waitpid(pid,&status,0);
 /* Publish/exit only after the required real SIGCHLD was delivered. */
 while(!child_handled)usleep(1000);
 f=fopen(result,"w");fprintf(f,"%d %d",handled,status);fclose(f);
 if(!strcmp(mode,"fault"))*(volatile int*)0=42;
 if(!strcmp(mode,"exit"))return 23;
 if(!strcmp(mode,"killed"))raise(SIGKILL);
 while(1)pause();
}
'''


class ParentStartupObserverTests(unittest.TestCase):
    def test_events_buffer_until_checkpoint_and_checkpoint_precedes_release_marker(self):
        # A slow atomic replacement must not run once for every nested event.
        with tempfile.TemporaryDirectory() as tmp:
            observer = OBSERVER.Observer.__new__(OBSERVER.Observer)
            observer.output = Path(tmp)
            observer.record = dict(events=[])
            writes = []
            def save(path, record):
                self.assertFalse((observer.output/'phase-3-armed').exists())
                writes.append(json.loads(json.dumps(record)))
            with patch.object(OBSERVER, 'save', side_effect=save):
                for i in range(40):
                    observer.emit('hardware', sequence=i)
                self.assertEqual(writes, [])
                observer.publish_marker('phase-3-armed')
            self.assertEqual(len(writes), 1)
            self.assertEqual([e['sequence'] for e in writes[0]['events']], list(range(40)))
            self.assertTrue(all(e['monotonic_ns'] for e in writes[0]['events']))
            self.assertTrue((observer.output/'phase-3-armed').exists())
            with patch.object(OBSERVER, 'save', side_effect=OSError('publication failed')):
                with self.assertRaisesRegex(OSError, 'publication failed'):
                    observer.publish_marker('unload-armed')
            self.assertFalse((observer.output/'unload-armed').exists())

    def test_hardware_slots_and_write_restrictions(self):
        with self.assertRaisesRegex(ValueError,'debug-register'):
            OBSERVER.ptrace(OBSERVER.POKEUSER,os.getpid(),0,1)
        base=dict(qualification_only=True,pid=1,start_ticks='1',association_evidence='fixture',exec_argv=['fixture'],
                  phases=[dict(name='bad',sites=[dict(name=str(i)) for i in range(5)])])
        with self.assertRaisesRegex(ValueError,'1..4'):
            OBSERVER.validate(base)

    def test_manual_mapping_signals_trap_fault_and_phase_rotation(self):
        self.qualify('fault')

    def test_service_wrapper_pair_and_raw_output(self):
        self.qualify('fault','service_proc_terminate')

    def test_bounded_detach_preserves_parent(self):
        self.qualify('bound')

    def test_zero_guard_branches_without_claiming_activation(self):
        self.qualify('skip')

    def test_same_parent_exit_status(self):
        self.qualify('exit')

    def test_thread_group_sigkill_retains_main_terminal_wait(self):
        self.qualify('killed')

    def test_tracer_death_exposes_residual_hardware_traps(self):
        self.qualify('fault', terminate_observer=True)

    def test_disappearing_queued_stop_requires_actual_terminal_wait(self):
        observer = OBSERVER.Observer.__new__(OBSERVER.Observer)
        observer.pid = 100
        observer.threads = {100}
        observer.stopped = {100}
        observer.current = {}
        observer.record = {'events': []}
        with patch.object(observer, 'flush'), patch.object(observer, 'event', side_effect=ProcessLookupError(3, 'No such process')):
            observer.consume_event(100, (128 << 16) | (signal.SIGTRAP << 8) | 127)
        self.assertEqual(observer.threads, {100})
        self.assertEqual(observer.stopped, set())
        self.assertNotIn('outcome', observer.record)
        with patch.object(observer, 'flush'):
            observer.consume_event(100, signal.SIGKILL)
        self.assertEqual(observer.threads, set())
        self.assertEqual(observer.record['events'][-1]['raw_status'], signal.SIGKILL)
        self.assertEqual(observer.record['outcome'], 'parent-exited')

    def test_wrong_wrapper_image_refuses_release(self):
        self.qualify('bad-wrapper')

    def test_wrong_target_authentication_has_no_post_detach_prevention_claim(self):
        self.qualify('bad-target')

    def qualify(self,mode,operation='kill',terminate_observer=False):
        root=Path(os.environ.get('XSIM_PARENT_STARTUP_TEST_ROOT',BASE));root.mkdir(parents=True,exist_ok=True)
        saved=Path(tempfile.mkdtemp(prefix=mode+'-'+operation+'-',dir=root))
        selected=Path(os.environ.get('XSIM_PARENT_STARTUP_SOURCE',SOURCE)).resolve()
        self.assertEqual(selected.read_bytes(),SOURCE.read_bytes())
        processes=[];logs=[];child_pid=None
        import ctypes
        libc=ctypes.CDLL(None);prior_subreaper=ctypes.c_int()
        self.assertEqual(libc.prctl(37,ctypes.byref(prior_subreaper),0,0,0),0)
        self.assertEqual(libc.prctl(36,1,0,0,0),0)
        record=dict(passed=False,mode=mode,operation=operation,source_sha256=OBSERVER.sha256(selected),commands=[],
                    original_apple_execution=False,provider_snapshot_sha256='N/A authored host fixture')
        def run(name,args):
            start=time.monotonic();p=subprocess.run(args,capture_output=True,text=True,timeout=20)
            (saved/(name+'.stdout')).write_text(p.stdout);(saved/(name+'.stderr')).write_text(p.stderr)
            record['commands'].append(dict(command=args,exit_code=p.returncode,elapsed_seconds=time.monotonic()-start,
                                            stdout=name+'.stdout',stderr=name+'.stderr'))
            self.assertEqual(p.returncode,0,p.stderr);return p
        def launch(name,args):
            streams=[(saved/(name+ext)).open('w') for ext in ('.stdout','.stderr')];logs.extend(streams)
            p=subprocess.Popen(args,stdout=streams[0],stderr=streams[1]);processes.append((p,args,name,time.monotonic()))
            return p
        def wait_file(path,process):
            end=time.monotonic()+12
            while not path.exists() and process.poll() is None and time.monotonic()<end:time.sleep(.005)
            self.assertTrue(path.exists(),str(path))
        def ticks(pid):
            raw=Path('/proc',str(pid),'stat').read_text();return raw[raw.rindex(')')+2:].split()[19]
        def symbols(path):
            p=run(path.name+'-symbols',['nm','-n',str(path)])
            return {l.split()[2]:int(l.split()[0],16) for l in p.stdout.splitlines() if len(l.split())==3 and l.split()[1].lower()=='t'}
        try:
            for name,content in [('wrapper.c',WRAPPER),('loader.c',LOADER),('code.S',CODE if operation=='kill' else CODE.replace(' mov 48(%rbx),%edi\n mov $15,%esi',' lea 48(%rbx),%rdi\n lea 56(%rbx),%rcx'))]:
                (saved/name).write_text(content)
            cc=shutil.which('cc');self.assertTrue(cc)
            for name in ('wrapper','loader'):
                run('compile-'+name,[cc,'-g','-O0','-no-pie','-pthread',str(saved/(name+'.c')),'-o',str(saved/name)])
            run('compile-code',[cc,'-nostdlib','-shared','-Wl,-Bsymbolic',str(saved/'code.S'),'-o',str(saved/'code.so')])
            syms=symbols(saved/'code.so');wsyms=symbols(saved/'wrapper');lsyms=symbols(saved/'loader')
            os.mkfifo(saved/'gate',0o600)
            parent_args=[str(saved/'wrapper'),str(saved/'ready'),str(saved/'gate'),str(saved/'wrapper'),'--relay',str(saved/'loader'),str(saved/'code.so'),
                         mode,str(saved/'stage'),str(saved/'go'),str(saved/'result'),str(saved/'child'),hex(syms['fixture_entry']),hex(syms['worker_site']),operation]
            parent=launch('wrapper',parent_args);wait_file(saved/'ready',parent)
            self.assertEqual((saved/'ready').read_text(),str(parent.pid))
            def site(name,**fields):return dict(name=name,image='target',vm_address=syms[name],**fields)
            config=dict(qualification_only=True,pid=parent.pid,start_ticks=ticks(parent.pid),gate=str(saved/'gate'),
                exec_argv=parent_args[3:],association_evidence='authored same-PID wrapper fixture; ready PID matches Popen',
                wrapper_site=dict(name='wrapper',image='wrapper',vm_address=wsyms['wrapper_site'],address=wsyms['wrapper_site']),
                wrapper_images={'wrapper':dict(suffix=str(saved/'wrapper'),sha256=OBSERVER.sha256(saved/'wrapper'))},
                images={'target':dict(suffix=str(saved/'code.so'),sha256=OBSERVER.sha256(saved/'code.so'))},
                child_config=str(saved/'child-config.json'),
                send=dict(operation='kill',target_register='rdi',signal_register='rsi',return_register='rax'),phases=[
                    dict(name='parser-and-guard',sites=[site('fixture_entry'),site('worker_site'),site('guard_site',advance=True,
                         reads=[dict(name='retained_paths',register='rbx',offset=8,size=8)],
                         branches=[dict(read='retained_paths',equals=0,phase='skip-confirm')])]),
                    dict(name='signal-and-create',sites=[site('signal_call'),site('signal_return'),site('create_call'),site('create_return',advance=True)]),
                    dict(name='handler-and-tail',sites=[site('handler_site'),site('activation_site',advance=True,
                         reads=[dict(name='actual_return',register='rsp',size=8,expect_vm=syms['activation_return'])])]),
                    dict(name='activation-return',sites=[site('activation_return',advance=True),site('callback_site')]),
                    dict(name='unload',unload=True,sites=[site('callback_site'),site('send_site',role='send'),site('send_return',role='return')]),
                    dict(name='skip-confirm',sites=[site('skip_site',advance=True,next_phase='unload')])])
            if operation=='service_proc_terminate':
                config['send'].update(operation=operation,target_offset=0,signal_output_register='rcx')
            if mode=='bad-wrapper':config['wrapper_images']['wrapper']['sha256']='0'*64
            if mode=='bad-target':config['images']['target']['sha256']='0'*64
            ready=dict(exec_argv=parent_args[3:],darwin_pid=parent.pid,task4_result=0,task4_port=1,scope='authored host fixture only; no Mach backend')
            (saved/'wrapper-ready.json').write_text(json.dumps(ready))
            config['wrapper_ready']=str(saved/'wrapper-ready.json')
            (saved/'config.json').write_text(json.dumps(config,indent=2)+'\n')
            command=[sys.executable,'-B',str(selected),'--config',str(saved/'config.json'),'--output',str(saved/'capture'),
                     '--seconds','5' if mode in ('bound','skip') else '10']
            driver=launch('observer',command)
            if mode not in ('bad-wrapper','bad-target'):
                wait_file(saved/'stage',driver);wait_file(saved/'child',driver)
                child_pid=int((saved/'child').read_text())
                child=dict(pid=child_pid,start_ticks=ticks(child_pid),darwin_pid=child_pid,
                           association_evidence='fixture loader fork, actual PPid checked',
                           images={'loader':dict(suffix=str(saved/'loader'),sha256=OBSERVER.sha256(saved/'loader'))},
                           site=dict(name='child',image='loader',vm_address=lsyms['child_site'],address=lsyms['child_site']))
                (saved/'child-config.json').write_text(json.dumps(child))
                # Activation function is blocked before its return, so final unload phase is not armed yet.
                wait_file(saved/'capture/phase-4-armed' if mode=='skip' else saved/'capture/phase-3-armed',driver)
                if terminate_observer:
                    before=json.loads((saved/'capture/observation.json').read_text())
                    self.assertEqual([e['signal'] for e in before['events'] if e['kind']=='signal'],
                                     [signal.SIGRTMIN+1,signal.SIGTRAP,signal.SIGTERM])
                    driver.terminate()
                    self.assertEqual(driver.wait(timeout=3),-signal.SIGTERM)
                    (saved/'go').touch()
                    self.assertEqual(parent.wait(timeout=5),-signal.SIGSEGV)
                    self.assertEqual((saved/'result').read_text(),'5 15')
                    record.update(passed=True,controlled_tracer_signal=signal.SIGTERM,
                                  later_target_signal=signal.SIGSEGV,
                                  proof='Tracer death leaves two hardware traps visible to the target; forced tracer death is unsafe for an original. Real child wait and later SIGSEGV are retained.')
                    return
                (saved/'go').touch()
                wait_file(saved/'capture/unload-armed',driver)
            driver.wait(timeout=16)
            state=json.loads((saved/'capture/observation.json').read_text());record['observation']=state
            driver_receipt=json.loads((saved/'capture/driver.json').read_text())
            self.assertLess(driver_receipt['elapsed_seconds'],16)
            self.assertEqual(driver_receipt['source_sha256'],OBSERVER.sha256(selected))
            if mode in ('bad-wrapper','bad-target'):
                self.assertEqual(driver.returncode,1,state)
                self.assertEqual(state['outcome'],'observer-error')
                self.assertIn('SHA-256 mismatch',state['error'])
                self.assertFalse([e for e in state['events'] if e['kind']=='hardware'])
                # Detach resumes the authored target; refusal is not a claim that it cannot later execute.
                if mode=='bad-wrapper':self.assertNotIn('wrapper-released',[e['kind'] for e in state['events']])
            else:
                self.assertEqual(driver.returncode,0,state)
                self.assertEqual(state['kernel_exec_events'],2)
                self.assertEqual(len([e for e in state['events'] if e['kind']=='mapping-rendezvous']),1)
                signals=[e['signal'] for e in state['events'] if e['kind']=='signal']
                self.assertEqual([s for s in signals if s != signal.SIGCHLD],[signal.SIGRTMIN+1,signal.SIGTRAP,signal.SIGTERM]+([signal.SIGSEGV] if mode=='fault' else []))
                self.assertEqual(signals.count(signal.SIGCHLD),1)
                hits=[e for e in state['events'] if e['kind']=='hardware']
                expected_hits=['fixture_entry','worker_site','guard_site','signal_call','signal_return',
                    'create_call','create_return','handler_site','activation_site','activation_return','callback_site','send_site','send_return']
                if mode=='skip':expected_hits=['fixture_entry','worker_site','guard_site','skip_site','callback_site','send_site','send_return']
                self.assertEqual([e['name'] for e in hits],expected_hits)
                self.assertEqual(hits[2]['reads']['retained_paths']['unsigned'],0 if mode=='skip' else 0x88776655)
                returned=[e for e in state['events'] if e['kind']=='return']
                self.assertEqual(len(returned),1)
                self.assertEqual(returned[0]['target'],child_pid)
                self.assertEqual(returned[0]['result_signed32'],0)
                self.assertTrue(returned[0]['selected'])
                self.assertEqual(state['outstanding_sends'],[[]])
                if operation=='kill':
                    self.assertEqual(hits[-2]['registers']['rdi'],child_pid)
                    self.assertEqual(hits[-2]['registers']['rsi'],signal.SIGTERM)
                else:
                    self.assertEqual(returned[0]['signal'],signal.SIGTERM)
                    self.assertEqual(returned[0]['output_address'],hits[-2]['registers']['rcx'])
                    self.assertEqual(returned[0]['target_field_address'],hits[-2]['registers']['rdi'])
                self.assertEqual(hits[-1]['registers']['rax'],0)
                self.assertEqual((saved/'result').read_text(),'3 15')
                worker_hit=next(e for e in hits if e['name']=='worker_site')
                self.assertNotEqual(worker_hit['tid'],parent.pid)
                self.assertTrue(any(e['kind']=='clone' and e['new_tid']==worker_hit['tid'] for e in state['events']))
                self.assertTrue(all(i['hardware_slots']<=4 and i['end_monotonic_ns'] is not None for i in state['intervals']))
                self.assertEqual(state['remaining_traced_tids'],[])
                if mode in ('bound','skip'):
                    self.assertEqual(state['outcome'],'bounded-detach')
                    self.assertIsNone(parent.poll())
                    self.assertIn('TracerPid:\t0',Path('/proc',str(parent.pid),'status').read_text())
                    parent.send_signal(signal.SIGTERM);time.sleep(.02);self.assertIsNone(parent.poll())
                else:
                    self.assertEqual(parent.wait(timeout=3),-signal.SIGSEGV if mode=='fault' else -signal.SIGKILL if mode=='killed' else 23)
                    self.assertEqual(state['outcome'],'fault-detach' if mode=='fault' else 'parent-exited')
            record['passed']=True
        finally:
            if child_pid is None and (saved/'child').exists():child_pid=int((saved/'child').read_text())
            if child_pid:
                try:os.kill(child_pid,signal.SIGKILL)
                except ProcessLookupError:pass
            for process,args,name,started in reversed(processes):
                if process.poll() is None:process.kill()
                process.wait(timeout=5)
                record['commands'].append(dict(command=args,exit_code=process.returncode,elapsed_seconds=time.monotonic()-started,
                                                stdout=name+'.stdout',stderr=name+'.stderr'))
            if child_pid:
                try:
                    got,raw=os.waitpid(child_pid,0)
                    record['synthetic_subreaper_wait']=dict(pid=got,raw_status=raw)
                except ChildProcessError:pass
            libc.prctl(36,prior_subreaper.value,0,0,0)
            for stream in logs:stream.close()
            (saved/'record.json').write_text(json.dumps(record,indent=2)+'\n')
            print('PARENT_STARTUP_QUALIFICATION '+str(saved),flush=True)


if __name__=='__main__':unittest.main()
