/* Invoke the existing private wait RPC without any child-arrival credit.
 * A real delivered signal must interrupt the actual server semaphore wait. */
#include <stdint.h>
#include <stddef.h>
#include <stdatomic.h>
extern long __linux_syscall(long,long,long,long,long,long,long);
extern int printf(const char *,...),fflush(void *),strcmp(const char *,const char *);
extern int pthread_create(void **,const void *,void *(*)(void *),void *),pthread_join(void *,void **);
extern int pthread_kill(void *,int),siginterrupt(int,int),usleep(unsigned),fork(void),waitpid(int,int *,int);
extern unsigned alarm(unsigned);
extern void _exit(int) __attribute__((noreturn));
extern void (*signal(int,void (*)(int)))(int);
static _Atomic int ready,done,signals;
static int result=999;
static void handler(int value) {(void)value;atomic_fetch_add(&signals,1);}
static void *waiter(void *unused) {
 (void)unused;
 /* Hash-gated by the runner; also validate the exact helper entry bytes
  * against the frozen kernel symbol table before invoking the private ABI. */
 const unsigned char expected[]={0x55,0x48,0x89,0xe5,0x48,0x83,0xec,0x10,0xe8,0x83,0x02,0xfe,0xff,0x89,0x45,0xf8};
 const unsigned char *target=(const unsigned char *)(uintptr_t)__linux_syscall+0x28970;
 for(size_t i=0;i<sizeof(expected);i++)if(target[i]!=expected[i]){result=998;atomic_store(&done,1);return 0;}
 atomic_store(&ready,1);
 result=((int (*)(void))(uintptr_t)target)();
 atomic_store(&done,1);return 0;
}
int main(int argc,char **argv) {
 int baseline=argc>1&&!strcmp(argv[1],"baseline");alarm(15);
 if(signal(30,handler)==(void (*)(int))-1||siginterrupt(30,1))return 1;
 void *thread=0;if(pthread_create(&thread,0,waiter,0))return 2;
 for(int i=0;i<1000&&!atomic_load(&ready)&&!atomic_load(&done);i++)usleep(1000);
 if(!atomic_load(&ready))return 3;
 usleep(100000);
 for(int i=0;i<20&&!atomic_load(&done);i++) {
  if(pthread_kill(thread,30))return 4;
  usleep(20000);
 }
 if(!atomic_load(&done)||pthread_join(thread,0))return 5;
 printf("actual_fork_wait result=%d expected=%d delivered_signals=%d no_child_arrival=1\n",result,baseline?0:-4,atomic_load(&signals));fflush(0);
 if(result!=(baseline?0:-4)||!atomic_load(&signals))return 6;
 int child=fork(),status=-1;if(child<0)return 7;if(!child)_exit(0);
 if(waitpid(child,&status,0)!=child||status)return 8;
 printf("actual_followup_fork child=%d status=%d\n",child,status);fflush(0);
 return 0;
}
