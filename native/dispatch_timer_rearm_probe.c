/* Exercise libdispatch's EV_ADD|EV_ENABLE update on the default workqueue. */
#include "workqueue.h"
#include <stdatomic.h>
extern int pthread_workqueue_setup(const struct xsim_workqueue_config *,size_t);
extern int kevent_qos(int,const struct xsim_kevent_qos *,int,struct xsim_kevent_qos *,int,void *,unsigned long *,unsigned int);
extern int printf(const char *,...),fflush(void *);
extern uint32_t mach_task_self_;
extern int semaphore_create(uint32_t,uint32_t *,int,int),semaphore_timedwait(uint32_t,unsigned long),semaphore_signal(uint32_t),semaphore_destroy(uint32_t,uint32_t);
extern uint64_t mach_absolute_time(void);
static uint32_t ack;
static _Atomic int received,bad;
static void worker(unsigned long priority){(void)priority;bad=1;semaphore_signal(ack);}
static void events(void **list,int *count)
{
    struct xsim_kevent_qos *event=*list;
    for(int i=0;i<*count;i++) {
        if(event[i].filter!=-7 || event[i].ident!=0xffffffffffffff00ULL || event[i].udata!=0x1234 || event[i].data!=1)bad=1;
        received++;semaphore_signal(ack);
    }
    *count=0;
}
int main(void)
{
    if(semaphore_create(mach_task_self_,&ack,0,0))return 1;
    struct xsim_workqueue_config config={.version=2,.worker_callback=worker,.kevent_callback=events};
    int result=pthread_workqueue_setup(&config,sizeof(config));if(result)return 2;
    uint64_t start=mach_absolute_time();
    struct xsim_kevent_qos change={.ident=0xffffffffffffff00ULL,.filter=-7,.flags=0x15,.qos=0x02000000,.udata=0x1234,.fflags=0x118,.data=start+300000000000ULL};
    if(kevent_qos(-1,&change,1,0,0,0,0,0x21))return 3;
    change.data=mach_absolute_time()+50000000;change.ext[1]=1000;
    if(kevent_qos(-1,&change,1,0,0,0,0,0x21))return 4;
    int wait=semaphore_timedwait(ack,1);
    uint64_t elapsed=mach_absolute_time()-start;
    printf("dispatch_timer_rearm wait=%d events=%d bad=%d elapsed_ticks=%llu old_deadline_seconds=300 new_deadline_ms=50\n",wait,received,bad,(unsigned long long)elapsed);fflush(0);
    if(wait || received!=1 || bad || elapsed<50000000 || elapsed>1000000000)return 5;
    semaphore_destroy(mach_task_self_,ack);return 0;
}
