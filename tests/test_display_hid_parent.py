import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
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
            src.write_text('#include <signal.h>\n#include <unistd.h>\n#include <stdio.h>\n#include <sys/prctl.h>\n#include <sys/resource.h>\n#include <pthread.h>\n#include <sys/wait.h>\nvoid *worker(void *x){return 0;} int spawn(int *p,char *s){*p=fork();if(!*p){sleep(1);_exit(0);}return 0;} void invoke(int*,char*); __asm__(".text\\n.global invoke\\ninvoke:\\npush %rbp\\nmov %rsp,%rbp\\n.global spawn_call\\nspawn_call:\\ncall spawn\\n.global spawn_return\\nspawn_return:\\nnop\\nleave\\nret\\n");\nvolatile sig_atomic_t rt=0,tr=0;void h(int x){if(x==SIGTRAP)tr++;else rt++;}\nint main(int c,char**v){struct rlimit r={0,0};setrlimit(RLIMIT_CORE,&r);prctl(PR_SET_PTRACER,PR_SET_PTRACER_ANY);signal(SIGRTMIN+1,h);signal(SIGTRAP,h);sleep(2);pthread_t thread;pthread_create(&thread,0,worker,0);pthread_join(thread,0);raise(SIGRTMIN+1);raise(SIGTRAP);dprintf(1,"HANDLERS %d %d\\n",rt,tr);int child;invoke(&child,"synthetic-child");waitpid(child,0,0);if(c>1)_exit(23);*(volatile int*)0=1;}')
            subprocess.run(['cc','-g','-pthread','-no-pie',str(src),'-o',str(exe)],check=True)
            for args,expected,status in [([], 'SIGSEGV',-11),(['exit'],'exit_group',23)]:
                t=subprocess.Popen([str(exe),*args],stdout=subprocess.PIPE)
                try:
                    import hashlib
                    address=int(next(line.split()[0] for line in subprocess.check_output(['nm',str(exe)],text=True).splitlines() if line.endswith(' T h')),16)
                    command=m.gdb_command(t.pid,address)
                    symbols={l.split()[2]:int(l.split()[0],16) for l in subprocess.check_output(['nm',str(exe)],text=True).splitlines() if len(l.split())==3}
                    command=[x.split(';p.arm_spawn(')[0]+';p.arm_spawn('+str(symbols['spawn_call'])+','+str(symbols['spawn_return'])+')' if ';p.arm_spawn(' in x else x for x in command]
                    command=[x.replace('p.arm_main(', 'p.SUFFIX='+repr(str(exe))+';p.DIGEST='+repr(hashlib.sha256(exe.read_bytes()).hexdigest())+';p.arm_main(') for x in command]
                    idx=next(i for i,x in enumerate(command) if x.endswith('p.resume()'))-1
                    command[idx:idx]=['-ex',"python import observe_display_hid_parent as p;p.operation_snapshot()"]
                    r=subprocess.run(command,capture_output=True,text=True,timeout=20)
                    self.assertIn(expected,r.stdout)
                    if status==-11:self.assertIn('PARENT_OPERATION ',r.stdout)
                    self.assertIn('PARENT_MAIN ',r.stdout)
                    import json
                    returned=json.loads(next(l.removeprefix('PARENT_SPAWN_RETURN ') for l in r.stdout.splitlines() if l.startswith('PARENT_SPAWN_RETURN ')))
                    self.assertEqual(returned['result'],0)
                    self.assertGreater(returned['child'],0)
                    self.assertEqual(returned['identity']['pid'],returned['child'])
                    self.assertEqual(returned['entry']['path'],'synthetic-child')
                    self.assertIn('exit_group', ' '.join(command))
                    self.assertNotIn('catch syscall exit exit_group',command)
                    print(r.stdout,r.stderr,flush=True)
                    self.assertIn('HANDLERS 1 1',t.stdout.read().decode())
                    self.assertIn('PARENT_USER_TRAP ',r.stdout,r.stderr)
                    self.assertEqual(r.returncode,0,r.stderr)
                    self.assertEqual(t.wait(timeout=5),status)
                finally:
                    if t.poll() is None:t.kill();t.wait()
                    t.stdout.close()

    def test_main_address_uses_load_command(self):
        from unittest.mock import patch
        import types,struct
        with tempfile.TemporaryDirectory() as d:
            image=Path(d)/'image';image.write_bytes(b'x')
            raw=bytearray(64);struct.pack_into('<Q',raw,16,0x123)
            with patch('xsim.macho.MachO',return_value=types.SimpleNamespace(commands=[(0x80000028,8,24)],data=raw)):
                self.assertEqual(m.main_address(image,0x1000),0x1123)
            with patch('xsim.macho.MachO',return_value=types.SimpleNamespace(commands=[],data=raw)):
                with self.assertRaises(ValueError):m.main_address(image,0)
