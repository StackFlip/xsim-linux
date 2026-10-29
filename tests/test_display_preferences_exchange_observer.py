"""Exact helpers and added stage expressions on ordinary signal/trap/fault life."""
import hashlib
import json
from pathlib import Path
import signal
import subprocess
import tempfile
import time
import unittest
from tools import observe_display_container_error as observer

SOURCE=r'''
#define _GNU_SOURCE
#include <signal.h>
#include <stdio.h>
#include <unistd.h>
#include <sys/prctl.h>
static int handled;
static void handler(int s){handled++;}
unsigned int message[16]={0,32,42,43,0,0x20000000,0x12345678,0xabcdef};
unsigned long connection[40]={0};
__asm__(".text\n.global capture\ncapture:\npush %rbp\nmov %rsp,%rbp\npush %rbx\npush %r15\nmov %rsi,%rbx\nmov %rsi,%r15\nmov %rdi,%rsi\nmov %rdi,%rax\nmov %rdi,%r8\n.global stage_a\nstage_a:\nnop\n.global stage_b\nstage_b:\nnop\n.global stage_c\nstage_c:\nnop\n.global stage_d\nstage_d:\nnop\npop %r15\npop %rbx\nleave\nret\n");
extern void capture(void*,void*);
int main(int argc,char**argv){alarm(20);prctl(PR_SET_PTRACER,PR_SET_PTRACER_ANY,0,0,0);signal(SIGRTMIN+1,handler);signal(SIGTRAP,handler);FILE*f=fopen(argv[1],"w");fclose(f);while(access(argv[2],F_OK))usleep(1000);raise(SIGRTMIN+1);__asm__ volatile("int3");capture(message,connection);printf("handled=%d\n",handled);fflush(stdout);*(volatile int*)0=1;}
'''

