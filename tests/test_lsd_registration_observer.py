"""Synthetic signals, trap, fault, argument/error capture and bounded detach."""
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import shutil
import signal
import subprocess
import tempfile
import time
import unittest
from unittest.mock import patch

from tools.observe_lsd_registration import render

HELPER = Path('/mnt/DATA/xsim-linux-cache/bootstrap-lsd-registration-20261026-r53/evidence/mapped_image.py')
helper_spec = importlib.util.spec_from_file_location('r53_mapped_image', HELPER)
helper = importlib.util.module_from_spec(helper_spec)
helper_spec.loader.exec_module(helper)

SOURCE = r'''
#define _GNU_SOURCE
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <unistd.h>
#include <sys/prctl.h>
static volatile sig_atomic_t handled;
static void handler(int s){handled++;}
extern void registration(const char*);
__asm__(".text\n.global registration\nregistration:\npush %rbp\nmov %rsp,%rbp\npush %rbx\npush %r12\nmov %rdi,%rdx\n.global fixture_path\nfixture_path:\nnop\nmov $42,%rax\n.global fixture_node\nfixture_node:\nnop\nmov $42,%rsi\nmov $0x11000001,%rcx\n.global fixture_call\nfixture_call:\nnop\nmov $11,%rax\n.global fixture_class\nfixture_class:\nnop\nmov $-50,%rsi\ncall fixture_error\n.global fixture_error_return\nfixture_error_return:\nnop\nmov $-50,%rax\n.global fixture_return\nfixture_return:\nnop\n.global fixture_next\nfixture_next:\nnop\npop %r12\npop %rbx\nleave\nret\n.global fixture_error\nfixture_error:\nmov $1234,%rax\nret\n");
int main(int argc,char**argv){
 alarm(20);prctl(PR_SET_PTRACER,PR_SET_PTRACER_ANY,0,0,0);
 signal(SIGRTMIN+1,handler);signal(SIGTRAP,handler);
 FILE*f=fopen(argv[1],"w");fprintf(f,"%d",getpid());fclose(f);
 while(access(argv[2],F_OK))usleep(1000);
 raise(SIGRTMIN+1);__asm__ volatile("int3");
 registration("/original/MobileCoreTypes.bundle");
 printf("handled=%d\n",handled);fflush(stdout);
 if(argv[3][0]=='s')while(1)pause();
 *(volatile int*)0=1;
}
'''


