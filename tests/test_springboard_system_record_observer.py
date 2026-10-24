"""Qualify the exact rendered script before observing original Apple code."""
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

from tools.observe_springboard_system_record import render_gdb

SOURCE = r'''
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <unistd.h>
#include <sys/prctl.h>
volatile int handled;
void handler(int s){handled++;}
extern void fixture(void);
__asm__(".text\n.global fixture\nfixture:\npush %rbp\nmov %rsp,%rbp\n"
"lea selector(%rip),%rsi\nxor %rdx,%rdx\n"
".global entry_a\nentry_a:\nnop\n.global return_a\nreturn_a:\nxor %rax,%rax\n"
".global entry_b\nentry_b:\nnop\n.global return_b\nreturn_b:\nxor %rax,%rax\n"
".global entry_c\nentry_c:\nnop\n.global return_c\nreturn_c:\nxor %rax,%rax\n"
"leave\nret\n.global terminal\nterminal:\nlea selector(%rip),%rsi\nxor %rdx,%rdx\n"
".global terminal_site\nterminal_site:\nnop\nret\n.data\nselector:\n.asciz \"fixtureLookup:\"\n");
extern void terminal(void);
int main(int argc,char**argv){
 prctl(PR_SET_PTRACER,PR_SET_PTRACER_ANY);signal(SIGRTMIN+1,handler);signal(SIGTRAP,handler);
 FILE*f=fopen(argv[1],"w");fprintf(f,"%d",getpid());fclose(f);
 while(access(argv[2],F_OK))usleep(10000);
 raise(SIGRTMIN+1);__asm__("int3");fixture();
 int mode=atoi(argv[3]);if(mode==0)terminal();if(mode==2){
 f=fopen(argv[4],"w");fprintf(f,"%d",handled);fclose(f);while(1)pause();}
 f=fopen(argv[4],"w");fprintf(f,"%d",handled);fclose(f);
 *(volatile int*)0=1;
}
'''


