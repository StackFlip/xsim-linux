import os
import hashlib,json,shutil
from pathlib import Path
import signal
import subprocess
import sys
import tempfile
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'tools'))
from observe_display_client_exit import observe

class Observer(unittest.TestCase):
    def test_real_signals_trap_fault_and_exit(self):
        root=Path('/mnt/DATA/xsim-linux-cache/display-client-environment-20261028-r1')
        with tempfile.TemporaryDirectory(dir=root) as temp:
            source=Path(temp)/'fixture.c'
            source.write_text('#include <signal.h>\n#include <unistd.h>\n#include <sys/prctl.h>\n#include <sys/resource.h>\nvoid handler(int n){}\n__attribute__((noinline)) void marker(void){asm volatile("nop");}\nint main(int n,char **v){struct rlimit r={0,0};setrlimit(RLIMIT_CORE,&r);prctl(PR_SET_PTRACER,PR_SET_PTRACER_ANY);signal(SIGRTMIN+1,handler);signal(SIGTRAP,handler);sleep(2);raise(SIGRTMIN+1);raise(SIGTRAP);marker();if(n>1)raise(SIGSEGV);_exit(78);}')
            binary=Path(temp)/'fixture'
            frozen=root/'qualifier-fixture'
            metadata=root/'qualifier-fixture.json'
            if shutil.which('cc'):
                subprocess.run(['cc','-O0','-g','-no-pie',str(source),'-o',str(binary)],check=True,capture_output=True)
                symbols=subprocess.check_output(['nm',str(binary)],text=True)
                site=int(next(line.split()[0] for line in symbols.splitlines() if line.endswith(' marker')),16)
                if not frozen.exists():
                    shutil.copyfile(binary,frozen);frozen.chmod(0o555)
                    metadata.write_text(json.dumps(dict(source_sha256=hashlib.sha256(source.read_bytes()).hexdigest(),binary_sha256=hashlib.sha256(frozen.read_bytes()).hexdigest(),site=site)))
            else:
                pin=json.loads(metadata.read_text())
                self.assertEqual(hashlib.sha256(source.read_bytes()).hexdigest(),pin['source_sha256'])
                self.assertEqual(hashlib.sha256(frozen.read_bytes()).hexdigest(),pin['binary_sha256'])
                shutil.copyfile(frozen,binary);binary.chmod(0o555);site=pin['site']
            for fault in (True,False):
                child=subprocess.Popen([str(binary)]+(['fault'] if fault else []))
                try:
                    out=Path(temp)/str(fault);observe(child.pid,out,30,sites_override=[site])
                    code=child.wait(timeout=5);text=(out/'stdout').read_text();err=(out/'stderr').read_text()
                    self.assertEqual(code,-signal.SIGSEGV if fault else 78,err+text)
                    self.assertIn('XSIM_EXIT_OBSERVATION project_site_',text,err)
                    if fault:self.assertIn('SIGSEGV',text,err)
                    self.assertIn('PROC maps',text)
                    self.assertTrue((out/'debugger-helper-waits.json').exists())
                finally:
                    if child.poll() is None:child.kill();child.wait()

    def test_environment_key_and_blob_boundaries(self):
        root=Path('/mnt/DATA/xsim-linux-cache/display-client-environment-20261028-r1')
        with tempfile.TemporaryDirectory(dir=root) as temp:
            source=Path(temp)/'env.c';binary=Path(temp)/'env'
            source.write_text('#include <signal.h>\n#include <unistd.h>\n#include <sys/prctl.h>\n#include <string.h>\nvoid handler(int n){}\n__attribute__((noinline)) void key(char *k,char *v){asm volatile("nop");}\n__attribute__((noinline)) void blob(char *p){asm volatile("nop");}\nint main(){prctl(PR_SET_PTRACER,PR_SET_PTRACER_ANY);signal(SIGRTMIN+1,handler);signal(SIGTRAP,handler);sleep(2);raise(SIGRTMIN+1);raise(SIGTRAP);key("UNRELATED_KEY_PADDING___","1");key("XSIM_RUNTIME_HOST_INIT","0");char p[256]={0};*(unsigned*)p=256;strcpy(p+156,"ls-client-logged-sim");blob(p);return 0;}')
            frozen=root/'env-fixture-r2';metadata=root/'env-fixture-r2.json'
            if shutil.which('cc'):
                subprocess.run(['cc','-O0','-g','-no-pie',str(source),'-o',str(binary)],check=True,capture_output=True)
                symbols=subprocess.check_output(['nm',str(binary)],text=True)
                sites=[(int(next(line.split()[0] for line in symbols.splitlines() if line.endswith(' '+name)),16),'rdi',name=='blob') for name in ('key','blob')]
                if not frozen.exists():
                    shutil.copyfile(binary,frozen);frozen.chmod(0o555)
                    metadata.write_text(json.dumps(dict(source_sha256=hashlib.sha256(source.read_bytes()).hexdigest(),binary_sha256=hashlib.sha256(frozen.read_bytes()).hexdigest(),sites=sites)))
            else:
                pin=json.loads(metadata.read_text())
                self.assertEqual(hashlib.sha256(source.read_bytes()).hexdigest(),pin['source_sha256'])
                self.assertEqual(hashlib.sha256(frozen.read_bytes()).hexdigest(),pin['binary_sha256'])
                shutil.copyfile(frozen,binary);binary.chmod(0o555);sites=pin['sites']
            child=subprocess.Popen([str(binary)])
            try:
                out=Path(temp)/'capture';observe(child.pid,out,30,sites_override=sites,environment=True)
                self.assertEqual(child.wait(timeout=5),0)
                text=(out/'stdout').read_text();self.assertIn('XSIM_ENV_BLOB ',text)
                self.assertEqual(text.count('XSIM_EXIT_OBSERVATION environment_site_'),2,text)
            finally:
                if child.poll() is None:child.kill();child.wait()

    def test_original_environment_mode_refuses_after_failed_captures(self):
        from observe_display_client_exit import watch
        with self.assertRaisesRegex(RuntimeError,'three attempts exhausted'):
            watch('original', '/must-not-create', environment=True)
