"""Qualify the actual fork/exec/exit controller before original attachment."""
import json
import hashlib
import os
from pathlib import Path
import subprocess
import tempfile
import time
import unittest
from tools.observe_filesystem_identity_demand import Demand, demand_job

class DemandTests(unittest.TestCase):
    def test_fork_route_excludes_unrelated_jobs(self):
        self.assertTrue(demand_job(b'\0com.apple.launchd.peruser.1000\0'))
        self.assertFalse(demand_job(b'org.darlinghq.iokitd\0'))
        self.assertFalse(demand_job(b'com.apple.launchd.peruser.10001\0'))

    def test_fork_exec_exit_signals_trap_fault(self):
        with tempfile.TemporaryDirectory(dir='/mnt/DATA/xsim-linux-cache') as d:
            out=Path(d);src=out/'fixture.c';binary=out/'fixture'
            src.write_text(r'''
#include <sys/prctl.h>
#include <sys/wait.h>
#include <unistd.h>
#include <signal.h>
#include <stdio.h>
#include <string.h>
__attribute__((noinline)) void job_child(void *job){}
void h(int s){}
int main(int c,char**v){if(c==2){signal(SIGRTMIN+1,h);signal(SIGTRAP,h);raise(SIGRTMIN+1);__asm__ volatile("int3");*(volatile int*)0=1;}
prctl(PR_SET_PTRACER,PR_SET_PTRACER_ANY,0,0,0);FILE*f=fopen(v[1],"w");fclose(f);while(access(v[2],F_OK))usleep(1000);
if(!fork()){char job[640]={0};strcpy(job+574,"com.apple.launchd.peruser.1000");job_child(job);execl(v[0],v[0],"child",NULL);_exit(9);}int s;wait(&s);if(!fork())_exit(37);wait(&s);return 0;}
''')
            subprocess.run(['gcc','-g','-no-pie',str(src),'-o',str(binary)],check=True,capture_output=True)
            p=subprocess.Popen([str(binary),str(out/'ready'),str(out/'go')],stdout=subprocess.PIPE,stderr=subprocess.PIPE)
            try:
                deadline=time.monotonic()+5
                while not (out/'ready').exists() and time.monotonic()<deadline:time.sleep(.01)
                raw=Path('/proc',str(p.pid),'stat').read_text()
                config=dict(pid=p.pid,starttime=raw[raw.rindex(')')+2:].split()[19],directory=d,seconds=8,fixture_go=str(out/'go'),images={str(binary):dict(sha256=hashlib.sha256(binary.read_bytes()).hexdigest(),aliases=[str(binary)])},sites=[dict(name='job_child',address=int(next(l.split()[0] for l in subprocess.check_output(['nm',str(binary)],text=True).splitlines() if l.endswith(' job_child')),16))],demand=True)
                r=subprocess.run(['gdb','-q','-nx','-batch','-p',str(p.pid),'-x',str(Path(__file__).resolve().parents[1]/'tools/observe_filesystem_identity_bootstrap.py')],env={**os.environ,'XSIM_BOOTSTRAP_CONFIG':json.dumps(config)},capture_output=True,text=True,timeout=15)
                rows=[json.loads(l) for l in (out/'events.jsonl').read_text().splitlines()]
                self.assertFalse([r for r in rows if r['kind']=='error'],r.stdout+r.stderr+str(rows))
                child=next(r for r in rows if r['kind']=='job_child')
                self.assertNotEqual(child['identity']['pid'],p.pid)
                self.assertIn(str(binary),child['identity']['maps'])
                self.assertIn(str(out/'ready').encode(),bytes.fromhex(child['identity']['cmdline']))
                stops=[r for r in rows if r['kind']=='demand_stop']
                self.assertTrue(any(any(str(binary) in i.get('exe','') and b'child' in bytes.fromhex(i.get('cmdline','')) for i in r['inferiors']) for r in stops),r.stdout+r.stderr)
                self.assertTrue(any(r['kind']=='signal' and r['signal']==11 for r in rows),r.stdout+r.stderr)
                self.assertTrue(any(r['kind']=='demand_exit' and r['exit_code']==37 for r in rows),r.stdout+r.stderr)
                self.assertTrue(any(len(r['inferiors'])>1 for r in stops))
                p.communicate(timeout=5)
            finally:
                if p.poll() is None:p.kill();p.wait()
