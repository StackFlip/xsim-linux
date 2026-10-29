import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'tools'))
import observe_display_backboardd_hid as m
class Observer(unittest.TestCase):
    def test_hardware_only(self):
        c=m.gdb_command(1,{'test':1});self.assertIn('handle SIG35 nostop noprint pass',c)
    def test_ordinary_signals_trap_fault(self):
        with tempfile.TemporaryDirectory(dir='/mnt/DATA/xsim-linux-cache') as d:
            p=Path(d);src=p/'fixture.c';exe=p/'fixture'
            src.write_text('#include <signal.h>\n#include <unistd.h>\n#include <sys/prctl.h>\n#include <sys/resource.h>\nvoid handler(int x){}\n__attribute__((noinline)) void marker(void){asm volatile("nop");}\nint main(){struct rlimit r={0,0};setrlimit(RLIMIT_CORE,&r);prctl(PR_SET_PTRACER,PR_SET_PTRACER_ANY);signal(SIGRTMIN+1,handler);signal(SIGTRAP,handler);sleep(2);raise(SIGRTMIN+1);raise(SIGTRAP);marker();*(volatile int*)0=1;}')
            subprocess.run(['cc','-g','-no-pie',str(src),'-o',str(exe)],check=True)
            address=int(next(l.split()[0] for l in subprocess.check_output(['nm',str(exe)],text=True).splitlines() if l.endswith(' marker')),16)
            target=subprocess.Popen([str(exe)])
            try:
                r=subprocess.run(m.gdb_command(target.pid,{'synthetic':address}),capture_output=True,text=True,timeout=20)
                self.assertIn('HID_SITE synthetic',r.stdout);self.assertIn('SIGSEGV',r.stdout)
                self.assertEqual(target.wait(timeout=10),-11)
            finally:
                if target.poll() is None:target.kill();target.wait()
