from pathlib import Path
import subprocess
import tempfile
import unittest
ROOT=Path(__file__).resolve().parents[1]
class LocalMutexTests(unittest.TestCase):
 def test_oversubscription_signal_and_fork_barrier(self):
  source=r'''
#define _GNU_SOURCE
#include <unistd.h>
#include <sys/syscall.h>
#include <errno.h>
#include <pthread.h>
#include <signal.h>
#include <sys/wait.h>
#include <sched.h>
#include <assert.h>
#include "local_mutex.h"
_Atomic int waits;
int __linux_syscall(int n,long a,long b,long c,long d,long e,long f){if(n==202 && b==128)atomic_fetch_add(&waits,1);long r=syscall(n,a,b,c,d,e,f);return r<0?-errno:r;}
xsim_local_mutex lock=XSIM_LOCAL_MUTEX_INIT;_Atomic int holding;long total;volatile sig_atomic_t seen;
void handler(int sig){seen++;}
void *worker(void *p){for(int i=0;i<20000;i++){xsim_local_lock(&lock);total++;xsim_local_unlock(&lock);}return p;}
void prepare(void){xsim_local_lock(&lock);}void parent(void){xsim_local_unlock(&lock);}void child(void){xsim_local_reset(&lock);}
void *held(void *p){xsim_local_lock(&lock);atomic_store(&holding,1);usleep(100000);xsim_local_unlock(&lock);return p;}
int main(){
 cpu_set_t all,two;sched_getaffinity(0,sizeof all,&all);CPU_ZERO(&two);
 for(int i=0,n=0;i<CPU_SETSIZE&&n<2;i++)if(CPU_ISSET(i,&all)){CPU_SET(i,&two);n++;}assert(!sched_setaffinity(0,sizeof two,&two));
 struct sigaction sa={.sa_handler=handler};sigaction(SIGUSR1,&sa,0);
 pthread_t ts[12];for(int i=0;i<12;i++)assert(!pthread_create(&ts[i],0,worker,0));
 for(int i=0;i<12;i++)pthread_kill(ts[i],SIGUSR1);
 for(int i=0;i<12;i++)pthread_join(ts[i],0);assert(total==240000);assert(seen);
 pthread_atfork(prepare,parent,child);pthread_t h;pthread_create(&h,0,held,0);while(!atomic_load(&holding))sched_yield();
 pid_t pid=fork();assert(pid>=0);if(!pid){alarm(2);xsim_local_lock(&lock);xsim_local_unlock(&lock);_exit(0);}
 int status;waitpid(pid,&status,0);assert(WIFEXITED(status)&&WEXITSTATUS(status)==0);pthread_join(h,0);assert(atomic_load(&waits)>0);
}
'''
  with tempfile.TemporaryDirectory() as tmp:
   p=Path(tmp);(p/'a.c').write_text(source)
   subprocess.run(['cc','-std=c11','-O2','-pthread','-I',str(ROOT/'native'),str(p/'a.c'),'-o',str(p/'a')],check=True,capture_output=True)
   subprocess.run([str(p/'a')],check=True,timeout=20)
