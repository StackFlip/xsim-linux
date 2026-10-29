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

    def test_four_sites_on_measured_failure_route(self):
        c=self.configuration();active={'directory_request','prefs_sync','prefs_create','prefs_lookup'}
        for name in ORDER:
            self.assertIn(name,active)
            s=c['stages'][name];active.difference_update(s.get('remove',[]))
            if s.get('once',True):active.discard(name)
            active.update(s.get('static_add',[]));active.update(s.get('add',[]));self.assertLessEqual(len(active),4,name)

    def test_exact_expressions_with_signals_trap_and_fault(self):
        c=self.configuration()
        # Execute exact capture expressions. Runtime symbol slots are two real
        # pointer cells placed at the observer's RIP-relative displacements.
        with tempfile.TemporaryDirectory(dir='/mnt/DATA/xsim-linux-cache/r53-fixtures') as tmp:
            d=Path(tmp)
            assembly=['.text','.global capture','capture:','push %rbp','mov %rsp,%rbp','sub $16384,%rsp']
            for i,n in enumerate(ORDER):
                if n == 'seeding_worker':
                    assembly += ['leave','ret','.global worker_capture','worker_capture:','push %rbp','mov %rsp,%rbp','sub $16384,%rsp']
                assembly += ['lea data(%rip),%rdi','lea data(%rip),%rsi','lea data(%rip),%rdx','lea data(%rip),%rax','lea data(%rip),%rbx','lea data(%rip),%r9','lea data(%rip),%r12','lea data(%rip),%r13','mov $32,%ecx','mov $32,%r8d','mov $32,%r9d','.global s%d'%i,'s%d: nop'%i]
                if n == 'false_request':
                    assembly[-2:-2] = ['xor %r11,%r11']
                    assembly[-1] = 's%d: .byte 0x66,0x0f,0x1f,0x44,0,0' % i
                    assembly += ['outer_return: cmp $1,%r11','je outer_done','jmp outer_skip','outer_skip:']
                if n == 'false_query':
                    assembly[-2:-2] = ['mov 8(%rbp),%r10','mov %r10,-16(%rbp)',
                        'lea s%d(%%rip),%%r10' % ORDER.index('false_caller'), 'mov %r10,8(%rbp)']
                if n == 'false_caller':
                    assembly[-2:-2] = ['lea s%d(%%rip),%%r10' % ORDER.index('false_result'), 'mov %r10,8(%rbp)']
                if n == 'false_result':
                    assembly[-1:] += ['mov $1,%r11','jmp outer_return','outer_done:',
                        'mov -16(%rbp),%r10','mov %r10,8(%rbp)']
                if n in ('content_request','final_scan_results','rebuild_response','container_registration','installation_connection','registration_proxy','installation_request','installation_error_constructor','installation_error_constructed','installation_error','container_callback','container_error_store','installation_endpoint_lookup','installation_endpoint_request','installation_endpoint_result','bootstrap_pipe_call','bootstrap_pipe_entry','bootstrap_pack','bootstrap_wire_call','bootstrap_wire_return','bootstrap_error_extract','bootstrap_reply_release'):
                    assembly[-2:-2] = ['lea data(%rip),%rcx','mov %rcx,8(%rsp)','lea data(%rip),%rcx','lea data(%rip),%r15','lea data(%rip),%r14','mov %rcx,-0x68(%rbp)','mov %rcx,-0x88(%rbp)','mov %rcx,-0x48(%rbp)']
                if n in ('directory_producer','directory_error_create','filter_branch'):
                    displacement={'directory_producer':0x337d8-0x211ac,'directory_error_create':0x337c0-0x15077,'filter_branch':0x37cc8-0x261a0}[n]
                    assembly+=['jmp skip%d'%i,'.org s%d+%d'%(i,displacement),'.quad slot','skip%d:'%i]
            assembly+=['leave','ret','.global legacy_site','legacy_site: nop','.data','slot: .quad data','data: .quad data,data,data,data,data,data', '.zero 4096']
            (d/'a.S').write_text('\n'.join(assembly)+'\n')
            (d/'a.c').write_text(r'''#define _GNU_SOURCE
#include <pthread.h>
#include <signal.h>
#include <stdio.h>
#include <unistd.h>
#include <sys/prctl.h>
static int n;void h(int s){n++;}extern void capture(void);extern void worker_capture(void);void *worker(void *p){worker_capture();return 0;}
int main(int c,char**v){alarm(20);prctl(PR_SET_PTRACER,PR_SET_PTRACER_ANY);signal(SIGRTMIN+1,h);signal(SIGTRAP,h);fclose(fopen(v[1],"w"));while(access(v[2],F_OK))usleep(1000);raise(SIGRTMIN+1);__asm__("int3");capture();pthread_t t;pthread_create(&t,0,worker,0);pthread_join(t,0);printf("handled=%d\n",n);fflush(stdout);*(volatile int*)0=1;}
''')
            subprocess.run(['cc','-pthread','-static','-g','-O0',str(d/'a.c'),str(d/'a.S'),'-o',str(d/'a')],check=True,capture_output=True)
            syms={l.split()[2]:int(l.split()[0],16) for l in subprocess.check_output(['nm',str(d/'a')],text=True).splitlines() if len(l.split())==3}
            c.update(image=str(d/'a'),sha256=hashlib.sha256((d/'a').read_bytes()).hexdigest(),text_vm=0x400000,fat_offset=0,initial=['directory_request'],release_path=str(d/'go'),images={})
            for i,n in enumerate(ORDER):
                c['stages'][n].pop('image',None);c['stages'][n]['vm']=syms['s%d'%i]
            for unused in ('bootstrap_result','bootstrap_block_return','builder_result','container_registration_return'):
                c['stages'][unused]['vm']=syms['legacy_site']
            c['stages']['legacy_call'].pop('image',None)
            c['stages']['legacy_call']['vm']=syms['legacy_site']
            c['stages']['seeding_worker_return']['finish']=False
            c['stages']['bootstrap_result']['once']=False
            c['stages']['directory_request']['capture']=dict(path='rdx',error_out='r9',birth='thread_birth()')
            c['stages']['directory_result']['capture']=dict(value='rax',birth='thread_birth()')
            (d/'gdb').write_text(render(c))
            child=subprocess.Popen([str(d/'a'),str(d/'ready'),str(d/'go')],stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
            try:
                end=time.monotonic()+5
                while not (d/'ready').exists() and time.monotonic()<end:time.sleep(.01)
                r=subprocess.run(['gdb','-q','-nx','-batch','-p',str(child.pid),'-x',str(d/'gdb')],capture_output=True,text=True,timeout=15)
                row=json.loads(next(l.split(' ',1)[1] for l in r.stdout.splitlines() if l.startswith('XSIM_REGISTRATION_RESULT ')))
                self.assertIsNone(row['error'],r.stdout+r.stderr)
                self.assertEqual([e['kind'] for e in row['events'] if e['kind']!='fault_delivery'],ORDER)
                events={e['kind']:e for e in row['events']}
                self.assertEqual(events['false_caller']['registers']['rip'], events['false_query']['caller'])
                self.assertEqual(events['false_result']['registers']['rip'], events['false_request']['return_address'])
                for role in ('false_caller','false_result'):
                    self.assertTrue(any(v['role']==role for v in row['validations']))
                self.assertEqual(events['false_response']['birth'],events['false_query']['birth'])
                self.assertNotEqual(events['seeding_dispatch']['thread'],events['seeding_worker']['thread'])
                self.assertEqual(row['outcome'],'fault');self.assertEqual(len(row['traps']),1)
                out,_=child.communicate(timeout=3);self.assertEqual(child.returncode,-signal.SIGSEGV);self.assertEqual(out,'handled=2\n')
            finally:
                if child.poll() is None:child.kill()
                child.communicate()
