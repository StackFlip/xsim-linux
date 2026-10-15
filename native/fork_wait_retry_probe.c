/* The external observer withholds the real Linux fork child before any
 * userspace check-in, then delivers a real signal to the waiting parent. */
#include <stdint.h>
#include <stdatomic.h>
extern long __linux_syscall(long,long,long,long,long,long,long);
extern int printf(const char *,...),fflush(void *),usleep(unsigned),fork(void),waitpid(int,int *,int);
extern long write(int,const void *,unsigned long);
extern void _exit(int) __attribute__((noreturn));
extern unsigned alarm(unsigned);
extern void (*signal(int,void (*)(int)))(int);
static _Atomic int go,interrupted;
static void start(int n) {(void)n;atomic_store(&go,1);}
static void interrupt(int n) {(void)n;atomic_fetch_add(&interrupted,1);write(1,"actual_parent_signal_handler\n",29);}
int main(void) {
 alarm(20);
 if(signal(30,interrupt)==(void (*)(int))-1||signal(31,start)==(void (*)(int))-1)return 1;
 printf("actual_retry_ready linux_pid=%ld\n",__linux_syscall(39,0,0,0,0,0,0));fflush(0);
 while(!atomic_load(&go))usleep(1000);
 int child=fork();
 if(child<0)return 2;
 if(!child){write(1,"actual_child_after_checkin\n",26);_exit(0);}
 printf("actual_parent_after_fork child=%d signals=%d\n",child,atomic_load(&interrupted));fflush(0);
 int status=-1;if(waitpid(child,&status,0)!=child||status||!atomic_load(&interrupted))return 3;
 printf("actual_retry_reaped child=%d status=%d\n",child,status);fflush(0);return 0;
}
