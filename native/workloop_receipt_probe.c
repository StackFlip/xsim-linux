/* Deterministically race an actual workloop comparison, then handle its
 * genuine ESTALE receipt through the registered callback and delete cleanly. */
#include "workloop.h"
#include <stdatomic.h>
extern int printf(const char *,...),fflush(void *),pthread_workqueue_setup(const struct xsim_workqueue_config *,size_t);
extern int kevent_id(uint64_t,const struct xsim_kevent_qos *,int,struct xsim_kevent_qos *,int,void *,unsigned long *,unsigned int);
extern uint32_t mach_task_self_;
extern int semaphore_create(uint32_t,uint32_t *,int,int),semaphore_signal(uint32_t),semaphore_timedwait(uint32_t,uint64_t),semaphore_destroy(uint32_t,uint32_t);
extern unsigned long _pthread_qos_class_encode(unsigned int,int,unsigned long);
extern void *dlsym(void *,const char *);
extern int nanosleep(const void *,void *);
static _Atomic uint64_t actual_state=0x111;
static atomic_int calls,failure;
static uint32_t done;
static const uint64_t key=0xabc17070;
static void worker(unsigned long priority){(void)priority;atomic_store(&failure,1);}
static void callback(uint64_t *id,void **list,int *count)
{
    int call=atomic_fetch_add(&calls,1);
    if(*id!=key||*count!=1){atomic_store(&failure,1);*count=0;semaphore_signal(done);return;}
    struct xsim_kevent_qos *event=*list;
    if(call==0) {
        if(event->filter!=-17 || (event->flags&0x4000))atomic_store(&failure,1);
        atomic_store(&actual_state,0x222);
        event->flags=5;event->fflags=0x11;event->ext[1]=(uintptr_t)&actual_state;
        event->ext[2]=UINT64_MAX;event->ext[3]=0x111;
        printf("actual_state_changed_before_returned_comparison=1\n");fflush(0);return;
    }
    if(call!=1||event->filter!=-17 || !(event->flags&0x4000) || event->data!=70 || event->ext[3]!=0x222)atomic_store(&failure,1);
    printf("registered_callback_actual_receipt_data=%lld actual_state=%llu\n",(long long)event->data,(unsigned long long)event->ext[3]);fflush(0);
    event->flags=6;event->fflags=1;event->ext[3]=0x222;
    semaphore_signal(done);
}
int main(void)
{
    struct xsim_workqueue_config config={.version=2,.worker_callback=worker,.workloop_callback=callback};
    if(pthread_workqueue_setup(&config,sizeof(config))||semaphore_create(mach_task_self_,&done,0,0))return 2;
    struct xsim_kevent_qos request={.ident=key,.filter=-17,.flags=5,.fflags=0x11,
        .qos=(int)_pthread_qos_class_encode(5,0,0x80000000UL),.ext={0,(uintptr_t)&actual_state,UINT64_MAX,0x111}},receipt={0};
    if(kevent_id(key,&request,1,&receipt,1,0,0,0x403)||semaphore_timedwait(done,5)||atomic_load(&failure)||atomic_load(&calls)!=2)return 3;
    int (*inspect)(uint64_t,struct xsim_workloop_snapshot *)=dlsym((void *)(intptr_t)-2,"xsim_workloop_inspect");
    if(!inspect)return 4;
    struct xsim_workloop_snapshot state={0};int result=0;
    for(int i=0;i<100;i++) {
        result=inspect(key,&state);if(result==2)break;
        struct {long sec,nsec;} delay={0,10000000};nanosleep(&delay,0);
    }
    if(result!=2||semaphore_destroy(mach_task_self_,done))return 5;
    printf("real_estale70_returned_to_callback=1 actual_snapshot222=1 retry_delete=1 manager_cleanup=1\n");return 0;
}
