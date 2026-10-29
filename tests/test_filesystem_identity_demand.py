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
    def test_selected_trampoline_uses_actual_argv(self):
        from tools.observe_filesystem_identity_demand import selected_trampoline
        self.assertTrue(selected_trampoline(b'launchd_sim_trampoline_tank\0\0'))
        self.assertFalse(selected_trampoline(b'launchd_sim\0'))
        self.assertFalse(selected_trampoline(b'trampoline-tank\0'))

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
#include <sys/mman.h>
#include <fcntl.h>
void *region;
struct pw {char *name,*passwd;uint32_t uid,gid;long change;char *class,*gecos,*home,*shell;long expire;int fields;};
struct pw account={"xsim","*",1000,1000,0,"","Darling User","/home/xsim","/bin/sh",0,0};
__attribute__((noinline)) void spawn(void *pid,char *path){if(munmap(region,4096))_exit(91);execl(path,path,"child",NULL);}
__attribute__((noinline)) void job_child(void *job){}
__attribute__((noinline)) void* account_file_user_byuid(long module,long uid){return 0;}
__attribute__((noinline)) FILE* account_fopen(char *path,char *mode){return fopen(path,mode);}
__attribute__((noinline)) void* account_getpwuid(long uid){FILE*f=account_fopen("/dev/null","r");fclose(f);account_file_user_byuid(1,uid);return &account;}
void h(int s){if(s==SIGTRAP)write(1,"trap\n",5);else write(1,"rt\n",3);}
int main(int c,char**v){if(c==2){signal(SIGRTMIN+1,h);signal(SIGTRAP,h);raise(SIGRTMIN+1);__asm__ volatile("int3");*(volatile int*)0=1;}
int fd=open(v[3],O_RDONLY);region=mmap((void*)0x500000000000,4096,PROT_READ|PROT_EXEC,MAP_PRIVATE|MAP_FIXED_NOREPLACE,fd,0);if(region==MAP_FAILED)return 90;close(fd);
prctl(PR_SET_PTRACER,PR_SET_PTRACER_ANY,0,0,0);FILE*f=fopen(v[1],"w");fclose(f);while(access(v[2],F_OK))usleep(1000);
if(!fork()){prctl(PR_SET_PTRACER,PR_SET_PTRACER_ANY,0,0,0);char job[640]={0};strcpy(job+574,"com.apple.launchd.peruser.1000");job_child(job);account_getpwuid(1000);int nullfd=open("/dev/null",O_RDONLY);char byte;read(nullfd,&byte,1);close(nullfd);char target[4096];snprintf(target,sizeof(target),"%s-child",v[0]);spawn(0,target);_exit(9);}int s;if(wait(&s)<0)return 92;if(!WIFSIGNALED(s)||WTERMSIG(s)!=SIGSEGV)return 93;((void(*)(void))region)();pid_t second=fork();if(second<0)return 94;if(!second)_exit(37);if(waitpid(second,&s,0)!=second)return 95;if(!WIFEXITED(s)||WEXITSTATUS(s)!=37)return 96;return 0;}
''')
            subprocess.run(['gcc','-g','-no-pie',str(src),'-o',str(binary)],check=True,capture_output=True)
            subprocess.run(['gcc','-g','-fPIE','-pie',str(src),'-o',str(binary)+'-child'],check=True,capture_output=True)
            region=out/'parent-code';region.write_bytes(b'\xc3'+b'\x90'*4095)
            p=subprocess.Popen([str(binary),str(out/'ready'),str(out/'go'),str(region)],stdout=subprocess.PIPE,stderr=subprocess.PIPE)
            try:
                deadline=time.monotonic()+5
                while not (out/'ready').exists() and time.monotonic()<deadline:time.sleep(.01)
                raw=Path('/proc',str(p.pid),'stat').read_text()
                config=dict(pid=p.pid,starttime=raw[raw.rindex(')')+2:].split()[19],directory=d,seconds=8,fixture_go=str(out/'go'),images={str(binary):dict(sha256=hashlib.sha256(binary.read_bytes()).hexdigest(),aliases=[str(binary)])},sites=[dict(name='job_child',address=int(next(l.split()[0] for l in subprocess.check_output(['nm',str(binary)],text=True).splitlines() if l.endswith(' job_child')),16))],demand=True,child_syscalls=['read'])
                syms={r.split()[2]:int(r.split()[0],16) for r in subprocess.check_output(['nm',str(binary)],text=True).splitlines() if len(r.split())==3}
                config['images'][str(region)]=dict(sha256=hashlib.sha256(region.read_bytes()).hexdigest(),aliases=[str(region)])
                config['sites'].append(dict(name='fixture_parent',address=0x500000000000))
                config['sites'] += [dict(name=n,address=syms[n]) for n in ['account_getpwuid','account_file_user_byuid','account_fopen','spawn']]
                r=subprocess.run(['gdb','-q','-nx','-batch','-p',str(p.pid),'-x',str(Path(__file__).resolve().parents[1]/'tools/observe_filesystem_identity_bootstrap.py')],env={**os.environ,'XSIM_BOOTSTRAP_CONFIG':json.dumps(config)},capture_output=True,text=True,timeout=15)
                parent_rows=[json.loads(l) for l in (out/'events.jsonl').read_text().splitlines()]
                children=list(out.glob('exec-child-*/events.jsonl'))
                rows=parent_rows+[json.loads(l) for childlog in children for l in childlog.read_text().splitlines()]
                self.assertEqual(len(children),1,r.stdout+r.stderr+str(rows))
                self.assertTrue(any(row['kind']=='fixture_parent' and row['pid']==p.pid for row in parent_rows),r.stdout+r.stderr+str(rows))
                self.assertTrue(any(row['kind']=='exec_child_handoff' for row in parent_rows))
                child_rows=[json.loads(l) for l in children[0].read_text().splitlines()]
                self.assertTrue(any(row['kind']=='demand_stop' and row['registers']['orig_rax']==11 and row['details'].get('reason')=='syscall-return' for row in child_rows),str(child_rows))
                self.assertFalse(any(row['kind']=='fixture_parent' for row in child_rows),str(child_rows))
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
                reads=[r for r in stops if r['registers']['orig_rax']==0]
                self.assertTrue(any(r['details'].get('reason')=='syscall-entry' for r in reads),str([r for r in rows if r['kind']=='child_syscall_scope']))
                self.assertTrue(any(r['details'].get('reason')=='syscall-return' and r['registers']['rax']==0 for r in reads))
                self.assertTrue(all(r['thread'][0]!=p.pid for r in reads))
                self.assertTrue(any(any(str(binary) in i.get('exe','') and b'child' in bytes.fromhex(i.get('cmdline','')) for i in r['inferiors']) for r in stops),r.stdout+r.stderr)
                self.assertTrue(any(r['kind']=='signal' and r['signal']==11 for r in rows),r.stdout+r.stderr)
                self.assertTrue(any(r['kind']=='demand_exit' and r['exit_code']==37 for r in rows),r.stdout+r.stderr)
                self.assertTrue(all(len(r['inferiors'])==1 for r in child_rows if r['kind']=='demand_stop'))
                stdout,stderr=p.communicate(timeout=5)
                self.assertEqual(p.returncode,0,(stdout,stderr,r.stdout,r.stderr))
                self.assertEqual(r.returncode,0,r.stdout+r.stderr)
                for code in (37,0):
                    entry=next(row for row in parent_rows if row['kind']=='demand_stop' and row['details'].get('reason')=='syscall-entry' and row['registers']['orig_rax']==231 and row['registers']['rdi']==code)
                    ident=entry['identity'];number=entry['inferior']
                    self.assertEqual(ident['pid']==p.pid,code==0)
                    retired=next(row for row in parent_rows if row['kind']=='exec_sites_retired' and row['reason']=='terminal-exit-group' and row['inferior']==number)
                    self.assertEqual((retired['owner_pid'],retired['owner_birth']),(ident['pid'],ident['birth']))
                    self.assertTrue(retired['sites'])
                    self.assertTrue(any(site['kind']=='fixture_parent' for site in retired['sites']))
                    self.assertTrue(all(loc['thread_groups']==[number] for site in retired['sites'] for loc in site['locations']))
                    terminal=next(row for row in parent_rows if row['kind']=='demand_exit' and row['inferior']==number and row['exit_code']==code)
                    self.assertEqual((terminal['identity']['pid'],terminal['identity']['birth']),(ident['pid'],ident['birth']))
                    self.assertLess(parent_rows.index(entry),parent_rows.index(retired))
                    self.assertLess(parent_rows.index(retired),parent_rows.index(terminal))
                handoff=next(row for row in parent_rows if row['kind']=='exec_child_handoff')['identity']
                fault=next(row for row in child_rows if row['kind']=='signal' and row['signal']==11)
                self.assertEqual((fault['thread'][0],fault['process_birth']),(handoff['pid'],handoff['birth']))
                self.assertIn(b'rt\n',stdout)
                self.assertIn(b'trap\n',stdout)
            finally:
                if p.poll() is None:p.kill();p.wait()

    def test_receiving_process_recvmsg_signals_trap_fault(self):
        with tempfile.TemporaryDirectory(dir='/mnt/DATA/xsim-linux-cache') as directory:
            out=Path(directory);source=out/'receive.c';binary=out/'receive'
            source.write_text(r'''
