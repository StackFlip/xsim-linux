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
#include <sys/eventfd.h>
#include <sys/epoll.h>
#include <sys/timerfd.h>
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
static _Atomic unsigned wake_posts;
int __linux_syscall(int n,long a,long b,long c,long d,long e,long f){
 if(n==1 && a==event_wait.wake)atomic_fetch_add(&wake_posts,1);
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
static int queue_fd;
static int fds[128],armed[128];
static unsigned modes[128];
static _Atomic int delivered_count;
static _Atomic int drop_batch;
int xsim_kqueue_impl(void){queue_fd=epoll_create1(EPOLL_CLOEXEC);return queue_fd;}
static void arm(int i) {
 struct epoll_event e={.events=EPOLLIN,.data.u32=i};
 assert(!epoll_ctl(queue_fd,armed[i]?EPOLL_CTL_MOD:EPOLL_CTL_ADD,fds[i],&e));armed[i]=1;
}
int xsim_kevent64_impl(int a,const struct event64*b,int c,struct event64*d,int cap,unsigned f,const struct adapter_timespec*g){
 (void)a;(void)f;(void)g;
 for(int j=0;j<c;j++) {
  int i=b[j].ident;assert(i>=0&&i<128);
  if(b[j].flags&2){if(armed[i])assert(!epoll_ctl(queue_fd,EPOLL_CTL_DEL,fds[i],0));armed[i]=0;continue;}
  if(b[j].flags&8){if(armed[i])assert(!epoll_ctl(queue_fd,EPOLL_CTL_DEL,fds[i],0));armed[i]=0;continue;}
  modes[i]=b[j].flags;
  if(!fds[i])fds[i]=eventfd(0,EFD_NONBLOCK|EFD_CLOEXEC);
  arm(i);
  if(b[j].fflags){uint64_t one=1;assert(write(fds[i],&one,8)==8);}
 }
 if(c)return 0;
 struct epoll_event e[32];int n=epoll_wait(queue_fd,e,cap,0),out=0;assert(n>=0);
 int drop=atomic_exchange(&drop_batch,0);
 for(int j=0;j<n;j++) {
  int i=e[j].data.u32;uint64_t v;assert(read(fds[i],&v,8)==8);
  if(modes[i]&0x100){assert(!epoll_ctl(queue_fd,EPOLL_CTL_DEL,fds[i],0));armed[i]=0;}
  if(!drop)d[out++]=(struct event64){.ident=i,.filter=-10,.flags=modes[i]};
 }
 return out;
}
int kevent64(int a,const struct event64*b,int c,struct event64*d,int e,unsigned f,const struct adapter_timespec*g){return xsim_kevent64_impl(a,b,c,d,e,f,g);}
int xsim_kqueue_close(int fd){(void)fd;return 0;}
void xsim_kqueue_closed_fd(int fd){if(fd>=0&&fd<128&&fds[fd]){if(armed[fd])assert(!epoll_ctl(queue_fd,EPOLL_CTL_DEL,fds[fd],0));armed[fd]=0;close(fds[fd]);fds[fd]=0;}}
int xsim_kqueue_owns_fd(int fd){(void)fd;return 0;}
static void callback(unsigned long p){(void)p;atomic_fetch_add(&entered,1);while(!atomic_load(&release_callbacks))usleep(100);atomic_fetch_add(&completed,1);}
static void await(_Atomic int *v,int n){for(int i=0;i<50000&&atomic_load(v)<n;i++)usleep(100);assert(atomic_load(v)>=n);}
static void *submit(void *unused){(void)unused;for(int i=0;i<100;i++)assert(!xsim_pthread_workqueue_addthreads(1,0x80000000));return 0;}

static double now(void){struct timespec t;clock_gettime(CLOCK_MONOTONIC,&t);return t.tv_sec+t.tv_nsec*1e-9;}
static void events(void **list,int *count){(void)list;atomic_fetch_add(&delivered_count,*count);*count=0;}
static void *register_many(void *arg){(void)arg;for(int i=0;i<100;i++){struct xsim_kevent_qos c={.ident=124,.filter=-1,.flags=1};assert(!xsim_sys_kevent_qos(-1,&c,1,0,0,0,0,WORKQ|IMMEDIATE));xsim_workqueue_closed_fd(125);}return 0;}

static void change(int i,unsigned flags,unsigned trigger) {
 struct xsim_kevent_qos c={.ident=i,.filter=-10,.flags=flags,.fflags=trigger};
 assert(!xsim_sys_kevent_qos(-1,&c,1,0,0,0,0,WORKQ|IMMEDIATE));
}
static void *random_producer(void *arg) {
 unsigned seed=12345+(unsigned)(uintptr_t)arg;int base=40+4*(int)(uintptr_t)arg;
 for(int j=0;j<4000;j++) {
  int i=base+rand_r(&seed)%4;unsigned op=rand_r(&seed)%7;
  if(op==0)xsim_workqueue_closed_fd(i);
  else if(op==1)change(i,2,0);
  else if(op==2)change(i,8,0);
  else change(i,1|((op==3)?0x100:0x20),1);
  if(!(j%31))usleep(rand_r(&seed)%300);
 }
 return 0;
}
int main(void){
 alarm(30);struct xsim_workqueue_config config={.version=2,.worker_callback=callback,.kevent_callback=events};
 assert(!xsim_pthread_workqueue_setup(&config,sizeof config));
 /* Force one completely filtered batch with another batch already ready.
  * Hold the adapter lock so the manager cannot partially collect setup. */
 event_enter();atomic_store(&drop_batch,1);
 for(int i=0;i<40;i++){fds[i]=eventfd(1,EFD_NONBLOCK|EFD_CLOEXEC);arm(i);}
 event_leave();event_wake();
 await(&delivered_count,8);assert(unannounced_work==0);
 unsigned before_posts=atomic_load(&wake_posts);
 struct xsim_kevent_qos receipt_change={.ident=120,.filter=-10,.flags=1|0x40};
 assert(xsim_sys_kevent_qos(-1,&receipt_change,1,0,0,0,0,WORKQ|IMMEDIATE)==-22);
 assert(atomic_load(&wake_posts)>before_posts);
 pthread_t t[8];for(int i=0;i<8;i++)assert(!pthread_create(&t[i],0,random_producer,(void*)(uintptr_t)i));
 for(int i=0;i<8;i++)pthread_join(t[i],0);
 usleep(1200000);assert(unannounced_work==0);
 /* Timer readiness originates in the kernel, without local post. */
 event_enter();fds[100]=timerfd_create(CLOCK_MONOTONIC,TFD_NONBLOCK|TFD_CLOEXEC);arm(100);
 struct itimerspec it={.it_value={0,1000000}};assert(!timerfd_settime(fds[100],0,&it,0));event_leave();
 int before=atomic_load(&delivered_count);await(&delivered_count,before+1);assert(unannounced_work==0);
 printf("seed=12345 randomized_operations=32000 filtered_batch=32 timer=1 deliveries=%d unannounced=%lu\n",atomic_load(&delivered_count),unannounced_work);
 return 0;
}
