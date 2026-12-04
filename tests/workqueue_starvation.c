#define _GNU_SOURCE
#include <assert.h>
#include <errno.h>
#include <pthread.h>
#include <semaphore.h>
#include <stdarg.h>
#include <stdio.h>
#include <stdlib.h>
#include <unistd.h>
#include <sys/syscall.h>
#include <sched.h>
#include <time.h>
#include <sys/wait.h>
#define pthread_t adapter_thread_t
#define pthread_create adapter_create
#define pthread_detach adapter_detach
#define timespec adapter_timespec
#include "workqueue.c"
#undef pthread_t
#undef pthread_create
#undef pthread_detach
#undef timespec
#undef kevent64
#undef kqueue
#undef close
#if defined(XSIM_WORKQUEUE_LOCAL_EVENT_LOCK) || defined(XSIM_WORKQUEUE_EVENT_WAIT)
#define FAIR_EVENT(p) 0
#else
#define FAIR_EVENT(p) ((p)==event_lock)
#endif
static sem_t sems[4096];
static pthread_mutex_t fair_lock=PTHREAD_MUTEX_INITIALIZER;
static pthread_cond_t fair_cond=PTHREAD_COND_INITIALIZER;
static unsigned ticket,serving;

static unsigned next_sem;
static _Atomic int created,entered,completed,release_callbacks;
uint32_t mach_task_self_;
int *__error(void){return &errno;}
int __linux_syscall(int n,long a,long b,long c,long d,long e,long f){
 if(n==140)return 20;if(n==141)return 0;
 long r=syscall(n,a,b,c,d,e,f);return r<0?-errno:r;
}
int semaphore_create(uint32_t t,uint32_t *p,int policy,int v){(void)t;(void)policy;*p=++next_sem;assert(*p<4096);return sem_init(&sems[*p],0,v);}
int semaphore_destroy(uint32_t t,uint32_t p){(void)t;return sem_destroy(&sems[p]);}
int semaphore_wait(uint32_t p){if(FAIR_EVENT(p)){pthread_mutex_lock(&fair_lock);unsigned mine=ticket++;while(mine!=serving)pthread_cond_wait(&fair_cond,&fair_lock);pthread_mutex_unlock(&fair_lock);return 0;}int r;do{r=sem_wait(&sems[p]);}while(r&&errno==EINTR);return r;}
int semaphore_signal(uint32_t p){if(FAIR_EVENT(p)){pthread_mutex_lock(&fair_lock);serving++;pthread_cond_broadcast(&fair_cond);pthread_mutex_unlock(&fair_lock);return 0;}return sem_post(&sems[p]);}
int xsim_workqueue_pthread_create(void *p,void *(*fn)(void *),void *arg){atomic_fetch_add(&created,1);return pthread_create(p,0,fn,arg);}
int adapter_detach(adapter_thread_t t){return pthread_detach((pthread_t)t);}
void _pthread_setspecific_static(unsigned long k,const void *p){(void)k;(void)p;}
unsigned _pthread_qos_class_decode(unsigned long p,int *r,unsigned long *f){*r=0;*f=p&0xfc000000;return 0x15;}
void _simple_dprintf(int fd,const char *f,...){(void)fd;(void)f;}
int xsim_kqueue_impl(void){return 7;}
int xsim_kevent64_impl(int a,const struct event64*b,int c,struct event64*d,int e,unsigned f,const struct adapter_timespec*g){(void)a;(void)b;(void)c;(void)d;(void)e;(void)f;(void)g;if(!c){usleep(1000);}return 0;}
int kevent64(int a,const struct event64*b,int c,struct event64*d,int e,unsigned f,const struct adapter_timespec*g){return xsim_kevent64_impl(a,b,c,d,e,f,g);}
int xsim_kqueue_close(int fd){(void)fd;return 0;}
void xsim_kqueue_closed_fd(int fd){(void)fd;}
int xsim_kqueue_owns_fd(int fd){(void)fd;return 0;}
static void callback(unsigned long p){(void)p;atomic_fetch_add(&entered,1);while(!atomic_load(&release_callbacks))usleep(100);atomic_fetch_add(&completed,1);}
static void await(_Atomic int *v,int n){for(int i=0;i<50000&&atomic_load(v)<n;i++)usleep(100);assert(atomic_load(v)>=n);}
static void *submit(void *unused){(void)unused;for(int i=0;i<100;i++)assert(!xsim_pthread_workqueue_addthreads(1,0x80000000));return 0;}

static double now(void){struct timespec t;clock_gettime(CLOCK_MONOTONIC,&t);return t.tv_sec+t.tv_nsec*1e-9;}
static void events(void **list,int *count){(void)list;*count=0;}
int main(void){
 alarm(15);
 struct xsim_workqueue_config config={.version=2,.worker_callback=callback,.kevent_callback=events};
 assert(!xsim_pthread_workqueue_setup(&config,sizeof config));usleep(20000);
 double start=now();xsim_workqueue_closed_fd(123);double closed=now()-start;
 struct xsim_kevent_qos change={.ident=124,.filter=-1,.flags=1};
 start=now();assert(xsim_sys_kevent_qos(-1,&change,1,0,0,0,0,WORKQ|IMMEDIATE)==0);
 printf("close_ms=%.3f registration_ms=%.3f\n",closed*1000,(now()-start)*1000);fflush(stdout);return 0;
}
