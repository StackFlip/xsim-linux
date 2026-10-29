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
#include <stdint.h>
struct pw {char *name,*passwd;uint32_t uid,gid;long change;char *class,*gecos,*home,*shell;long expire;int fields;};
struct pw account={"xsim","*",1000,1000,0,"","Darling User","/home/xsim","/bin/sh",0,0};
__attribute__((noinline)) void spawn(void *pid,char *path){execl(path,path,"child",NULL);}
__attribute__((noinline)) void job_child(void *job){}
__attribute__((noinline)) void* account_file_user_byuid(long module,long uid){return 0;}
__attribute__((noinline)) FILE* account_fopen(char *path,char *mode){return fopen(path,mode);}
__attribute__((noinline)) void* account_getpwuid(long uid){FILE*f=account_fopen("/dev/null","r");fclose(f);account_file_user_byuid(1,uid);return &account;}
void h(int s){}
int main(int c,char**v){if(c==2){signal(SIGRTMIN+1,h);signal(SIGTRAP,h);raise(SIGRTMIN+1);__asm__ volatile("int3");*(volatile int*)0=1;}
prctl(PR_SET_PTRACER,PR_SET_PTRACER_ANY,0,0,0);FILE*f=fopen(v[1],"w");fclose(f);while(access(v[2],F_OK))usleep(1000);
if(!fork()){char job[640]={0};strcpy(job+574,"com.apple.launchd.peruser.1000");job_child(job);account_getpwuid(1000);char target[4096];snprintf(target,sizeof(target),"%s-child",v[0]);spawn(0,target);_exit(9);}int s;wait(&s);if(!fork())_exit(37);wait(&s);return 0;}
''')
            subprocess.run(['gcc','-g','-no-pie',str(src),'-o',str(binary)],check=True,capture_output=True)
            subprocess.run(['gcc','-g','-fPIE','-pie',str(src),'-o',str(binary)+'-child'],check=True,capture_output=True)
            p=subprocess.Popen([str(binary),str(out/'ready'),str(out/'go')],stdout=subprocess.PIPE,stderr=subprocess.PIPE)
            try:
                deadline=time.monotonic()+5
                while not (out/'ready').exists() and time.monotonic()<deadline:time.sleep(.01)
                raw=Path('/proc',str(p.pid),'stat').read_text()
                config=dict(pid=p.pid,starttime=raw[raw.rindex(')')+2:].split()[19],directory=d,seconds=8,fixture_go=str(out/'go'),images={str(binary):dict(sha256=hashlib.sha256(binary.read_bytes()).hexdigest(),aliases=[str(binary)])},sites=[dict(name='job_child',address=int(next(l.split()[0] for l in subprocess.check_output(['nm',str(binary)],text=True).splitlines() if l.endswith(' job_child')),16))],demand=True)
                syms={r.split()[2]:int(r.split()[0],16) for r in subprocess.check_output(['nm',str(binary)],text=True).splitlines() if len(r.split())==3}
                config['sites'] += [dict(name=n,address=syms[n]) for n in ['account_getpwuid','account_file_user_byuid','account_fopen','spawn']]
                r=subprocess.run(['gdb','-q','-nx','-batch','-p',str(p.pid),'-x',str(Path(__file__).resolve().parents[1]/'tools/observe_filesystem_identity_bootstrap.py')],env={**os.environ,'XSIM_BOOTSTRAP_CONFIG':json.dumps(config)},capture_output=True,text=True,timeout=15)
                rows=[json.loads(l) for l in (out/'events.jsonl').read_text().splitlines()]
                self.assertFalse([r for r in rows if r['kind']=='error'],r.stdout+r.stderr+str(rows))
                self.assertTrue(any(r['kind']=='account_return' for r in rows),r.stdout+r.stderr+str(rows))
                self.assertEqual(next(r['result'] for r in rows if r['kind']=='account_return' and r['api']=='account_file_user_byuid'),0)
                self.assertEqual(next(r['passwd'] for r in rows if r['kind']=='account_return' and r['api']=='account_getpwuid'),dict(name='xsim',uid=1000,gid=1000,home='/home/xsim',shell='/bin/sh'))
                self.assertTrue(any(r['kind']=='exec_sites_retired' for r in rows))
                self.assertTrue(any(r['kind']=='transition_begin' for r in rows))
                self.assertEqual(next(r for r in rows if r['kind']=='account_entry')['entry']['args']['rdi'],1000)
                child=next(r for r in rows if r['kind']=='job_child')
                self.assertNotEqual(child['identity']['pid'],p.pid)
                self.assertIn(str(binary),child['identity']['maps'])
                self.assertIn('Uid:',child['identity']['status'])
                self.assertTrue(any(fd.get('target')=='/dev/null' for r in rows if r['kind']=='account_return' and r['api']=='account_fopen' for fd in r['fds']))
                self.assertIn(str(out/'ready').encode(),bytes.fromhex(child['identity']['cmdline']))
                stops=[r for r in rows if r['kind']=='demand_stop']
                self.assertTrue(any(any(str(binary) in i.get('exe','') and b'child' in bytes.fromhex(i.get('cmdline','')) for i in r['inferiors']) for r in stops),r.stdout+r.stderr)
                self.assertTrue(any(r['kind']=='signal' and r['signal']==11 for r in rows),r.stdout+r.stderr)
                self.assertTrue(any(r['kind']=='demand_exit' and r['exit_code']==37 for r in rows),r.stdout+r.stderr)
                self.assertTrue(any(len(r['inferiors'])>1 for r in stops))
                p.communicate(timeout=5)
            finally:
                if p.poll() is None:p.kill();p.wait()
