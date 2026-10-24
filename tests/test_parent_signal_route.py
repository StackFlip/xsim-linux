"""Focused host-only route qualification; persistent authored fixtures on DATA."""
import ctypes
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
SOURCE = ROOT/'tools/observe_parent_startup.py'
sys.path.insert(0, str(ROOT/'tools'))
import observe_parent_startup as OBSERVER
import parent_signal_route as ROUTE

OLD_SPEC = importlib.util.spec_from_file_location('startup_fixture_constants', Path(__file__).with_name('test_parent_startup_observer.py'))
OLD = importlib.util.module_from_spec(OLD_SPEC)
OLD_SPEC.loader.exec_module(OLD)
BASE = '/mnt/DATA/xsim-linux-cache/native-signal-source-route-20261024-r4/observer-work/qualification'

PARENT_ASM = r'''
.text
.global fixture_entry,create_call,create_return,context_site,handler_site,activation_return
.global queue_activate,dispatch_main,callback_site,source_global,queue_global,domain_global,type_global
fixture_entry:
 push %rbx
 mov %rdi,%rbx
 mov 8(%rbx),%rcx
 mov $0x44556677,%rdi
 mov $15,%rsi
 xor %rdx,%rdx
create_call:
 nop
 mov 0(%rbx),%rax
create_return:
 nop
 mov 0(%rbx),%rdi
 mov 16(%rbx),%rsi
context_site:
 nop
 mov 0(%rbx),%rdi
 lea callback_site(%rip),%rsi
handler_site:
 nop
activation_return:
 nop
 mov 8(%rbx),%rdi
queue_activate:
 nop
dispatch_main:
 nop
 call *24(%rbx)
 mov 16(%rbx),%rdi
callback_site:
 nop
 pop %rbx
 ret
.rept 32
 nop
.endr
.balign 8
source_global: .quad 0
queue_global: .quad 0
domain_global: .quad 0
type_global: .quad 0x44556677
.rept 32
 nop
.endr
.section .note.GNU-stack,"",@progbits
'''
DISPATCH_ASM = r'''
.text
.global kevent_site,merge_site,invoke_site
kevent_site:
 nop
 ret
.rept 30
 nop
.endr
merge_site:
 nop
 ret
.rept 30
 nop
.endr
invoke_site:
 nop
 ret
.rept 30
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
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <sys/prctl.h>
#include <sys/resource.h>
#include <unistd.h>
static unsigned char source[128],unote[128],other[128],queue[32],domain[32];
static void (*kevent_hook)(void*,void*),(*merge_hook)(void*,unsigned,long,unsigned long),(*invoke_hook)(void*);
struct event {uint64_t ident;int16_t filter;uint16_t flags;int qos;uint64_t udata;unsigned fflags,xflags;int64_t data;};
static char *mode,*stage,*go,*result;
static int handled;
static void handler(int sig){handled++;}
static void *worker(void *ignored){
 invoke_hook(source); /* newborn, startup invocation before the selected event */
 struct event e={88,-6,0,17,0xfeed0001,0x11223344,0x55667788,2};
 kevent_hook(other,&e);merge_hook(other,0,2,999);invoke_hook(other);
 e.ident=15;
 if(!strcmp(mode,"error"))e.flags=0x4000;
 if(!strcmp(mode,"drop"))e.data=0;
 if(!strcmp(mode,"badread")){kevent_hook(unote,(void*)1);return 0;}
 if(!strcmp(mode,"event-bound")){for(int i=0;i<200;i++)kevent_hook(other,&e);return 0;}
 if(!strcmp(mode,"out-of-order")){merge_hook(unote,0,2,999);return 0;}
 kevent_hook(unote,&e);
 if(!strcmp(mode,"error")||!strcmp(mode,"drop")||!strcmp(mode,"note-only"))return 0;
 merge_hook(unote,!strcmp(mode,"bad-merge")?1:e.flags,e.data,999);
 if(!strcmp(mode,"bad-queue"))*(void**)(source+0x18)=other;
 if(strcmp(mode,"cross-thread"))invoke_hook(source);
 return 0;
}
static void run_route(void){
 FILE*f=fopen(stage,"w");fputs("ready",f);fclose(f);
 while(access(go,F_OK))usleep(1000);
 raise(SIGRTMIN+1);__asm__ volatile("int3");raise(SIGTERM);
 pthread_t thread;pthread_create(&thread,0,worker,0);pthread_join(thread,0);
 if(!strcmp(mode,"cross-thread"))invoke_hook(source);
}
__attribute__((noinline)) void child_site(void){__asm__ volatile("nop");}
static unsigned long vm;
static void *map_image(char*path,int writable){
 int fd=open(path,O_RDONLY);Elf64_Ehdr h;pread(fd,&h,sizeof(h),0);Elf64_Phdr p;
 for(int i=0;i<h.e_phnum;i++){
  pread(fd,&p,sizeof(p),h.e_phoff+i*h.e_phentsize);
  if(p.p_type==PT_LOAD&&(p.p_flags&PF_X)){
   vm=p.p_vaddr;void*a=mmap(0,p.p_filesz,PROT_READ|(writable?PROT_WRITE:PROT_EXEC),MAP_PRIVATE,fd,p.p_offset);
   close(fd);if(a==MAP_FAILED)_exit(81);return a;
  }
 }_exit(82);
}
int main(int argc,char**argv){
 struct rlimit limit={0,0};setrlimit(RLIMIT_CORE,&limit);prctl(PR_SET_PTRACER,PR_SET_PTRACER_ANY,0,0,0);
 mode=argv[3];stage=argv[4];go=argv[5];result=argv[6];
 signal(SIGRTMIN+1,handler);signal(SIGTRAP,handler);signal(SIGTERM,handler);
 int pid=fork();if(!pid){prctl(PR_SET_PTRACER,PR_SET_PTRACER_ANY,0,0,0);while(1)pause();}
 FILE*f=fopen(argv[7],"w");fprintf(f,"%d",pid);fclose(f);
 void*d=map_image(argv[2],1);unsigned long dv=vm;
 if(!strcmp(mode,"wrong-backing")){
  int old=open(argv[2],O_RDONLY);unlink(argv[2]);int fresh=open(argv[2],O_WRONLY|O_CREAT|O_EXCL,0700);
  char bytes[4096];int n;while((n=read(old,bytes,sizeof(bytes)))>0){if(write(fresh,bytes,n)!=n)return 85;}
  close(fresh);close(old);
 }
 kevent_hook=(void*)((char*)d+strtoul(argv[8],0,0)-dv);
 merge_hook=(void*)((char*)d+strtoul(argv[9],0,0)-dv);
 invoke_hook=(void*)((char*)d+strtoul(argv[10],0,0)-dv);
 if(!strcmp(mode,"corrupt-map"))*(unsigned char*)kevent_hook=0x90^0x01;
 if(mprotect(d,4096,PROT_READ|PROT_EXEC))return 83;
 void*p=map_image(argv[1],1);unsigned long pv=vm;
 *(void**)(source+0x58)=!strcmp(mode,"bad-topology-read")?(void*)1:unote;
 *(void**)(source+0x18)=queue;*(uint64_t*)(unote+8)=~(uint64_t)source;
 *(uint64_t*)(other+8)=~(uint64_t)other;
 if(!strcmp(mode,"bad-topology"))*(uint64_t*)(unote+8)=0;
 *(void**)((char*)p+strtoul(argv[12],0,0)-pv)=source;
 *(void**)((char*)p+strtoul(argv[13],0,0)-pv)=queue;
 *(void**)((char*)p+strtoul(argv[14],0,0)-pv)=domain;
 if(mprotect(p,4096,PROT_READ|PROT_EXEC))return 84;
 struct {void*s,*q,*domain;void(*run)(void);}ctx={source,queue,domain,run_route};
 ((void(*)(void*))((char*)p+strtoul(argv[11],0,0)-pv))(&ctx);
 f=fopen(result,"w");fprintf(f,"%d",handled);fclose(f);
 if(!strcmp(mode,"bound")){while(1)pause();}
 *(volatile int*)0=42;
}
'''


