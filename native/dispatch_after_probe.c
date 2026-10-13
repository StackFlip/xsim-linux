/* The display host's public delayed serial-queue route, with main-thread
 * waiting and dispatch_main variants. Observe actual calls before failure. */
#include <stdint.h>
extern void *dispatch_queue_create(const char *,const void *),*dispatch_semaphore_create(long);
extern uint64_t dispatch_time(uint64_t,int64_t);
extern void dispatch_after(uint64_t,void *,void (^)(void));
extern void dispatch_async(void *,void (^)(void));
extern long dispatch_semaphore_signal(void *),dispatch_semaphore_wait(void *,uint64_t);
extern void dispatch_main(void) __attribute__((noreturn));
extern void dispatch_release(void *);
extern uint32_t mach_task_self_;
extern int task_get_special_port(uint32_t,int,uint32_t *),task_info(uint32_t,int,void *,uint32_t *),mach_port_deallocate(uint32_t,uint32_t);
extern int getpid(void),printf(const char *,...),fflush(void *),strcmp(const char *,const char *),fcntl(int,int,...);
extern int pthread_threadid_np(void *,uint64_t *);
extern void *dlsym(void *,const char *);
extern void exit(int) __attribute__((noreturn));
static void *completed;
static int main_mode,callback_error;
static void observe(const char *stage)
{
    uint64_t tid=0;int thread_result=pthread_threadid_np(0,&tid);
    int (*socket)(void)=dlsym((void *)(intptr_t)-2,"mach_driver_get_fd");
    int fd=socket?socket():-1;int flags=fd>=0?fcntl(fd,1):-1;
    printf("delayed_stage=%s actual_pid=%d actual_tid=%llu thread_result=%d socket_getter_resolved=%d rpc_fd=%d fd_flags=%d\n",
        stage,getpid(),(unsigned long long)tid,thread_result,!!socket,fd,flags);fflush(0);
}
static int actual_calls(const char *stage)
{
    observe(stage);
    uint32_t context=0,count=8,token[8]={0};
    int special=task_get_special_port(mach_task_self_,4,&context);
    printf("delayed_stage=%s actual_task_special_result=%d context=%u\n",stage,special,context);fflush(0);
    int info=task_info(mach_task_self_,15,token,&count);
    printf("delayed_stage=%s actual_task_audit_result=%d count=%u token=%u,%u,%u,%u,%u,%u,%u,%u\n",
        stage,info,count,token[0],token[1],token[2],token[3],token[4],token[5],token[6],token[7]);fflush(0);
    int cleanup=context?mach_port_deallocate(mach_task_self_,context):0;
    return special||info||count!=8||cleanup;
}
static void delayed(void)
{
    printf("delayed_callback_entered=1\n");fflush(0);
    callback_error=actual_calls("callback");
    printf("delayed_callback_completed=1 error=%d\n",callback_error);fflush(0);
    if(main_mode)exit(callback_error?3:0);
    dispatch_semaphore_signal(completed);
}
int main(int argc,char **argv)
{
    if(argc!=2||(!strcmp(argv[1],"main")?!(main_mode=1):strcmp(argv[1],"wait")))return 2;
    printf("public_dispatch_after_probe mode=%s delay_ns=25000000000\n",argv[1]);fflush(0);
    if(actual_calls("before"))return 3;
    void *queue=dispatch_queue_create("org.xsim.IOSurface.Remote",0);
    completed=dispatch_semaphore_create(0);if(!queue||!completed)return 4;
    dispatch_async(queue,^{
        printf("immediate_callback_entered=1\n");fflush(0);
        callback_error=actual_calls("immediate-callback");
        printf("immediate_callback_completed=1 error=%d\n",callback_error);fflush(0);
        dispatch_semaphore_signal(completed);
    });
    long immediate=dispatch_semaphore_wait(completed,dispatch_time(0,3000000000LL));
    printf("immediate_public_wait=%ld callback_error=%d\n",immediate,callback_error);fflush(0);
    if(immediate||callback_error)return 7;
    dispatch_after(dispatch_time(0,25000000000LL),queue,^{delayed();});
    printf("delayed_callback_scheduled=1\n");fflush(0);
    if(main_mode)dispatch_main();
    long waited=dispatch_semaphore_wait(completed,dispatch_time(0,35000000000LL));
    printf("delayed_public_wait=%ld callback_error=%d\n",waited,callback_error);fflush(0);
    if(waited||callback_error)return 5;
    int result=actual_calls("parent-continued");
    dispatch_release(completed);dispatch_release(queue);
    return result?6:0;
}
