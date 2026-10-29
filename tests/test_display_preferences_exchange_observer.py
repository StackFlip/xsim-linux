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
