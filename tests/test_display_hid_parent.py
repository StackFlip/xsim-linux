import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'tools'))
import observe_display_hid_parent as m

class Parent(unittest.TestCase):
    def test_mapping_independent_of_argv(self):
        line='1000-2000 r-xp 00004000 00:01 3 /original'+m.SUFFIX
        self.assertEqual(m.parent_mapping(line),line)
        self.assertIsNone(m.parent_mapping(line+'_trampoline'))
    def test_signals_trap_fault_and_exit(self):
        with tempfile.TemporaryDirectory(dir='/mnt/DATA/xsim-linux-cache') as d:
            p=Path(d);src=p/'fixture.c';exe=p/'fixture'
            src.write_text('#include <signal.h>\n#include <unistd.h>\n#include <sys/prctl.h>\n#include <sys/resource.h>\nvoid h(int x){}\nint main(int c,char**v){struct rlimit r={0,0};setrlimit(RLIMIT_CORE,&r);prctl(PR_SET_PTRACER,PR_SET_PTRACER_ANY);signal(SIGRTMIN+1,h);signal(SIGTRAP,h);sleep(2);raise(SIGRTMIN+1);raise(SIGTRAP);if(c>1)_exit(23);*(volatile int*)0=1;}')
            subprocess.run(['cc','-g',str(src),'-o',str(exe)],check=True)
            for args,expected,status in [([], 'SIGSEGV',-11),(['exit'],'exit_group',23)]:
                t=subprocess.Popen([str(exe),*args])
                try:
                    r=subprocess.run(m.gdb_command(t.pid),capture_output=True,text=True,timeout=20)
                    self.assertIn(expected,r.stdout)
                    self.assertEqual(t.wait(timeout=5),status)
                finally:
                    if t.poll() is None:t.kill();t.wait()
