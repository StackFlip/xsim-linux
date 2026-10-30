"""Qualify directory stage transitions and every added expression on host life."""
import hashlib
import json
from pathlib import Path
import signal
import subprocess
import tempfile
import time
import unittest
from tools.observe_display_directory_error import extend_config as directory_config
from tools.observe_display_getattrlist_backend import extend_config as backend_config
from tools.observe_display_database_bootstrap import extend_config
from tools.observe_display_container_error import render

ORDER=['directory_request','directory_conversion','directory_converted','directory_lower',
       'filter_branch','filter_tail','public_entry','adapter_entry','adapter_at','attribute_copy',
       'option_filter','adapter_return','public_return','directory_lower_return','directory_producer','directory_error_create',
       'directory_error_created','directory_produced','directory_result','error_domain','error_code',
       'after_log','directory_next','directory_next_result','next_request','next_result','system_url_release','defaults_branch_request','defaults_branch_result','false_request','false_query','false_response','false_path','false_caller','false_result','false_release','sync_request','sync_result','context_result','context_set','context_get','bootstrap_request','bootstrap_entry','bootstrap_lower_request','bootstrap_lower_response','bootstrap_block_call','builder_init','builder_initialized','builder_request','seeding_dispatch','seeding_worker','enumerate_entry','stats_request','stats_result','rebuild_request','rebuild_body','rebuild_context_request','rebuild_context_body','scan_request','workspace_request','workspace_result','content_request','content_response','scan_stored','scan_error','save_context_request','save_context_response','container_scan_request','registration_options','container_registration','installation_connection','connection_namespace','foundation_mach_create','foundation_mach_created','connection_initialized','installation_endpoint_lookup','lookup_type','lookup_handle','lookup_lookup_handle','lookup_flags','lookup_name','installation_endpoint_request','bootstrap_pipe_call','bootstrap_pipe_entry','bootstrap_pack','bootstrap_wire_call','bootstrap_wire_return','bootstrap_pipe_return','bootstrap_error_extract','bootstrap_error_extracted','bootstrap_reply_release','installation_endpoint_response','installation_endpoint_result','installation_connected','registration_proxy','registration_proxy_result','installation_request','installation_error_constructor','installation_error_constructed','installation_error','container_callback','container_error_store','container_error_record','final_scan_results','enumeration_store','rebuild_response','enumerate_return','enumerate_consumer','seeding_write','seeding_write_callback','seeding_write_selector','seeding_write_return','seeding_completion','seeding_worker_return']

