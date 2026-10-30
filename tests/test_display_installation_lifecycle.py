"""Exact receiver expressions under ordinary signals, a trap and a fault."""
import hashlib
import json
from pathlib import Path
import signal
import subprocess
import tempfile
import time
import unittest
from tools.observe_display_installation_lifecycle import config
from tools.observe_display_container_error import render

ORDER=['admission','admission_return','inserted','attach_return','import_return','host_registration','ownership','receive','resolved','service','table','service_result','reply_sent','activation','activation_return','job_removal','removal_return']

class LifecycleTests(unittest.TestCase):
    def test_hardware_site_budget(self):
        c=config('/tmp/auth');active=set(c['initial'])
        for name in ORDER:
            self.assertIn(name,active)
            spec=c['stages'][name];active.discard(name)
            active.difference_update(spec.get('remove',[]))
            active.update(spec.get('static_add',[])+spec.get('add',[]))
            self.assertLessEqual(len(active),4,(name,active))

    def test_exact_expressions_signals_trap_fault(self):
        self.capture(False)

    def test_diagnostic_schedule_and_signals(self):
        from unittest.mock import patch
        with patch.dict('os.environ', XSIM_DISPLAY_DATABASE_BOOTSTRAP='1'):
            self.capture(False, diagnostic=True)

    def test_diagnostic_recycled_object_refuses_join(self):
        from unittest.mock import patch
        with patch.dict('os.environ', XSIM_DISPLAY_DATABASE_BOOTSTRAP='1'):
            self.capture(False, diagnostic=True, recycled=True)

    def test_diagnostic_handoff_identity_guards(self):
        from unittest.mock import patch
        with patch.dict('os.environ',XSIM_DISPLAY_DATABASE_BOOTSTRAP='1'):
            c=config('/tmp/auth')
        stages=c['stages'];self.assertEqual(c['images']['dispatch']['fat_offset'],16384)
        birth={'ptid':[1,2,0],'start_ticks':'3'}
        saved={'diagnostic_merge':{'birth':birth,'hdr':100},'diagnostic_created':{'dmsg':200}}
        created=stages['diagnostic_created']['accept']
        self.assertTrue(eval(created,{'__builtins__':{}},dict(saved=saved,thread_birth=lambda:birth,r15=100)))
        # Another thread's return, or the same thread's other header, is not this creation.
        self.assertFalse(eval(created,{'__builtins__':{}},dict(saved=saved,thread_birth=lambda:{'ptid':[1,9,0],'start_ticks':'3'},r15=100)))
        self.assertFalse(eval(created,{'__builtins__':{}},dict(saved=saved,thread_birth=lambda:birth,r15=101)))
        dispose=stages['diagnostic_dispose']['accept']
        self.assertTrue(eval(dispose,{'__builtins__':{}},dict(saved=saved,rdi=200)))
        self.assertFalse(eval(dispose,{'__builtins__':{}},dict(saved=saved,rdi=201)))
        self.assertEqual(stages['diagnostic_receive']['remove'],['diagnostic_merge','diagnostic_created','diagnostic_dispose'])

    def test_diagnostic_no_setter_signals_fault(self):
        from unittest.mock import patch
        with patch.dict('os.environ', XSIM_DISPLAY_DATABASE_BOOTSTRAP='1'):
            self.capture(False, diagnostic=True, no_setter=True)

    def test_actual_watcher_flag_forwarding(self):
        import os, sys
        sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'tools'))
        from unittest.mock import patch
        from tools.stage_display_host_endpoint import namespace_popen
        from tools import observe_display_notifyd as watcher
        from tools import observe_display_container_error as observer
        from tools.observe_display_installation_lifecycle import main
        root=Path('/actual/final/source')
        with patch.dict(os.environ, XSIM_DISPLAY_INSTALLATION_LIFECYCLE='1', XSIM_DISPLAY_DATABASE_BOOTSTRAP='1'):
            forwarded=namespace_popen(lambda argv:argv,root)([str(root/'tools/observe_display_notifyd.py'),'--service','bootstrap-domain'])
            self.assertEqual(forwarded[0],str(root/'tools/observe_display_installation_lifecycle.py'))
            original=observer.config
            try:
                with patch.object(watcher,'main',side_effect=lambda: self.assertIn('diagnostic_receive',observer.config('bootstrap-domain')['stages'])):
                    main()
            finally: observer.config=original
        # The container invocation uses this existing exact forwarding clause.
        source=Path(__file__).resolve().parents[1]/'tools/run_display_owned_server.py'
        self.assertIn("if os.environ.get('XSIM_DISPLAY_DATABASE_BOOTSTRAP'): D[2:2]=['--env','XSIM_DISPLAY_DATABASE_BOOTSTRAP=1']",source.read_text())

    def test_diagnostic_identity_guards(self):
        from unittest.mock import patch
        with patch.dict('os.environ',XSIM_DISPLAY_DATABASE_BOOTSTRAP='1'):
            stages=config('/tmp/auth')['stages']
        birth={'ptid':[1,2,0],'start_ticks':'3'}
        saved={'diagnostic_receive':{'receiver_birth':birth},'diagnostic_decoded':{'request':123}}
        env=dict(saved=saved,thread_birth=lambda:birth,rsi=804,rbx=123)
        for name in ('diagnostic_decoded','diagnostic_demux_return','diagnostic_reply_send'):
            expression=stages[name]['accept']
            self.assertTrue(eval(expression,{'__builtins__':{}},env))
            for wrong in ({'ptid':[1,9,0],'start_ticks':'3'},{'ptid':[1,2,0],'start_ticks':'4'}):
                self.assertFalse(eval(expression,{'__builtins__':{}},dict(env,thread_birth=lambda:wrong)))
            self.assertFalse(eval(expression,{'__builtins__':{}},dict(env,**({'rsi':805} if name=='diagnostic_decoded' else {'rbx':124}))))

    def capture(self, failed_domain, diagnostic=False, no_setter=False, recycled=False):
        self.assertFalse(no_setter and not diagnostic)
        base=Path('/mnt/DATA/xsim-linux-cache/r53-fixtures');base.mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(dir=base) as tmp:
            d=Path(tmp);(d/'auth/lifetime').mkdir(parents=True);(d/'auth/lifetime/authentication.json').touch()
            c=config(d/'auth');order=ORDER
            if diagnostic:
                order=ORDER[:ORDER.index('ownership')+1]+['diagnostic_merge','diagnostic_created']+(['diagnostic_dispose'] if recycled else [])+['diagnostic_receive','diagnostic_decoded','diagnostic_backend_error','diagnostic_demux_return','diagnostic_demux_error','diagnostic_reply_send','diagnostic_reply_sent']
            installed_order=list(order)
            setters={'diagnostic_backend_error','diagnostic_demux_error'}
            if no_setter:order=[name for name in order if name not in setters]
            if diagnostic: c['stages']['diagnostic_reply_sent']['once']=False
            active=set(c['initial']);ever_armed=set(active)
            for name in order:
                self.assertIn(name,active)
                spec=c['stages'][name]
                if spec.get('once',True):active.discard(name)
                active.difference_update(spec.get('remove',[]))
                active.update(spec.get('add',[])+spec.get('static_add',[]))
                ever_armed.update(active)
                self.assertLessEqual(len(active),4,(name,active))
            if no_setter:
                self.assertTrue(setters <= ever_armed)
                self.assertFalse(setters & active)
            assembly=['.text','.global capture','capture:','push %rbp','mov %rsp,%rbp','sub $16384,%rsp']
            for i,n in enumerate(installed_order):
                if no_setter and n in setters:assembly += ['jmp skip_s%d'%i]
                assembly += ['lea data(%rip),%rax','lea data(%rip),%rbx','lea data(%rip),%rcx',
                             'lea data(%rip),%rdx','lea data(%rip),%rsi','lea data(%rip),%rdi',
                             'lea data(%rip),%r8','lea data(%rip),%r12','lea data(%rip),%r13','lea data(%rip),%r14','lea data(%rip),%r15',
                             'mov %rax,(%rsp)','mov %rax,8(%rsp)','mov %rax,-0x50(%rbp)',
                             'mov %rax,0x10(%rbp)','mov %rax,-0x30(%rbp)','mov %rax,-0x48(%rbp)','mov %rax,-0x78(%rbp)','mov $0,%rcx','lea label(%rip),%rax','mov %rax,-0x480(%rbp)',
                             '.global s%d'%i,'s%d: nop'%i]
                if n=='host_registration':assembly[-2:-2]=['lea host(%rip),%rsi']
                if n=='receive':assembly[-2:-2]=['lea wire(%rip),%rax']
                if n=='diagnostic_receive':assembly[-2:-2]=['lea dmsg_wire(%rip),%rax','lea dmsg(%rip),%r12']
                if n=='diagnostic_merge':assembly[-2:-2]=['lea wire(%rip),%rdi','mov $64,%esi']
                if n=='diagnostic_created':assembly[-2:-2]=['lea dmsg(%rip),%rax','lea wire(%rip),%r15']
                if n=='diagnostic_dispose':assembly[-2:-2]=['lea dmsg(%rip),%rdi']
                if n=='diagnostic_decoded':assembly[-2:-2]=['mov $804,%esi']
                if n in ('diagnostic_backend_error','diagnostic_demux_error'):
                    assembly[-2:-2]=['lea error_key(%rip),%rsi','movabs $0x1234567800000003,%rdx']
                if n=='admission':assembly[-2:-2]=['lea label(%rip),%rax']
                if n in ('activation','job_event'):assembly[-2:-2]=['lea label(%rip),%rdi']
                if n=='job_removal':assembly[-2:-2]=['lea label(%rip),%rsi']
                if no_setter and n in ('diagnostic_demux_return','diagnostic_reply_sent'):
                    assembly[-2:-2]=['xor %eax,%eax']
                if no_setter and n in setters:assembly += ['.global skip_s%d'%i,'skip_s%d: nop'%i]
            assembly+=['leave','ret','.data','data: .quad data,data','.zero 152','.asciz "com.apple.mobile.installd"','.zero 4096',
                       'host: .asciz "com.apple.CoreSimulator.host.bootstrap_port"','label: .asciz "com.apple.mobile.installd"','wire: .long 0x1513,64,1799,43011,0,0x40000324','.asciz "com.apple.mobile.installd"','.zero 15','.section .fixture,"aw"','.zero 0x850','.quad data','.zero 0x118','.quad data']
            if diagnostic:
                assembly=[line.replace('.asciz "com.apple.mobile.installd"','.asciz "com.apple.diagnosticd"') if i>assembly.index('wire: .long 0x1513,64,1799,43011,0,0x40000324') else line for i,line in enumerate(assembly)]
                assembly+=['.data','error_key: .asciz "error"','dmsg: .zero 0x48','.long 0','.zero 12',
                           'dmsg_wire: .long 0x1513,64,1799,43011,0,0x40000324','.asciz "com.apple.diagnosticd"','.zero 64']
            protected=[]
            for ins in assembly:
                if ins=='leave':
                    protected += ['mov -%d(%%rbp),%%%s'%(200+8*j,r) for j,r in enumerate(('rbx','r12','r13','r14','r15'))]
                protected.append(ins)
                if ins=='sub $16384,%rsp':
                    protected += ['mov %%%s,-%d(%%rbp)'%(r,200+8*j) for j,r in enumerate(('rbx','r12','r13','r14','r15'))]
            assembly=protected
            (d/'a.S').write_text('\n'.join(assembly)+'\n')
            (d/'a.c').write_text(r'''#define _GNU_SOURCE
#include <signal.h>
#include <stdio.h>
#include <unistd.h>
#include <sys/prctl.h>
static int n;void h(int s){n++;}extern void capture(void);
int main(int c,char**v){alarm(20);prctl(PR_SET_PTRACER,PR_SET_PTRACER_ANY);signal(SIGRTMIN+1,h);signal(SIGTRAP,h);fclose(fopen(v[1],"w"));while(access(v[2],F_OK))usleep(1000);raise(SIGRTMIN+1);__asm__("int3");capture();printf("handled=%d\n",n);fflush(stdout);*(volatile int*)0=1;}
''')
            subprocess.run(['cc','-no-pie','-g','-O0','-Wl,--section-start=.fixture=0x5f000',str(d/'a.c'),str(d/'a.S'),'-o',str(d/'a')],check=True,capture_output=True)
            syms={l.split()[2]:int(l.split()[0],16) for l in subprocess.check_output(['nm',str(d/'a')],text=True).splitlines() if len(l.split())==3}
            c.update(image=str(d/'a'),sha256=hashlib.sha256((d/'a').read_bytes()).hexdigest(),text_vm=0x400000,fat_offset=0,release_path=str(d/'go'))
            for i,n in enumerate(installed_order):
                spec=c['stages'][n];spec['vm']=syms['s%d'%i]
                if 'next_address' in spec:
                    spec['capture']['qualified_dynamic_address']=spec['next_address']
                    target=spec['add'][0];spec.pop('next_address');spec.setdefault('static_add',[]).extend(spec.pop('add'))
                spec.pop('finish',None)
            for n,spec in c['stages'].items():
                if n not in installed_order:spec['vm']=syms['s0']
            if no_setter:
                self.assertEqual(len({c['stages'][name]['vm'] for name in setters}),2)
                for name in setters:self.assertNotEqual(c['stages'][name]['vm'],syms['s0'])
            import struct
            data=(d/'a').read_bytes();phoff=struct.unpack_from('<Q',data,32)[0];phsize,phnum=struct.unpack_from('<HH',data,54)
            for j in range(phnum):
                kind,flags,offset,vaddr=struct.unpack_from('<IIQQ',data,phoff+j*phsize)
                if kind==1 and flags & 1:
                    c['text_vm']=vaddr-offset;break
            if diagnostic:
                c['images']['dispatch']=dict(image=c['image'],sha256=c['sha256'],text_vm=c['text_vm'],fat_offset=0)
            (d/'gdb').write_text(render(c))
            child=subprocess.Popen([str(d/'a'),str(d/'ready'),str(d/'go')],stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
            try:
                end=time.monotonic()+5
                while not(d/'ready').exists() and time.monotonic()<end:time.sleep(.01)
                r=subprocess.run(['gdb','-q','-nx','-batch','-p',str(child.pid),'-x',str(d/'gdb')],capture_output=True,text=True,timeout=15)
                row=json.loads(next(l.split(' ',1)[1] for l in r.stdout.splitlines() if l.startswith('XSIM_REGISTRATION_RESULT ')))
                self.assertIsNone(row['error'],r.stdout+r.stderr)
                self.assertEqual([e['kind'] for e in row['events'] if e['kind']!='fault_delivery'],order)
                if diagnostic:
                    events={e['kind']:e for e in row['events']}
                    if no_setter:
                        for name in setters:self.assertNotIn(name,events)
                        birth=events['diagnostic_receive']['receiver_birth']
                        for name in ('diagnostic_decoded','diagnostic_demux_return','diagnostic_reply_send','diagnostic_reply_sent'):
                            self.assertEqual(events[name]['birth'],birth)
                        request=events['diagnostic_decoded']['request']
                        self.assertNotEqual(request,0)
                        self.assertEqual(events['diagnostic_decoded']['routine'],804)
                        self.assertEqual(events['diagnostic_demux_return']['request'],request)
                        self.assertEqual(events['diagnostic_reply_send']['request'],request)
                        self.assertEqual(events['diagnostic_demux_return']['reply'],events['diagnostic_reply_send']['reply'])
                        self.assertNotEqual(events['diagnostic_reply_send']['reply'],0)
                        self.assertEqual(events['diagnostic_demux_return']['result'],0)
                        self.assertEqual(events['diagnostic_reply_sent']['result'],0)
                    else:
                        self.assertEqual(events['diagnostic_backend_error']['error'],0x1234567800000003)
                        self.assertEqual(events['diagnostic_demux_error']['key'],'error')
                    merge,created,receive=events['diagnostic_merge'],events['diagnostic_created'],events['diagnostic_receive']
                    self.assertEqual(created['hdr'],merge['hdr']);self.assertEqual(created['destructor'],0)
                    self.assertEqual(receive['dispatch_message'],created['dmsg'])
                    self.assertEqual(receive['wire']['address'],created['dmsg']+0x58)
                    # The real captured receiver rows through the same join, behind a
                    # synthetic selected copyout into the merged header.
                    from tools.observe_display_bootstrap_owner import handoff_join
                    birth=merge['birth'];t=merge['monotonic_ns']-2
                    held=dict(pid=birth['ptid'][0],tid=birth['ptid'][1],thread_birth=birth['start_ticks'])
                    backend=[dict(monotonic_ns=t,owner=dict(kind='copyout',owner=held,copyout=dict(destination=merge['hdr'],size=64,source_bytes=merge['wire']['bytes']))),
                             dict(monotonic_ns=t,owner=dict(kind='copyout_return',status=0)),
                             dict(monotonic_ns=t+1,owner=dict(kind='fill_return',ext=[merge['hdr'],64,0,0]))]
                    joined=handoff_join(backend,row['events'])
                    if recycled:
                        self.assertEqual(events['diagnostic_dispose']['dmsg'],created['dmsg'])
                        self.assertEqual(joined['missing_edge'],'object_live_until_handler',joined)
                    elif not no_setter:
                        self.assertTrue(joined['joined'],joined)
                self.assertEqual(row['outcome'],'fault',r.stdout+r.stderr+repr(child.poll()));self.assertEqual(len(row['traps']),1)
                out,_=child.communicate(timeout=3);self.assertEqual(child.returncode,-signal.SIGSEGV);self.assertEqual(out,'handled=2\n')
            finally:
                if child.poll() is None:child.kill()
                child.communicate()
