import json
import os
from pathlib import Path
import signal
import subprocess
import tempfile
import threading
import time
import unittest
from tools import observe_native_parent_readiness as r


class ReadinessTests(unittest.TestCase):
    def test_bounds(self):
        with self.assertRaises(ValueError):r.debug(1,{},'unused',threading.Event(),131)

    def test_watcher_does_not_wait_for_future_event(self):
        from types import SimpleNamespace
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);(root/'original-launchd-identities.json').write_text('[]')
            stop=threading.Event();stop.set();ready=threading.Event()
            r.observe(SimpleNamespace(OUT=root),stop,ready)
            self.assertTrue(ready.is_set())
            self.assertFalse(json.loads((root/'parent-readiness/watcher-ready.json').read_text())['ptrace_attached'])

    def test_real_debugger_signals_entry_call_return_fault_and_detach(self):
        for fault in (True,False):
            with self.subTest(fault=fault),tempfile.TemporaryDirectory(dir='/tmp') as directory:
                d=Path(directory)
                (d/'fixture.c').write_text(r'''#define _GNU_SOURCE
#include <signal.h>
#include <sys/prctl.h>
#include <unistd.h>
#include <stdio.h>
static void handler(int s){}
__attribute__((noinline)) int operation(int n){return n+7;}
__attribute__((noinline)) int program_entry(){return operation(3);}
int main(int argc,char**argv){prctl(PR_SET_PTRACER,PR_SET_PTRACER_ANY);signal(SIGRTMIN+1,handler);signal(SIGTRAP,handler);alarm(15);
FILE*f=fopen(argv[1],"w");fclose(f);while(access(argv[2],F_OK))usleep(1000);
raise(SIGRTMIN+1);__asm__ volatile("int3");program_entry();
if(argc==4)*(volatile int*)0=1;else while(1)usleep(1000);}
''')
                subprocess.run(['cc','-g','-O0','-fno-pie','-no-pie','-o',str(d/'fixture'),str(d/'fixture.c')],check=True,capture_output=True)
                symbols={line.split()[2]:int(line.split()[0],16) for line in subprocess.check_output(['nm',str(d/'fixture')],text=True).splitlines() if len(line.split())==3}
                config=dict(image=str(d/'fixture'),sha256=r.hashlib.sha256((d/'fixture').read_bytes()).hexdigest(),text_vm=0x400000,fat_offset=0,initial=['entry'],stages={
                    'entry':dict(vm=symbols['program_entry'],static_add=['call']),
                    'call':dict(vm=symbols['operation'],capture=dict(arg='rdi'),next_address='word(rsp)',add=['returned']),
                    'returned':dict(vm=0,once=False,capture=dict(value='rax'))})
                child=subprocess.Popen([str(d/'fixture'),str(d/'ready'),str(d/'go'),*(['fault'] if fault else [])])
                stop=threading.Event();errors=[]
                def run():
                    try:r.debug(child.pid,config,d/'capture',stop,5)
                    except BaseException as e:errors.append(e)
                worker=threading.Thread(target=run)
                try:
                    end=time.monotonic()+3
                    while not (d/'ready').exists() and time.monotonic()<end:time.sleep(.01)
                    worker.start();end=time.monotonic()+3
                    while not (d/'capture/armed').exists() and time.monotonic()<end:time.sleep(.01)
                    self.assertTrue((d/'capture/armed').exists());(d/'go').touch()
                    end=time.monotonic()+3
                    while '"kind": "returned"' not in (d/'capture/stdout').read_text() and time.monotonic()<end:time.sleep(.01)
                    if fault:child.wait(timeout=5)
                    else:stop.set()
                    worker.join(6);self.assertFalse(worker.is_alive());self.assertFalse(errors)
                    text=(d/'capture/stdout').read_text()
                    result=json.loads(next(line.split('XSIM_REGISTRATION_RESULT ',1)[1] for line in text.splitlines() if line.startswith('XSIM_REGISTRATION_RESULT ')))
                    self.assertIsNone(result['error']);self.assertEqual([e['kind'] for e in result['events']][:3],['entry','call','returned'])
                    self.assertEqual(result['events'][2]['value'],10);self.assertEqual(len(result['traps']),1)
                    self.assertEqual(len(result['validations']),3)
                    if fault:self.assertEqual(child.returncode,-signal.SIGSEGV);self.assertEqual(result['outcome'],'fault')
                    else:
                        after=json.loads((d/'capture/after-detach.json').read_text());self.assertEqual(after['pid'],child.pid)
                        self.assertIn('end_stack',result);self.assertIn('detach',result)
                finally:
                    import shutil
                    retained=Path('/mnt/DATA/xsim-linux-cache/native-parent-entry-readiness-20261029-r1/qualification-artifacts')/str(time.time_ns())
                    shutil.copytree(d,retained)
                    stop.set()
                    if child.poll() is None:child.kill();child.wait()
                    if worker.ident:worker.join(6)
