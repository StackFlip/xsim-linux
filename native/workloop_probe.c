/* Real named workloop callbacks, independent keyed storage, Darwin pipe and
 * Mach payload readiness, debounce and synchronous wait/wake lifecycle. */
#include "workloop.h"
#include "mach_msg2.h"
#include <stdatomic.h>
#ifdef XSIM_WORKLOOP_INSTALLED
extern int pthread_workqueue_setup(const struct xsim_workqueue_config *,size_t);
extern int _pthread_workqueue_supported(void);
extern int kevent_id(uint64_t,const struct xsim_kevent_qos *,int,struct xsim_kevent_qos *,int,void *,unsigned long *,unsigned int);
extern void *dlopen(const char *,int);
extern void *dlsym(void *,const char *);
static int (*diagnostic_destroy)(uint64_t);
static int (*diagnostic_inspect)(uint64_t,struct xsim_workloop_snapshot *);
#define xsim_workloop_destroy diagnostic_destroy
#define xsim_workloop_inspect diagnostic_inspect
#define xsim_sys_kevent_id kevent_id
#endif
extern int printf(const char *,...);
extern int pipe(int *);
extern int close(int);
extern long write(int,const void *,unsigned long);
extern long read(int,void *,unsigned long);
extern int *__error(void);
extern int __linux_syscall(int,long,long,long,long,long,long);
extern uint32_t mach_task_self_;
extern int semaphore_create(uint32_t,uint32_t *,int,int);
extern int semaphore_signal(uint32_t);
extern int semaphore_timedwait(uint32_t,uint64_t);
extern int semaphore_destroy(uint32_t,uint32_t);
extern int mach_port_allocate(uint32_t,uint32_t,uint32_t *);
extern int mach_port_insert_right(uint32_t,uint32_t,uint32_t,uint32_t);
extern int mach_port_destroy(uint32_t,uint32_t);
extern unsigned long _pthread_qos_class_encode(unsigned int,int,unsigned long);
typedef struct _opaque_pthread_t *pthread_t;
extern int pthread_create(pthread_t *,const void *,void *(*)(void *),void *);
extern int pthread_join(pthread_t,void **);
extern pthread_t pthread_self(void);
extern uint32_t pthread_mach_thread_np(pthread_t);
extern int nanosleep(const void *,void *);
static uint32_t done,main_thread;
static atomic_int failures,requests_a,requests_b,pipes,messages,wait_return;
static int read_fd;
static unsigned char mach_buffer[256];
static uint64_t debounce=0xabc;
static uint64_t owner_word;
static const uint64_t key_a=0xabcdef001234,key_b=0xabcdef001235;
static void callback(uint64_t *key,void **list,int *count)
{
    uint32_t self=pthread_mach_thread_np(pthread_self());
    if(!self || self==main_thread)atomic_fetch_add(&failures,1);
    for(int i=0;i<*count;i++) {
        struct xsim_kevent_qos *event=&((struct xsim_kevent_qos *)*list)[i];
        if(event->filter==-17) {
            if(*key==key_a && event->udata==key_a)atomic_fetch_add(&requests_a,1);
            else if(*key==key_b && event->udata==key_b)atomic_fetch_add(&requests_b,1);
            else atomic_fetch_add(&failures,1);
            if(20-__linux_syscall(140,0,0,0,0,0,0)!=19)atomic_fetch_add(&failures,1);
        }else if(event->filter==-1) {
            char value=0;
            if(*key!=key_a || event->ident!=(uint64_t)read_fd || event->udata!=0x51 ||
               read(read_fd,&value,1)!=1 || value!='P')atomic_fetch_add(&failures,1);
            atomic_fetch_add(&pipes,1);
        }else if(event->filter==-8) {
            struct xsim_mach_header *header=(void *)mach_buffer;
            if(*key!=key_b || event->udata!=0x52 || header->id!=987 ||
               *(uint32_t *)(mach_buffer+sizeof(*header))!=0xdecafbad)atomic_fetch_add(&failures,1);
            atomic_fetch_add(&messages,1);
        }else atomic_fetch_add(&failures,1);
        semaphore_signal(done);
    }
    *count=0;
}
static long change(uint64_t key,struct xsim_kevent_qos *event,struct xsim_kevent_qos *receipt)
{return xsim_sys_kevent_id(key,event,1,receipt,1,0,0,0x403);}
static void *sync_waiter(void *unused)
{
    (void)unused;struct xsim_kevent_qos event={.ident=0x111,.filter=-17,.flags=1|8,.fflags=4,.udata=key_a},receipt;
    long result=change(key_a,&event,&receipt);
    if(result)atomic_fetch_add(&failures,1);
    atomic_store(&wait_return,1);return 0;
}
static uint64_t pack(uint32_t low,uint32_t high){return low|((uint64_t)high<<32);}
#ifdef XSIM_WORKLOOP_SIMULATOR
struct image_info {const char *path;void *base;const char *symbol;void *address;};
extern int dladdr(const void *,struct image_info *);
extern const void *_NSGetMachExecuteHeader(void);
static int provenance(void)
{
    struct image_info kernel={0},libc={0};
    if(!dladdr((const void *)kevent_id,&kernel) || !dladdr((const void *)printf,&libc))return 1;
    printf("kevent_id_provider=%s libc_provider=%s\n",kernel.path,libc.path);
    const unsigned char *header=_NSGetMachExecuteHeader(),*cursor=header+32;
    unsigned int commands=*(const unsigned int *)(header+16);int simulator=0;
    for(unsigned int i=0;i<commands;i++) {
        unsigned int kind=*(const unsigned int *)cursor,size=*(const unsigned int *)(cursor+4);
        if(kind==0x32 && *(const unsigned int *)(cursor+8)==7)simulator=1;
        cursor+=size;
    }
    static const unsigned char expected[16]={XSIM_APPLE_LIBC_UUID};
    header=libc.base;commands=*(const unsigned int *)(header+16);cursor=header+32;int match=0;
    for(unsigned int i=0;i<commands;i++) {
        unsigned int kind=*(const unsigned int *)cursor,size=*(const unsigned int *)(cursor+4);
        if(kind==0x1b){match=1;for(int j=0;j<16;j++)if(cursor[8+j]!=expected[j])match=0;}
        cursor+=size;
    }
    printf("main_platform7=%d genuine_apple_libc_uuid=%d public_kevent_id=1\n",simulator,match);
    return !simulator||!match;
}
#endif
static void unused_worker(unsigned long priority){(void)priority;atomic_fetch_add(&failures,1);}
int main(int argc,char **argv)
{
#ifdef XSIM_WORKLOOP_INSTALLED
    if(argc!=2)return 30;
    void *provider=dlopen(argv[1],2);
    if(!provider)return 31;
    diagnostic_destroy=(int (*)(uint64_t))dlsym(provider,"xsim_workloop_destroy");
    diagnostic_inspect=(int (*)(uint64_t,struct xsim_workloop_snapshot *))dlsym(provider,"xsim_workloop_inspect");
    if(!diagnostic_destroy||!diagnostic_inspect)return 32;
#else
    (void)argc;(void)argv;
#endif
#ifdef XSIM_WORKLOOP_SIMULATOR
    if(provenance())return 33;
#endif
    main_thread=pthread_mach_thread_np(pthread_self());
#ifdef XSIM_WORKLOOP_INSTALLED
    struct xsim_workqueue_config configuration={.version=2,.worker_callback=unused_worker,.workloop_callback=callback};
    int setup=pthread_workqueue_setup(&configuration,sizeof(configuration));
    printf("workloop_public_setup=%d features=%x\n",setup,_pthread_workqueue_supported());
    if(!(_pthread_workqueue_supported()&0x80))return 34;
#else
    int biased=__linux_syscall(140,0,0,0,0,0,0);
    int setup=xsim_workloop_setup(callback,20-biased);
    printf("workloop_setup=%d original_features_unchanged=1\n",setup);
    (void)unused_worker;
#endif
    if(setup || semaphore_create(mach_task_self_,&done,0,0))return 1;
    int pair[2];if(pipe(pair))return 2;read_fd=pair[0];
    unsigned long priority=_pthread_qos_class_encode(5,0,0x80000000UL);
    struct xsim_kevent_qos request={.ident=key_a,.filter=-17,.flags=5,.fflags=0x111,
        .qos=(int)priority,.udata=key_a,.ext={0,(uintptr_t)&debounce,0xffff,0xabc}},receipt={0};
    if(change(key_a,&request,&receipt))return 3;
    request.ident=key_b;request.udata=key_b;if(change(key_b,&request,&receipt))return 4;
    for(int i=0;i<2;i++)if(semaphore_timedwait(done,2))return 5;
    request.ident=key_a;request.udata=key_a;request.ext[3]=0x123;
    if(change(key_a,&request,&receipt) || atomic_load(&requests_a)!=1)return 6;
    request.fflags&=~0x100U;
    if(change(key_a,&request,&receipt)!=1 || receipt.data!=70 || receipt.ext[3]!=debounce)return 7;
    request.ext[1]=8;request.ext[3]=0;
    if(change(key_a,&request,&receipt)!=1 || receipt.data!=14)return 8;
    printf("debounce_stale=70 ignored_no_new_callback=1 invalid_address=14\n");
    owner_word=main_thread;
    request=(struct xsim_kevent_qos){.ident=key_a,.filter=-17,.flags=5,.fflags=0x91,
        .qos=(int)priority,.udata=key_a,.ext={0,(uintptr_t)&owner_word,0xffff,owner_word}};
    if(change(key_a,&request,&receipt))return 35;
    struct xsim_workloop_snapshot owner;
    if(xsim_workloop_inspect(key_a,&owner)||owner.owner!=main_thread)return 36;
    struct {long sec,nsec;} ownership_delay={0,20000000};nanosleep(&ownership_delay,0);
    if(atomic_load(&requests_a)!=1)return 37;
    request.fflags=0x21;
    if(change(key_a,&request,&receipt)||semaphore_timedwait(done,2)||atomic_load(&requests_a)!=2)return 38;
    if(xsim_workloop_inspect(key_a,&owner)||owner.owner)return 39;
    printf("real_owner_port=%u blocks_callback=1 end_ownership_delivers=1\n",main_thread);
    /* Releasing ownership through an absent ADD|DELETE note must wake the
     * manager too; this path returns before the ordinary change epilogue. */
    request.fflags=0x91;
    if(change(key_a,&request,&receipt))return 45;
    struct xsim_kevent_qos absent={.ident=0xbeef,.filter=-17,.flags=3,.fflags=0x28};
    if(change(key_a,&absent,&receipt) || semaphore_timedwait(done,250000000ULL<<32) || atomic_load(&requests_a)!=3)return 46;
    printf("absent_delete_end_owner_wakes=1\n");
    struct xsim_kevent_qos event={.ident=pair[0],.filter=-1,.flags=1|0x20,.qos=(int)priority,.udata=0x51};
    if(change(key_a,&event,&receipt))return 9;
    if(write(pair[1],"P",1)!=1)return 10;
    uint32_t port=0;
    if(mach_port_allocate(mach_task_self_,1,&port)||mach_port_insert_right(mach_task_self_,port,port,20))return 11;
    event=(struct xsim_kevent_qos){.ident=port,.filter=-8,.flags=1|0x20,.fflags=2|4,
        .qos=(int)priority,.udata=0x52,.ext={(uintptr_t)mach_buffer,sizeof(mach_buffer)}};
    if(change(key_b,&event,&receipt))return 12;
    struct {struct xsim_mach_header header;uint32_t payload;} message={.payload=0xdecafbad};
    if(mach_msg2_internal(&message,1|(4ULL<<32),pack(19,sizeof(message)),pack(port,0),pack(0,987),0,0,0))return 13;
    for(int i=0;i<2;i++)if(semaphore_timedwait(done,2))return 14;
    const uint64_t unsupported_key=0xabcdef001237;
    event=(struct xsim_kevent_qos){.ident=pair[0],.filter=-1,.flags=1|0x20,.qos=(int)priority,.udata=0x54};
    long unsupported=xsim_sys_kevent_id(unsupported_key,&event,1,&receipt,1,0,0,0x401);
#ifdef XSIM_WORKLOOP_INSTALLED
    if(unsupported!=-1 || *__error()!=45)return 43;
#else
    if(unsupported!=-45)return 43;
#endif
    struct xsim_workloop_snapshot unavailable;
    if(xsim_workloop_inspect(unsupported_key,&unavailable)!=2)return 44;
    printf("unsupported_output_mode=45 no_registration_side_effect=1\n");
    pthread_t waiter;if(pthread_create(&waiter,0,sync_waiter,0))return 15;
    struct {long sec,nsec;} delay={0,20000000};nanosleep(&delay,0);
    if(atomic_load(&wait_return))return 16;
    event=(struct xsim_kevent_qos){.ident=0x111,.filter=-17,.flags=1|8,.fflags=8,.udata=key_a};
    if(change(key_a,&event,&receipt)||pthread_join(waiter,0)||!atomic_load(&wait_return))return 17;
    if(change(key_a,&event,&receipt))return 18;
    printf("sync_wait_blocked=1 real_wake=1 duplicate_wake=0\n");
    struct xsim_workloop_snapshot a,b;
    if(xsim_workloop_inspect(key_a,&a)||xsim_workloop_inspect(key_b,&b))return 19;
    printf("keyed_descriptors=%d,%d requests=%d,%d pipe=%d mach=%d callbacks=%u,%u errors=%d,%d failure=%d\n",
       a.descriptor,b.descriptor,atomic_load(&requests_a),atomic_load(&requests_b),atomic_load(&pipes),atomic_load(&messages),a.callbacks,b.callbacks,a.error,b.error,atomic_load(&failures));
    if(a.descriptor==b.descriptor||a.error||b.error||atomic_load(&failures)||atomic_load(&requests_a)!=3||atomic_load(&requests_b)!=1||atomic_load(&pipes)!=1||atomic_load(&messages)!=1)return 20;
    const uint64_t disposable_key=0xabcdef001236;
    event=(struct xsim_kevent_qos){.ident=pair[0],.filter=-1,.flags=1|0x20,.qos=(int)priority,.udata=0x53};
    struct xsim_workloop_snapshot disposable;
    if(change(disposable_key,&event,&receipt)||xsim_workloop_inspect(disposable_key,&disposable))return 40;
    event.flags=2;if(change(disposable_key,&event,&receipt))return 41;
    int removed=0;
    for(int i=0;i<100;i++) {
        struct xsim_workloop_snapshot ignored;
        if(xsim_workloop_inspect(disposable_key,&ignored)==2){removed=1;break;}
        nanosleep(&delay,0);
    }
    if(!removed||close(disposable.descriptor)!=-1||*__error()!=9)return 42;
    printf("last_note_delete_retires_real_named_queue=1\n");
    if(xsim_workloop_destroy(key_a)||xsim_workloop_destroy(key_b))return 21;
    if(close(a.descriptor)!=-1 || *__error()!=9 || close(b.descriptor)!=-1 || *__error()!=9)return 22;
    if(xsim_workloop_inspect(key_a,&a)!=2||xsim_workloop_inspect(key_b,&b)!=2)return 23;
    close(pair[0]);close(pair[1]);mach_port_destroy(mach_task_self_,port);semaphore_destroy(mach_task_self_,done);
    printf("real_callback_threads=1 keyed_payloads=1 descriptors_closed=1 state_removed=1\n");return 0;
}
