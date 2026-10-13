/* Real named-workloop Mach receive arenas, rearm, deferred-delete ack and
 * too-large preservation through the canonical installed public syscall.
 * The auxiliary variant checks libxpc's linear ext[3] delivery contract. */
#include "workloop.h"
#include "mach_msg2.h"
#include <stdatomic.h>
extern int printf(const char *,...);
extern int *__error(void);
extern uint32_t mach_task_self_;
extern int semaphore_create(uint32_t,uint32_t *,int,int),semaphore_signal(uint32_t),semaphore_timedwait(uint32_t,uint64_t),semaphore_destroy(uint32_t,uint32_t);
extern int mach_port_allocate(uint32_t,uint32_t,uint32_t *),mach_port_insert_right(uint32_t,uint32_t,uint32_t,uint32_t),mach_port_destroy(uint32_t,uint32_t);
extern int nanosleep(const void *,void *);
extern unsigned long _pthread_qos_class_encode(unsigned int,int,unsigned long);
extern int __linux_syscall(int,long,long,long,long,long,long);
typedef struct _opaque_pthread_t *pthread_t;
extern pthread_t pthread_self(void);
extern uint32_t pthread_mach_thread_np(pthread_t);
#ifdef XSIM_WORKLOOP_INSTALLED
extern int pthread_workqueue_setup(const struct xsim_workqueue_config *,size_t),_pthread_workqueue_supported(void);
extern int kevent_id(uint64_t,const struct xsim_kevent_qos *,int,struct xsim_kevent_qos *,int,void *,unsigned long *,unsigned int);
extern void *dlopen(const char *,int),*dlsym(void *,const char *);
static int (*destroy_loop)(uint64_t);
static int (*inspect_loop)(uint64_t,struct xsim_workloop_snapshot *);
#define xsim_sys_kevent_id kevent_id
#define xsim_workloop_destroy destroy_loop
#define xsim_workloop_inspect inspect_loop
#endif
static const uint64_t key=0xabcabc0123;
static uint32_t port,done,main_thread;
static unsigned long priority;
static atomic_int failure,polls,automatic;
struct payload {struct xsim_mach_header header;uint32_t value;};
#ifdef XSIM_WORKLOOP_AUXILIARY
struct auxiliary {uint32_t size,reserved;unsigned char bytes[32];};
static const struct auxiliary captured_auxiliary={.size=40,.reserved=0,
    .bytes={0xfa,0xce,0x90,3,0,0,0,0,0x30,0,0,0,0,0,0,0x80}};
