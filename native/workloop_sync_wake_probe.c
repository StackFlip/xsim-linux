/* Public workloop repeated-wake touch, with deletion held behind a real gate. */
#include "workloop.h"
#include <stdatomic.h>
extern int printf(const char *,...);
extern int pthread_workqueue_setup(const struct xsim_workqueue_config *,size_t);
extern int kevent_id(uint64_t,const struct xsim_kevent_qos *,int,struct xsim_kevent_qos *,int,void *,unsigned long *,unsigned int);
extern void *dlopen(const char *,int);
extern void *dlsym(void *,const char *);
extern uint32_t mach_task_self_;
extern int semaphore_create(uint32_t,uint32_t *,int,int);
extern int semaphore_signal(uint32_t);
extern int semaphore_timedwait(uint32_t,uint64_t);
extern int semaphore_destroy(uint32_t,uint32_t);
typedef struct _opaque_pthread_t *pthread_t;
extern int pthread_create(pthread_t *,const void *,void *(*)(void *),void *);
extern int pthread_join(pthread_t,void **);
extern pthread_t pthread_self(void);
extern uint32_t pthread_mach_thread_np(pthread_t);
extern int nanosleep(const void *,void *);
static int (*inspect)(uint64_t,struct xsim_workloop_snapshot *);
static int (*destroy)(uint64_t);
static const uint64_t key=0xabcdef004747;
static uint32_t returned,delete_gate;
static atomic_int failed,wait_returned;
static uint64_t owner_word;
static void worker(unsigned long priority){(void)priority;atomic_store(&failed,1);}
static void callback(uint64_t *id,void **events,int *count)
{(void)id;(void)events;*count=0;atomic_store(&failed,1);}
static long change(struct xsim_kevent_qos *event)
{
    struct xsim_kevent_qos receipt={0};
    long result=kevent_id(key,event,1,&receipt,1,0,0,0x403);
    if(result)printf("change_fflags=%x flags=%x result=%ld receipt_error=%lld\n",
        event->fflags,event->flags,result,(long long)receipt.data);
    return result;
}
static void *waiter(void *unused)
{
    (void)unused;
    struct xsim_kevent_qos event={.ident=0x111,.filter=-17,.flags=9,.fflags=4};
    if(change(&event))atomic_store(&failed,1);
    atomic_store(&wait_returned,1);semaphore_signal(returned);
    if(semaphore_timedwait(delete_gate,10))atomic_store(&failed,1);
    event.flags=2;
    if(change(&event))atomic_store(&failed,1);
    return 0;
}
#ifdef XSIM_WORKLOOP_SIMULATOR
struct image_info {const char *path;void *base;const char *symbol;void *address;};
extern int dladdr(const void *,struct image_info *);
extern const void *_NSGetMachExecuteHeader(void);
static int provenance(void)
{
    struct image_info libc={0},kernel={0};
    if(!dladdr((const void *)printf,&libc)||!dladdr((const void *)kevent_id,&kernel))return 1;
    const unsigned char *header=_NSGetMachExecuteHeader(),*cursor=header+32;
    unsigned int commands=*(const unsigned int *)(header+16);int platform7=0;
    for(unsigned int i=0;i<commands;i++) {
        if(*(const unsigned int *)cursor==0x32 && *(const unsigned int *)(cursor+8)==7)platform7=1;
        cursor+=*(const unsigned int *)(cursor+4);
    }
    static const unsigned char expected[16]={XSIM_APPLE_LIBC_UUID};
    header=libc.base;cursor=header+32;commands=*(const unsigned int *)(header+16);int match=0;
    for(unsigned int i=0;i<commands;i++) {
        if(*(const unsigned int *)cursor==0x1b) {
            match=1;for(int j=0;j<16;j++)if(cursor[8+j]!=expected[j])match=0;
        }
        cursor+=*(const unsigned int *)(cursor+4);
    }
    printf("main_platform7=%d genuine_apple_libc_uuid=%d public_kevent_id=1 libc_provider=%s kernel_provider=%s\n",
        platform7,match,libc.path,kernel.path);
    return !platform7||!match;
}
#endif
int main(int argc,char **argv)
{
    if(argc!=2)return 1;
    void *provider=dlopen(argv[1],2);if(!provider)return 2;
    inspect=(int (*)(uint64_t,struct xsim_workloop_snapshot *))dlsym(provider,"xsim_workloop_inspect");
    destroy=(int (*)(uint64_t))dlsym(provider,"xsim_workloop_destroy");
    if(!inspect||!destroy)return 3;
#ifdef XSIM_WORKLOOP_SIMULATOR
    if(provenance())return 4;
#endif
    struct xsim_workqueue_config config={.version=2,.worker_callback=worker,.workloop_callback=callback};
    if(pthread_workqueue_setup(&config,sizeof(config)) ||
       semaphore_create(mach_task_self_,&returned,0,0)||semaphore_create(mach_task_self_,&delete_gate,0,0))return 5;
    pthread_t thread;if(pthread_create(&thread,0,waiter,0))return 6;
    struct xsim_workloop_snapshot state={0};struct {long sec,nsec;} delay={0,1000000};
    int registered=0;
    for(int i=0;i<2000;i++) {
        if(!inspect(key,&state)&&state.notes==1){registered=1;break;}
        nanosleep(&delay,0);
    }
    if(!registered||atomic_load(&wait_returned))return 7;
    owner_word=pthread_mach_thread_np(pthread_self());
    struct xsim_kevent_qos event={.ident=0x111,.filter=-17,.flags=9,.fflags=0x88,
        .ext={0,(uintptr_t)&owner_word,0,0}};
    if(change(&event)||semaphore_timedwait(returned,5))return 8;
    if(inspect(key,&state)||state.notes!=1||state.owner!=(uint32_t)owner_word)return 9;
    long repeat=change(&event);
    printf("sync_wait_blocked=1 first_wake=0 repeated_wake=%ld waiter_delete_held=1\n",repeat);
    if(repeat)return 10;
    /* A touch must still discover the current owner, rather than bypassing it. */
    owner_word=0;
    if(change(&event)||inspect(key,&state)||state.owner||state.notes!=1)return 11;
    /* Once woken, touching SYNC_WAIT must also return without blocking. */
    event.fflags=4;
    if(change(&event))return 12;
    if(semaphore_signal(delete_gate)||pthread_join(thread,0)||atomic_load(&failed))return 13;
    int retired=0;
    for(int i=0;i<2000;i++) {
        if(inspect(key,&state)==2){retired=1;break;}
        nanosleep(&delay,0);
    }
    if(!retired)return 14;
    /* A fresh wake-before-wait note has the same sticky wake contract. */
    event=(struct xsim_kevent_qos){.ident=0x112,.filter=-17,.flags=9,.fflags=8};
    if(change(&event)||change(&event))return 15;
    event.fflags=4;if(change(&event))return 16;
    event.flags=2;if(change(&event))return 17;
    if(destroy(key)!=0 && inspect(key,&state)!=2)return 18;
    semaphore_destroy(mach_task_self_,returned);semaphore_destroy(mach_task_self_,delete_gate);
    printf("repeated_sync_wake_touch=1 discover_owner_updated=1 sticky_wait=1 waiter_delete=1 wake_before_wait=1 cleanup=1\n");
    return 0;
}
