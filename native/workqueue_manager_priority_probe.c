/* An actual default-workqueue USER request selects the event-manager class.
 * Its delivered event and servicing thread must preserve that request. */
#include "workqueue.h"
extern int pthread_workqueue_setup(const struct xsim_workqueue_config *,unsigned long);
extern int kevent_qos(int,const struct xsim_kevent_qos *,int,struct xsim_kevent_qos *,int,void *,unsigned long *,unsigned int);
extern void *pthread_getspecific(unsigned long);
extern unsigned int mach_task_self_;
extern int semaphore_create(unsigned int,unsigned int *,int,int),semaphore_signal(unsigned int);
struct interval {unsigned int sec,nsec;};
extern int semaphore_timedwait(unsigned int,struct interval),semaphore_destroy(unsigned int,unsigned int);
extern int printf(const char *,...),fflush(void *);
extern long __linux_syscall(long,long,long,long,long,long,long);
static unsigned int acknowledged;
static volatile unsigned long actual_priority;
static volatile int actual_qos,actual_event;
static void ordinary(unsigned long priority) {(void)priority;}
static void events(void **list,int *count)
{
    struct xsim_kevent_qos *input=*list;
    if(*count==1&&input[0].ident==1&&input[0].filter==-10&&input[0].udata==0xfffffffffffffff8ULL) {
        actual_priority=(unsigned long)pthread_getspecific(4);
        actual_qos=input[0].qos;actual_event=1;
        printf("actual_manager_event_qos=0x%x actual_service_tsd4=0x%lx linux_nice=%ld\n",
            actual_qos,actual_priority,20-__linux_syscall(140,0,0,0,0,0,0));fflush(0);
        semaphore_signal(acknowledged);
    }
    *count=0;
}
int main(void)
{
    if(semaphore_create(mach_task_self_,&acknowledged,0,0))return 1;
    struct xsim_workqueue_config config={.version=2,.kevent_callback=events,.worker_callback=ordinary};
    if(pthread_workqueue_setup(&config,sizeof(config)))return 2;
    struct xsim_kevent_qos change={.ident=1,.filter=-10,.flags=0x21,.qos=0x02000000,.udata=0xfffffffffffffff8ULL};
    if(kevent_qos(-1,&change,1,0,0,0,0,0x21))return 3;
    change.flags=0;change.qos=0;change.fflags=0x01000000;
    if(kevent_qos(-1,&change,1,0,0,0,0,0x21))return 4;
    if(semaphore_timedwait(acknowledged,(struct interval){2,0}))return 5;
    if(!actual_event||actual_qos!=0x02000000||actual_priority!=0x02000000)return 6;
    change.flags=2;change.fflags=0;
    if(kevent_qos(-1,&change,1,0,0,0,0,0x21))return 7;
    if(semaphore_destroy(mach_task_self_,acknowledged))return 8;
    printf("real_user_trigger=1 requested_manager_priority_preserved=1 callback_cleanup=1\n");
    return 0;
}