class SignalRouteTests(unittest.TestCase):
    def test_partial_scalar_bytes_survive_rejection(self):
        rows=[]
        route=ROUTE.SignalRoute(dict(type_vm=8),lambda address,size:b'\x12\x34',lambda kind,**fields:rows.append(fields))
        with self.assertRaisesRegex(ValueError,'short signal route scalar'):
            route.capture('create-call',dict(rdi=1,rsi=15,rdx=0,rcx=2),1,0)
        self.assertEqual(rows[0]['reads']['imported_signal_type']['raw_hex'],'1234')
        self.assertIn('error',rows[0])

    def test_production_allowlist_and_phase_contract(self):
        roles = ROUTE.ROUTE_SITES
        def s(role, **extra):
            pin, vm = roles[role]
            return dict(name=role, route_role=role, image='parent' if pin==ROUTE.PARENT_SHA else 'dispatch',vm_address=vm,**extra)
        cfg=dict(images={'parent':dict(sha256=ROUTE.PARENT_SHA),'dispatch':dict(sha256=ROUTE.DISPATCH_SHA)},max_events=512,
            signal_route=dict(parent_image='parent',dispatch_image='dispatch',source_vm=0x10005f860,queue_vm=0x10005f180,domain_vm=0x10005f850,
                              callback_vm=0x100028b8d,type_vm=0x100057100),
            phases=[dict(name='create',sites=[s('create-call'),s('create-return'),s('context'),s('handler')]),
                    dict(name='activation',sites=[s('activation',advance=True)]),
                    dict(name='queue',sites=[s('callback'),s('queue-activate'),s('dispatch-main',advance=True,next_phase='unload')]),
                    dict(name='unload',unload=True,sites=[s(r) for r in ('kevent','merge','invoke','callback')])])
        ROUTE.validate_route(cfg)
        for label, mutate in [('wrong-hash',lambda c:c['images']['dispatch'].update(sha256='0'*64)),
            ('wrong-vm',lambda c:c['phases'][-1]['sites'][0].update(vm_address=0x26935)),
            ('wrong-role',lambda c:c['phases'][-1]['sites'][0].update(route_role='invoke')),
            ('extra-final',lambda c:c['phases'][-1]['sites'].append(s('callback'))),
            ('no-limit',lambda c:c.pop('max_events')),
            ('wrong-topology',lambda c:c['signal_route'].update(source_vm=0)),
            ('wrong-callback',lambda c:c['signal_route'].update(callback_vm=0)),
            ('wrong-type-slot',lambda c:c['signal_route'].update(type_vm=0)),
            ('production-type-literal',lambda c:c['signal_route'].update(type_literal=1))]:
            with self.subTest(label=label):
                c=json.loads(json.dumps(cfg));mutate(c)
                with self.assertRaises(ValueError):ROUTE.validate_route(c)

    def test_two_image_newborn_muxed_route_signals_fault(self):
        self.qualify('fault')

    def test_two_image_bounded_detach(self):
        self.qualify('bound')

    def test_cross_thread_invocation_records_collection_limit(self):
        self.qualify('cross-thread')

    def test_source_creation_arguments_refuse_type_signal_and_mask(self):
        for mode in ('bad-type','bad-signal','bad-mask'):
            with self.subTest(mode=mode):self.qualify(mode)

    def test_error_drop_and_note_without_invoke(self):
        for mode in ('error','drop','note-only'):
            with self.subTest(mode=mode):self.qualify(mode)

    def test_raw_bad_reads_topology_and_order_failures(self):
        for mode in ('badread','bad-topology','bad-topology-read','out-of-order','bad-merge','bad-queue'):
            with self.subTest(mode=mode):self.qualify(mode)

    def test_missing_corrupt_and_wrong_hash_mapping_refuse(self):
        for mode in ('missing-map','corrupt-map','wrong-hash','wrong-backing'):
            with self.subTest(mode=mode):self.qualify(mode)

    def test_unrelated_event_exhaustion_is_inconclusive(self):
        self.qualify('event-bound')

    def qualify(self, mode):
        root=Path(os.environ.get('XSIM_PARENT_SIGNAL_ROUTE_TEST_ROOT',BASE));root.mkdir(parents=True,exist_ok=True)
        saved=Path(tempfile.mkdtemp(prefix=mode+'-',dir=root))
        selected=Path(os.environ.get('XSIM_PARENT_STARTUP_SOURCE',SOURCE)).resolve()
        self.assertEqual(selected.read_bytes(),SOURCE.read_bytes())
        processes=[];streams=[];child_pid=None
        libc=ctypes.CDLL(None);prior=ctypes.c_int()
        self.assertEqual(libc.prctl(37,ctypes.byref(prior),0,0,0),0)
        self.assertEqual(libc.prctl(36,1,0,0,0),0)
        record=dict(passed=False,mode=mode,commands=[],original_apple_execution=False,
                    observer_sha256=OBSERVER.sha256(selected),route_sha256=OBSERVER.sha256(ROOT/'tools/parent_signal_route.py'))
        def run(name,args):
            start=time.monotonic();p=subprocess.run(args,capture_output=True,text=True,timeout=20)
            (saved/(name+'.stdout')).write_text(p.stdout);(saved/(name+'.stderr')).write_text(p.stderr)
            record['commands'].append(dict(command=args,exit_code=p.returncode,elapsed_seconds=time.monotonic()-start,stdout=name+'.stdout',stderr=name+'.stderr'))
            self.assertEqual(p.returncode,0,p.stderr);return p.stdout
        def launch(name,args):
            files=[(saved/(name+ext)).open('w') for ext in ('.stdout','.stderr')];streams.extend(files)
            p=subprocess.Popen(args,stdout=files[0],stderr=files[1]);processes.append((p,args,name,time.monotonic()));return p
        def wait_file(path,p):
            end=time.monotonic()+12
            while not path.exists() and p.poll() is None and time.monotonic()<end:time.sleep(.005)
            self.assertTrue(path.exists(),str(path))
        def ticks(pid):
            raw=Path('/proc',str(pid),'stat').read_text();return raw[raw.rindex(')')+2:].split()[19]
        def symbols(name):
            return {l.split()[2]:int(l.split()[0],16) for l in run(name+'-symbols',['nm','-n',str(saved/name)]).splitlines() if len(l.split())==3 and l.split()[1].lower()=='t'}
        try:
            cc=shutil.which('cc');self.assertTrue(cc)
            assembly=PARENT_ASM
            if mode=='bad-type':assembly=assembly.replace('$0x44556677,%rdi','$0x44556678,%rdi')
            if mode=='bad-signal':assembly=assembly.replace('$15,%rsi','$14,%rsi')
            if mode=='bad-mask':assembly=assembly.replace('xor %rdx,%rdx','mov $1,%rdx')
            for name,content in (('wrapper.c',OLD.WRAPPER),('loader.c',LOADER),('parent.S',assembly),('dispatch.S',DISPATCH_ASM)):
                (saved/name).write_text(content)
            for name in ('wrapper','loader'):
                run('compile-'+name,[cc,'-g','-O0','-no-pie','-pthread',str(saved/(name+'.c')),'-o',str(saved/name)])
            for name in ('parent','dispatch'):
                run('compile-'+name,[cc,'-nostdlib','-shared','-Wl,-Bsymbolic',str(saved/(name+'.S')),'-o',str(saved/(name+'.so'))])
            ps=symbols('parent.so');ds=symbols('dispatch.so');ws=symbols('wrapper');ls=symbols('loader')
            os.mkfifo(saved/'gate',0o600)
            args=[str(saved/'wrapper'),str(saved/'ready'),str(saved/'gate'),str(saved/'wrapper'),'--relay',str(saved/'loader'),str(saved/'parent.so'),str(saved/'dispatch.so'),mode,
                  str(saved/'stage'),str(saved/'go'),str(saved/'result'),str(saved/'child')]+[hex(ds[n]) for n in ('kevent_site','merge_site','invoke_site')]+[hex(ps[n]) for n in ('fixture_entry','source_global','queue_global','domain_global')]
            parent=launch('wrapper',args);wait_file(saved/'ready',parent)
            def s(role, **fields):
                names={'create-call':'create_call','create-return':'create_return','context':'context_site','handler':'handler_site','activation':'activation_return',
                       'queue-activate':'queue_activate','dispatch-main':'dispatch_main','callback':'callback_site','kevent':'kevent_site','merge':'merge_site','invoke':'invoke_site'}
                image='dispatch' if role in ('kevent','merge','invoke') else 'parent'
                return dict(name=role,image=image,vm_address=(ds if image=='dispatch' else ps)[names[role]],route_role=role,**fields)
            cfg=dict(qualification_only=True,pid=parent.pid,start_ticks=ticks(parent.pid),gate=str(saved/'gate'),exec_argv=args[3:],association_evidence='authored FIFO wrapper and two separate manually mapped ELF images',
                wrapper_site=dict(name='wrapper',image='wrapper',vm_address=ws['wrapper_site'],address=ws['wrapper_site']),
                wrapper_images={'wrapper':dict(suffix=str(saved/'wrapper'),sha256=OBSERVER.sha256(saved/'wrapper'))},
                images={n:dict(suffix=str(saved/(n+'.so')),sha256=OBSERVER.sha256(saved/(n+'.so'))) for n in ('parent','dispatch')},
                child_config=str(saved/'child-config.json'),max_events=100 if mode=='event-bound' else 1024,
                signal_route=dict(parent_image='parent',dispatch_image='dispatch',source_vm=ps['source_global'],queue_vm=ps['queue_global'],domain_vm=ps['domain_global'],callback_vm=ps['callback_site'],type_vm=ps['type_global']),
                phases=[dict(name='create',sites=[s('create-call'),s('create-return'),s('context'),s('handler',advance=True)]),
                    dict(name='activation',sites=[s('callback'),s('activation',advance=True)]),
                    dict(name='queue',sites=[s('callback'),s('queue-activate'),s('dispatch-main',advance=True,next_phase='unload')]),
                    dict(name='unload',unload=True,sites=[s(r) for r in ('kevent','merge','invoke','callback')])])
            if mode=='missing-map':cfg['images']['dispatch']['suffix']+='.missing'
            if mode=='wrong-hash':cfg['images']['dispatch']['sha256']='0'*64
            if mode=='wrong-backing':
                cfg['images']['dispatch'].update(suffix=str(saved/'dispatch.so')+' (deleted)', aliases=[str(saved/'dispatch.so')])
            if mode=='bound':
                cfg['signal_route'].pop('type_vm');cfg['signal_route']['type_literal']=0x44556677
            (saved/'config.json').write_text(json.dumps(cfg,indent=2)+'\n')
            observer=launch('observer',[sys.executable,'-B',str(selected),'--config',str(saved/'config.json'),'--output',str(saved/'capture'),'--seconds','3' if mode=='bound' else '8'])
            bad_setup=mode in ('bad-topology','bad-topology-read','missing-map','corrupt-map','wrong-hash','wrong-backing','bad-type','bad-signal','bad-mask')
            if not bad_setup:
                wait_file(saved/'stage',observer);wait_file(saved/'child',observer)
                child_pid=int((saved/'child').read_text())
                child=dict(pid=child_pid,start_ticks=ticks(child_pid),darwin_pid=child_pid,association_evidence='authored fork child with exact PPid',
                    images={'loader':dict(suffix=str(saved/'loader'),sha256=OBSERVER.sha256(saved/'loader'))},
                    site=dict(name='child',image='loader',vm_address=ls['child_site'],address=ls['child_site']))
                (saved/'child-config.json').write_text(json.dumps(child))
                wait_file(saved/'capture/unload-armed',observer)
                (saved/'go').touch()
            observer.wait(timeout=15)
            state=json.loads((saved/'capture/observation.json').read_text());record['observation']=state
            receipt=json.loads((saved/'capture/driver.json').read_text())
            self.assertLess(receipt['elapsed_seconds'],12)
            self.assertEqual(state['remaining_traced_tids'],[])
            self.assertNotIn('stop_all_error',state)
            self.assertNotIn('detach_errors',state)
            rows=[e for e in state['events'] if e['kind']=='signal-route'];classes=[e['classification'] for e in rows]
            failures={'badread','bad-topology','bad-topology-read','out-of-order','bad-merge','bad-queue','missing-map','corrupt-map','wrong-hash','wrong-backing','bad-type','bad-signal','bad-mask'}
            if mode in failures:
                self.assertEqual(observer.returncode,1,state)
                self.assertEqual(state['outcome'],'observer-error')
                if mode in ('badread','bad-topology-read'):
                    failure=next(e for e in rows if 'error' in e)
                    self.assertTrue(any('error' in r for r in failure['reads'].values()))
                    if mode=='bad-topology-read':self.assertIn('S',failure['reads'])
                if bad_setup:self.assertFalse((saved/'capture/unload-armed').exists())
                if mode=='wrong-backing':self.assertIn('mapped backing device/inode mismatch',state['error'])
                if mode in ('bad-type','bad-signal','bad-mask'):
                    failure=next(e for e in rows if 'error' in e)
                    self.assertIn('source_create_arguments',failure)
                    self.assertIn('imported_signal_type',failure['reads'])
            else:
                self.assertEqual(observer.returncode,0,state)
                self.assertEqual(state['kernel_exec_events'],2)
                self.assertNotEqual(state['authenticated_images']['parent']['slide'],state['authenticated_images']['dispatch']['slide'])
                self.assertIn('activated-topology',classes);self.assertIn('dispatch-main-after-queue-return',classes)
                for reason in ('phase-arm','before-unload','SIGTERM'):
                    self.assertTrue(any(e['kind']=='task-census' and e['reason']==reason and e['exact'] for e in state['events']),reason)
                for signum in (signal.SIGRTMIN+1,signal.SIGTRAP,signal.SIGTERM):
                    self.assertTrue(any(e['kind']=='signal' and e['signal']==signum for e in state['events']))
                if mode=='event-bound':
                    self.assertEqual(state['outcome'],'event-bound-detach');self.assertFalse(state['absence_claim_valid'])
                    self.assertIn('unrelated-note',classes)
                else:
                    self.assertIn('selected-invoke-before-event',classes)
                    self.assertIn('unrelated-note',classes);self.assertIn('unrelated-source-merge',classes);self.assertIn('unrelated-source-invoke',classes)
                    worker_hit=next(e for e in rows if e['classification']=='selected-invoke-before-event')
                    self.assertNotEqual(worker_hit['tid'],parent.pid)
                    self.assertTrue(any(e['kind']=='thread-initial-stop' and e['tid']==worker_hit['tid'] for e in state['events']))
                    expected='selected-error-note' if mode=='error' else 'selected-drop-note' if mode=='drop' else 'selected-note'
                    self.assertIn(expected,classes)
                    note=next(e for e in rows if e['classification']==expected)
                    self.assertNotEqual(note['reads']['udata']['unsigned'],state['signal_route']['topology']['unote'])
                    self.assertEqual(note['reads']['fflags']['unsigned'],0x11223344)
                    self.assertEqual(note['reads']['xflags']['unsigned'],0x55667788)
                    if mode in ('error','drop','note-only'):self.assertEqual(state['signal_route']['post_event_invocations'],0)
                    else:self.assertEqual(state['signal_route']['post_event_invocations'],1)
                    if mode=='cross-thread':
                        invocation=next(e for e in rows if e['classification']=='selected-source-invoke')
                        self.assertNotEqual(invocation['tid'],invocation['last_matched_merge']['tid'])
                        self.assertIn('causality unknown',invocation['ordering'])
                    self.assertIn('selected-callback',classes)
                    self.assertEqual((saved/'result').read_text(),'3')
                    self.assertTrue(all(i['end_monotonic_ns'] is not None and i['hardware_slots']<=4 and 'debug_register_readbacks' in i for i in state['intervals']))
                    if mode=='bound':
                        self.assertEqual(state['outcome'],'bounded-detach');self.assertIsNone(parent.poll())
                        self.assertIn('TracerPid:\t0',Path('/proc',str(parent.pid),'status').read_text())
                    else:
                        self.assertEqual(state['outcome'],'fault-detach')
                        self.assertEqual(parent.wait(timeout=3),-signal.SIGSEGV)
            self.assertFalse(state['original_result_claim'])
            record['passed']=True
        finally:
            if child_pid is None and (saved/'child').exists():child_pid=int((saved/'child').read_text())
            if child_pid:
                try:os.kill(child_pid,signal.SIGKILL)
                except ProcessLookupError:pass
            for p,args,name,start in reversed(processes):
                if p.poll() is None:p.kill()
                p.wait(timeout=5)
                record['commands'].append(dict(command=args,exit_code=p.returncode,elapsed_seconds=time.monotonic()-start,stdout=name+'.stdout',stderr=name+'.stderr'))
            if child_pid:
                try:
                    pid,status=os.waitpid(child_pid,0);record['synthetic_cleanup_wait']=dict(pid=pid,raw_status=status)
                except ChildProcessError:pass
            libc.prctl(36,prior.value,0,0,0)
            for f in streams:f.close()
            (saved/'record.json').write_text(json.dumps(record,indent=2)+'\n')
            print('PARENT_SIGNAL_ROUTE_QUALIFICATION '+str(saved),flush=True)


if __name__=='__main__':unittest.main()
