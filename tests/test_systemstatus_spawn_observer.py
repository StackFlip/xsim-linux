import hashlib
import json
from pathlib import Path
import shutil
import signal
import subprocess
import tempfile
import time
import unittest
from tools.observe_systemstatus_spawn import render, stages

SOURCE = r'''
#define _GNU_SOURCE
#include <signal.h>
#include <stdio.h>
#include <unistd.h>
#include <sys/prctl.h>
static volatile int handled;
static void handler(int s){handled++;}
__attribute__((noinline)) long spawn(int *pid,const char *path,void *desc,char **argv){return -45;}
int main(int argc,char **argv){
 prctl(PR_SET_PTRACER,PR_SET_PTRACER_ANY,0,0,0);alarm(15);
 signal(SIGRTMIN+1,handler);signal(SIGTRAP,handler);
 while(access(argv[1],F_OK))usleep(1000);
 raise(SIGRTMIN+1);__asm__ volatile("int3");
 unsigned long attr[23]={0x400c},files[3]={1,2,3},ports[4]={1,2,3,4};
 unsigned long desc[6]={184,(unsigned long)attr,24,(unsigned long)files,32,(unsigned long)ports};
 char *args[]={"xpcproxy_sim","com.apple.systemstatusd",0};
 spawn(0,"/original/xpcproxy_sim",desc,args);
 printf("handled=%d\n",handled);fflush(stdout);*(volatile int*)0=1;
}
'''

class SpawnObserverTests(unittest.TestCase):
    def test_request_return_signals_and_fault(self):
        with tempfile.TemporaryDirectory() as directory:
            p=Path(directory);src=p/'fixture.c';exe=p/'fixture';src.write_text(SOURCE)
            subprocess.run(['cc','-static','-g','-O0',str(src),'-o',str(exe)],check=True)
            symbols={l.split()[2]:int(l.split()[0],16) for l in subprocess.check_output(['nm',str(exe)],text=True).splitlines() if len(l.split())==3}
            cfg=dict(image=str(exe),sha256=hashlib.sha256(exe.read_bytes()).hexdigest(),text_vm=0x400000,fat_offset=0,initial=['request'],stages=stages(symbols['spawn']),release_path=str(p/'go'))
            script=p/'observer.gdb';script.write_text(render(cfg))
            child=subprocess.Popen([str(exe),str(p/'go')],stdout=subprocess.PIPE,text=True)
            try:
                result=subprocess.run([shutil.which('gdb'),'-q','-nx','-batch','-p',str(child.pid),'-x',str(script)],capture_output=True,text=True,timeout=20)
                self.assertEqual(result.returncode,0,result.stderr)
                records=[json.loads(l.split(' ',1)[1]) for l in result.stdout.splitlines() if l.startswith('XSIM_REGISTRATION_RESULT ')]
                self.assertEqual(records[0]['outcome'],'fault',result.stdout)
                rows=records[0]['events'];request=next(x for x in rows if x['kind']=='request')
                self.assertEqual(request['label'],'com.apple.systemstatusd')
                self.assertEqual(len(bytes.fromhex(request['attributes']['bytes'])),184)
                self.assertEqual(len(bytes.fromhex(request['files']['bytes'])),24)
                self.assertEqual(len(bytes.fromhex(request['ports']['bytes'])),32)
                returned=next(x for x in rows if x['kind']=='result')
                self.assertEqual(returned['result'] & ((1<<64)-1),(1<<64)-45)
                self.assertEqual(returned['thread'],request['thread'])
                out,_=child.communicate(timeout=3)
                self.assertEqual(out,'handled=2\n');self.assertEqual(child.returncode,-signal.SIGSEGV)
            finally:
                if child.poll() is None:child.kill()
                child.communicate()
