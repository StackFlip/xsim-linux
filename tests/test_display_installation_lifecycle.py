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

    def capture(self, failed_domain):
        base=Path('/mnt/DATA/xsim-linux-cache/r53-fixtures');base.mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(dir=base) as tmp:
            d=Path(tmp);(d/'auth/lifetime').mkdir(parents=True);(d/'auth/lifetime/authentication.json').touch()
            c=config(d/'auth');order=ORDER
            assembly=['.text','.global capture','capture:','push %rbp','mov %rsp,%rbp','sub $16384,%rsp']
            for i,n in enumerate(order):
                assembly += ['lea data(%rip),%rax','lea data(%rip),%rbx','lea data(%rip),%rcx',
                             'lea data(%rip),%rdx','lea data(%rip),%rsi','lea data(%rip),%rdi',
                             'lea data(%rip),%r8','lea data(%rip),%r12','lea data(%rip),%r13','lea data(%rip),%r14','lea data(%rip),%r15',
                             'mov %rax,(%rsp)','mov %rax,8(%rsp)','mov %rax,-0x50(%rbp)',
                             'mov %rax,0x10(%rbp)','mov %rax,-0x30(%rbp)','mov %rax,-0x48(%rbp)','mov $0,%rcx','lea label(%rip),%rax','mov %rax,-0x480(%rbp)',
                             '.global s%d'%i,'s%d: nop'%i]
                if n=='host_registration':assembly[-2:-2]=['lea host(%rip),%rsi']
                if n=='receive':assembly[-2:-2]=['lea wire(%rip),%rax']
                if n=='admission':assembly[-2:-2]=['lea label(%rip),%rax']
                if n in ('activation','job_event'):assembly[-2:-2]=['lea label(%rip),%rdi']
                if n=='job_removal':assembly[-2:-2]=['lea label(%rip),%rsi']
            assembly+=['leave','ret','.data','data: .quad data,data','.zero 152','.asciz "com.apple.mobile.installd"','.zero 4096',
                       'host: .asciz "com.apple.CoreSimulator.host.bootstrap_port"','label: .asciz "com.apple.mobile.installd"','wire: .long 0x1513,64,1799,43011,0,0x40000324','.asciz "com.apple.mobile.installd"','.zero 15','.section .fixture,"aw"','.zero 0x850','.quad data','.zero 0x118','.quad data']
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
            for i,n in enumerate(order):
                spec=c['stages'][n];spec['vm']=syms['s%d'%i]
                if 'next_address' in spec:
                    spec['capture']['qualified_dynamic_address']=spec['next_address']
                    target=spec['add'][0];spec.pop('next_address');spec.setdefault('static_add',[]).extend(spec.pop('add'))
                spec.pop('finish',None)
            for n,spec in c['stages'].items():
                if n not in order:spec['vm']=syms['s0']
            import struct
            data=(d/'a').read_bytes();phoff=struct.unpack_from('<Q',data,32)[0];phsize,phnum=struct.unpack_from('<HH',data,54)
            for j in range(phnum):
                kind,flags,offset,vaddr=struct.unpack_from('<IIQQ',data,phoff+j*phsize)
                if kind==1 and flags & 1:
                    c['text_vm']=vaddr-offset;break
            (d/'gdb').write_text(render(c))
            child=subprocess.Popen([str(d/'a'),str(d/'ready'),str(d/'go')],stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
            try:
                end=time.monotonic()+5
                while not(d/'ready').exists() and time.monotonic()<end:time.sleep(.01)
                r=subprocess.run(['gdb','-q','-nx','-batch','-p',str(child.pid),'-x',str(d/'gdb')],capture_output=True,text=True,timeout=15)
                row=json.loads(next(l.split(' ',1)[1] for l in r.stdout.splitlines() if l.startswith('XSIM_REGISTRATION_RESULT ')))
                self.assertIsNone(row['error'],r.stdout+r.stderr)
                self.assertEqual([e['kind'] for e in row['events'] if e['kind']!='fault_delivery'],order)
                self.assertEqual(row['outcome'],'fault');self.assertEqual(len(row['traps']),1)
                out,_=child.communicate(timeout=3);self.assertEqual(child.returncode,-signal.SIGSEGV);self.assertEqual(out,'handled=2\n')
            finally:
                if child.poll() is None:child.kill()
                child.communicate()
