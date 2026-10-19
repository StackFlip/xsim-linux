/* Real request/reply threads around libdispatch's exact SYNC_IPC kevent. */
#include "workloop.h"
#include "mach_msg2.h"
#include <stdatomic.h>
extern int printf(const char *,...),fflush(void *);
extern int strcmp(const char *,const char *);
extern char *getenv(const char *);
extern int pthread_workqueue_setup(const struct xsim_workqueue_config *,size_t);
extern int kevent_id(uint64_t,const struct xsim_kevent_qos *,int,struct xsim_kevent_qos *,int,void *,unsigned long *,unsigned int);
extern uint32_t mach_task_self_;
extern uint32_t mach_reply_port(void),thread_get_special_reply_port(void);
extern int mach_port_allocate(uint32_t,uint32_t,uint32_t *);
extern int mach_port_insert_right(uint32_t,uint32_t,uint32_t,uint32_t);
extern int mach_port_destroy(uint32_t,uint32_t);
extern int mach_port_type(uint32_t,uint32_t,uint32_t *);
extern int mach_port_get_refs(uint32_t,uint32_t,int,uint32_t *);
typedef struct _opaque_pthread_t *pthread_t;
extern int pthread_create(pthread_t *,const void *,void *(*)(void *),void *);
extern int pthread_join(pthread_t,void **);
extern int getpid(void);
extern int fork(void),waitpid(int,int *,int),usleep(unsigned int);
extern void _exit(int) __attribute__((noreturn));
extern pthread_t pthread_self(void);
extern uint32_t pthread_mach_thread_np(pthread_t);
extern int *__error(void);
extern int setpriority(int,int,int);
extern int __linux_syscall(int,long,long,long,long,long,long);
extern unsigned long _pthread_qos_class_encode(unsigned int,int,unsigned long);
extern int semaphore_create(uint32_t,uint32_t *,int,int),semaphore_signal(uint32_t);
extern int semaphore_timedwait(uint32_t,uint64_t),semaphore_destroy(uint32_t,uint32_t);
extern void *dlopen(const char *,int),*dlsym(void *,const char *);
static int (*inspect)(uint64_t,struct xsim_workloop_snapshot *);
static uint32_t service;
static int (*validate)(uint32_t,uint64_t *);
static atomic_int failed;
static int require_attachment;
static int (*destroy_loop)(uint64_t);
static uint32_t callback_done;
static int callback_result;
static atomic_int callback_requested;
static uint64_t word;
static const uint64_t key=0xabcdef004848;
static int roundtrip(int);
static int (*backend)(uint32_t,uint64_t,uint32_t,uint32_t,uint64_t);
static int (*backend_inspect)(uint64_t,uint64_t *);
static uint32_t lifetime_reply;
static int lifetime_result;
static int priority_refusal;
static int foreign_servicer;
static const uint64_t destination_key=0xabcdef004849;
static uint32_t destination_ready,destination_release,destination_done;
struct message {struct xsim_mach_header header;uint64_t payload;unsigned char trailer[128];};
struct sender_state {int special;uint32_t reply;int result;};
static void worker(unsigned long p){(void)p;atomic_store(&failed,1);}
static void callback(uint64_t *k,void **list,int *n)
{
    (void)list;*n=0;
    if(foreign_servicer && *k==destination_key) {
        if(semaphore_signal(destination_ready) || semaphore_timedwait(destination_release,30) ||
           semaphore_signal(destination_done))atomic_store(&failed,1);
        return;
    }
    if(!require_attachment || *k!=key || atomic_exchange(&callback_requested,2)!=1){atomic_store(&failed,1);return;}
    callback_result=roundtrip(1);
    if(semaphore_signal(callback_done))atomic_store(&failed,1);
}
struct priority_result {int before,after,result,error;};
static void *priority_setter(void *argument)
{
    struct priority_result *result=argument;
    result->before=20-__linux_syscall(140,0,0,0,0,0,0);
    *__error()=0;
    result->result=setpriority(0,0,result->before+1);result->error=*__error();
    result->after=20-__linux_syscall(140,0,0,0,0,0,0);
    return 0;
}
static int priority_control(const char *phase)
{
    struct priority_result result={0};pthread_t thread;
    if(pthread_create(&thread,0,priority_setter,&result)||pthread_join(thread,0))return 1;
    printf("priority_mutation phase=%s before=%d after=%d result=%d errno=%d\n",
        phase,result.before,result.after,result.result,result.error);
    return result.result!=-1 || result.error!=45 || result.after!=result.before;
}
static uint64_t pair(uint32_t lo,uint32_t hi){return lo|((uint64_t)hi<<32);}
static void *sender(void *argument)
{
    struct sender_state *state=argument;
    state->reply=state->special?thread_get_special_reply_port():mach_reply_port();
    if(!state->reply){state->result=1;return 0;}
    struct message msg={.payload=0x1122334455667788};
    uint64_t opts=3|0x100|(8ULL<<32);
    if(state->special)opts|=0x4000; /* real MACH_RCV_SYNC_WAIT */
    state->result=mach_msg2_internal(&msg,opts,pair(19|(21<<8),32),pair(service,state->reply),
        pair(0,0x4848),pair(0,state->reply),pair(sizeof(msg),state->special?service:0),5000);
    if(!state->result && (msg.header.id!=0x4849||msg.payload!=0x8877665544332211))state->result=2;
    if(mach_port_destroy(mach_task_self_,state->reply))state->result=3;
    return 0;
}
static long change(uint64_t id,struct xsim_kevent_qos *e,int *error)
{
    struct xsim_kevent_qos receipt={0};
    long r=kevent_id(id,e,1,&receipt,1,0,0,0x403);
    *error=r==1 && (receipt.flags&0x4000)?(int)receipt.data:r?-1:0;
    return r;
}
static void *lifetime_owner(void *unused)
{
    (void)unused;
    struct message msg={0};
    lifetime_result=mach_msg2_internal(&msg,2|0x100|(8ULL<<32),0,0,0,pair(0,service),pair(sizeof(msg),0),5000);
    if(lifetime_result || msg.header.id!=0x4848){lifetime_result=1;return 0;}
    lifetime_reply=msg.header.remote;
    if(priority_refusal && __linux_syscall(141,0,0,19,0,0,0)){lifetime_result=3;return 0;}
    lifetime_result=backend(1,key,lifetime_reply,pthread_mach_thread_np(pthread_self()),0);
    uint64_t state=0,actual[4]={0};
    if(priority_refusal) {
        int nice=20-__linux_syscall(140,0,0,0,0,0,0);
        int valid=validate(lifetime_reply,&state),inspected=backend_inspect(key,actual);
        printf("actual_lower_priority_servicer_nice=%d result=%d state=0x%llx loops=%llu notes=%llu bound=%llu\n",nice,lifetime_result,
            (unsigned long long)state,(unsigned long long)actual[0],(unsigned long long)actual[1],(unsigned long long)actual[3]);
        lifetime_result=lifetime_result!=45 || nice!=19 || valid!=45 || inspected ||
            state!=0x10400040000ULL || actual[0] || actual[1] || actual[2] || actual[3];
    } else if(validate(lifetime_reply,&state)!=45 || backend_inspect(key,actual) ||
       state!=0x10200040000ULL || actual[0]!=1 || actual[1]!=1 || !actual[2] || !actual[3])lifetime_result=2;
    printf("lifetime_attached result=%d state=0x%llx loops=%llu notes=%llu inheritor=%llu bound=%llu\n",
        lifetime_result,(unsigned long long)state,(unsigned long long)actual[0],
        (unsigned long long)actual[1],(unsigned long long)actual[2],(unsigned long long)actual[3]);fflush(0);
    return 0;
}
static int backend_lifetimes(int task_exit)
{
    uint64_t actual[4]={0};
    if(backend_inspect(key,actual) || actual[0] || actual[1] || actual[2] || actual[3])return 20;
    struct sender_state state={.special=1};pthread_t waiting,owner;
    if(pthread_create(&waiting,0,sender,&state))return 21;
    if(task_exit) {
        lifetime_owner(0);
        if(lifetime_result)return 22;
        printf("unclean_task_exit_with_actual_attached_note=1\n");fflush(0);_exit(0);
    }
    if(pthread_create(&owner,0,lifetime_owner,0)||pthread_join(owner,0)||lifetime_result)return 23;
    if(priority_refusal) {
        struct message reply={.payload=0x8877665544332211};
        if(mach_msg2_internal(&reply,1|(8ULL<<32),pair(18,32),pair(lifetime_reply,0),pair(0,0x4849),0,0,0) ||
           pthread_join(waiting,0) || state.result)return 31;
        printf("actual_priority_promotion_required_ENOTSUP45=1 no_linkage_mutation=1 actual_reply=1 cleanup=1\n");
        return 0;
    }
    for(int i=0;i<1000;i++) {
        if(backend_inspect(key,actual))return 24;
        if(!actual[2])break;
        usleep(1000);
    }
    printf("owner_thread_died loops=%llu notes=%llu inheritor=%llu bound=%llu\n",
        (unsigned long long)actual[0],(unsigned long long)actual[1],
        (unsigned long long)actual[2],(unsigned long long)actual[3]);
    if(actual[0]!=1 || actual[1]!=1 || actual[2] || actual[3])return 25;
    int child=fork(),status=-1;
    if(child<0)return 26;
    if(!child) {
        uint64_t inherited[4]={0};
        int error=backend_inspect(key,inherited);
        printf("fork_child_backend error=%d loops=%llu notes=%llu inheritor=%llu bound=%llu\n",error,
            (unsigned long long)inherited[0],(unsigned long long)inherited[1],
            (unsigned long long)inherited[2],(unsigned long long)inherited[3]);fflush(0);
        _exit(error || inherited[0] || inherited[1] || inherited[2] || inherited[3]);
    }
    if(waitpid(child,&status,0)!=child || status)return 27;
    if(backend(3,key,0,pthread_mach_thread_np(pthread_self()),0) || backend_inspect(key,actual) ||
       actual[0]!=1 || actual[1]!=1 || !actual[2] || actual[3]!=1)return 28;
    printf("real_current_thread_rebind=1 donor_revalidated=1 inheritor=%llu\n",(unsigned long long)actual[2]);
    if(backend(2,key,lifetime_reply,0,0))return 29;
    uint64_t raw=0;uint32_t refs=0;
    if(validate(lifetime_reply,&raw)!=45 || raw!=0x10400040000ULL ||
       mach_port_get_refs(mach_task_self_,lifetime_reply,2,&refs) || refs!=1)return 30;
    struct message reply={.payload=0x8877665544332211};
    if(mach_msg2_internal(&reply,1|(8ULL<<32),pair(18,32),pair(lifetime_reply,0),pair(0,0x4849),0,0,0) ||
       pthread_join(waiting,0) || state.result)return 31;
    if(backend(5,key,0,0,0) || backend_inspect(key,actual) || actual[0] || actual[1] || actual[2] || actual[3])return 32;
    printf("real_thread_death_cleanup=1 fork_registry_empty=1 actual_rebind=1 detach_before_reply_state4=1 right_refs1=1 actual_reply=1 task_death_prior_cleanup=1 loops0_notes0_bound0=1\n");
    return 0;
}
static int roundtrip(int special)
{
    struct sender_state state={.special=special};pthread_t thread;
    if(pthread_create(&thread,0,sender,&state))return 1;
    struct message msg={0};
    int recv=mach_msg2_internal(&msg,2|0x100|(8ULL<<32),0,0,0,pair(0,service),pair(sizeof(msg),0),5000);
    if(recv||msg.header.id!=0x4848||msg.payload!=0x1122334455667788)return 2;
    uint32_t reply=msg.header.remote,type=0,refs=0;
    if(mach_port_type(mach_task_self_,reply,&type)||mach_port_get_refs(mach_task_self_,reply,2,&refs))return 3;
    uint64_t target=foreign_servicer && special?destination_key:key;
    word=target;
    struct xsim_kevent_qos e={.ident=reply,.filter=-17,.flags=9,.udata=target,
        .fflags=0x80000100U,.ext={0,(uintptr_t)&word,UINT64_MAX,target}};
    uint64_t port_state=0;
    int validation=validate?validate(reply,&port_state):-1;
    struct xsim_workloop_snapshot initial={0};
    if(special && require_attachment && inspect(target,&initial))return 10;
    int error=-1;long count=change(target,&e,&error);
    printf("server_validation=%d actual_port_state=0x%llx\n",validation,(unsigned long long)port_state);
    printf("sync_ipc special=%d request_id=%d reply_name=%u actual_type=0x%x refs=%u result=%ld receipt=%d\n",
        special,msg.header.id,reply,type,refs,count,error);fflush(0);
    int attachment_error=0;
    if(special && require_attachment) {
        struct xsim_workloop_snapshot attached={0};
        uint64_t linked_state=0;
        int present=inspect(target,&attached);
        int linked_validation=validate?validate(reply,&linked_state):-1;
        uint32_t linked_refs=0;
        int refs_error=mach_port_get_refs(mach_task_self_,reply,2,&linked_refs);
        printf("attachment_required=1 initial_state=0x%llx receipt=%d named_state=%d notes=%u linked_validation=%d linked_state=0x%llx linked_refs=%u refs_error=%d\n",
            (unsigned long long)port_state,error,present,attached.notes,linked_validation,
            (unsigned long long)linked_state,linked_refs,refs_error);
        /* A client-side note alone cannot prove a real server attachment.
         * Match the actual original state-4 special reply and require XNU's
         * WORKLOOP_KNOTE state, retaining the real send-once right. */
        if(port_state!=0x10400040000ULL || error!=(foreign_servicer?45:0) ||
           count!=(foreign_servicer?1:0) || present || attached.notes!=initial.notes+!foreign_servicer ||
           linked_state!=(foreign_servicer?0x10400040000ULL:0x10200040000ULL) ||
           refs_error || linked_refs!=1)attachment_error=8;
        if(foreign_servicer)printf("foreign_servicer_control actual_special_reply=1 truthful_refusal=%d no_linkage_mutation=%d destination_callbacks=%u\n",
            error==45,linked_state==port_state,attached.callbacks);
        if(!attachment_error && !foreign_servicer && priority_control("attached"))attachment_error=11;
    }
    /* No request is consumed by kevent; the actual send-once right must still reply. */
    msg=(struct message){.payload=0x8877665544332211};
    int send=mach_msg2_internal(&msg,1|(8ULL<<32),pair(18,32),pair(reply,0),pair(0,0x4849),0,0,0);
    int join=pthread_join(thread,0);
    printf("actual_reply special=%d send=%d join=%d sender_result=%d\n",special,send,join,state.result);
    if(send||join||state.result||!(type&0x40000)||refs!=1)return 4;
    if(special) {
        /* Diagnostic mode permits a truthful refusal of an eligible port. */
        if(error!=0&&error!=2&&error!=45)return 5;
    }else if(error!=2)return 6; /* XNU excludes ordinary SEND_ONCE rights. */
    if(!error) {
        e.flags=7;e.fflags=0x80000000U;e.ext[1]=0;
        if(change(target,&e,&error)||error)return 7;
    }
    if(special && require_attachment) {
        struct xsim_workloop_snapshot detached={0};
        int present=inspect(target,&detached);
        printf("attachment_cleanup named_state=%d notes=%u\n",present,detached.notes);
        if(present || detached.notes!=initial.notes)attachment_error=9;
    }
    return attachment_error;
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
#ifdef XSIM_WORKLOOP_SIMULATOR
    if(provenance())return 30;
#endif
    if(argc!=2 && argc!=3)return 1;
    int lifetime_mode=0;
    if(argc==3 && !strcmp(argv[2],"--backend-lifetimes"))lifetime_mode=1;
    else if(argc==3 && !strcmp(argv[2],"--backend-task-exit"))lifetime_mode=2;
    else if(argc==3 && !strcmp(argv[2],"--backend-priority-refusal")){lifetime_mode=1;priority_refusal=1;}
    else if(argc==3 && !strcmp(argv[2],"--foreign-servicer-control")){require_attachment=1;foreign_servicer=1;}
    else if(argc==3) {
        if(strcmp(argv[2],"--require-attachment"))return 1;
        require_attachment=1;
    }
    if(getenv("XSIM_SYNC_IPC_OBSERVER_PAUSE")) {
        printf("sync_ipc_probe_observer_ready namespace_pid=%d\n",__linux_syscall(39,0,0,0,0,0,0));fflush(0);
        usleep(5000000);
    }
    void *p=dlopen(argv[1],2);if(!p)return 2;
    inspect=(int (*)(uint64_t,struct xsim_workloop_snapshot *))dlsym(p,"xsim_workloop_inspect");if(!inspect)return 3;
    destroy_loop=(int (*)(uint64_t))dlsym(p,"xsim_workloop_destroy");if(!destroy_loop)return 3;
    struct xsim_workqueue_config config={.version=2,.worker_callback=worker,.workloop_callback=callback};
    if(pthread_workqueue_setup(&config,sizeof(config))||mach_port_allocate(mach_task_self_,1,&service)||
       mach_port_insert_right(mach_task_self_,service,service,20))return 4;
    validate=(int (*)(uint32_t,uint64_t *))dlsym(p,"xsim_workloop_sync_ipc_validate");
    if(lifetime_mode) {
        backend=(int (*)(uint32_t,uint64_t,uint32_t,uint32_t,uint64_t))dlsym(p,"xsim_workloop_sync_ipc_backend_rpc");
        backend_inspect=(int (*)(uint64_t,uint64_t *))dlsym(p,"xsim_workloop_sync_ipc_backend_inspect");
        if(!backend || !backend_inspect || !validate)return 19;
        int error=backend_lifetimes(lifetime_mode==2);
        if(mach_port_destroy(mach_task_self_,service))return 33;
        return error;
    }
    int first=roundtrip(0),second=0;
    if(require_attachment) {
        if(priority_control("before") || semaphore_create(mach_task_self_,&callback_done,0,0))return 12;
        if(foreign_servicer) {
            if(semaphore_create(mach_task_self_,&destination_ready,0,0) ||
               semaphore_create(mach_task_self_,&destination_release,0,0) ||
               semaphore_create(mach_task_self_,&destination_done,0,0))return 16;
            struct xsim_kevent_qos destination={.ident=destination_key,.filter=-17,.flags=1,.fflags=1,
                .qos=(int)_pthread_qos_class_encode(0x15,0,0)};
            int error=0;
            if(change(destination_key,&destination,&error) || error || semaphore_timedwait(destination_ready,30))return 17;
        }
        atomic_store(&callback_requested,1);
        struct xsim_kevent_qos request={.ident=key,.filter=-17,.flags=1,.fflags=1,
            .qos=(int)_pthread_qos_class_encode(0x15,0,0)};
        int error=0;
        if(change(key,&request,&error)||error || semaphore_timedwait(callback_done,30))return 13;
        second=callback_result;
        request.flags=2;
        if(change(key,&request,&error)||error || destroy_loop(key) || semaphore_destroy(mach_task_self_,callback_done))return 14;
        if(foreign_servicer) {
            if(semaphore_signal(destination_release) || semaphore_timedwait(destination_done,30))return 18;
            request.ident=destination_key;
            if(change(destination_key,&request,&error) || error || destroy_loop(destination_key) ||
               semaphore_destroy(mach_task_self_,destination_ready) ||
               semaphore_destroy(mach_task_self_,destination_release) ||
               semaphore_destroy(mach_task_self_,destination_done))return 18;
        }
        if(priority_control("after"))return 15;
    } else second=roundtrip(1);
    struct xsim_workloop_snapshot state={0};int present=inspect(key,&state);
    printf("pid=%d ordinary=%d special=%d named_state=%d notes=%u failure=%d\n",
        getpid(),first,second,present,state.notes,atomic_load(&failed));
    if(mach_port_destroy(mach_task_self_,service)||first||second||atomic_load(&failed))return 5;
    printf("actual_sync_request_reply_threads=1 ordinary_send_once_ENOENT=1 attachment_required=%d cleanup=1\n",require_attachment);
    return 0;
}
