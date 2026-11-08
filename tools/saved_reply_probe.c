/* Darwin semaphore wait interrupted by a signal handler making real RPCs. */
typedef unsigned port_t;
typedef unsigned long pthread_t;
extern port_t mach_task_self_, mach_thread_self(void);
extern int semaphore_create(port_t,port_t*,int,int),semaphore_wait(port_t),semaphore_destroy(port_t,port_t);
extern int mach_port_deallocate(port_t,port_t);
extern pthread_t pthread_self(void);
extern int pthread_create(pthread_t*,const void*,void*(*)(void*),void*),pthread_join(pthread_t,void**),pthread_kill(pthread_t,int);
extern void (*signal(int,void(*)(int)))(int);
extern int usleep(unsigned),printf(const char*,...);
static _Atomic int done;
static volatile int handled,rpc_error;
static pthread_t waiter;
static void handler(int sig) {
 (void)sig;
 port_t t=mach_thread_self();
 if(!t || mach_port_deallocate(mach_task_self_,t))rpc_error=1;
 ++handled;
}
static void* sender(void* p) {
 (void)p;
 while(!done) {usleep(200000);if(!done)pthread_kill(waiter,30);}
 return 0;
}
int main(void) {
 port_t sem;pthread_t thread;unsigned aborted=0;
 waiter=pthread_self();
 if(signal(30,handler)==(void(*)(int))-1)return 2;
 if(semaphore_create(mach_task_self_,&sem,0,0))return 3;
 if(pthread_create(&thread,0,sender,0))return 4;
 for(unsigned i=0;i<200;i++) {
  int kr=semaphore_wait(sem);
  if(kr!=14){printf("unexpected_wait=%d iteration=%u\n",kr,i);done=1;return 5;}
  ++aborted;
 }
 done=1;
 if(pthread_join(thread,0))return 6;
 if(semaphore_destroy(mach_task_self_,sem))return 7;
 printf("aborted=%u handled=%d rpc_error=%d\n",aborted,handled,rpc_error);
 return rpc_error || handled<200;
}