class SystemRecordObserverTests(unittest.TestCase):
    def test_terminal_detach_preserves_signals_and_later_fault(self):
        self.qualify(0)

    def test_actual_fault_detaches_and_delivers_fault(self):
        self.qualify(1)

    def test_bound_detaches_without_changing_pending_execution(self):
        self.qualify(2)

    def qualify(self, mode):
        gdb = os.environ.get('XSIM_SYSTEM_RECORD_GDB') or os.environ.get('XSIM_LS_GDB') or shutil.which('gdb')
        if not gdb:
            self.skipTest('host GDB unavailable')
        root = Path(os.environ.get('XSIM_SYSTEM_RECORD_TEST_ROOT','/mnt/DATA/xsim-linux-cache/bootstrap-springboard-system-record-20261024-r33/qualification'))
        root.mkdir(parents=True,exist_ok=True)
        d = Path(tempfile.mkdtemp(prefix=str(mode)+'-',dir=root))
        commands=[]
        def run(label,argv):
            t=time.monotonic();r=subprocess.run(argv,capture_output=True,text=True,timeout=30)
            (d/(label+'.stdout')).write_text(r.stdout);(d/(label+'.stderr')).write_text(r.stderr)
            commands.append(dict(command=argv,exit_code=r.returncode,elapsed_seconds=time.monotonic()-t))
            return r
        source,binary,script,ready,go,handled=[d/n for n in ('fixture.c','fixture','selected.gdb','ready','go','handled')]
        source.write_text(SOURCE)
        fixture_manifest=os.environ.get('XSIM_SYSTEM_RECORD_FIXTURE_MANIFEST')
        if fixture_manifest:
            pin=json.loads(Path(fixture_manifest).read_text())
            self.assertEqual(pin['source_sha256'],hashlib.sha256(SOURCE.encode()).hexdigest())
            self.assertEqual(pin['binary_sha256'],hashlib.sha256(Path(pin['binary']).read_bytes()).hexdigest())
            shutil.copyfile(pin['binary'],binary);binary.chmod(0o755)
            syms=pin['symbols']
        else:
            r=run('compile',['gcc','-static','-g','-O0','-fno-omit-frame-pointer','-o',str(binary),str(source)])
            self.assertEqual(r.returncode,0,r.stderr)
            r=run('symbols',['nm',str(binary)])
            syms={l.split()[-1]:int(l.split()[0],16) for l in r.stdout.splitlines() if len(l.split())==3}
        digest=hashlib.sha256(binary.read_bytes()).hexdigest();name=str(binary)
        config=dict(images={name:dict(path=name,sha256=digest,text_vm=0x400000,fat_offset=0)},original_image=name,
            pairs={n:[[name,syms['entry_'+s]],[name,syms['return_'+s]]] for n,s in [('enumerator','a'),('identifier_proxy','b'),('system_record','c')]},
            terminal=[name,syms['terminal_site']],qualification_only=True)
        selected = os.environ.get('XSIM_SYSTEM_RECORD_SELECTED_SCRIPT')
        rendered = render_gdb()
        if selected:
            self.assertEqual(Path(selected).read_text(),rendered)
        script.write_text(Path(selected).read_text() if selected else rendered)
        env=dict(os.environ,XSIM_SYSTEM_RECORD_FIXTURE=json.dumps(config))
        child=subprocess.Popen([str(binary),str(ready),str(go),str(mode),str(handled)],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        debugger=None
        try:
            end=time.monotonic()+5
            while not ready.exists() and time.monotonic()<end:time.sleep(.02)
            self.assertTrue(ready.exists())
            out=(d/'gdb.stdout').open('w');err=(d/'gdb.stderr').open('w')
            argv=[gdb,'-q','-nx','-batch','-p',str(child.pid),'-x',str(script)]
            start=time.monotonic();debugger=subprocess.Popen(argv,stdout=out,stderr=err,env=env)
            end=time.monotonic()+15
            while 'XSIM_LOGGER_ARMED' not in (d/'gdb.stdout').read_text() and debugger.poll() is None and time.monotonic()<end:time.sleep(.02)
            self.assertIn('XSIM_LOGGER_ARMED',(d/'gdb.stdout').read_text(),(d/'gdb.stderr').read_text())
            go.touch()
            if mode==2:
                end=time.monotonic()+10
                while not handled.exists() and debugger.poll() is None and time.monotonic()<end:time.sleep(.02)
                self.assertTrue(handled.exists())
                debugger.send_signal(signal.SIGINT)
            debugger.wait(timeout=15);out.close();err.close()
            commands.append(dict(command=argv,exit_code=debugger.returncode,elapsed_seconds=time.monotonic()-start))
            text=(d/'gdb.stdout').read_text()
            rows=[json.loads(l.split(' ',1)[1]) for l in text.splitlines() if l.startswith('XSIM_LOGGER_RESULT ')]
            self.assertTrue(rows,text);r=rows[-1]
            self.assertNotIn('observer_failure',r)
            self.assertEqual(r['outcome'],{0:'sites-observed',1:'fault-observed',2:'stall-observed'}[mode],r)
            self.assertEqual(len(r['sites']),7 if mode==0 else 6)
            self.assertEqual(len(r['trap_observations']),1)
            self.assertIn('detach',r)
            if mode==2:
                self.assertIn('TracerPid:\t0',Path('/proc/%d/status'%child.pid).read_text())
                child.terminate();child.wait(timeout=5)
            else:
                self.assertEqual(child.wait(timeout=5),-signal.SIGSEGV)
                self.assertEqual(handled.read_text(),'2')
        finally:
            if debugger and debugger.poll() is None:debugger.kill();debugger.wait()
            if child.poll() is None:child.kill();child.wait()
            (d/'commands.json').write_text(json.dumps(dict(commands=commands,script_sha256=hashlib.sha256(script.read_bytes()).hexdigest(),config=config),indent=2)+'\n')