class DirectoryTests(unittest.TestCase):
    def configuration(self):
        c=dict(images={},stages=dict(directory_request=dict(capture={},static_add=[]),directory_result=dict(capture={}),after_log=dict(capture={})))
        return extend_config(backend_config(directory_config(c,lambda p:dict(image=p))))

    def test_foundation_identity_does_not_read_host_mount(self):
        from unittest.mock import patch
        c=self.configuration()
        with patch('pathlib.Path.read_bytes',side_effect=AssertionError('no host image dependency')):
            c=extend_config(c)
        self.assertEqual(c['images']['foundation']['sha256'],'1cb3f62a9e8ccfb1b01e456beefb6affc2f6d1ba22c7c8c401f5c7b76e1618c6')

    def test_forwarded_database_gate(self):
        from unittest.mock import patch
        with patch.dict('os.environ',XSIM_DISPLAY_DATABASE_BOOTSTRAP='1'):
            self.assertIn('pending_lookup',self.configuration()['stages'])

    def test_four_sites_on_measured_failure_route(self):
        c=self.configuration();active={'directory_request','prefs_sync','prefs_create','prefs_lookup'}
        for name in ORDER:
            self.assertIn(name,active)
            s=c['stages'][name];active.difference_update(s.get('remove',[]))
            if s.get('once',True):active.discard(name)
            active.update(s.get('static_add',[]));active.update(s.get('add',[]));self.assertLessEqual(len(active),4,name)

    def test_pending_lookup_signals_trap_fault(self):
        from unittest.mock import patch
        with patch.dict('os.environ', XSIM_DISPLAY_PENDING_LOOKUP='1'):
            c=self.configuration()
        for lower,status,reply in [(3,3,'data'),(0,3,'data'),(0,0x1234567800000003,'data'),(0,0,'data'),(0,0,'0'),(0,0,'1'),(0,0,'truncated')]:
            order=ORDER[:ORDER.index('builder_request')+1]+['pending_lookup','pending_request','pending_pipe_call','pending_mach_call','pending_mach_return','pending_pipe_return']
            if not lower: order+=['pending_error_extract','pending_error_extracted']
            if status and reply=='data': order+=['pending_reply_release']
            order+=['pending_response','pending_return']
            active={'directory_request','prefs_sync','prefs_create','prefs_lookup'}
            for name in order:
                spec=c['stages'][name]
                self.assertIn(name,active)
                active.difference_update(spec.get('remove',[]));active.discard(name)
                active.update(spec.get('static_add',[]));active.update(spec.get('add',[]))
                self.assertLessEqual(len(active),4,name)
            with self.subTest(lower=lower,status=status,reply=reply):
                self.run_fixture(c,order,status,reply,lower)

    def test_post_diagnosticd_composed_continuation(self):
        from unittest.mock import patch
        with patch.dict('os.environ', XSIM_DISPLAY_PENDING_LOOKUP='1', XSIM_DISPLAY_POST_DIAGNOSTICD='1'):
            c=self.configuration()
        pending=['pending_lookup','pending_request','pending_pipe_call','pending_mach_call','pending_mach_return','pending_pipe_return','pending_error_extract','pending_error_extracted','pending_reply_release','pending_response','pending_return']
        following=['diagnostic_error_branch','diagnostic_pipe_null','diagnostic_log_return','diagnostic_original_caller','persistent_request','persistent_result']
        order=['builder_request']+pending+following+ORDER[ORDER.index('seeding_dispatch'):]
        active={'builder_request'}
        for name in order:
            spec=c['stages'][name]
            self.assertIn(name,active)
            active.difference_update(spec.get('remove',[]));active.discard(name)
            active.update(spec.get('static_add',[]));active.update(spec.get('add',[]))
            self.assertLessEqual(len(active),4,name)
        self.run_fixture(c,order,3)

    def test_wrong_process_birth_refused(self):
        self.run_fixture(self.configuration(),ORDER,wrong_birth=True)

    def test_exact_expressions_with_signals_trap_and_fault(self):
        self.run_fixture(self.configuration(),ORDER)

    def run_fixture(self,c,order,status=0,reply='data',lower=0,wrong_birth=False):
        import copy
        c=copy.deepcopy(c)
        # Execute exact capture expressions. Runtime symbol slots are two real
        # pointer cells placed at the observer's RIP-relative displacements.
        with tempfile.TemporaryDirectory(dir='/mnt/DATA/xsim-linux-cache/r53-fixtures') as tmp:
            d=Path(tmp)
            assembly=['.text','.global capture','capture:','push %rbp','mov %rsp,%rbp','sub $16384,%rsp']
            for i,n in enumerate(order):
                if n == 'seeding_worker':
                    assembly += ['leave','ret','.global worker_capture','worker_capture:','push %rbp','mov %rsp,%rbp','sub $16384,%rsp']
                if n == 'pending_lookup': assembly += ['pending_begin:']
                assembly += ['lea data(%rip),%rdi','lea data(%rip),%rsi','lea data(%rip),%rdx','lea data(%rip),%rax','lea data(%rip),%rbx','lea data(%rip),%r9','lea data(%rip),%r12','lea data(%rip),%r13','mov $32,%ecx','mov $32,%r8d','mov $32,%r9d','.global s%d'%i,'s%d: nop'%i]
                if n == 'false_request':
                    assembly[-2:-2] = ['xor %r11,%r11']
                    assembly[-1] = 's%d: .byte 0x66,0x0f,0x1f,0x44,0,0' % i
                    assembly += ['outer_return: cmp $1,%r11','je outer_done','jmp outer_skip','outer_skip:']
                if n == 'false_query':
                    assembly[-2:-2] = ['mov 8(%rbp),%r10','mov %r10,-16(%rbp)',
                        'lea s%d(%%rip),%%r10' % order.index('false_caller'), 'mov %r10,8(%rbp)']
                if n == 'false_caller':
                    assembly[-2:-2] = ['lea s%d(%%rip),%%r10' % order.index('false_result'), 'mov %r10,8(%rbp)']
                if n == 'false_result':
                    assembly[-1:] += ['mov $1,%r11','jmp outer_return','outer_done:',
                        'mov -16(%rbp),%r10','mov %r10,8(%rbp)']
                if n in ('content_request','final_scan_results','rebuild_response','container_registration','installation_connection','registration_proxy','installation_request','installation_error_constructor','installation_error_constructed','installation_error','container_callback','container_error_store','installation_endpoint_lookup','installation_endpoint_request','installation_endpoint_result','bootstrap_pipe_call','bootstrap_pipe_entry','bootstrap_pack','bootstrap_wire_call','bootstrap_wire_return','bootstrap_error_extract','bootstrap_reply_release'):
                    assembly[-2:-2] = ['lea data(%rip),%rcx','mov %rcx,8(%rsp)','lea data(%rip),%rcx','lea data(%rip),%r15','lea data(%rip),%r14','mov %rcx,-0x68(%rbp)','mov %rcx,-0x88(%rbp)','mov %rcx,-0x48(%rbp)']
                if n in ('directory_producer','directory_error_create','filter_branch'):
                    displacement={'directory_producer':0x337d8-0x211ac,'directory_error_create':0x337c0-0x15077,'filter_branch':0x37cc8-0x261a0}[n]
                    assembly+=['jmp skip%d'%i,'.org s%d+%d'%(i,displacement),'.quad slot','skip%d:'%i]
                if n == 'builder_request' and 'pending_lookup' in order:
                    assembly += ['call wrong_thread']
                if n == 'pending_lookup':
                    assembly[-2:-2]=['lea s%d(%%rip),%%r10'%order.index('pending_return'),'mov %r10,(%rsp)','lea data(%rip),%r10','mov %r10,16(%rsp)','mov %r10,24(%rsp)']
                if n == 'pending_request':
                    assembly[-2:-2]=['lea reply_slot(%rip),%rdx']
                if n == 'pending_pipe_call':
                    assembly[-2:-2]=['lea internal_slot(%rip),%rcx','mov $804,%esi']
                if n == 'pending_pipe_return':
                    assembly[-2:-2]=['mov $%d,%%eax'%lower]
                if n in ('pending_error_extract','pending_reply_release'):
                    assembly[-2:-2]=['mov internal_slot(%rip),%rdi','lea error_key(%rip),%rsi','movabs $%d,%%r14'%status]
                if n == 'pending_error_extracted':
                    assembly[-2:-2]=['movabs $%d,%%rax'%status]
                if n == 'pending_mach_call':
                    assembly[-2:-2]=[('mov wire_slot(%rip),%rdi' if reply=='truncated' else 'lea wire(%rip),%rdi'),'mov $3,%esi','mov $28,%edx','mov $4096,%ecx']
                if n == 'persistent_request':
                    assembly[-2:-2]=['lea data(%rip),%rcx']
                if n in ('diagnostic_error_branch',):
                    assembly[-2:-2]=['mov $3,%eax','xor %ebx,%ebx']
                if n == 'diagnostic_pipe_null':
                    assembly[-2:-2]=['xor %ebx,%ebx']
                if n in ('pending_mach_return','pending_response','pending_return'):
                    assembly[-2:-2]=['mov $%d,%%eax'%(0 if n=='pending_mach_return' else status & 0xffffffff)]
                if n == 'pending_return' and 'diagnostic_error_branch' in order:
                    assembly += ['test %eax,%eax','jnz diagnostic_error_taken','ud2','diagnostic_error_taken:']
                if n == 'diagnostic_pipe_null':
                    assembly += ['test %rbx,%rbx','jz diagnostic_null_taken','ud2','diagnostic_null_taken:']
            if 'seeding_worker' not in order:
                assembly+=['leave','ret','.global worker_capture','worker_capture:','push %rbp','mov %rsp,%rbp','sub $16384,%rsp','jmp pending_begin']
            assembly+=['leave','ret','.global legacy_site' ,'legacy_site: nop','.data','slot: .quad data','data: .quad data,data,data,data,data,data', '.zero 4096','error_key: .asciz \"error\"','.global internal_slot','internal_slot: .quad '+('0' if reply=='truncated' else reply),'.global reply_slot','reply_slot: .quad '+('0' if reply=='truncated' else reply),' .global wire_slot','wire_slot: .quad wire','wire: .long 0,28,17,18,0,42,123']
            # Host ABI: preserve callee-saved registers across pthread fixtures.
            protected=[]
            regs=('rbx','r12','r13','r14','r15')
            for ins in assembly:
                if ins=='leave':
                    protected += ['mov -%d(%%rbp),%%%s'%(200+8*j,r) for j,r in enumerate(regs)]
                protected.append(ins)
                if ins=='sub $16384,%rsp':
                    protected += ['mov %%%s,-%d(%%rbp)'%(r,200+8*j) for j,r in enumerate(regs)]
            (d/'a.S').write_text('\n'.join(protected)+'\n')
            (d/'a.c').write_text(r'''#define _GNU_SOURCE
#include <pthread.h>
#include <signal.h>
#include <stdio.h>
#include <unistd.h>
#include <sys/prctl.h>
#include <sys/mman.h>
extern void *reply_slot,*wire_slot,*internal_slot;
static int n;void h(int s){n++;}extern void capture(void);extern void worker_capture(void);void *worker(void *p){worker_capture();return 0;}
void wrong_thread(void){pthread_t t;pthread_create(&t,0,worker,0);pthread_join(t,0);}
int main(int c,char**v){alarm(20);prctl(PR_SET_PTRACER,PR_SET_PTRACER_ANY);signal(SIGRTMIN+1,h);signal(SIGTRAP,h);fclose(fopen(v[1],"w"));while(access(v[2],F_OK))usleep(1000);raise(SIGRTMIN+1);__asm__("int3");capture();pthread_t t;pthread_create(&t,0,worker,0);pthread_join(t,0);printf("handled=%d\n",n);fflush(stdout);*(volatile int*)0=1;}
''')
            if 'seeding_worker' not in order:
                c['stages']['pending_return']['finish']=False
                source=(d/'a.c').read_text().replace('capture();pthread_t t;pthread_create(&t,0,worker,0);pthread_join(t,0);','capture();')
                if reply=='truncated':
                    source=source.replace('alarm(20);','char *p=mmap(0,8192,PROT_READ|PROT_WRITE,MAP_PRIVATE|MAP_ANONYMOUS,-1,0);munmap(p+4096,4096);wire_slot=reply_slot=internal_slot=p+4096-24;((unsigned int*)wire_slot)[1]=64;alarm(20);')
                (d/'a.c').write_text(source)
            subprocess.run(['cc' ,'-pthread','-static','-g','-O0',str(d/'a.c'),str(d/'a.S'),'-o',str(d/'a')],check=True,capture_output=True)
            syms={l.split()[2]:int(l.split()[0],16) for l in subprocess.check_output(['nm',str(d/'a')],text=True).splitlines() if len(l.split())==3}
            c.update(image=str(d/'a'),sha256=hashlib.sha256((d/'a').read_bytes()).hexdigest(),text_vm=0x400000,fat_offset=0,initial=c.get('initial',['directory_request']),release_path=str(d/'go'),images={})
            for i,n in enumerate(order):
                c['stages'][n].pop('image',None);c['stages'][n]['vm']=syms['s%d'%i]
            for unused,spec in c['stages'].items():
                if unused not in order:
                    spec.pop('image',None);spec['vm']=syms['legacy_site']
            c['stages']['legacy_call'].pop('image',None)
            c['stages']['legacy_call']['vm']=syms['legacy_site']
            c['stages']['seeding_worker_return']['finish']=False
            c['stages']['bootstrap_result']['once']=False
            c['stages']['directory_request']['capture']=dict(path='rdx',error_out='r9',birth='thread_birth()')
            c['stages']['directory_result']['capture']=dict(value='rax',birth='thread_birth()')
            if wrong_birth: c['start_ticks']='-1'
            (d/'gdb').write_text(render(c))
            child=subprocess.Popen([str(d/'a'),str(d/'ready'),str(d/'go')],stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
            try:
                end=time.monotonic()+5
                while not (d/'ready').exists() and time.monotonic()<end:time.sleep(.01)
                r=subprocess.run(['gdb','-q','-nx','-batch','-p',str(child.pid),'-x',str(d/'gdb')],capture_output=True,text=True,timeout=15)
                row=json.loads(next(l.split(' ',1)[1] for l in r.stdout.splitlines() if l.startswith('XSIM_REGISTRATION_RESULT ')))
                if wrong_birth:
                    self.assertIn('PID/start mismatch',row['error'])
                    self.assertEqual(row['events'],[])
                    return
                self.assertIsNone(row['error'],r.stdout+r.stderr)
                self.assertEqual([e['kind'] for e in row['events'] if e['kind']!='fault_delivery'],order)
                events={e['kind']:e for e in row['events']}
                if 'false_query' in events:
                    self.assertEqual(events['false_caller']['registers']['rip'], events['false_query']['caller'])
                    self.assertEqual(events['false_result']['registers']['rip'], events['false_request']['return_address'])
                    for role in ('false_caller','false_result'):
                        self.assertTrue(any(v['role']==role for v in row['validations']))
                    self.assertEqual(events['false_response']['birth'],events['false_query']['birth'])
                if 'diagnostic_error_branch' in order:
                    self.assertEqual(events['pending_return']['registers']['rip'],events['pending_lookup']['caller'])
                    self.assertEqual(events['diagnostic_error_branch']['registers']['rbp'],events['pending_lookup']['registers']['rbp'])
                    self.assertEqual(events['diagnostic_error_branch']['value'],3)
                    self.assertEqual(events['diagnostic_pipe_null']['value'],0)
                    self.assertIn('persistent_result',events)
                if 'seeding_worker' in order:
                    self.assertNotEqual(events['seeding_dispatch']['thread'],events['seeding_worker']['thread'])
                else:
                    self.assertEqual(events['pending_return']['registers']['rip'],events['pending_lookup']['caller'])
                    self.assertTrue(any(v['role']=='pending_return' for v in row['validations']))
                    self.assertEqual(events['pending_return']['status'],status & 0xffffffff)
                    for name in order[order.index('pending_lookup'):]:
                        self.assertEqual(events[name]['thread'],events['false_query']['thread'])
                        self.assertEqual(events[name]['birth'],events['false_query']['birth'])
                    self.assertNotEqual(events['pending_lookup']['name_pointer'],status)
                    self.assertNotEqual(events['pending_pipe_call']['reply_out'],events['pending_request']['reply_out'])
                    self.assertEqual(events['pending_pipe_call']['routine'],804)
                    self.assertEqual(events['pending_pipe_return']['status'],lower)
                    if not lower:
                        self.assertEqual(events['pending_error_extract']['reply'],events['pending_pipe_return']['reply'])
                        self.assertEqual(events['pending_error_extract']['key'],'error')
                        self.assertEqual(events['pending_error_extracted']['error'],status)
                        self.assertEqual(events['pending_error_extracted']['scalar'],status & 0xffffffff)
                    if reply in ('1','truncated'):
                        self.assertIn('unavailable',events['pending_pipe_return']['reply_raw'])
                    elif reply=='0':
                        self.assertEqual(events['pending_pipe_return']['reply_raw'],dict(address=0))
                    self.assertEqual(events['pending_mach_call']['wire']['complete'],reply!='truncated')
                    if status:
                        self.assertIsNone(events['pending_response']['reply_raw'])
                        self.assertTrue(events['pending_mach_return']['wire']['complete'])
                    elif reply in ('1','truncated'):
                        self.assertIn('unavailable',events['pending_response']['reply_raw'])
                    elif reply=='0':
                        self.assertEqual(events['pending_response']['reply_raw'],dict(address=0))
                self.assertEqual(row['outcome'],'fault','\n'.join(l for l in r.stdout.splitlines() if not l.startswith('XSIM_'))+r.stderr);self.assertEqual(len(row['traps']),1)
                out,_=child.communicate(timeout=3);self.assertEqual(child.returncode,-signal.SIGSEGV);self.assertEqual(out,'handled=2\n')
            finally:
                if child.poll() is None:child.kill()
                child.communicate()

class ReadinessTests(unittest.TestCase):
    def test_bounded_generation_and_lifetime_readiness(self):
        import os, types
        from tools.observe_display_database_bootstrap import READINESS_HELPERS
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);dest=root/'lsd-observer'/'lifetime';dest.mkdir(parents=True)
            raw=Path('/proc/self/stat').read_text();birth=raw[raw.rindex(')')+2:].split()[19]
            env=dict(pathlib=__import__('pathlib'),json=json,time=time,pid=os.getpid(),start=birth,
                CONFIG=dict(observer_ready_path=str(dest/'ready.json')),
                saved={'pending_mach_call':{'wire':{'size':172},'request':123}},
                gdb=types.SimpleNamespace(selected_thread=lambda:types.SimpleNamespace(ptid=[os.getpid(),os.getpid(),0])))
            exec(READINESS_HELPERS,env)
            self.assertFalse(env['selected_send_ready']())
            env['display_readiness']('ownership')
            receiver=json.loads((root/'receiver-armed.json').read_text())
            env['display_readiness']('pending_mach_call')
            self.assertTrue(env['selected_send_ready']())
            path=root/'selected-send.json';selected=json.loads(path.read_text())
            self.assertLess(receiver['monotonic_ns'],selected['monotonic_ns'])
            for key,value in [('generation','stale'),('birth','0'),('pid_namespace','pid:[wrong]')]:
                path.write_text(json.dumps(dict(selected,**{key:value})))
                self.assertFalse(env['selected_send_ready']())
            (root/'receiver-armed.json').unlink()
            with self.assertRaisesRegex(ValueError,'readiness timeout'):
                env['display_readiness']('pending_mach_call')
            self.assertEqual(json.loads(path.read_text())['pid_namespace'],'pid:[wrong]')
