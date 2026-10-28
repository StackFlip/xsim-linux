"""Exact renderer qualification, with real signal delivery and child reaping."""
import errno
import hashlib
import shutil
import json
import os
from pathlib import Path
import signal
import subprocess
import tempfile
import time
import unittest
from tools import observe_backboardd_unote_lifetime as observer

SOURCE = r'''
#define _GNU_SOURCE
#include <signal.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <unistd.h>
#include <sys/prctl.h>
#include <sys/wait.h>
#include <pthread.h>
#include <errno.h>
#include <sys/resource.h>
static volatile sig_atomic_t handled;
static int stall;
static void handler(int s){handled++;}
struct event {uint64_t ident;int16_t filter;uint16_t flags;int32_t qos;uint64_t udata;uint32_t fflags,xflags;int64_t data;uint64_t ext[4];};
static uint64_t unote[8]={1,0x12345678};
static struct event e={77,-8,0x181,0,(uint64_t)unote};
__attribute__((noinline)) long xsim_sys_kevent_id(uint64_t id,struct event *c,long nc,struct event *o,long no,long a,long b,long flags){asm volatile("":::"memory");return 0;}
__attribute__((noinline)) void xsim_fixture_deliver(uint64_t *id,struct event **arena,int *count){asm volatile("":::"memory");}
__attribute__((noinline)) void xsim_fixture_mach_receive(void *u,long a,void *msg){asm volatile("":::"memory");}
static void *worker(void *unused){
 raise(SIGRTMIN+1);raise(SIGTRAP);asm volatile("int3");
 xsim_sys_kevent_id(42,&e,1,0,0,0,0,0x20401);e.flags=0x182;
 xsim_sys_kevent_id(42,&e,1,0,0,0,0,0x20401);
 uint64_t id=42;struct event *arena=&e;int count=1;
 xsim_fixture_deliver(&id,&arena,&count);
 unote[1]=0;xsim_fixture_mach_receive(unote,0,unote);e.flags=2;
 xsim_sys_kevent_id(42,&e,1,0,0,0,0,0x20401);
 printf("handled=%d helper=ECHILD\n",handled);fflush(stdout);
 if(!stall)*(volatile int*)0=1;return 0;
}
int main(int argc,char **argv){
 struct rlimit core={0,0};setrlimit(RLIMIT_CORE,&core);
 alarm(15);prctl(PR_SET_PTRACER,PR_SET_PTRACER_ANY,0,0,0);
 signal(SIGRTMIN+1,handler);signal(SIGTRAP,handler);
 FILE *f=fopen(argv[1],"w");fprintf(f,"ready");fclose(f);
 while(access(argv[2],F_OK))usleep(1000);
 pid_t helper=fork();if(!helper)_exit(0);
 int status; if(waitpid(helper,&status,0)!=helper)return 10;
 errno=0;if(waitpid(helper,&status,WNOHANG)!=-1||errno!=ECHILD)return 11;
 stall=argv[3][0]=='s';pthread_t t;pthread_create(&t,0,worker,0);pthread_join(t,0);
 if(argv[3][0]=='s')while(1)pause();
 *(volatile int*)0=1;
}
'''

