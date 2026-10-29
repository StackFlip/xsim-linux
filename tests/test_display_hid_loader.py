import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'tools'))
import observe_display_hid_loader as m

class Loader(unittest.TestCase):
    def test_fd_backing_identity(self):
        with tempfile.TemporaryFile() as f:
            f.write(b'identity');f.flush()
            row=m.fd_identity(os.getpid(),f.fileno())
            self.assertEqual(row['inode'],os.fstat(f.fileno()).st_ino)
            self.assertEqual(row['sha256'],hashlib.sha256(b'identity').hexdigest())

    def test_real_pread_signals_fault_and_registrar_trace(self):
        with tempfile.TemporaryDirectory(dir='/mnt/DATA/xsim-linux-cache') as d:
            p=Path(d);src=p/'fixture.c';exe=p/'fixture';data=p/'data';data.write_bytes(b'0123456789')
            src.write_text('#include <signal.h>\n#include <unistd.h>\n#include <fcntl.h>\n#include <sys/prctl.h>\n#include <sys/resource.h>\nvoid h(int x){}\nint main(int c,char**v){struct rlimit r={0,0};setrlimit(RLIMIT_CORE,&r);prctl(PR_SET_PTRACER,PR_SET_PTRACER_ANY);signal(SIGRTMIN+1,h);signal(SIGTRAP,h);write(1,"ready\\n",6);sleep(2);raise(SIGRTMIN+1);raise(SIGTRAP);char b[4];int f=open(v[1],O_RDONLY);pread(f,b,4,3);if(c>2)_exit(23);*(volatile int*)0=1;}')
            subprocess.run(['cc','-g','-no-pie',str(src),'-o',str(exe)],check=True)
            target=subprocess.Popen([str(exe),str(data)])
            try:
                result=subprocess.run(m.gdb_command(target.pid),capture_output=True,text=True,timeout=20)
                self.assertIn('SIGSEGV',result.stdout)
                rows=[json.loads(l.split(' ',1)[1]) for l in result.stdout.splitlines() if l.startswith('PREAD_RETURN ')]
                self.assertEqual(len(rows),1,result.stdout+result.stderr)
                row=rows[0];self.assertEqual(row['offset'],3);self.assertEqual(row['returned'],4)
                self.assertEqual(row['bytes_prefix_hex'],b'3456'.hex());self.assertTrue(row['identity_unchanged'])
                self.assertEqual(row['file']['sha256'],hashlib.sha256(data.read_bytes()).hexdigest())
                self.assertEqual(target.wait(timeout=5),-11)
            finally:
                if target.poll() is None:target.kill();target.wait()
                if target.stdout:target.stdout.close()
            output=p/'trace'
            result=subprocess.run(m.trace_command([str(exe),str(data),'exit'],output),capture_output=True,text=True,timeout=15)
            self.assertEqual(result.returncode,23)
            text=output.read_text();self.assertIn('SIGRT_3',text);self.assertIn('SIGTRAP',text)
            self.assertIn('pread64(',text);self.assertIn('exit_group(23)',text)

            fault_output=p/'fault-trace'
            result=subprocess.run(m.trace_command([str(exe),str(data)],fault_output),capture_output=True,text=True,timeout=15)
            self.assertEqual(result.returncode,-11)
            self.assertIn('SIGSEGV',fault_output.read_text())
            target=subprocess.Popen([str(exe),str(data)],stdout=subprocess.PIPE)
            try:
                self.assertEqual(target.stdout.readline(),b'ready\n')
                birth=(Path('/proc')/str(target.pid)/'stat').read_text().rsplit(')',1)[1].split()[19]
                attached=p/'attached-trace'
                self.assertEqual(m.attach_trace(target.pid,birth,attached),0)
                self.assertEqual(target.wait(timeout=5),-11)
                text=attached.read_text();self.assertIn('SIGTRAP',text);self.assertIn('SIGRT_3',text)
                self.assertIn('SIGSEGV',text);self.assertIn('pread64(',text)
            finally:
                if target.poll() is None:target.kill();target.wait()
                if target.stdout:target.stdout.close()
