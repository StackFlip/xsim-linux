/* Default-workqueue metadata follows successful real registrations. */
#include "workqueue.h"
extern int pthread_workqueue_setup(const struct xsim_workqueue_config *,unsigned long);
extern int kevent_qos(int,const struct xsim_kevent_qos *,int,struct xsim_kevent_qos *,int,void *,unsigned long *,unsigned int);
extern void *pthread_getspecific(unsigned long);
extern unsigned int mach_task_self_;
extern int semaphore_create(unsigned int,unsigned int *,int,int),semaphore_signal(unsigned int);
struct interval {unsigned int sec,nsec;};
extern int semaphore_timedwait(unsigned int,struct interval),semaphore_destroy(unsigned int,unsigned int);
extern int printf(const char *,...);
extern int pipe(int *),close(int),dup2(int,int),write(int,const void *,unsigned long);
static unsigned int acknowledged;
static volatile unsigned long priority;
static volatile int qos;
static void ordinary(unsigned long value) {(void)value;}
static void events(void **list,int *count)
{
    struct xsim_kevent_qos *input=*list;
    if(*count==1) {
        priority=(unsigned long)pthread_getspecific(4);qos=input->qos;
        semaphore_signal(acknowledged);
    }
    *count=0;
}
static int change(unsigned int flags,int requested,unsigned int fflags)
{
    struct xsim_kevent_qos input={.ident=73,.filter=-10,.flags=flags,.qos=requested,.fflags=fflags};
    return kevent_qos(-1,&input,1,0,0,0,0,0x21);
}
static int triggered(int expected,unsigned long service)
{
    if(change(0,0,0x01000000))return 1;
    if(semaphore_timedwait(acknowledged,(struct interval){2,0}))return 2;
    printf("actual_event_qos=0x%x service_tsd4=0x%lx expected_qos=0x%x\n",qos,priority,expected);
    return qos!=expected || priority!=service;
}
int main(void)
{
    if(semaphore_create(mach_task_self_,&acknowledged,0,0))return 1;
    struct xsim_workqueue_config config={.version=2,.kevent_callback=events,.worker_callback=ordinary};
    if(pthread_workqueue_setup(&config,sizeof(config)))return 2;
    if(change(0x21,0x02000000,0)||triggered(0x02000000,0x02000000))return 3;
    if(change(8,0,0)||change(4,0,0)||triggered(0x02000000,0x02000000))return 4;
    /* A missing descriptor produces a real error receipt and no registration. */
    struct xsim_kevent_qos bad={.ident=999999,.filter=-1,.flags=1,.qos=0x02000000},receipt={0};
    if(kevent_qos(-1,&bad,1,&receipt,1,0,0,0x23)!=1 || !(receipt.flags&0x4000) || receipt.data!=9)return 5;
    if(change(2,0,0))return 6;
    if(change(0x21,0,0)||triggered(0,0))return 7;
    if(change(0x21,0x02000000,0)||triggered(0x02000000,0x02000000))return 8;
    if(change(2,0,0))return 9;
    if(change(0x31,0x02000000,0)||triggered(0x02000000,0x02000000))return 10;
    if(change(0x21,0,0)||triggered(0,0))return 11;
    if(change(2,0,0))return 12;
    int original[2],replacement[2];if(pipe(original))return 13;
    struct xsim_kevent_qos read_event={.ident=original[0],.filter=-1,.flags=0x21,.qos=0x02000000};
    if(kevent_qos(-1,&read_event,1,0,0,0,0,0x21))return 14;
    int reused=original[0];if(close(original[0])||close(original[1])||pipe(replacement))return 15;
    if(replacement[0]!=reused) {if(dup2(replacement[0],reused)<0||close(replacement[0]))return 16;replacement[0]=reused;}
    read_event.qos=0;
    if(kevent_qos(-1,&read_event,1,0,0,0,0,0x21)||write(replacement[1],"x",1)!=1)return 17;
    if(semaphore_timedwait(acknowledged,(struct interval){2,0}))return 18;
    printf("reused_fd=%d event_qos=0x%x service_tsd4=0x%lx\n",reused,qos,priority);
    if(qos || priority)return 19;
    if(close(replacement[0])||close(replacement[1])||semaphore_destroy(mach_task_self_,acknowledged))return 20;
    printf("registration_qos_preserved=1 enable_disable_preserved=1 real_error_receipt=1 deletion_readd_clean=1 oneshot_readd_clean=1 implicit_fd_close_reuse_clean=1\n");
    return 0;
}
