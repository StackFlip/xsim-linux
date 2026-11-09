/* Darwin probe: race semaphore waits against signal delivery and handler
 * RPCs to reproduce the saved-reply collision. Targets the widest windows
 * from the r3 interleaving analysis:
 *  - a nested second signal arriving while the first handler's RPC is in
 *    flight (interrupt_enter queued behind the handler call; the handler
 *    reply becomes a stray that the client pushes back while the first
 *    interrupt frame already holds the interrupted wait's saved reply);
 *  - a semaphore_signal racing the signal (reply produced around the
 *    interrupt: stray pushed back, or saved, per which side wins);
 *  - CPU-bound sibling threads to raise scheduling delay inside the probe.
 * Accepted wait results: 0 (signaled) and 14 (KERN_ABORTED, interrupted). */
typedef unsigned port_t;
typedef unsigned long pthread_t;
extern port_t mach_task_self_, mach_thread_self(void);
extern int semaphore_create(port_t,port_t*,int,int),semaphore_wait(port_t),semaphore_signal(port_t),semaphore_destroy(port_t,port_t);
extern int mach_port_deallocate(port_t,port_t);
extern pthread_t pthread_self(void);
extern int pthread_create(pthread_t*,const void*,void*(*)(void*),void*),pthread_join(pthread_t,void**),pthread_kill(pthread_t,int);
extern void (*signal(int,void(*)(int)))(int);
extern int usleep(unsigned),printf(const char*,...),atoi(const char*);
extern void* malloc(unsigned long);
static _Atomic int stop,handled1,handled2,rpc_error,bad;
static _Atomic unsigned waits,signaled,aborted;
static volatile unsigned spin;
static port_t *sems;
static pthread_t *waiters;
static int nwait;
static unsigned rng(void){static _Atomic unsigned s=0x9e3779b9u;unsigned v=s;s^=v<<13;s^=v>>17;s^=v<<5;return v;}
/* Several real RPCs per handler, like cfprefsd's handlers. */
static void handler(int sig) {
 for(int i=0;i<2;i++) {
  port_t t=mach_thread_self();
  if(!t||mach_port_deallocate(mach_task_self_,t))rpc_error=1;
 }
 if(sig==30)++handled1; else ++handled2;
}
static void* spinner(void* p) {
 (void)p;unsigned x=1;
 while(!stop)x=x*1664525u+1013904223u+spin;
 return 0;
}
struct warg {int idx,iters;};
static void* waiter(void* p) {
 struct warg* a=p;
 for(int i=0;i<a->iters;i++) {
  int kr=semaphore_wait(sems[a->idx]);
  if(kr==0)++signaled;
  else if(kr==14)++aborted;
  else {printf("unexpected_wait=%d idx=%d iter=%d\n",kr,a->idx,i);++bad;return 0;}
  ++waits;
 }
 return 0;
}
/* Exactly one semaphore_signal per waiter per round keeps every wait
 * completable; pthread_kill patterns add interrupt pressure only. */
static void* signaller(void* p) {
 (void)p;
 while(!stop) {
  for(int i=0;i<nwait&&!stop;i++) {
   unsigned r=rng()%100;
   if(r<30) { /* signal first: lands near the wait's completion */
    pthread_kill(waiters[i],30);
    if(semaphore_signal(sems[i])){++rpc_error;return 0;}
   } else if(r<60) { /* semaphore first: wake races the interrupt */
    if(semaphore_signal(sems[i])){++rpc_error;return 0;}
    pthread_kill(waiters[i],30);
   } else if(r<85) { /* nested second signal during the handler's RPCs */
    pthread_kill(waiters[i],30);
    usleep(rng()%400);
    pthread_kill(waiters[i],31);
    if(semaphore_signal(sems[i])){++rpc_error;return 0;}
   } else {
    if(semaphore_signal(sems[i])){++rpc_error;return 0;}
   }
   if((rng()%8)==0)usleep(rng()%2000);
  }
 }
 return 0;
}
/* Extra kill pressure without disturbing semaphore counts. */
static void* killer(void* p) {
 (void)p;
 while(!stop) {
  for(int i=0;i<nwait&&!stop;i++) {
   pthread_kill(waiters[i],(rng()%2)?30:31);
   usleep(rng()%300);
  }
 }
 return 0;
}
int main(int argc,char** argv) {
 int iters=4000,spinners=6;
 if(argc>1)iters=atoi(argv[1]);
 if(argc>2)spinners=atoi(argv[2]);
 nwait=8;
 if(signal(30,handler)==(void(*)(int))-1)return 2;
 if(signal(31,handler)==(void(*)(int))-1)return 3;
 sems=(port_t*)malloc(nwait*sizeof(port_t));
 waiters=(pthread_t*)malloc(nwait*sizeof(pthread_t));
 for(int i=0;i<nwait;i++)
  if(semaphore_create(mach_task_self_,&sems[i],0,0))return 4;
 static struct warg args[8];
 pthread_t sig,kill;static pthread_t sp[16];
 for(int i=0;i<nwait;i++) {
  args[i].idx=i;args[i].iters=iters;
  if(pthread_create(&waiters[i],0,waiter,&args[i]))return 8;
 }
 if(pthread_create(&sig,0,signaller,0))return 5;
 if(pthread_create(&kill,0,killer,0))return 6;
 for(int i=0;i<spinners&&i<16;i++)
  if(pthread_create(&sp[i],0,spinner,0))return 7;
 for(int i=0;i<nwait;i++)
  if(pthread_join(waiters[i],0))return 9;
 stop=1;
 if(pthread_join(sig,0)||pthread_join(kill,0))return 10;
 for(int i=0;i<spinners&&i<16;i++)
  if(pthread_join(sp[i],0))return 11;
 for(int i=0;i<nwait;i++)
  if(semaphore_destroy(mach_task_self_,sems[i]))return 12;
 printf("waits=%u signaled=%u aborted=%u handled1=%d handled2=%d rpc_error=%d bad=%d\n",
  waits,signaled,aborted,handled1,handled2,rpc_error,bad);
 return (rpc_error||bad)?1:((handled1&&handled2)?0:1);
}
