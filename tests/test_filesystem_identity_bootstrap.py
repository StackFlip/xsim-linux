"""Actual breakpoint, transport and ordinary signal qualification."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile
import time
import unittest

ROOT=Path(__file__).resolve().parents[1]

class BootstrapObserverTests(unittest.TestCase):
    def test_missing_backing_site_is_refused(self):
        from tools.observer_mapped_image import checked_image_site
        with self.assertRaisesRegex(ValueError,'no executable image'):
            checked_image_site(os.getpid(),'','/missing',1,'0'*64,lambda a,n:b'')

    def test_external_interrupt_detaches(self):
        self.qualify(timed=True)

    def test_transport_callback_and_signal_fault(self):
        self.qualify(timed=False)

    def qualify(self,timed):
        with tempfile.TemporaryDirectory(dir='/mnt/DATA/xsim-linux-cache') as d:
            out=Path(d);src=out/'fixture.c';binary=out/'fixture'
            src.write_text(r'''
#include <signal.h>
#include <stdint.h>
#include <stdio.h>
#include <sys/prctl.h>
#include <unistd.h>
volatile sig_atomic_t count;
void h(int s){count++;}
__attribute__((noinline)) long transport(void *p,long o,long s,long r,long port,long timeout,void *rcv){return 0;}
__attribute__((noinline)) void callback(void){count++;}
int main(int argc,char **argv){prctl(PR_SET_PTRACER,PR_SET_PTRACER_ANY,0,0,0);signal(SIGRTMIN+1,h);signal(SIGTRAP,h);
FILE *f=fopen(argv[1],"w");fclose(f);while(access(argv[2],F_OK))usleep(1000);
uint32_t msg[6]={0,24,123,456,0,1023};transport(msg,3,24,24,456,0,msg);
void *block[3]={0,0,callback};
__asm__ volatile("mov %0,%%rdi; .global callback_call; callback_call: call *16(%%rdi)"::"r"(block):"rdi","rax","rcx","rdx","rsi","r8","r9","r10","r11","memory");
raise(SIGRTMIN+1);__asm__ volatile("int3");printf("handled=%d\n",count);fflush(stdout);*(volatile int*)0=1;}
''')
            subprocess.run(['gcc','-g','-O0','-no-pie','-fno-omit-frame-pointer',str(src),'-o',str(binary)],check=True,capture_output=True)
            symbols={r.split()[2]:int(r.split()[0],16) for r in subprocess.check_output(['nm',str(binary)],text=True).splitlines() if len(r.split())==3}
            ready=out/'ready';go=out/'go'
            p=subprocess.Popen([str(binary),str(ready),str(go)],stdout=subprocess.PIPE,stderr=subprocess.PIPE)
            try:
                deadline=time.monotonic()+5
                while not ready.exists() and time.monotonic()<deadline:time.sleep(.01)
                self.assertTrue(ready.exists())
                raw=Path('/proc',str(p.pid),'stat').read_text();pin=hashlib.sha256(binary.read_bytes()).hexdigest()
                config=dict(pid=p.pid,starttime=raw[raw.rindex(')')+2:].split()[19],directory=d,seconds=.3 if timed else 8,fixture_go=None if timed else str(go),images={str(binary):dict(sha256=pin,aliases=[str(binary)])},sites=[dict(address=symbols['transport'],name='transport'),dict(address=symbols['callback_call'],name='block_call')])
                result=subprocess.run(['gdb','-q','-nx','-batch','-p',str(p.pid),'-x',str(ROOT/'tools/observe_filesystem_identity_bootstrap.py')],env={**os.environ,'XSIM_BOOTSTRAP_CONFIG':json.dumps(config)},capture_output=True,text=True,timeout=20)
                self.assertEqual(result.returncode,0,result.stderr)
                rows=[json.loads(l) for l in (out/'events.jsonl').read_text().splitlines()]
                self.assertFalse([r for r in rows if r['kind']=='error'],result.stdout+result.stderr+str(rows))
                kinds=[r['kind'] for r in rows]
                if timed:
                    self.assertIn('detach',kinds);self.assertIn(2,[r['signal'] for r in rows if r['kind']=='signal'])
                    go.touch();stdout,stderr=p.communicate(timeout=5)
                    self.assertEqual(p.returncode,-11,stderr);self.assertIn(b'handled=3',stdout)
                    return
                for kind in ['transport_entry','transport_return','callback_entry','callback_return','detach']:self.assertIn(kind,kinds)
                entry=next(r for r in rows if r['kind']=='transport_entry')['entry']
                self.assertEqual(entry['packet']['id'],1023)
                self.assertEqual([r['signal'] for r in rows if r['kind']=='signal'],[5,11])
                stdout,stderr=p.communicate(timeout=5)
                self.assertEqual(p.returncode,-11,stderr);self.assertIn(b'handled=3',stdout)
            finally:
                if p.poll() is None:p.kill();p.wait()