class RegistrationObserverTests(unittest.TestCase):
    def test_descriptor_mount_lookup_uses_exact_target_namespace(self):
        def read(path,*args,**kwargs):
            if str(path)=='/proc/self/mountinfo':return '1 0 0:10 / / rw - tmpfs x rw\n'
            if str(path)=='/proc/123/mountinfo':return '77 1 0:90 / /target rw - btrfs x rw\n'
            raise AssertionError(str(path))
        with patch.object(Path,'read_text',read):
            self.assertEqual(helper.descriptor_mount_device('77',123),(0,90))
            with self.assertRaisesRegex(ValueError,'absent from observer and target'):
                helper.descriptor_mount_device('78',123)

    def test_signals_trap_fault_arguments_error_and_dynamic_return(self):
        self.capture('fault')

    def test_following_operation_detaches(self):
        self.capture('following')

    def test_event_cap_detaches(self):
        self.capture('cap')

    def test_time_bound_detaches(self):
        self.capture('stall')

    def test_wrong_image_refuses_before_release(self):
        self.capture('wrong-image')

    def test_pid_start_mismatch_refuses(self):
        self.capture('wrong-start')

    def capture(self,mode):
        base=Path(os.environ.get('XSIM_CONTAINER_REPLY_FIXTURE_ROOT','/mnt/DATA/xsim-linux-cache/r53-fixtures')).resolve()
        base.mkdir(parents=True,exist_ok=True)
        d=Path(tempfile.mkdtemp(dir=base,prefix=mode+'-'))
        binary=d/'fixture'; (d/'fixture.c').write_text(SOURCE)
        built=subprocess.run(['cc','-static','-g','-O0','-o',str(binary),str(d/'fixture.c')],capture_output=True,text=True)
        self.assertEqual(built.returncode,0,built.stderr)
        symbols={l.split()[2]:int(l.split()[0],16) for l in subprocess.check_output(['nm',str(binary)],text=True).splitlines() if len(l.split())==3}
        def stage(name,**kw): return dict(vm=symbols['fixture_'+name],**kw)
        stages=dict(path=stage('path',capture=dict(path='string(rdx)'),add=['node']),node=stage('node',capture=dict(node='rax'),add=['error']),call=stage('call',select_thread=True,capture=dict(node='rsi',flags='rcx'),add=['class']),
                    error=stage('error',selected_only=True,capture=dict(code='rsi',caller='word(rsp)'),next_address='word(rsp)',add=['error_return']),
                    error_return=stage('error_return',selected_only=True,capture=dict(error_object='rax'),add=['error']),
                    **{'class':stage('class',capture=dict(bundle_class='rax'))},
                    returned=stage('return',capture=dict(status='(rax & 0xffffffff)-0x100000000 if rax & 0x80000000 else rax & 0xffffffff'),remove=['error']),
                    following=stage('next',once=False,finish=mode=='following'))
        config=dict(image=str(binary),sha256=hashlib.sha256(binary.read_bytes()).hexdigest(),text_vm=0x400000,fat_offset=0,initial=['path','call','returned','following'],stages=stages,release_path=str(d/'go'),helper_directory=str(HELPER.parent))
        if mode=='cap': config['max_events']=2
        if mode=='wrong-image':config['sha256']='0'*64
        if mode=='wrong-start':config['start_ticks']='-1'
        (d/'observer.gdb').write_text(render(config))
        child=subprocess.Popen([str(binary),str(d/'ready'),str(d/'go'),'stall' if mode=='stall' else 'fault'],stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
        try:
            end=time.monotonic()+5
            while not (d/'ready').exists() and time.monotonic()<end:time.sleep(.01)
            self.assertTrue((d/'ready').exists())
            argv=(['timeout','--signal=INT','--kill-after=3','2'] if mode=='stall' else [])+[shutil.which('gdb'),'-q','-nx','-batch','-p',str(child.pid),'-x',str(d/'observer.gdb')]
            result=subprocess.run(argv,capture_output=True,text=True,timeout=15)
            (d/'gdb.stdout').write_text(result.stdout);(d/'gdb.stderr').write_text(result.stderr)
            rows=[json.loads(l.removeprefix('XSIM_REGISTRATION_RESULT ')) for l in result.stdout.splitlines() if l.startswith('XSIM_REGISTRATION_RESULT ')]
            self.assertEqual(len(rows),1,result.stdout+result.stderr);record=rows[0]
            self.assertEqual(result.returncode,124 if mode=='stall' else 0,result.stderr)
            if mode.startswith('wrong'):
                self.assertEqual(record['outcome'],'observer-error');self.assertTrue(record['error']);self.assertFalse((d/'go').exists());self.assertEqual(record['events'],[])
            else:
                self.assertIsNone(record['error'],result.stdout+result.stderr);self.assertEqual(len(record['traps']),1)
                expected='event-bound' if mode=='cap' else 'following-operation' if mode=='following' else 'bounded' if mode=='stall' else 'fault'
                self.assertEqual(record['outcome'],expected)
                self.assertEqual(record['events'][0]['path'],'/original/MobileCoreTypes.bundle')
                if mode!='cap':
                    self.assertEqual([r['kind'] for r in record['events'][:8]],['path','node','call','class','error','error_return','returned','following'])
                    self.assertEqual(record['events'][2]['flags'],0x11000001)
                    self.assertEqual(record['events'][4]['code'],-50)
                    self.assertEqual(record['events'][5]['error_object'],1234)
                    self.assertEqual(record['events'][6]['status'],-50)
                if mode=='fault':
                    out,err=child.communicate(timeout=3);self.assertEqual(child.returncode,-signal.SIGSEGV);self.assertEqual(out,'handled=2\n')
                self.assertIn('detached',record['detach'].lower())
            if child.poll() is None:self.assertIn('TracerPid:\t0',Path('/proc',str(child.pid),'status').read_text())
        finally:
            if child.poll() is None:child.kill()
            out,err=child.communicate();(d/'fixture.stdout').write_text(out);(d/'fixture.stderr').write_text(err)
            (d/'terminal.json').write_text(json.dumps(dict(returncode=child.returncode,mode=mode))+'\n')


if __name__=='__main__':unittest.main()