_Static_assert(sizeof(struct auxiliary)==40,"captured libxpc auxiliary size");
#endif
static int negative(long result,int error)
{
#ifdef XSIM_WORKLOOP_INSTALLED
    return result==-1&&*__error()==error;
#else
    return result==-error;
#endif
}
static int message_valid(const struct xsim_kevent_qos *event,uint32_t value)
{
    if(event->filter!=-8 || event->ident!=port || event->udata!=0x82 || event->fflags || !event->ext[0] || event->ext[1]<sizeof(struct payload))return 0;
    const struct payload *body=(void *)(uintptr_t)event->ext[0];
#ifdef XSIM_WORKLOOP_AUXILIARY
    if(event->ext[3]!=sizeof(captured_auxiliary))return 0;
    const struct auxiliary *aux=(void *)(uintptr_t)(event->ext[0]+event->ext[1]);
    if(aux->size!=40||aux->reserved)return 0;
    for(unsigned int i=0;i<sizeof(aux->bytes);i++)if(aux->bytes[i]!=captured_auxiliary.bytes[i])return 0;
#endif
    return body->header.id==1987&&body->value==value;
}
static void callback(uint64_t *identifier,void **list,int *count)
{
    if(*identifier!=key||pthread_mach_thread_np(pthread_self())==main_thread)atomic_fetch_add(&failure,1);
    for(int i=0;i<*count;i++) {
        struct xsim_kevent_qos *entry=&((struct xsim_kevent_qos *)*list)[i];
        if(entry->filter==-8) {
            if(!message_valid(entry,0x44))atomic_fetch_add(&failure,1);
            struct {long sec,nsec;} delay={0,20000000};nanosleep(&delay,0);
            if(!message_valid(entry,0x44))atomic_fetch_add(&failure,1);
            atomic_fetch_add(&automatic,1);continue;
        }
        if(entry->filter!=-17){atomic_fetch_add(&failure,1);continue;}
        unsigned char data[32768]={0};struct xsim_kevent_qos event[16]={0};unsigned long available=sizeof(data);
        if(!negative(xsim_sys_kevent_id(key,0,0,event,16,data,(void *)8,0x20401),14))atomic_fetch_add(&failure,1);
        struct xsim_kevent_qos rearm={.ident=port,.filter=-8,.flags=0x184,.qos=(int)priority,.udata=0x82,.fflags=0x07000a0e};
        available=0;
        long result=xsim_sys_kevent_id(key,&rearm,1,event,16,data,&available,0x20401);
        printf("actual_zero_arena_result=%ld mach_result=%#x required=%llu identity=%lld residual=%lu auxiliary=%llu\n",result,event[0].fflags,(unsigned long long)event[0].ext[1],(long long)event[0].data,available,(unsigned long long)event[0].ext[3]);
        if(result!=1||event[0].fflags!=0x10004004U||event[0].ext[1]<sizeof(struct payload)||event[0].data!=port||available)atomic_fetch_add(&failure,1);
#ifdef XSIM_WORKLOOP_AUXILIARY
        if(event[0].ext[3]!=40)atomic_fetch_add(&failure,1);
        /* This buffer fits the primary message and the requested trailer,
         * but cannot hold both that receive and the auxiliary bytes. */
        available=128;
        result=xsim_sys_kevent_id(key,&rearm,1,event,16,data,&available,0x20401);
        printf("actual_auxiliary_short_arena_result=%ld mach_result=%#x required_main=%llu required_auxiliary=%llu residual=%lu\n",result,event[0].fflags,(unsigned long long)event[0].ext[1],(unsigned long long)event[0].ext[3],available);
        if(result!=1||event[0].fflags!=0x10004004U||event[0].ext[3]!=40||available!=128)atomic_fetch_add(&failure,1);
#endif
        for(uint32_t value=0x11;value<=0x33;value+=0x11) {
            available=sizeof(data);
            result=xsim_sys_kevent_id(key,&rearm,1,event,16,data,&available,0x20401);
            if(result!=1||!message_valid(&event[0],value)||event[0].ext[0]!=(uintptr_t)data||available!=sizeof(data)-event[0].ext[1]-event[0].ext[3])atomic_fetch_add(&failure,1);
            else atomic_fetch_add(&polls,1);
            printf("actual_bound_poll=%ld payload=%#x received=%llu residual=%lu\n",result,value,(unsigned long long)event[0].ext[1],available);
#ifdef XSIM_WORKLOOP_AUXILIARY
            printf("actual_linear_auxiliary=%llu exact_opaque_bytes32=%d primary_and_auxiliary_residual=%lu\n",(unsigned long long)event[0].ext[3],message_valid(&event[0],value),available);
#endif
        }
        rearm.flags=0x186;available=sizeof(data);
        result=xsim_sys_kevent_id(key,&rearm,1,event,16,data,&available,0x20401);
        if(result||available!=sizeof(data))atomic_fetch_add(&failure,1);
        printf("actual_delete_ack=%ld empty_engine_poll=1 residual=%lu\n",result,available);
    }
    *count=0;semaphore_signal(done);
}
static void unused_worker(unsigned long p){(void)p;atomic_fetch_add(&failure,1);}
static uint64_t pack(uint32_t low,uint32_t high){return low|((uint64_t)high<<32);}
static int send(uint32_t value)
{
    struct payload body={.value=value};
#ifdef XSIM_WORKLOOP_AUXILIARY
    struct xsim_mach_vector vectors[2]={{.data=(uintptr_t)&body,.send_size=sizeof(body)},
        {.data=(uintptr_t)&captured_auxiliary,.send_size=sizeof(captured_auxiliary)}};
    return mach_msg2_internal(vectors,1|(5ULL<<32),pack(19,2),pack(port,0),pack(0,1987),0,0,0);
#else
    return mach_msg2_internal(&body,1|(4ULL<<32),pack(19,sizeof(body)),pack(port,0),pack(0,1987),0,0,0);
#endif
}
#ifdef XSIM_WORKLOOP_SIMULATOR
struct image_info {const char *path;void *base;const char *symbol;void *address;};
extern int dladdr(const void *,struct image_info *);
extern const void *_NSGetMachExecuteHeader(void);
static int provenance(void)
{
    struct image_info kernel={0},libc={0};if(!dladdr((void *)kevent_id,&kernel)||!dladdr((void *)printf,&libc))return 1;
    printf("kevent_id_provider=%s libc_provider=%s\n",kernel.path,libc.path);
    const unsigned char *header=_NSGetMachExecuteHeader(),*cursor=header+32;unsigned int commands=*(const unsigned int *)(header+16);int sim=0,match=0;
    for(unsigned int i=0;i<commands;i++){if(*(const unsigned int *)cursor==0x32&&*(const unsigned int *)(cursor+8)==7)sim=1;cursor+=*(const unsigned int *)(cursor+4);}
    static const unsigned char expected[16]={XSIM_APPLE_LIBC_UUID};header=libc.base;cursor=header+32;commands=*(const unsigned int *)(header+16);
    for(unsigned int i=0;i<commands;i++){if(*(const unsigned int *)cursor==0x1b){match=1;for(int j=0;j<16;j++)if(cursor[8+j]!=expected[j])match=0;}cursor+=*(const unsigned int *)(cursor+4);}
    printf("main_platform7=%d genuine_apple_libc_uuid=%d\n",sim,match);return !sim||!match;
}
#endif
int main(int argc,char **argv)
{
#ifdef XSIM_WORKLOOP_INSTALLED
    if(argc!=2)return 30;void *adapter=dlopen(argv[1],2);if(!adapter)return 31;
    destroy_loop=(int (*)(uint64_t))dlsym(adapter,"xsim_workloop_destroy");inspect_loop=(int (*)(uint64_t,struct xsim_workloop_snapshot *))dlsym(adapter,"xsim_workloop_inspect");if(!destroy_loop||!inspect_loop)return 32;
#else
    (void)argc;(void)argv;(void)unused_worker;
#endif
#ifdef XSIM_WORKLOOP_SIMULATOR
    if(provenance())return 33;
#endif
    main_thread=pthread_mach_thread_np(pthread_self());
#ifdef XSIM_WORKLOOP_INSTALLED
    struct xsim_workqueue_config config={.version=2,.worker_callback=unused_worker,.workloop_callback=callback};
    int result=pthread_workqueue_setup(&config,sizeof(config));printf("public_setup=%d features=%x\n",result,_pthread_workqueue_supported());if(!(_pthread_workqueue_supported()&0x80))return 34;
#else
    int result=xsim_workloop_setup(callback,20-__linux_syscall(140,0,0,0,0,0,0));
#endif
    if(result||semaphore_create(mach_task_self_,&done,0,0)||mach_port_allocate(mach_task_self_,1,&port)||mach_port_insert_right(mach_task_self_,port,port,20))return 1;
    priority=_pthread_qos_class_encode(5,0,0x84000000UL);
    struct xsim_kevent_qos note={.ident=port,.filter=-8,.flags=0x389,.qos=(int)priority,.udata=0x82,.fflags=0x07000a0e},receipt={0};
    if(xsim_sys_kevent_id(key,&note,1,&receipt,1,0,0,0x403)||send(0x11)||send(0x22)||send(0x33))return 2;
    struct xsim_kevent_qos request={.ident=key,.filter=-17,.flags=5,.fflags=0x11,.qos=(int)priority,.udata=key};
    if(xsim_sys_kevent_id(key,&request,1,&receipt,1,0,0,0x403)||semaphore_timedwait(done,3))return 3;
    if(atomic_load(&failure)||atomic_load(&polls)!=3){printf("poll_failure=%d successful_polls=%d\n",atomic_load(&failure),atomic_load(&polls));return 4;}
    note.flags=0x385;
    if(xsim_sys_kevent_id(key,&note,1,&receipt,1,0,0,0x403)||send(0x44)||semaphore_timedwait(done,3))return 5;
    struct xsim_workloop_snapshot state;if(xsim_workloop_inspect(key,&state)||state.error||atomic_load(&failure)||atomic_load(&automatic)!=1)return 6;
    if(xsim_workloop_destroy(key)||mach_port_destroy(mach_task_self_,port)||semaphore_destroy(mach_task_self_,done))return 7;
#ifdef XSIM_WORKLOOP_AUXILIARY
    printf("linear_auxiliary_ext3=40 exact_opaque_bytes32=1 auxiliary_short_arena_preserves_message=1 callback_auxiliary_lifetime=1\n");
#endif
    printf("genuine_mach_payloads=4 caller_residuals=1 zero_arena_message_preserved=1 callback_arena_lifetime=1 fallback_priority=1 cleanup=1 failure=%d\n",atomic_load(&failure));return 0;
}
