/* Exercise the supplied Apple libdispatch against installed worker scheduling. */
#include <stdatomic.h>
#include <stdint.h>
extern void *dispatch_group_create(void);
extern void *dispatch_get_global_queue(long,unsigned long);
extern void dispatch_group_async_f(void *,void *,void *,void (*)(void *));
extern long dispatch_group_wait(void *,uint64_t);
extern uint64_t dispatch_time(uint64_t,int64_t);
extern void dispatch_release(void *);
extern int printf(const char *,...),fflush(void *);
extern uint32_t mach_thread_self(void),mach_task_self_;
extern int mach_port_deallocate(uint32_t,uint32_t);
static _Atomic unsigned int callbacks,failures;
static _Atomic unsigned int completed[3];
static uint32_t main_thread;
static void work(void *context)
{
    uint32_t thread=mach_thread_self();
    uintptr_t index=(uintptr_t)context;
    if(thread==main_thread || index>=3)atomic_fetch_add(&failures,1);
    else atomic_fetch_add(&completed[index],1);
    atomic_fetch_add(&callbacks,1);
    mach_port_deallocate(mach_task_self_,thread);
}
int main(void)
{
    printf("Original Apple dispatch asynchronous probe entered main\n");fflush(0);
    main_thread=mach_thread_self();void *group=dispatch_group_create();
    if(!group)return 1;
    long priorities[]={0,-2,-32768};
    for(int i=0;i<3;i++) {
        void *queue=dispatch_get_global_queue(priorities[i],0);
        if(!queue)return 2;
        dispatch_group_async_f(group,queue,(void *)(uintptr_t)i,work);
    }
    long result=dispatch_group_wait(group,dispatch_time(0,3000000000LL));
    printf("apple_dispatch_wait=%ld callbacks=%u failures=%u default=%u low=%u background=%u\n",
        result,callbacks,failures,completed[0],completed[1],completed[2]);fflush(0);
    dispatch_release(group);mach_port_deallocate(mach_task_self_,main_thread);
    return result || callbacks!=3 || failures;
}