class ObserverTests(unittest.TestCase):
    def test_deliver_displacement(self):
        self.assertTrue(observer.deliver_site_is_consistent())

    def test_missing_stages_and_order(self):
        extracted=observer.extract_unote_lifetime([], {})
        self.assertEqual(observer.classification(extracted,{})['classification'],'Unverified')
        self.assertIn('invalid-event-order',observer.extract_unote_lifetime(
            [dict(sequence=1),dict(sequence=0)],{})['gaps'])

    def test_measured_enable_delete_is_not_disabled_dispatch2_deletion(self):
        # Original attempt 2: EV_ENABLE bypasses the XNU defer-delete condition.
        row=dict(sequence=0,kind='kevent-entry',id=140345445747280,
                 changes=[dict(ident=35843,filter=-8,udata=140344640426128,
                               flags=0x196,owner_word=0)])
        extracted=observer.extract_unote_lifetime([row],{})
        self.assertEqual(extracted['candidates'],[])
        self.assertEqual(observer.classification(extracted,{})['classification'],'Unverified')

    def test_parser(self):
        self.assertEqual(observer.parse_renderer_output('XSIM_KEVENT {"sequence":0}\n'),([dict(sequence=0)],None))

    def test_exact_multithread_signals_traps_fault_detach_helper_echild(self):
        self.capture('fault')

    def test_exact_multithread_bounded_interrupt_detach_helper_echild(self):
        self.capture('stall')

    def capture(self, mode):
        root=observer.STORAGE/'synthetic'
        root.mkdir(parents=True,exist_ok=True)
        d=Path(tempfile.mkdtemp(prefix=mode+'-',dir=root))
        (d/'fixture.c').write_text(SOURCE)
        pin=hashlib.sha256(SOURCE.encode()).hexdigest()
        artifact=Path('/mnt/DATA/xsim-linux-cache/unote-observer-fixtures')/pin
        if shutil.which('cc'):
            command=['cc','-static','-g','-O0','-pthread','-no-pie','-o',str(d/'fixture'),str(d/'fixture.c')]
            result=subprocess.run(command,capture_output=True,text=True)
            self.assertEqual(result.returncode,0,result.stderr)
            artifact.mkdir(parents=True,exist_ok=True)
            binary=artifact/'fixture'
            digest=observer.base.sha(d/'fixture')
            if not binary.exists():
                shutil.copyfile(d/'fixture',binary);binary.chmod(0o555)
                (artifact/'manifest.json').write_text(json.dumps(dict(source_sha256=pin,binary_sha256=digest)))
                (artifact/'manifest.json').chmod(0o444)
        else:
            manifest=json.loads((artifact/'manifest.json').read_text())
            self.assertEqual(manifest['source_sha256'],pin)
            self.assertEqual(manifest['binary_sha256'],observer.base.sha(artifact/'fixture'))
            shutil.copyfile(artifact/'fixture',d/'fixture');(d/'fixture').chmod(0o555)
        (d/'observer.gdb').write_text(observer.RENDERER)
        child=subprocess.Popen([str(d/'fixture'),str(d/'ready'),str(d/'go'),mode],stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
        debugger=None
        try:
            deadline=time.monotonic()+3
            while not (d/'ready').exists() and time.monotonic()<deadline:time.sleep(.01)
            self.assertTrue((d/'ready').exists())
            command=[str(observer.DEBUGGER),'-q','-nx','-batch','-iex','set non-stop off','-p',str(child.pid),'-x',str(d/'observer.gdb')]
            started=time.time()
            debugger=subprocess.Popen(command,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True,
                env=dict(os.environ,XSIM_UNOTE_FIXTURE_RELEASE=str(d/'go'),PYTHONPATH=str(observer.ROOT)))
            if mode=='stall':
                deadline=time.monotonic()+5
                while not (d/'go').exists() and time.monotonic()<deadline:time.sleep(.01)
                time.sleep(.5);debugger.send_signal(signal.SIGINT)
            stdout,stderr=debugger.communicate(timeout=12)
            (d/'gdb.stdout').write_text(stdout);(d/'gdb.stderr').write_text(stderr)
            (d/'receipt.json').write_text(json.dumps(dict(command=command,exit_code=debugger.returncode,elapsed_seconds=time.time()-started,
                observer_sha256=observer.base.sha(Path(observer.__file__)),renderer_sha256=observer.base.sha(d/'observer.gdb'),apple_image_sha256=None,provider_snapshot_sha256=None)))
            self.assertEqual(debugger.returncode,0,stdout+stderr)
            records,final=observer.parse_renderer_output(stdout)
            self.assertIsNotNone(final,stdout+stderr)
            self.assertEqual(final['outcome'],'fault-observed' if mode=='fault' else 'stall-observed',stdout+stderr)
            self.assertIn('detached',final['detach'].lower())
            self.assertEqual(final['exceptions'],[])
            self.assertEqual([r['kind'] for r in records],['kevent-entry','kevent-return','kevent-entry','kevent-return','workloop-deliver','mach-receive','kevent-entry','kevent-return'])
            extracted=observer.extract_unote_lifetime(records,final)
            selected=extracted['selected']
            self.assertEqual(selected['receive']['owner_word'],0)
            self.assertEqual(selected['delete_event']['owner_word'],0x12345678)
            self.assertIn('acknowledgement',selected)
            self.assertNotEqual(records[0]['thread'][1],child.pid)
            self.assertEqual(records[0]['flags'],0x20401)
            if mode=='fault':
                self.assertNotEqual(final['faulting_thread'][1],child.pid)
                self.assertGreaterEqual(len(final['final_frame_chains']),2)
            self.assertFalse(observer.classification(extracted,final)['owner_survival_proved'])
            # An unrelated delivery and receive must not fill the joined stages.
            changed=json.loads(json.dumps(records));changed[4]['id']=99;changed[5]['udata']+=8
            bad=observer.extract_unote_lifetime(changed,final)
            self.assertNotIn('receive',bad['selected'])
            if mode=='stall':
                status=Path('/proc',str(child.pid),'status').read_text()
                self.assertIn('TracerPid:\t0',status);child.terminate()
            out,err=child.communicate(timeout=3)
            (d/'fixture.stdout').write_text(out);(d/'fixture.stderr').write_text(err)
            (d/'terminal.json').write_text(json.dumps(dict(returncode=child.returncode)))
            self.assertEqual(out,'handled=3 helper=ECHILD\n')
            self.assertEqual(child.returncode,-signal.SIGSEGV if mode=='fault' else -signal.SIGTERM)
            with self.assertRaises(ChildProcessError):os.waitpid(child.pid,os.WNOHANG)
        finally:
            if debugger and debugger.poll() is None:debugger.kill();debugger.communicate()
            if child.poll() is None:child.kill()
            child.communicate()
