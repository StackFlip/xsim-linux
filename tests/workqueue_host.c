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
static sem_t sems[4096];
static unsigned next_sem;
static _Atomic int created,entered,completed,release_callbacks,inject_aborts,coop_callbacks;
static _Atomic unsigned long last_tsd_priority,last_cb_priority;
uint32_t mach_task_self_;
int *__error(void){return &errno;}
int __linux_syscall(int n,long a,long b,long c,long d,long e,long f){
 if(n==140)return 20;if(n==141)return 0;
 long r=syscall(n,a,b,c,d,e,f);return r<0?-errno:r;
}
int semaphore_create(uint32_t t,uint32_t *p,int policy,int v){(void)t;(void)policy;*p=++next_sem;assert(*p<4096);return sem_init(&sems[*p],0,v);}
int semaphore_destroy(uint32_t t,uint32_t p){(void)t;return sem_destroy(&sems[p]);}
int semaphore_wait(uint32_t p){
 int rem=atomic_load(&inject_aborts);
 while(rem>0){if(atomic_compare_exchange_weak(&inject_aborts,&rem,rem-1))return 14;}
 int r;do{r=sem_wait(&sems[p]);}while(r&&errno==EINTR);return r;
}
int semaphore_signal(uint32_t p){return sem_post(&sems[p]);}
int xsim_workqueue_pthread_create(void *p,void *(*fn)(void *),void *arg){atomic_fetch_add(&created,1);return pthread_create(p,0,fn,arg);}
int adapter_detach(adapter_thread_t t){return pthread_detach((pthread_t)t);}
void _pthread_setspecific_static(unsigned long k,const void *p){if(k==4)atomic_store(&last_tsd_priority,(unsigned long)p);}
unsigned _pthread_qos_class_decode(unsigned long p,int *r,unsigned long *f){*r=0;*f=p&0xfc000000;return 0x15;}
void _simple_dprintf(int fd,const char *f,...){(void)fd;(void)f;}
int xsim_kqueue_impl(void){return -1;}
int xsim_kevent64_impl(int a,const struct event64*b,int c,struct event64*d,int e,unsigned f,const struct adapter_timespec*g){(void)a;(void)b;(void)c;(void)d;(void)e;(void)f;(void)g;return -1;}
int kevent64(int a,const struct event64*b,int c,struct event64*d,int e,unsigned f,const struct adapter_timespec*g){return xsim_kevent64_impl(a,b,c,d,e,f,g);}
int xsim_kqueue_close(int fd){(void)fd;return 0;}
void xsim_kqueue_closed_fd(int fd){(void)fd;}
int xsim_kqueue_owns_fd(int fd){(void)fd;return 0;}
static void callback(unsigned long p){atomic_store(&last_cb_priority,p);if(p&0x08000000UL)atomic_fetch_add(&coop_callbacks,1);atomic_fetch_add(&entered,1);while(!atomic_load(&release_callbacks))usleep(100);atomic_fetch_add(&completed,1);}
static void await(_Atomic int *v,int n){for(int i=0;i<50000&&atomic_load(v)<n;i++)usleep(100);assert(atomic_load(v)>=n);}
static void *submit(void *unused){(void)unused;for(int i=0;i<100;i++)assert(!xsim_pthread_workqueue_addthreads(1,0x80000000));return 0;}
int main(int argc,char **argv){
 assert(argc==2);alarm(25);
 cpu_set_t all,two;sched_getaffinity(0,sizeof all,&all);CPU_ZERO(&two);
 for(int i=0,n=0;i<CPU_SETSIZE&&n<2;i++)if(CPU_ISSET(i,&all)){CPU_SET(i,&two);n++;}assert(!sched_setaffinity(0,sizeof two,&two));
 struct xsim_workqueue_config config={.version=2,.worker_callback=callback};assert(!xsim_pthread_workqueue_setup(&config,sizeof config));
 switch(argv[1][0]){
#ifdef XSIM_WORKQUEUE_LOCAL_EVENT_LOCK
 case 'f': {
  assert(!event_init());
  pid_t child=fork();assert(child>=0);
  if(!child){event_enter();event_leave();_exit(0);}
  int status;assert(waitpid(child,&status,0)==child);assert(status==0);
  event_enter();event_leave();break;
 }
#endif
 case 'b': /* Same-priority blocked callback cannot strand the next request. */
  assert(!xsim_pthread_workqueue_addthreads(1,0x80000000));await(&entered,1);
  assert(!xsim_pthread_workqueue_addthreads(1,0x80000000));await(&entered,2);assert(created==2);break;
 case 'c': /* Constrained queue waits at 64; overcommit bypasses allowance. */
  assert(!xsim_pthread_workqueue_addthreads(65,0));await(&entered,64);usleep(20000);assert(entered==64);
  assert(!xsim_pthread_workqueue_addthreads(1,0x80000000));await(&entered,65);assert(created==65);
  atomic_store(&release_callbacks,1);await(&completed,66);break;
 case 'i':
  atomic_store(&release_callbacks,1);assert(!xsim_pthread_workqueue_addthreads(1,0));await(&completed,1);
  for(int i=0;i<100;i++){lock();int idle=buckets[0].busy==0;unlock();if(idle)break;usleep(1000);}
  assert(!xsim_pthread_workqueue_addthreads(1,0));await(&completed,2);assert(created==1);break;
 case 'p':
  assert(!xsim_pthread_workqueue_addthreads(512,0x80000000));await(&entered,512);
  assert(!xsim_pthread_workqueue_addthreads(1,0x80000000));usleep(20000);assert(created==512);assert(entered==512);
  atomic_store(&release_callbacks,1);await(&completed,513);break;
 case 'w':{
  atomic_store(&release_callbacks,1);pthread_t t[12];for(int i=0;i<12;i++)assert(!pthread_create(&t[i],0,submit,0));
  for(int i=0;i<12;i++)pthread_join(t[i],0);await(&completed,1200);assert(created<=512);break;}
 case 'a': /* KERN_ABORTED (14) from signal-interrupted semaphore_wait retries cleanly. */
  atomic_store(&release_callbacks,1);atomic_store(&inject_aborts,4);
  assert(!xsim_pthread_workqueue_addthreads(2,0x80000000));await(&completed,2);
  atomic_store(&inject_aborts,3);
  assert(!xsim_pthread_workqueue_addthreads(2,0x80000000));await(&completed,4);
  assert(atomic_load(&inject_aborts)==0);break;
 case 'k': /* Cooperative workqueue requests validate flags and preserve 0x08000000. */
  assert(xsim_pthread_workqueue_addthreads(1,0x08000000UL)==45);
  assert(xsim_pthread_workqueue_add_cooperativethreads(1,0x80000000UL)==22);
  assert(xsim_pthread_workqueue_add_cooperativethreads(1,0x02000000UL)==45);
  assert(xsim_pthread_workqueue_add_cooperativethreads(-1,0x08000000UL)==22);
  atomic_store(&release_callbacks,1);
  assert(!xsim_pthread_workqueue_add_cooperativethreads(2,0x08000000UL));
  assert(!xsim_pthread_workqueue_add_cooperativethreads(1,0x0c000000UL));
  await(&completed,3);
  assert(atomic_load(&coop_callbacks)==3);
  assert((atomic_load(&last_tsd_priority)&0x08000000UL)!=0);
  for(unsigned i=1;i<=6;i++){
   assert(!xsim_pthread_workqueue_addthreads(1,0x100UL+i));
   assert(!xsim_pthread_workqueue_addthreads(1,0x80000100UL+i));
   assert(!xsim_pthread_workqueue_add_cooperativethreads(1,0x08000100UL+i));
  }
  await(&completed,21);
  assert(atomic_load(&coop_callbacks)==9);
  break;
 default:abort();
 }
 printf("PASS %s created=%d entered=%d completed=%d\n",argv[1],created,entered,completed);
 return 0;
}
