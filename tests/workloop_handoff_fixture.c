#define _GNU_SOURCE
#define XSIM_WORKLOOP_LOCAL_HANDOFF
#include <assert.h>
#include <errno.h>
#include <pthread.h>
#include <signal.h>
#include <stdio.h>
#include <sys/syscall.h>
#include <sys/wait.h>
#include <unistd.h>
#include "workloop_handoff.h"
int __linux_syscall(int n,long a,long b,long c,long d,long e,long f)
{long r=syscall(n,a,b,c,d,e,f);return r<0?-errno:r;}
static xsim_handoff s;
static pthread_t waiter;
static void handler(int n){(void)n;}
static void *post(void *p){(void)p;for(int i=0;i<10000;i++)assert(!xsim_handoff_post(&s));return 0;}
static void *take(void *p){(void)p;for(int i=0;i<10000;i++)assert(!xsim_handoff_wait(&s));return 0;}
static void *interrupt(void *p){(void)p;usleep(10000);pthread_kill(waiter,SIGUSR1);usleep(10000);assert(!xsim_handoff_post(&s));return 0;}
int main(void)
{
    assert(!xsim_handoff_init(&s));assert(!xsim_handoff_post(&s));assert(!xsim_handoff_wait(&s));
    assert(xsim_handoff_timed(&s,1000000ULL<<32,1)==49);
    waiter=pthread_self();signal(SIGUSR1,handler);pthread_t t;pthread_create(&t,0,interrupt,0);assert(!xsim_handoff_wait(&s));pthread_join(t,0);
    pthread_t producers[8],consumers[8];
    for(int i=0;i<8;i++)assert(!pthread_create(consumers+i,0,take,0));
    for(int i=0;i<8;i++)assert(!pthread_create(producers+i,0,post,0));
    for(int i=0;i<8;i++){pthread_join(consumers[i],0);pthread_join(producers[i],0);}
    assert(atomic_load(&s.count)==0);assert(!xsim_handoff_post(&s));
    pid_t child=fork();assert(child>=0);if(!child){xsim_handoff_init(&s);_exit(xsim_handoff_timed(&s,1000000ULL<<32,1)!=49);}
    int status;waitpid(child,&status,0);assert(status==0);assert(!xsim_handoff_wait(&s));
    puts("posted_credit=1 timeout=1 interruption=1 producers=8 consumers=8 handoffs=80000 fork_isolation=1");
}
