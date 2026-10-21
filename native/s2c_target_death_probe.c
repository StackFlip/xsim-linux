/* A server-to-client (S2C) call whose target process dies while the server waits.
 *
 * mach_vm_allocate on another task makes darlingserver run an S2C mmap on one of
 * that task's threads (duct-tape mach_vm_allocate_kernel -> task_allocate_pages ->
 * Thread::_s2cPerform). The child here is stopped (SIGSTOP), so it cannot take the
 * S2C signal, as a thread held in a tracer stop cannot. A helper thread then kills
 * the child. Task death destroys the child's semaphores (XNU semaphore_destroy_all,
 * osfmk/kern/sync_sema.c:316-327), which ends the server's wait.
 *
 * The probe reports the allocate result and then checks that the server still
 * answers. It does not decide what the allocate result should be beyond "not
 * success": the child's map is gone.
 *
 * Exit codes: 0 allocate refused and server alive; 3 allocate succeeded on a dead
 * child; 70 server no longer answers; other values are setup failures.
 */
#include <stdint.h>
#include <stddef.h>
extern uint32_t mach_task_self_;
extern int task_for_pid(uint32_t,int,uint32_t *);
extern int mach_vm_allocate(uint32_t,uint64_t *,uint64_t,int),mach_vm_deallocate(uint32_t,uint64_t,uint64_t);
extern int mach_port_allocate(uint32_t,int,uint32_t *),mach_port_destroy(uint32_t,uint32_t),mach_port_deallocate(uint32_t,uint32_t);
extern int printf(const char *,...),fflush(void *),fork(void),waitpid(int,int *,int),getpid(void),kill(int,int);
extern int pipe(int *),close(int),usleep(unsigned);
extern long read(int,void *,size_t),write(int,const void *,size_t);
extern int pthread_create(void *,const void *,void *(*)(void *),void *),pthread_join(uintptr_t,void **);
extern int gettimeofday(void *,void *);
extern void _exit(int);
enum { PAGE=4096,ANYWHERE=1,RIGHT_RECEIVE=1,MAC_SIGKILL=9,MAC_SIGSTOP=17,MAC_WUNTRACED=2 };
static int child_pid;
static unsigned kill_delay_us=1000000;
static double now(void)
{
    struct { long sec; int usec; } tv={0,0};
    gettimeofday(&tv,0);return (double)tv.sec+tv.usec/1e6;
}
static void *killer(void *unused)
{
    (void)unused;usleep(kill_delay_us);
    int result=kill(child_pid,MAC_SIGKILL);
    printf("killer sigkill=%d at=%.3f\n",result,now());fflush(0);return 0;
}
static int server_answers(void)
{
    uint32_t port=0;int result=mach_port_allocate(mach_task_self_,RIGHT_RECEIVE,&port);
    if(!result)result=mach_port_destroy(mach_task_self_,port);
    return result;
}
int main(void)
{
    int ready[2],hold[2];
    if(pipe(ready)||pipe(hold))return 10;
    child_pid=fork();
    if(child_pid<0)return 11;
    if(!child_pid){
        char byte=1;close(ready[0]);close(hold[1]);
        write(ready[1],&byte,1);
        /* A plain Linux read: the child has no server call in progress. */
        for(;;)read(hold[0],&byte,1);
    }
    close(ready[1]);close(hold[0]);
    char byte=0;if(read(ready[0],&byte,1)!=1)return 12;
    uint32_t task=0;int tfp=task_for_pid(mach_task_self_,child_pid,&task);
    printf("parent=%d child=%d task_for_pid=%d task=%u\n",getpid(),child_pid,tfp,task);fflush(0);
    if(tfp)return 13;

    /* Control: the running child answers the same S2C mmap. */
    uint64_t live=0;int live_result=mach_vm_allocate(task,&live,PAGE,ANYWHERE);
    int live_free=live_result?-1:mach_vm_deallocate(task,live,PAGE);
    printf("live_child allocate=%d address=%#llx deallocate=%d\n",live_result,(unsigned long long)live,live_free);fflush(0);
    if(live_result||live_free)return 14;

    int status=0,stopped=kill(child_pid,MAC_SIGSTOP),waited=waitpid(child_pid,&status,MAC_WUNTRACED);
    printf("stop sigstop=%d waitpid=%d status=%#x stopped=%d\n",stopped,waited,status,(status&0xff)==0x7f);fflush(0);
    if(stopped||waited!=child_pid||(status&0xff)!=0x7f)return 15;

    uintptr_t thread=0;if(pthread_create(&thread,0,killer,0))return 16;
    double start=now();
    uint64_t dead=0;int dead_result=mach_vm_allocate(task,&dead,PAGE,ANYWHERE);
    double done=now();
    printf("dying_child allocate=%d address=%#llx started=%.3f returned=%.3f elapsed=%.3f\n",dead_result,(unsigned long long)dead,start,done,done-start);fflush(0);
    pthread_join(thread,0);
    status=0;waited=waitpid(child_pid,&status,0);
    printf("child_reaped waitpid=%d status=%#x signal=%d\n",waited,status,status&0x7f);fflush(0);
    mach_port_deallocate(mach_task_self_,task);

    /* The server must still serve this process and a new one. */
    int answer=server_answers();
    int second=fork();
    if(!second)_exit(server_answers()?71:0);
    status=-1;if(second>0)waitpid(second,&status,0);
    printf("server_after self_port=%d new_child=%d new_child_status=%#x\n",answer,second,status);fflush(0);
    if(answer||second<0||status!=0)return 70;
    return dead_result?0:3;
}
