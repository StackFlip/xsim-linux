"""Qualify the exact XPC observer with authored signals, hardware sites and fault."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import signal
import subprocess
import tempfile
import time
import unittest

from tools.observe_containermanager_reply import client_config, render
from tools.observer_mapped_image import checked_image_site

ROOT=Path(__file__).resolve().parents[1]
SOURCE=r'''
#define _GNU_SOURCE
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <unistd.h>
#include <sys/prctl.h>
static volatile sig_atomic_t handled;
static void handler(int s){handled++;}
static unsigned char connection[256];
unsigned char invalid_reply[128];
const char fixture_identifier[]="com.apple.lsd";
static unsigned int message[6]={19,24,123,456,0,0x10000000};
extern void fixture_round(void*,void*,void*,const char*,const char*);
__asm__(".text\n.global fixture_round\nfixture_round:\npush %rbp\nmov %rsp,%rbp\nsub $0x80,%rsp\npush %rbx\npush %r12\npush %r13\npush %r14\npush %r15\nmov %rdx,-0x80(%rbp)\nmovq $1,-0x30(%rbp)\nmov %rcx,%r13\nmov %rsi,%r14\nmov %rdi,%r15\nmov %rsi,%rax\n.global fixture_serialized\nfixture_serialized:\nnop\nmov $1000,%rbx\nmov $7,%r12\nmov $5,%r15\nmov $1102,%rax\n.global fixture_endpoint_result\nfixture_endpoint_result:\nnop\nmov -0x80(%rbp),%r15\n.global fixture_sync_result\nfixture_sync_result:\nnop\nmov %r8,%r15\nlea fixture_identifier(%rip),%r12\n.global fixture_system_result\nfixture_system_result:\nnop\npop %r15\npop %r14\npop %r13\npop %r12\npop %rbx\nleave\nret\n");
extern void fixture_create(const char*,void*,long);
__asm__(".text\n.global fixture_create\nfixture_create:\nnop\nret\n");
int main(int argc,char**argv){
 alarm(15);prctl(PR_SET_PTRACER,PR_SET_PTRACER_ANY,0,0,0);
 signal(SIGRTMIN+1,handler);signal(SIGTRAP,handler);
 FILE*f=fopen(argv[1],"w");fprintf(f,"%d",getpid());fclose(f);
 while(access(argv[2],F_OK))usleep(1000);
 raise(SIGRTMIN+1);__asm__ volatile("int3");
 fixture_round(connection,message,invalid_reply,"com.apple.containermanagerd","/authored/system/container");
 printf("handled=%d\n",handled);fflush(stdout);
 if(argv[3][0]=='s')while(1)pause();
 *(volatile int*)0=1;
}
'''


class ContainermanagerReplyObserverTests(unittest.TestCase):
    def test_unmapped_site_refuses(self):
        with self.assertRaisesRegex(ValueError,"no executable image"):
            checked_image_site(os.getpid(),"","missing",0,"0"*64,lambda a,n:b"" )

    def test_four_hardware_sites_and_no_inferior_calls(self):
        config=client_config();self.assertEqual(len(config['sites']),4)
        script=render(config)
        self.assertIn('gdb.BP_HARDWARE_BREAKPOINT',script)
        self.assertNotIn("gdb.execute('call",script)

    def test_ordinary_signal_breakpoint_trap_and_fault(self):
        self.qualify('fault')

    def test_bounded_detach(self):
        self.qualify('stall')

    def test_wrong_image_refuses_before_release(self):
        self.qualify('bad-image')

    def qualify(self,mode):
        gdb=shutil.which('gdb');self.assertIsNotNone(gdb,'qualified host GDB required')
        base=Path(os.environ.get('XSIM_CONTAINER_REPLY_FIXTURE_ROOT',str(ROOT/'.cache/large'))).resolve()
        base.mkdir(parents=True,exist_ok=True)
        d=Path(tempfile.mkdtemp(dir=base,prefix='container-reply-'+mode+'-'))
        source,binary,script,ready,go=[d/n for n in ('fixture.c','fixture','observer.gdb','ready','go')]
        source.write_text(SOURCE)
        built=subprocess.run(['cc','-static','-g','-O0','-o',str(binary),str(source)],capture_output=True,text=True)
        self.assertEqual(built.returncode,0,built.stderr)
        symbols={l.split()[2]:int(l.split()[0],16) for l in subprocess.check_output(['nm',str(binary)],text=True).splitlines() if len(l.split())==3}
        config=dict(image=str(binary),sha256=hashlib.sha256(binary.read_bytes()).hexdigest(),text_vm=0x400000,fat_offset=0,sites={role:symbols['fixture_'+role] for role in ('serialized','endpoint_result','sync_result','system_result')},constants=dict(connection_invalid=symbols['invalid_reply']),release_path=str(go))
        config['images']=dict(mcm={k:config[k] for k in ('image','sha256','text_vm','fat_offset')})
        config['sites']['system_result']=['mcm',symbols['fixture_system_result']]
        if mode=='bad-image':config['sha256']='0'*64
        script.write_text(render(config))
        fixture=subprocess.Popen([str(binary),str(ready),str(go),mode],stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
        started=time.monotonic();command=[];result=None
        try:
            end=time.monotonic()+5
            while not ready.exists() and time.monotonic()<end:time.sleep(.01)
            self.assertTrue(ready.exists())
            command=(['timeout','--signal=INT','--kill-after=3','2'] if mode=='stall' else [])+[gdb,'-q','-nx','-batch','-p',str(fixture.pid),'-x',str(script)]
            result=subprocess.run(command,capture_output=True,text=True,timeout=12)
            (d/'gdb.stdout').write_text(result.stdout);(d/'gdb.stderr').write_text(result.stderr)
            rows=[json.loads(l.removeprefix('XSIM_CONTAINER_RESULT ')) for l in result.stdout.splitlines() if l.startswith('XSIM_CONTAINER_RESULT ')]
            self.assertEqual(len(rows),1,result.stdout+result.stderr);record=rows[0]
            if mode=='bad-image':
                self.assertEqual(record['outcome'],'observer-error');self.assertIn('verified mapped image',record['error']);self.assertFalse(go.exists());self.assertEqual(record['events'],[])
            else:
                self.assertIsNone(record['error']);self.assertEqual(len(record['traps']),1)
                self.assertEqual(len(record['events']),4)
                serialized,endpoint,result_event,system=record['events']
                self.assertEqual(serialized['request']['remote'],123)
                self.assertEqual(endpoint['name'],'com.apple.containermanagerd');self.assertEqual(endpoint['result_signed32'],1102)
                self.assertEqual(result_event['request']['request'],serialized['request'])
                self.assertEqual(result_event['result_constant'],'connection_invalid')
                self.assertEqual(record['unreturned_requests'],[])
                self.assertEqual(system['identifier'],'com.apple.lsd');self.assertEqual(system['path'],'/authored/system/container');self.assertEqual(system['frame_error_value'],1)
                self.assertEqual(record['outcome'],'bounded' if mode=='stall' else 'fault')
                self.assertEqual(result.returncode,124 if mode=='stall' else 0)
                if mode=='fault':
                    out,err=fixture.communicate(timeout=3);self.assertEqual(fixture.returncode,-signal.SIGSEGV);self.assertEqual(out,'handled=2\n')
                else:
                    self.assertIsNone(fixture.poll());status=Path('/proc',str(fixture.pid),'status').read_text();self.assertIn('TracerPid:\t0',status)
            self.assertIn('detached',record['detach'].lower())
        finally:
            if fixture.poll() is None:fixture.kill()
            out,err=fixture.communicate()
            (d/'fixture.stdout').write_text(out);(d/'fixture.stderr').write_text(err)
            (d/'receipt.json').write_text(json.dumps(dict(command=command,exit_code=result.returncode if result else None,elapsed_seconds=time.monotonic()-started,fixture_exit=fixture.returncode,observer_sha256=hashlib.sha256(script.read_bytes()).hexdigest(),fixture_sha256=hashlib.sha256(binary.read_bytes()).hexdigest()),indent=2)+'\n')
