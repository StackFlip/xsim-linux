import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from tools.trace_registration_perf import command

class PerfTests(unittest.TestCase):
    def test_scoped_command(self):
        cmd=command(123)
        self.assertEqual(cmd[-2:],['-p','123'])
        self.assertNotIn('-a',cmd)

    @unittest.skipUnless(os.environ.get('XSIM_OBSERVER_TEST_CONTAINER')=='xsim-bootstrap','container qualification requires explicit XSIM_OBSERVER_TEST_CONTAINER')
    def test_signals_trap_fault_syscall_and_uprobe(self):
        from tools.trace_registration_perf import BASE
        saved=Path(tempfile.mkdtemp(dir=BASE.parent,prefix='perf-fixture-'))
        source=saved/'fixture.c';binary=saved/'fixture'
        source.write_text('''#include <signal.h>
#include <fcntl.h>
#include <stdio.h>
#include <unistd.h>
static int handled;
static void h(int s){handled++;}
__attribute__((noinline)) int lookup(const char *s){return open(s,O_RDONLY);}
int main(){signal(SIGRTMIN+1,h);signal(SIGTRAP,h);raise(SIGRTMIN+1);__asm__("int3");int f=lookup("/dev/null");close(f);printf("handled=%d\\n",handled);fflush(stdout);*(volatile int*)0=1;}
''')
        subprocess.run(['gcc','-static','-g','-O0','-o',str(binary),str(source)],check=True)
        lines=subprocess.check_output(['nm','-n',str(binary)],text=True).splitlines()
        addr=int(next(l.split()[0] for l in lines if l.endswith(' lookup')),16)-0x400000
        spec=saved/'probes.json';spec.write_text(json.dumps([['lookup',str(binary),addr,'name=+0(%di):string',False],['returned',str(binary),addr,'result=$retval:s32',True]]))
        prefix=['docker','exec','--privileged','-u0','xsim-bootstrap']
        from observer_fixture import observer_path
        setup=prefix+['python3',observer_path('tools/trace_registration_perf.py'),'--group','xsim_bootstrap_r7_test','--spec',str(spec)]
        subprocess.run(setup,check=True,capture_output=True)
        try:
            cmd=prefix+command(events='openat,xsim_bootstrap_r7_test:*',program=[binary])
            result=subprocess.run(cmd,capture_output=True,text=True,timeout=15)
            (saved/'stdout').write_text(result.stdout);(saved/'stderr').write_text(result.stderr)
            self.assertIn('handled=2',result.stdout)
            self.assertIn('/dev/null',result.stderr)
            self.assertIn('returned(',result.stderr)
            self.assertIn('openat',result.stderr)
            (saved/'receipt.json').write_text(json.dumps(dict(command=cmd,exit_code=result.returncode),indent=2))
        finally:subprocess.run(setup+['--remove'],check=True,capture_output=True)

    def test_symbol_file_offset_comes_from_actual_image(self):
        import struct
        from tools.trace_registration_perf import symbol_offset
        with tempfile.TemporaryDirectory() as saved:
            data=bytearray(512)
            struct.pack_into('<IIIIIIII',data,0,0xfeedfacf,0x1000007,3,6,2,96,0,0)
            struct.pack_into('<II16sQQQQ',data,32,0x19,72,b'__TEXT',0x1000,512,0,512)
            struct.pack_into('<IIIIII',data,104,2,24,256,1,300,9)
            struct.pack_into('<IBBHQ',data,256,1,0xf,1,0,0x1140)
            data[300:309]=b'\0_target\0'
            path=Path(saved)/'image';path.write_bytes(data)
            self.assertEqual(symbol_offset(path,'_target'),320)
            with self.assertRaises(ValueError):symbol_offset(path,'_absent')
