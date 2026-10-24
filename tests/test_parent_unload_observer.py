"""Exact-source host-only qualification. Never uses Docker or a Darling prefix.

XSIM_PARENT_UNLOAD_TEST_ROOT retains every attempt on DATA. XSIM_PARENT_UNLOAD_GDB
selects the pinned host wrapper. XSIM_PARENT_UNLOAD_SOURCE can select frozen
handoff bytes; tests assert they equal the repository's current source.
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

ROOT = Path(__file__).resolve().parents[1]
SOURCE_PATH = ROOT / 'tools/observe_parent_unload.py'
SPEC = importlib.util.spec_from_file_location('parent_unload_observer', SOURCE_PATH)
OBSERVER = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(OBSERVER)
PINNED_GDB = '/mnt/DATA/xsim-linux-cache/bootstrap-display-api-result-20261024-r28/observer-prep/bin/gdb'
EVIDENCE = '/mnt/DATA/xsim-linux-cache/native-unload-fanout-20261024-r2/observer-qualification'
FIXTURE = r'''
#define _GNU_SOURCE
#include <pthread.h>
#include <signal.h>
#include <stdatomic.h>
#include <stdio.h>
#include <stdlib.h>
#include <sys/prctl.h>
#include <sys/resource.h>
#include <unistd.h>
static volatile sig_atomic_t handled;
static atomic_int worker_ready, worker_go, worker_done;
static int use_proc;
static void handler(int s){handled++;}
extern int fixture_send(int pid,int sig);
__asm__(".text\n.global fixture_send\nfixture_send:\npush %rbp\nmov %rsp,%rbp\n"
        ".global send_site\nsend_site:\ncall kill\n.global return_site\nreturn_site:\nnop\nleave\nret\n");
struct service { char padding[0x3a0]; int pid; };
int terminate_impl(struct service *s,void *context,void *token,int *out){
 *out=-777;int result=kill(s->pid,s->pid==2147483647?0:SIGTERM);
 if(result==0)*out=SIGTERM;return result;
}
extern int fixture_terminate(struct service*,void*,void*,int*);
__asm__(".text\n.global fixture_terminate\nfixture_terminate:\npush %rbp\nmov %rsp,%rbp\n"
        ".global proc_send_site\nproc_send_site:\ncall terminate_impl\n"
        ".global proc_return_site\nproc_return_site:\nnop\nleave\nret\n");
static int send_selected(int pid,int sig){
 if(!use_proc)return fixture_send(pid,sig);
 struct service s;s.pid=pid;int out=-999;return fixture_terminate(&s,0,0,&out);
}
__attribute__((noinline)) void callback(void){__asm__ volatile("nop");}
static void *worker(void *p){
 atomic_store(&worker_ready,1);while(!atomic_load(&worker_go))usleep(1000);
 if(send_selected(2147483647,0)!=-1)_exit(12);
 atomic_store(&worker_done,1);while(1)usleep(10000);return 0;
}
int main(int argc,char **argv){
 struct rlimit limit={0,0};setrlimit(RLIMIT_CORE,&limit);
 prctl(PR_SET_PTRACER,PR_SET_PTRACER_ANY,0,0,0);
 signal(SIGRTMIN+1,handler);signal(SIGTRAP,handler);signal(SIGTERM,handler);
 use_proc=argc>6 && !strcmp(argv[6],"service_proc_terminate");
 pthread_t t;pthread_create(&t,0,worker,0);
 while(!atomic_load(&worker_ready))usleep(1000);
 FILE *f=fopen(argv[1],"w");fprintf(f,"%d",getpid());fclose(f);
 while(access(argv[2],F_OK))usleep(1000);
 if(!strcmp(argv[3],"child")){while(1)pause();}
 raise(SIGRTMIN+1);__asm__ volatile("int3");raise(SIGTERM);callback();
 atomic_store(&worker_go,1);
 if(send_selected(atoi(argv[4]),SIGTERM)!=0)return 13;
 while(!atomic_load(&worker_done))usleep(1000);
 f=fopen(argv[5],"w");fprintf(f,"%d",handled);fclose(f);
 if(!strcmp(argv[3],"exit"))return 23;
 if(!strcmp(argv[3],"bound")){while(1)pause();}
 *(volatile int*)0=1;return 11;
}
'''.replace('#include <stdio.h>', '#include <stdio.h>\n#include <string.h>')


class ParentUnloadObserverTests(unittest.TestCase):
    def test_rejects_stale_identity_and_wrong_vm_before_reading_memory(self):
        raw = Path('/proc/self/stat').read_text()
        start = raw[raw.rindex(')') + 2:].split()[19]
        with self.assertRaisesRegex(ValueError, 'PID/start'):
            OBSERVER.identity(os.getpid(), str(int(start) + 1))
        with open('/proc/self/exe', 'rb') as stream:
            with self.assertRaisesRegex(ValueError, 'VM site absent'):
                OBSERVER.image_offset(stream, 1)

    def test_production_pin_and_register_rejection(self):
        base = dict(pid=1, start_ticks='1', images={'parent':dict(sha256='0'*64)},
                    callback=dict(image='parent', vm_address=OBSERVER.CALLBACK_VM, address=1))
        with self.assertRaisesRegex(ValueError, 'pin mismatch'):
            OBSERVER.validate(base)
        base['qualification_only'] = True
        base['send'] = dict(target_register='rdi; call evil()', signal_register='rsi', return_register='rax')
        with self.assertRaisesRegex(ValueError, 'register'):
            OBSERVER.validate(base)

    def test_fault_forwards_signals_and_detaches(self):
        self.qualify('fault')

    def test_bounded_detach_preserves_execution(self):
        self.qualify('bound')

    def test_parent_exit_and_selected_return(self):
        self.qualify('exit')

    def test_wrong_image_fails_closed_and_detaches(self):
        self.qualify('bad-image')

    def test_proc_terminate_fault_and_output_pointer(self):
        self.qualify('fault','service_proc_terminate')

    def test_proc_terminate_bound_and_output_pointer(self):
        self.qualify('bound','service_proc_terminate')

    def test_proc_terminate_exit_and_output_pointer(self):
        self.qualify('exit','service_proc_terminate')

    def qualify(self, mode, operation='kill'):
        gdb = os.environ.get('XSIM_PARENT_UNLOAD_GDB', PINNED_GDB)
        self.assertTrue(Path(gdb).is_file(), 'pinned host GDB required; no container fallback')
        root = Path(os.environ.get('XSIM_PARENT_UNLOAD_TEST_ROOT', EVIDENCE))
        root.mkdir(parents=True, exist_ok=True)
        saved = Path(tempfile.mkdtemp(prefix=mode+'-'+operation+'-', dir=root))
        selected = Path(os.environ.get('XSIM_PARENT_UNLOAD_SOURCE', SOURCE_PATH)).resolve()
        self.assertEqual(selected.read_bytes(), SOURCE_PATH.read_bytes())
        observer_sha = hashlib.sha256(selected.read_bytes()).hexdigest()
        commands = []
        record = dict(mode=mode, operation=operation, observer_sha256=observer_sha, passed=False,
                      original_apple_execution=False, provider_snapshot_sha256='N/A host fixture', commands=commands)
        processes, logs = [], []
        def run(label, argv, timeout=20):
            started = time.monotonic()
            result = subprocess.run(argv, capture_output=True, text=True, timeout=timeout)
            (saved/(label+'.stdout')).write_text(result.stdout)
            (saved/(label+'.stderr')).write_text(result.stderr)
            commands.append(dict(command=argv, exit_code=result.returncode,
                                 elapsed_seconds=time.monotonic()-started,
                                 stdout=label+'.stdout', stderr=label+'.stderr'))
            return result
        def wait_file(path, process, timeout=8):
            deadline=time.monotonic()+timeout
            while not path.exists() and process.poll() is None and time.monotonic()<deadline:
                time.sleep(.01)
            self.assertTrue(path.exists(), str(path))
        def launch(label, args):
            out=(saved/(label+'.stdout')).open('w');err=(saved/(label+'.stderr')).open('w')
            logs.extend([out,err])
            process=subprocess.Popen(args, stdout=out, stderr=err)
            processes.append(process)
            return process
        try:
            source,binary=saved/'fixture.c',saved/'fixture'
            source.write_text(FIXTURE)
            result=run('compile',[shutil.which('cc'),'-g','-O0','-fno-omit-frame-pointer','-no-pie','-pthread',
                                  str(source),'-o',str(binary)])
            self.assertEqual(result.returncode,0,result.stderr)
            result=run('symbols',['nm',str(binary)])
            self.assertEqual(result.returncode,0,result.stderr)
            symbols={line.split()[-1]:int(line.split()[0],16) for line in result.stdout.splitlines()
                     if len(line.split())==3 and line.split()[1].lower()=='t'}
            digest=hashlib.sha256(binary.read_bytes()).hexdigest()
            record['fixture_binary_sha256']=digest
            record['fixture_source_sha256']=hashlib.sha256(source.read_bytes()).hexdigest()
            record['gdb_wrapper_sha256']=OBSERVER.sha256(gdb)
            run('gdb-version',[gdb,'--version'])
            def site(name):return dict(image='fixture',address=symbols[name],vm_address=symbols[name])
            child_go=saved/'child-go';child_go.touch()
            child_args=[str(binary),str(saved/'child-ready'),str(child_go),'child','0',str(saved/'child-handled')]
            child=launch('child',child_args);wait_file(saved/'child-ready',child)
            parent_args=[str(binary),str(saved/'parent-ready'),str(saved/'go'),mode,str(child.pid),str(saved/'handled'),operation]
            parent=launch('parent',parent_args);wait_file(saved/'parent-ready',parent)
            def start_ticks(pid):
                raw=Path('/proc',str(pid),'stat').read_text()
                return raw[raw.rindex(')')+2:].split()[19]
            config=dict(qualification_only=True,pid=parent.pid,start_ticks=start_ticks(parent.pid),
                images={'fixture':dict(suffix=str(binary),sha256=digest)},callback=site('callback'),
                child=dict(pid=child.pid,start_ticks=start_ticks(child.pid),darwin_pid=child.pid,
                           site=site('callback'),association='synthetic Linux target PID equals configured target PID'),
                send=dict(entry=site('send_site'),return_register='rax',target_register='rdi',signal_register='rsi',
                          operation=operation,
                          semantics='synthetic public kill(int32 pid,int32 signal), signed int32 return',
                          **{'return':site('return_site')}))
            if operation=='service_proc_terminate':
                config['send'].update(entry=site('proc_send_site'),target_offset=0x3a0,
                    signal_output_register='rcx',semantics='synthetic service wrapper; PID int32 at service+0x3a0, int* output RCX',
                    **{'return':site('proc_return_site')})
            if mode=='bad-image':config['images']['fixture']['sha256']='0'*64
            (saved/'config.json').write_text(json.dumps(config,indent=2)+'\n')
            command=[sys.executable,str(selected),'--config',str(saved/'config.json'),'--gdb',gdb,
                     '--gdb-sha256',OBSERVER.sha256(gdb),'--output',str(saved/'capture'),
                     '--seconds','2' if mode=='bound' else '10','--flush-seconds','5']
            tick=time.monotonic();driver=launch('driver',command)
            if mode=='bad-image':
                driver.wait(timeout=15)
            else:
                wait_file(saved/'capture/armed',driver,timeout=8)
                (saved/'go').touch()
                driver.wait(timeout=18)
            commands.append(dict(command=command,exit_code=driver.returncode,elapsed_seconds=time.monotonic()-tick,
                                 stdout='driver.stdout',stderr='driver.stderr'))
            state=json.loads((saved/'capture/observation.json').read_text())
            report=json.loads((saved/'capture/driver.json').read_text())
            record.update(observation=state,driver=report,child_command=child_args,parent_command=parent_args)
            self.assertLess(report['elapsed_seconds'],10 if mode=='bound' else 15)
            if mode=='bad-image':
                self.assertEqual(driver.returncode,1)
                self.assertEqual(state['outcome'],'observer-error',state)
                self.assertIn('SHA-256 mismatch',state['observer_error'])
                self.assertFalse((saved/'capture/armed').exists())
                self.assertIn('TracerPid:\t0',Path('/proc',str(parent.pid),'status').read_text())
                record['passed']=True
                return
            self.assertEqual(driver.returncode,0,(saved/'capture/gdb.stderr').read_text())
            self.assertNotIn('observer_error',state)
            self.assertEqual(state['thread_count'],2)
            self.assertEqual(state['breakpoint_types'],[2,2,2])
            events=state['events']
            signal_events=[e for e in events if e['kind']=='signal']
            expected=['SIG35','SIGTRAP','SIGTERM']+(['SIGSEGV'] if mode=='fault' else [])
            self.assertEqual([e['signal'] for e in signal_events],expected)
            self.assertEqual(len([e for e in events if e['kind']=='callback']),1)
            sends=[e for e in events if e['kind']=='send']
            returns=[e for e in events if e['kind']=='return']
            self.assertEqual(len(sends),2)
            self.assertEqual(len(returns),2)
            self.assertEqual(len({tuple(e['thread']) for e in sends}),2)
            self.assertEqual([(e['target'],e['signal'],e['result_signed32']) for e in returns if e['selected']],
                             [(child.pid,signal.SIGTERM,0)])
            self.assertEqual([e['result_signed32'] for e in returns if not e['selected']],[-1])
            if operation=='service_proc_terminate':
                self.assertEqual([e['signal'] for e in returns if not e['selected']],[-777])
                for entry in sends:
                    self.assertEqual(entry['target_field_address'],entry['registers']['rdi']+0x3a0)
                    self.assertEqual(entry['signal_output_address'],entry['registers']['rcx'])
            for entry in sends:
                returned=next(e for e in returns if e['call_id']==entry['call_id'])
                self.assertEqual(entry['thread'],returned['thread'])
                self.assertEqual(entry['registers']['rsp'],returned['registers']['rsp'])
            for event in events:
                if 'site' in event:
                    self.assertEqual(event['site']['instruction_bytes'],
                                     binary.read_bytes()[event['site']['file_offset']:event['site']['file_offset']+16].hex())
                    self.assertEqual(event['site']['image_sha256'],digest)
                    self.assertIn('/proc/',event['site']['backing_path'])
            self.assertEqual(state['coverage']['setup_guard_and_source'],'UNKNOWN')
            self.assertEqual((saved/'handled').read_text(),'3')
            self.assertEqual(SOURCE_PATH.read_bytes(),selected.read_bytes())
            if mode=='exit':
                self.assertEqual(state['outcome'],'parent-exited')
                self.assertEqual(state['parent_exit']['exit_code'],23)
                self.assertEqual(parent.wait(timeout=3),23)
            elif mode=='fault':
                self.assertEqual(state['outcome'],'fault-detach')
                self.assertIn('detached',state['detach'].lower())
                self.assertEqual(parent.wait(timeout=3),-signal.SIGSEGV)
            else:
                self.assertEqual(state['outcome'],'bounded-detach')
                self.assertIn('detached',state['detach'].lower())
                self.assertIn('TracerPid:\t0',Path('/proc',str(parent.pid),'status').read_text())
                self.assertIsNone(parent.poll())
                # Ordinary target SIGTERM remains handled after the debugger
                # detached. Cleanup SIGKILL below is synthetic-fixture-only.
                parent.send_signal(signal.SIGTERM)
                time.sleep(.03)
                self.assertIsNone(parent.poll())
                self.assertTrue(report['bounded_interrupt'])
            record['passed']=True
        finally:
            record['fixture_cleanup']=[]
            for process in reversed(processes):
                before=process.poll()
                if process.poll() is None:
                    process.kill()
                process.wait(timeout=5)
                record['fixture_cleanup'].append(dict(pid=process.pid,returncode_before_cleanup=before,
                                                     returncode_after_cleanup=process.returncode))
            for log in logs:log.close()
            (saved/'record.json').write_text(json.dumps(record,indent=2)+'\n')
            print('PARENT_UNLOAD_QUALIFICATION '+str(saved),flush=True)


if __name__=='__main__':
    unittest.main()
