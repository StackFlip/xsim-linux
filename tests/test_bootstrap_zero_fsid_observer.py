"""Qualify the exact zero branch observer on a signal/trap/fault host."""
import hashlib
import json
import shutil
import signal
import subprocess
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from tests import test_lsd_registration_observer as registration
HELPER=registration.HELPER
from tools.observe_bootstrap_zero_fsid import render, configure

class Qualification(registration.RegistrationObserverTests):
    def setUp(self):
        p = patch('tests.test_lsd_registration_observer.render', render)
        p.start(); self.addCleanup(p.stop)

class ZeroBranchTests(unittest.TestCase):
    def test_actual_zero_branch_store_return_with_signals_and_fault(self):
        root=Path(tempfile.mkdtemp(prefix='zero-fsid-',dir='/mnt/DATA/xsim-linux-cache/r53-fixtures'))
        source=r'''
#define _GNU_SOURCE
#include <signal.h>
#include <stdio.h>
#include <unistd.h>
#include <sys/prctl.h>
static int handled;
static void handler(int n){handled++;}
extern long producer(void*,void*,void*);
__asm__(".text\n.global producer,compare,taken,store,result\nproducer:\npush %rbp\nmov %rsp,%rbp\npush %r14\npush %rbx\nmov %rdx,%rbx\ncmp $0,0x70(%rsi)\ncompare:\nje taken\nmov $7,%eax\njmp store\ntaken:\nxor %eax,%eax\nstore:\nmov %rax,(%rbx)\nmov $1,%eax\npop %rbx\npop %r14\npop %rbp\nresult:\nret\n");
int main(int argc,char**argv){
 alarm(20);prctl(PR_SET_PTRACER,PR_SET_PTRACER_ANY,0,0,0);
 signal(SIGRTMIN+1,handler);signal(SIGTRAP,handler);
 FILE*f=fopen(argv[1],"w");fprintf(f,"%d",getpid());fclose(f);
 while(access(argv[2],F_OK))usleep(1000);
 raise(SIGRTMIN+1);__asm__ volatile("int3");
 char attributes[272]={0};long value=99;
 long status=producer(0,attributes,&value);
 printf("handled=%d status=%ld value=%ld\n",handled,status,value);fflush(stdout);
 *(volatile int*)0=1;
}
'''
        (root/'fixture.c').write_text(source)
        subprocess.run(['cc','-static','-O0','-g','-o',str(root/'fixture'),str(root/'fixture.c')],check=True,capture_output=True)
        symbols={l.split()[2]:int(l.split()[0],16) for l in subprocess.check_output(['nm',str(root/'fixture')],text=True).splitlines() if len(l.split())==3}
        original=json.loads(Path('/mnt/DATA/xsim-linux-cache/bootstrap-container-manager-startup-20261027-r1/capture/registration-config.json').read_text())
        config=configure(original,Path('/mnt/DATA/xsim-linux-cache/bootstrap-volume-attributes-receiving-20261028-r1/prepared'))
        roles={'volume_producer':'producer','zero_compare':'compare','zero_taken':'taken','zero_store':'store','zero_ret':'result'}
        stages={name:config['stages'][name] for name in roles}
        stages['volume_producer_return']=dict(vm=0,selected_only=False,capture=dict(result='rax'),static_add=['volume_producer'])
        for name,symbol in roles.items():
            stages[name].pop('image',None);stages[name].update(vm=symbols[symbol],selected_only=False)
        config=dict(image=str(root/'fixture'),sha256=hashlib.sha256((root/'fixture').read_bytes()).hexdigest(),text_vm=0x400000,fat_offset=0,initial=['volume_producer'],stages=stages,release_path=str(root/'go'),helper_directory=str(HELPER.parent))
        (root/'observer.gdb').write_text(render(config))
        child=subprocess.Popen([str(root/'fixture'),str(root/'ready'),str(root/'go')],stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
        try:
            deadline=time.monotonic()+5
            while not (root/'ready').exists() and time.monotonic()<deadline:time.sleep(.01)
            self.assertTrue((root/'ready').exists())
            result=subprocess.run([shutil.which('gdb'),'-q','-nx','-batch','-p',str(child.pid),'-x',str(root/'observer.gdb')],capture_output=True,text=True,timeout=15)
            (root/'gdb.stdout').write_text(result.stdout);(root/'gdb.stderr').write_text(result.stderr)
            self.assertEqual(result.returncode,0,result.stderr)
            record=json.loads(next(l.split('XSIM_REGISTRATION_RESULT ',1)[1] for l in result.stdout.splitlines() if l.startswith('XSIM_REGISTRATION_RESULT ')))
            self.assertIsNone(record['error'],result.stdout+result.stderr)
            self.assertEqual(record['outcome'],'fault');self.assertEqual(len(record['traps']),1)
            self.assertEqual([e['kind'] for e in record['events']],list(roles)+['volume_producer_return','fault_delivery'])
            self.assertEqual(record['events'][3]['value'],0)
            self.assertEqual(record['events'][4]['result'],1)
            self.assertEqual(record['events'][4]['output'],0)
            out,err=child.communicate(timeout=3)
            self.assertEqual(child.returncode,-signal.SIGSEGV)
            self.assertEqual(out,'handled=2 status=1 value=0\n')
            self.assertIn('detached',record['detach'].lower())
        finally:
            if child.poll() is None:child.kill()
            child.communicate()
