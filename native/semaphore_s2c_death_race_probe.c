/* An S2C interrupt-exchange whose client dies mid-exchange, at swept delays.
 *
 * Each round forks an idle child (no server call in progress, its thread
 * waiting for the next call). The parent then mach_vm_allocates in the child's
 * task; darlingserver runs that as an S2C mmap on the child's thread: the
 * runner signals the child, the child's sigexc handler performs the
 * interrupt-enter up and then waits on the S2C interrupt-exit semaphore
 * (server src/call.cpp S2CPerform::processCall) while the runner finishes the
 * exchange. A killer thread SIGKILLs the child after a per-round swept delay,
 * so the child dies while its microthread is parked in that duct-taped
 * semaphore wait and the runner may still hold the exchange open. Task death
 * destroys the child's semaphores under the waiters.
 *
 * The probe reports per-round allocate results and verifies the server still
 * answers afterwards. It does not decide the allocate result beyond "task
 * dead": every nonzero result is accepted; zero after the kill is suspicious
 * but only reported.
 *
 * Exit codes: 0 all rounds done and server alive; 20x setup failures per
 * round (200+round); 70 server stopped answering.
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
extern unsigned alarm(unsigned);
extern int atoi(const char *);
enum { PAGE=4096,ANYWHERE=1,RIGHT_RECEIVE=1,SIGKILL_NUMBER=9 };
static int child_pid;
static unsigned kill_delay_us;
static double now(void)
{
    struct { long sec; int usec; } tv={0,0};
    gettimeofday(&tv,0);return (double)tv.sec+tv.usec/1e6;
}
static void *killer(void *unused)
{
    (void)unused;usleep(kill_delay_us);
    int result=kill(child_pid,SIGKILL_NUMBER);
    printf("killer sigkill=%d delay_us=%u at=%.3f\n",result,kill_delay_us,now());fflush(0);return 0;
}
static int server_answers(void)
{
    uint32_t port=0;int result=mach_port_allocate(mach_task_self_,RIGHT_RECEIVE,&port);
    if(!result)result=mach_port_destroy(mach_task_self_,port);
    return result;
}
int main(int argc,char **argv)
{
    alarm(120);
    unsigned rounds=argc>1?(unsigned)atoi(argv[0+1]):32;
    unsigned step_us=argc>2?(unsigned)atoi(argv[1+1]):250;
    unsigned alloc_mb=argc>3?(unsigned)atoi(argv[2+1]):16;
    if(!rounds||!step_us||!alloc_mb)return 1;
    printf("s2c_death_race rounds=%u step_us=%u alloc_mb=%u parent=%d\n",rounds,step_us,alloc_mb,getpid());fflush(0);
    unsigned killed_mid_exchange=0,dead_allocates=0,zero_after_kill=0;
    for(unsigned round=0;round<rounds;round++) {
        int ready[2],hold[2];
        if(pipe(ready)||pipe(hold))return 200+(int)round;
        child_pid=fork();
        if(child_pid<0)return 210+(int)round;
        if(!child_pid){
            char byte=1;close(ready[0]);close(hold[1]);
            write(ready[1],&byte,1);
            /* Idle child: its thread has no server call in progress, so the
             * S2C exchange must use the interrupt path. */
            for(;;read(hold[0],&byte,1));
        }
        close(ready[1]);close(hold[0]);
        char byte=0;
        if(read(ready[0],&byte,1)!=1)return 220+(int)round;
        uint32_t task=0;
        if(task_for_pid(mach_task_self_,child_pid,&task))return 230+(int)round;

        /* Widen the exchange: one larger allocation keeps the S2C mmap busy. */
        kill_delay_us=round*step_us;
        uintptr_t thread=0;
        if(pthread_create(&thread,0,killer,0))return 240+(int)round;
        uint64_t address=0;
        double start=now();
        int result=mach_vm_allocate(task,&address,(uint64_t)alloc_mb*1024*1024,ANYWHERE);
        double done=now();
        pthread_join(thread,0);
        int status=0,waited=waitpid(child_pid,&status,0);
        int died_by_kill=(waited==child_pid&&(status&0xff)==SIGKILL_NUMBER);
        if(!result){mach_vm_deallocate(task,address,(uint64_t)alloc_mb*1024*1024);}
        if(result)dead_allocates++;
        if(died_by_kill&&!result)zero_after_kill++;
        if(died_by_kill&&done-start>0.0)killed_mid_exchange++;
        printf("round=%u delay_us=%u allocate=%d address=%#llx elapsed=%.3f reaped=%d signal=%d\n",
            round,kill_delay_us,result,(unsigned long long)address,done-start,waited,status&0xff);fflush(0);
        mach_port_deallocate(mach_task_self_,task);
        if(server_answers())return 70;
    }
    printf("s2c_death_race_done nonzero_after_kill=%u zero_after_kill=%u killed_mid_exchange=%u server_alive=1\n",
        dead_allocates,zero_after_kill,killed_mid_exchange);fflush(0);
    return 0;
}