class ExchangeTests(unittest.TestCase):
    def test_exact_added_expressions_and_failure_preservation(self):
        with tempfile.TemporaryDirectory(dir='/mnt/DATA/xsim-linux-cache/r53-fixtures') as tmp:
            d=Path(tmp);(d/'fixture.c').write_text(SOURCE)
            subprocess.run(['cc','-static','-g','-O0',str(d/'fixture.c'),'-o',str(d/'fixture')],check=True,capture_output=True)
            symbols={l.split()[2]:int(l.split()[0],16) for l in subprocess.check_output(['nm',str(d/'fixture')],text=True).splitlines() if len(l.split())==3}
            stages={}
            # Every newly used expression is executed; malformed extents and type
            # failures remain records instead of fabricated bytes or success.
            captures=[dict(connection='rdi',state='opaque(rdi,256)',caller='word(rsp)'),
                      dict(connection='rbx',name='string(rdi)',operation='rsi',flags='rcx',port_out='r8',state='opaque(rbx,256)'),
                      dict(result='rax & 0xffffffff',connection='rbx',port='word(rbx+0x44) & 0xffffffff',state='opaque(rbx,256)'),
                      dict(message='rsi',connection='r15',dispatch_message='r13',wire='mach_message(rsi)',sent='mach_message(rax)',reply_object='xpc_object(rax)',invalid='mach_message(1)')]
            for i,(name,capture) in enumerate(zip('abcd',captures)):
                stages[name]=dict(vm=symbols['stage_'+name],capture=capture)
                if i<3: stages[name]['static_add']=['abcd'[i+1]]
                else: stages[name]['once']=False
            c=dict(image=str(d/'fixture'),sha256=hashlib.sha256((d/'fixture').read_bytes()).hexdigest(),text_vm=0x400000,fat_offset=0,initial=['a'],stages=stages,release_path=str(d/'go'))
            (d/'observer.gdb').write_text(observer.render(c))
            child=subprocess.Popen([str(d/'fixture'),str(d/'ready'),str(d/'go')],stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
            try:
                end=time.monotonic()+5
                while not (d/'ready').exists() and time.monotonic()<end:time.sleep(.01)
                run=subprocess.run(['gdb','-q','-nx','-batch','-p',str(child.pid),'-x',str(d/'observer.gdb')],capture_output=True,text=True,timeout=15)
                self.assertEqual(run.returncode,0,run.stderr)
                row=json.loads(next(l.split(' ',1)[1] for l in run.stdout.splitlines() if l.startswith('XSIM_REGISTRATION_RESULT ')))
                self.assertIsNone(row['error'],run.stdout+run.stderr)
                self.assertEqual(len(row['traps']),1)
                self.assertEqual(row['outcome'],'fault',run.stdout+run.stderr)
                last=next(e for e in row['events'] if e['kind']=='d')
                self.assertTrue(last['wire']['complete']);self.assertEqual(len(bytes.fromhex(last['wire']['bytes'])),32)
                self.assertFalse(last['invalid']['complete']);self.assertIn('error',last['invalid'])
                self.assertEqual(last['reply_object']['type'],'unproved')
                out,err=child.communicate(timeout=3)
                self.assertEqual(child.returncode,-signal.SIGSEGV);self.assertEqual(out,'handled=2\n')
            finally:
                if child.poll() is None:child.kill()
                child.communicate()

    def test_descriptor_lengths_and_mapping_bounds(self):
        from tools.observe_display_preferences_exchange import GDB_HELPERS
        import struct
        ns=dict(pathlib=Path,struct=struct,pid=__import__('os').getpid())
        exec(GDB_HELPERS,ns)
        data=bytearray(64);struct.pack_into('<6I',data,0,0x80000000,48,1,2,0,9)
        struct.pack_into('<I',data,24,1);struct.pack_into('<Q',data,28,1000);data[39]=1;struct.pack_into('<I',data,40,5)
        def read(a,n):
            if a==1000:return b'hello'[:n]
            if 100<=a and a+n<=164:return bytes(data[a-100:a-100+n])
            raise ValueError('unreadable')
        ns['mapped_read']=read
        row=ns['mach_message'](100);self.assertTrue(row['complete']);self.assertEqual(row['descriptors'][0]['bytes_ool'],b'hello'.hex())
        struct.pack_into('<I',data,4,40)
        row=ns['mach_message'](100);self.assertFalse(row['complete']);self.assertIn('short descriptor extent',row['error'])

CONSUMER=r"""
#define _GNU_SOURCE
#include <fcntl.h>
#include <signal.h>
#include <stdio.h>
#include <sys/mman.h>
#include <sys/prctl.h>
#include <sys/syscall.h>
#include <asm/prctl.h>
#include <unistd.h>
static int handled;
static void handler(int s){handled++;}
static int tsd_errno_value=2;
static unsigned long tsd[4];
__asm__(".text\n.global consume\nconsume:\npush %rbp\nmov %rsp,%rbp\npush %rbx\nmov %rdi,%rax\n.global stage_e\nstage_e:\nnop\nmov $2,%ebx\n1:\nmov (%rax),%ecx\n.global stage_f\nstage_f:\nnop\ndec %ebx\njnz 1b\n.global stage_h\nstage_h:\nnop\nlea 4(%rax),%rax\n.global stage_i\nstage_i:\nnop\n.global stage_j\nstage_j:\nnop\n.global stage_k\nstage_k:\nnop\nmov $0x77,%eax\npop %rbx\nleave\nret\n");
extern long consume(void*);
__attribute__((noinline)) static long leaf(void*p){return consume(p);}
__attribute__((noinline)) static long deep(void*p,int n){long r=n?deep(p,n-1):leaf(p);__asm__ volatile("" : "+r"(r));return r;}
int main(int argc,char**argv){alarm(20);prctl(PR_SET_PTRACER,PR_SET_PTRACER_ANY,0,0,0);signal(SIGRTMIN+1,handler);signal(SIGTRAP,handler);
 tsd[1]=(unsigned long)&tsd_errno_value;syscall(SYS_arch_prctl,ARCH_SET_GS,tsd);
 int fd=shm_open(argv[3],O_CREAT|O_RDWR,0600);ftruncate(fd,16384);unsigned int*page=mmap(0,16384,PROT_READ|PROT_WRITE,MAP_SHARED,fd,0);close(fd);shm_unlink(argv[3]);page[0]=0x1234;page[1]=0x5678;
 FILE*f=fopen(argv[1],"w");fclose(f);while(access(argv[2],F_OK))usleep(1000);raise(SIGRTMIN+1);__asm__ volatile("int3");
 long r=deep(page,48);__asm__ volatile(".global stage_l\nstage_l:\nnop");raise(SIGRTMIN+1);__asm__ volatile("int3");printf("handled=%d r=%lx\n",handled,r);fflush(stdout);*(volatile int*)0=1;}
"""

class ConsumerTests(unittest.TestCase):
    def run_consumer(self,finish):
        with tempfile.TemporaryDirectory(dir='/mnt/DATA/xsim-linux-cache/r53-fixtures') as tmp:
            d=Path(tmp);(d/'fixture.c').write_text(CONSUMER)
            subprocess.run(['cc','-static','-g','-O0',str(d/'fixture.c'),'-o',str(d/'fixture')],check=True,capture_output=True)
            symbols={l.split()[2]:int(l.split()[0],16) for l in subprocess.check_output(['nm',str(d/'fixture')],text=True).splitlines() if len(l.split())==3}
            v=lambda n:symbols['stage_'+n]
            stages=dict(
                e=dict(vm=v('e'),capture=dict(birth='thread_birth()',mapping='mapping_row(rax)',shared='mapped_word(rax)',
                       receiver='rdi',selector='string(rsi)',path='rdx',path_head='opaque(rdx,128)',error_out='r9',error='word(rbp-0x198)',error_head='opaque(word(rbp-0x198),128)',errno='tsd_errno()',chain='return_chain(rbp)',unreadable='mapped_word(1)',unmapped='mapping_row(1)'),static_add=['f','h']),
                f=dict(vm=v('f'),once=False,capture=dict(value='rcx & 0xffffffff')),
                h=dict(vm=v('h'),remove=['f','absent'],static_add=['k'],next_stage="'i' if rax else 'j'"),
                i=dict(vm=v('i'),once=False,capture=dict(entry='rax',word='mapped_word(rax)')),
                j=dict(vm=v('j')),
                k=dict(vm=v('k'),remove=['i','j'],next_address='first_return_in(rbp)',add=['g']),
                # A self-deleting final stop loses later trap/fault stops in GDB 17;
                # the kept final site restores them, as the lsd stage does.
                g=dict(once=False,capture=dict(value='rax',birth='thread_birth()',chain='return_chain(rbp)'),static_add=['l']),
                l=dict(vm=v('l'),once=False,remove=['g'],capture=dict(error='word(rbp-0x128)',contents='word(rbp-0x120)',birth='thread_birth()',chain='return_chain(rbp)'),finish=finish))
            c=dict(image=str(d/'fixture'),sha256=hashlib.sha256((d/'fixture').read_bytes()).hexdigest(),text_vm=0x400000,fat_offset=0,initial=['e'],stages=stages,release_path=str(d/'go'))
            (d/'observer.gdb').write_text(observer.render(c))
            name='/xsim-consumer-%d'%time.monotonic_ns()
            child=subprocess.Popen([str(d/'fixture'),str(d/'ready'),str(d/'go'),name],stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
            try:
                end=time.monotonic()+5
                while not (d/'ready').exists() and time.monotonic()<end:time.sleep(.01)
                run=subprocess.run(['gdb','-q','-nx','-batch','-p',str(child.pid),'-x',str(d/'observer.gdb')],capture_output=True,text=True,timeout=15)
                self.assertEqual(run.returncode,0,run.stderr)
                row=json.loads(next(l.split(' ',1)[1] for l in run.stdout.splitlines() if l.startswith('XSIM_REGISTRATION_RESULT ')))
                out,err=child.communicate(timeout=3)
                return row,out,child.returncode,child.pid,str(d/'fixture'),symbols
            finally:
                if child.poll() is None:child.kill()
                child.communicate()

    def test_consumer_expressions_and_transitions_preserve_ordinary_life(self):
        for finish in (True,False):
            row,out,code,pid,image,symbols=self.run_consumer(finish)
            self.assertIsNone(row['error'],row)
            kinds=[e['kind'] for e in row['events'] if e['kind']!='fault_delivery']
            self.assertEqual(kinds,['e','f','f','h','i','k','g','l'])
            self.assertEqual([x['signal'] for x in row['events'] if x['kind']=='fault_delivery'],[] if finish else ['SIGSEGV'])
            e=next(x for x in row['events'] if x['kind']=='e')
            self.assertEqual(e['birth']['ptid'][1],pid);self.assertTrue(e['birth']['start_ticks'].isdigit())
            self.assertTrue(e['mapping']['path'].startswith('/dev/shm/xsim-consumer-'),e['mapping'])
            self.assertEqual(e['mapping']['high']-e['mapping']['low'],16384)
            self.assertEqual(e['shared']['bytes'],'34120000')
            self.assertEqual(e['errno']['value'],2)
            self.assertIn('error',e['unreadable']);self.assertIsNone(e['unmapped']['line'])
            self.assertTrue(e['chain'][0]['path'].endswith(image))
            self.assertGreater(len(e['chain']),48)
            self.assertEqual([x['value'] for x in row['events'] if x['kind']=='f'],[0x1234,0x1234])
            i=next(x for x in row['events'] if x['kind']=='i');self.assertEqual(i['word']['bytes'],'78560000')
            g=next(x for x in row['events'] if x['kind']=='g');self.assertEqual(g['value'],0x77)
            self.assertEqual(g['registers']['rip'],e['chain'][0]['ret'])
            self.assertEqual(len(row['traps']),2 if not finish else 1)
            self.assertEqual(row['outcome'],'following-operation' if finish else 'fault')
            self.assertEqual(code,-signal.SIGSEGV);self.assertEqual(out,'handled=4 r=77\n')

    def test_missing_main_image_return_is_an_observer_error(self):
        from tools.observe_display_preferences_exchange import GDB_HELPERS
        import struct
        ns=dict(pathlib=Path,struct=struct,pid=__import__('os').getpid(),CONFIG=dict(image='/not-mapped-image'))
        exec(GDB_HELPERS,ns)
        ns['return_chain']=lambda frame,limit=32:[dict(frame=frame,ret=1,path='/other')]
        with self.assertRaises(ValueError):ns['first_return_in'](16)

    def test_deep_frame_bound_and_main_image_selection(self):
        from tools.observe_display_preferences_exchange import GDB_HELPERS
        import struct
        ns=dict(struct=struct,CONFIG=dict(image='/main'))
        exec(GDB_HELPERS,ns)
        ns['mapped_read']=lambda a,n: struct.pack('<Q', (a+8 if a%16==8 else a+16))
        ns['mapping_row']=lambda a: dict(line=True,low=0,offset=0,path='/main' if a==16*64 else '/other')
        self.assertEqual(len(ns['return_chain'](16)),128)
        self.assertEqual(ns['first_return_in'](16),16*64)
        self.assertEqual(len(ns['return_chain'](16,32)),32)
        for limit in (0,129):
            with self.assertRaises(ValueError):ns['return_chain'](16,limit)