#include <sys/prctl.h>
#include <sys/socket.h>
#include <unistd.h>
#include <signal.h>
#include <stdio.h>
void h(int s){write(1,s==SIGTRAP?"trap\n":"rt\n",s==SIGTRAP?5:3);}
int main(int c,char**v){prctl(PR_SET_PTRACER,PR_SET_PTRACER_ANY,0,0,0);FILE*f=fopen(v[1],"w");fclose(f);while(access(v[2],F_OK))usleep(1000);int fd[2];socketpair(AF_UNIX,SOCK_DGRAM,0,fd);write(fd[0],"actual",6);char buf[16]={0};struct iovec i={buf,16};struct msghdr m={.msg_iov=&i,.msg_iovlen=1};if(recvmsg(fd[1],&m,0)!=6)return 90;signal(SIGRTMIN+1,h);signal(SIGTRAP,h);raise(SIGRTMIN+1);__asm__ volatile("int3");*(volatile int*)0=1;}
''')
            subprocess.run(['gcc','-g',str(source),'-o',str(binary)],check=True,capture_output=True)
            p=subprocess.Popen([str(binary),str(out/'ready'),str(out/'go')],stdout=subprocess.PIPE,stderr=subprocess.PIPE)
            try:
                deadline=time.monotonic()+5
                while not (out/'ready').exists() and time.monotonic()<deadline:time.sleep(.01)
                raw=Path('/proc',str(p.pid),'stat').read_text()
                config=dict(directory=directory,starttime=raw[raw.rindex(')')+2:].split()[19],sha256=hashlib.sha256(binary.read_bytes()).hexdigest(),seconds=5,own_syscalls=['recvmsg','sendmsg'],fixture_go=str(out/'go'))
                result=subprocess.run(['gdb','-q','-nx','-batch','-p',str(p.pid),'-x',str(Path(__file__).resolve().parents[1]/'tools/observe_filesystem_identity_demand.py')],env={**os.environ,'XSIM_RECEIVE_CONFIG':json.dumps(config)},capture_output=True,text=True,timeout=12)
                rows=[json.loads(l) for l in (out/'events.jsonl').read_text().splitlines()]
                self.assertFalse([r for r in rows if r['kind']=='error'],result.stdout+result.stderr+str(rows))
                self.assertTrue(any(r['kind']=='receive_attach' and r['backtrace'] for r in rows))
                self.assertTrue(any(r['kind']=='demand_callback_cost' and r['seconds']>=0 for r in rows))
                ident=next(r for r in rows if r['kind']=='receive_identity')
                self.assertEqual(ident['identity']['pid'],p.pid)
                self.assertEqual(ident['identity']['birth'],config['starttime'])
                self.assertEqual(ident['pid_namespace'],os.readlink('/proc/self/ns/pid'))
                calls=[r for r in rows if r['kind']=='demand_stop' and r['registers']['orig_rax']==47]
                self.assertTrue(any(r['details']['reason']=='syscall-entry' for r in calls),str(rows))
                returned=next(r for r in calls if r['details']['reason']=='syscall-return')
                self.assertEqual(returned['registers']['rax'],6)
                self.assertTrue(returned['socket']['target'].startswith('socket:['))
                self.assertEqual(bytes.fromhex(returned['socket']['iovecs'][0]['bytes'])[:6],b'actual')
                self.assertTrue(any(r['kind']=='signal' and r['signal']==11 for r in rows))
                stdout,stderr=p.communicate(timeout=5)
                self.assertIn(b'rt\n',stdout);self.assertIn(b'trap\n',stdout)
            finally:
                if p.poll() is None:p.kill();p.wait()
