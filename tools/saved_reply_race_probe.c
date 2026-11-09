/* Darwin probe: race semaphore waits against signal delivery and handler
 * RPCs to reproduce the saved-reply collision, with round-structured
 * pressure. Targets the widest windows from the r3 interleaving analysis:
 *  - a nested second signal arriving while the first handler's RPC is in
 *    flight (interrupt_enter queued behind the handler call; the handler
 *    reply becomes a stray that the client pushes back while the first
 *    interrupt frame already holds the interrupted wait's saved reply);
 *  - a semaphore_signal racing the signal (reply produced around the
 *    interrupt: stray pushed back, or saved, per which side wins);
 *  - CPU-bound sibling threads to raise scheduling delay inside the probe.
 *
 * Attempt 1 (2026-11-09, .cache/evidence/kernel-saved-reply-repro-20261109-r3/
 * attempt1) proved that an uncoordinated signal flood cannot exercise the
 * race: the separate killer thread re-interrupted the client's own
 * interrupt handling (137 sigexc captures at the instruction after the
 * receive syscall, against 8 at the syscall itself), no interrupt round
 * completed (146 interrupt_enter, 0 interrupt_exit, 0 saved-reply sends,
 * 9 semaphore_waits) and the process was torn down 1.03 s after exec.
 * The r2 probe in the same log completed every round (200/200) with one
 * fault capture per round. This rewrite therefore serializes rounds per
 * waiter behind an atomic round barrier and drops the killer thread:
 *  - the signaller never starts waiter i's next round until waiter i
 *    completed its previous wait iteration (atomic counter), so the
 *    client-side interrupt machinery is never asked to overlap rounds on
 *    the same thread;
 *  - each round still fires one of the four race patterns, including the
 *    nested second signal (0-400 us after the first) aimed at the first
 *    handler's in-flight RPC;
 *  - a round that never completes (a lost reply hangs the outer call) is
 *    reported as stalled and drops that waiter from rotation instead of
 *    flooding it; every output line is flushed and progress lines are printed so
 *    partial evidence survives an abnormal death (attempt 1 exited 0 with
 *    empty stdout because the buffered summary was never flushed).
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
extern int fflush(void*);
extern void* malloc(unsigned long);
static _Atomic int stop,handled1,handled2,rpc_error,bad;
static _Atomic unsigned waits,signaled,aborted,timeout_waits,round_cnt[8],round_target[8];
static _Atomic int stalled[8];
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
  else {printf("unexpected_wait=%d idx=%d iter=%d\n",kr,a->idx,i);fflush(0);++bad;return 0;}
  ++waits;
  round_cnt[a->idx]++; /* round barrier for this waiter */
 }
 return 0;
}
/* Exactly one semaphore_signal per round keeps every wait completable; the
 * round barrier, not pacing, prevents pile-up. Returns 0 once the waiter
 * completed this round, -1 on timeout (stalled waiter). */
static int await_round(int idx,int budget_ms) {
 for(int ms=0;ms<budget_ms;ms++) {
  if(round_cnt[idx]>=round_target[idx])return 0;
  if(stop)return 0;
  usleep(1000);
 }
 return round_cnt[idx]>=round_target[idx]?0:-1;
}
static void* signaller(void* p) {
 (void)p;
 while(!stop) {
  for(int i=0;i<nwait&&!stop;i++) {
   if(stalled[i]||bad||rpc_error)continue;
   round_target[i]=round_cnt[i]+1;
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
   if(await_round(i,250)) {
    ++timeout_waits;
    stalled[i]=1;
    printf("round_stalled idx=%d rounds=%u\n",i,(unsigned)round_cnt[i]);fflush(0);
   }
  }
 }
 return 0;
}
int main(int argc,char** argv) {
 int iters=4000,spinners=6;
 if(argc>1)iters=atoi(argv[1]);
 if(argc>2)spinners=atoi(argv[2]);
 nwait=8;
 /* Output is flushed after every line (fflush(0)): attempt 2 aborted at
  * dyld bind because the runtime's libsystem_c exports no _stdout data
  * symbol, so stdout cannot be referenced here at all; flushed lines keep
  * partial evidence alive on abnormal death. */
 if(signal(30,handler)==(void(*)(int))-1)return 2;
 if(signal(31,handler)==(void(*)(int))-1)return 3;
 sems=(port_t*)malloc(nwait*sizeof(port_t));
 waiters=(pthread_t*)malloc(nwait*sizeof(pthread_t));
 for(int i=0;i<nwait;i++)
  if(semaphore_create(mach_task_self_,&sems[i],0,0))return 4;
 static struct warg args[8];
 pthread_t sig;static pthread_t sp[16];
 for(int i=0;i<nwait;i++) {
  args[i].idx=i;args[i].iters=iters;
  if(pthread_create(&waiters[i],0,waiter,&args[i]))return 8;
 }
 if(pthread_create(&sig,0,signaller,0))return 5;
 for(int i=0;i<spinners&&i<16;i++)
  if(pthread_create(&sp[i],0,spinner,0))return 7;
 int done=0,elapsed_ms=0;
 while(elapsed_ms<300000) {
  done=0;
  for(int i=0;i<nwait;i++)
   if(round_cnt[i]>=(unsigned)iters||stalled[i]||bad||rpc_error)++done;
  if(done==nwait)break;
  if((elapsed_ms%2000)==0)
   printf("progress t=%d.%03d waits=%u signaled=%u aborted=%u handled1=%d handled2=%d done=%d/%d stalled=%d\n",
    elapsed_ms/1000,elapsed_ms%1000,waits,signaled,aborted,handled1,handled2,done,nwait,
    stalled[0]+stalled[1]+stalled[2]+stalled[3]+stalled[4]+stalled[5]+stalled[6]+stalled[7]);
  fflush(0);
  usleep(1000);
  elapsed_ms++;
 }
 stop=1;
 if(pthread_join(sig,0))return 10;
 for(int i=0;i<spinners&&i<16;i++)
  if(pthread_join(sp[i],0))return 11;
 /* Waiters are not joined on purpose: one wedged in semaphore_wait is the
  * lost-reply symptom and must not prevent the summary from printing. */
 int total_stalled=0;
 for(int i=0;i<nwait;i++)total_stalled+=stalled[i];
 printf("waits=%u signaled=%u aborted=%u handled1=%d handled2=%d rpc_error=%d bad=%d done=%d/%d stalled=%d timeout_waits=%u\n",
  waits,signaled,aborted,handled1,handled2,rpc_error,bad,done,nwait,total_stalled,timeout_waits);
 fflush(0);
 return (rpc_error||bad||total_stalled||done<nwait)?1:0;
}
