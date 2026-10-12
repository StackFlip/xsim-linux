/* Real worker callbacks, maintenance CPU scheduling, pipe and Mach kevent
 * delivery. Features remain disabled during this direct backend check. */
#include "workqueue.h"
#include "mach_msg2.h"
#ifdef XSIM_WORKQUEUE_INSTALLED
extern int pthread_workqueue_setup(const struct xsim_workqueue_config *,size_t);
extern int _pthread_workqueue_addthreads(int,unsigned long);
extern int _pthread_workqueue_supported(void);
extern int kevent_qos(int,const struct xsim_kevent_qos *,int,struct xsim_kevent_qos *,int,void *,unsigned long *,unsigned int);
#define xsim_pthread_workqueue_setup pthread_workqueue_setup
#define xsim_pthread_workqueue_addthreads _pthread_workqueue_addthreads
#define xsim_pthread_workqueue_supported _pthread_workqueue_supported
#define xsim_sys_kevent_qos kevent_qos
#endif
#include <stdatomic.h>
extern int printf(const char *,...);
extern int *__error(void);
extern int __linux_syscall(int,long,long,long,long,long,long);
extern uint32_t mach_task_self_;
extern uint32_t mach_thread_self(void);
extern int mach_port_deallocate(uint32_t,uint32_t);
extern int semaphore_create(uint32_t,uint32_t *,int,int);
extern int semaphore_timedwait(uint32_t,unsigned long);
extern int semaphore_signal(uint32_t);
extern int semaphore_destroy(uint32_t,uint32_t);
extern unsigned long _pthread_qos_class_encode(unsigned int,int,unsigned long);
extern unsigned int _pthread_qos_class_decode(unsigned long,int *,unsigned long *);
extern int pipe(int *),close(int);
extern long write(int,const void *,unsigned long);
extern long read(int,void *,unsigned long);
extern int mach_port_allocate(uint32_t,uint32_t,uint32_t *);
extern int mach_port_insert_right(uint32_t,uint32_t,uint32_t,uint32_t);
extern int mach_port_destroy(uint32_t,uint32_t);
static uint32_t ack,main_thread;
static _Atomic unsigned int workers,maintenance,pipe_events,mach_events;
static _Atomic int failure;
static int pipe_descriptor;
static unsigned char receive_buffer[256];
static int wait(void) { return semaphore_timedwait(ack,3); }
static uint64_t pack(uint32_t low,uint32_t high) { return low|((uint64_t)high<<32); }
static void callback(unsigned long priority)
{
    uint32_t thread=mach_thread_self();
    if(thread==main_thread)atomic_store(&failure,1);
    unsigned int qos=_pthread_qos_class_decode(priority,0,0);
    if(qos==5) {
        int biased=__linux_syscall(140,0,0,0,0,0,0);
        printf("maintenance_linux_nice=%d thread=%u\n",20-biased,thread);
        if(biased!=1)atomic_store(&failure,2);
        atomic_fetch_add(&maintenance,1);
    }
    atomic_fetch_add(&workers,1);
    mach_port_deallocate(mach_task_self_,thread);semaphore_signal(ack);
}
static void event_callback(void **list,int *count)
{
    struct xsim_kevent_qos *events=*list;
    for(int index=0;index<*count;index++) {
        const struct xsim_kevent_qos *event=&events[index];
        if(event->filter==-1 && event->ident==(uint64_t)pipe_descriptor && event->udata==0x1111) {
            char byte;if(read(pipe_descriptor,&byte,1)!=1 || byte!='X')atomic_store(&failure,3);
            atomic_fetch_add(&pipe_events,1);
        }else if(event->filter==-8 && event->udata==0x2222) {
            struct xsim_mach_header *header=(void*)receive_buffer;
            if(header->id!=543 || *(uint32_t *)(receive_buffer+sizeof(*header))!=0xaabbccdd)atomic_store(&failure,4);
            atomic_fetch_add(&mach_events,1);
        }else { printf("unexpected event filter=%d data=%lld flags=%x\n",event->filter,(long long)event->data,event->flags);atomic_store(&failure,5); }
        semaphore_signal(ack);
    }
    *count=0;
}
#ifdef XSIM_WORKQUEUE_SIMULATOR
struct image_info { const char *path;void *base;const char *symbol;void *address; };
extern int dladdr(const void *,struct image_info *);
extern int xsim_kqueue_impl(void);
extern const void *_NSGetMachExecuteHeader(void);
static int provenance(void)
{
    struct image_info engine={0},libc={0};
    if(!dladdr((const void *)xsim_kqueue_impl,&engine) || !dladdr((const void *)printf,&libc))return 1;
    printf("engine_provider=%s libc_provider=%s\n",engine.path,libc.path);
    const unsigned char *header=_NSGetMachExecuteHeader();
    unsigned int commands=*(const unsigned int *)(header+16);const unsigned char *cursor=header+32;
    int simulator=0;
    for(unsigned int i=0;i<commands;i++) {
        unsigned int kind=*(const unsigned int *)cursor,size=*(const unsigned int *)(cursor+4);
        if(kind==0x32 && *(const unsigned int *)(cursor+8)==7)simulator=1;
        cursor+=size;
    }
    /* Exact mapped image UUID identifies the genuine Apple libc independently
     * of its canonical pathname or a substituted function name. */
    static const unsigned char expected[16]={XSIM_APPLE_LIBC_UUID};
    header=libc.base;commands=*(const unsigned int *)(header+16);cursor=header+32;
    int match=0;
    for(unsigned int i=0;i<commands;i++) {
        unsigned int kind=*(const unsigned int *)cursor,size=*(const unsigned int *)(cursor+4);
        if(kind==0x1b) { match=1;for(int j=0;j<16;j++)if(cursor[8+j]!=expected[j])match=0; }
        cursor+=size;
    }
    printf("main_platform7=%d genuine_apple_libc_uuid=%d\n",simulator,match);
    return !simulator || !match;
}
#endif
int main(void)
{
#ifdef XSIM_WORKQUEUE_SIMULATOR
    if(provenance())return 20;
#endif
    main_thread=mach_thread_self();
    if(semaphore_create(mach_task_self_,&ack,0,0))return 1;
    struct xsim_workqueue_config config={.version=2,.worker_callback=callback,.kevent_callback=event_callback};
    int result=xsim_pthread_workqueue_setup(&config,sizeof(config));printf("real_setup=%d features=%x\n",result,xsim_pthread_workqueue_supported());if(result)return 2;
    if(xsim_pthread_workqueue_setup(&config,sizeof(config))!=16)return 3;
    unsigned long normal=_pthread_qos_class_encode(0x15,0,0),low=_pthread_qos_class_encode(5,0,0);
    if(xsim_pthread_workqueue_addthreads(2,normal) || wait() || wait() || xsim_pthread_workqueue_addthreads(1,low) || wait())return 4;
    int pair[2];if(pipe(pair))return 5;pipe_descriptor=pair[0];
    struct xsim_kevent_qos change={.ident=pair[0],.filter=-1,.flags=1|0x20,.udata=0x1111};
    if(xsim_sys_kevent_qos(-1,&change,1,0,0,0,0,0x21))return 6;
    if(write(pair[1],"X",1)!=1 || wait())return 7;
    uint32_t port=0;if(mach_port_allocate(mach_task_self_,1,&port) || mach_port_insert_right(mach_task_self_,port,port,20))return 8;
    change=(struct xsim_kevent_qos){.ident=port,.filter=-8,.flags=1|0x20,.fflags=2|4,.udata=0x2222,.ext={(uintptr_t)receive_buffer,sizeof(receive_buffer),0,0}};
    result=(int)xsim_sys_kevent_qos(-1,&change,1,0,0,0,0,0x21);printf("workq_mach_register=%d\n",result);if(result)return 9;
    struct {struct xsim_mach_header header;uint32_t value;} message={.value=0xaabbccdd};
    if(mach_msg2_internal(&message,1|(4ULL<<32),pack(19,sizeof(message)),pack(port,0),pack(0,543),0,0,0) || wait())return 10;
    printf("workers=%u maintenance=%u pipe_events=%u mach_events=%u failure=%d\n",workers,maintenance,pipe_events,mach_events,failure);
    change.flags=2;if(xsim_sys_kevent_qos(-1,&change,1,0,0,0,0,0x21))return 11;
    mach_port_destroy(mach_task_self_,port);close(pair[0]);close(pair[1]);
    mach_port_deallocate(mach_task_self_,main_thread);semaphore_destroy(mach_task_self_,ack);
    return workers!=3 || maintenance!=1 || pipe_events!=1 || mach_events!=1 || failure;
}
