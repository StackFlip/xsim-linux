/* Real request/reply threads around libdispatch's exact SYNC_IPC kevent. */
#include "workloop.h"
#include "mach_msg2.h"
#include "workloop_sync_ipc_refusal.h"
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
static int foreign_servicer,foreign_attachment,foreign_priority;
static uint32_t destination_mach;
static uint64_t destination_tid;
static const uint64_t destination_key=0xabcdef004849;
static uint32_t destination_ready,destination_release,destination_done;
/* Diagnostic-record controls: the actual refusal and the adapter's record of it. */
static int current_priority,owner_gate;
static uint32_t callback_active,callback_owned,owner_name;
static uint64_t owner_word;
static int waiter_result=-1;
static const uint64_t waiter_ident=0x5157;
static struct xsim_sync_ipc_refusal *refusal;
static int require_record;
struct message {struct xsim_mach_header header;uint64_t payload;unsigned char trailer[128];};
struct sender_state {int special;uint32_t reply;int result,tid;};
static void worker(unsigned long p){(void)p;atomic_store(&failed,1);}
/* Idle-target controls: a servicer of loop key registers its received special
 * reply on another loop with no owner, no active callback and no servicer, as
 * libdispatch _dispatch_mach_ipc_handoff_async does after pushing to the
 * handoff queue's workloop. That loop's own worker then replies. */
static int idle_target,idle_refusal,idle_race;
/* Background controls: runningboardd's measured BIND state. The handoff
 * target's thread request has background QoS (request nice base+4) while the
 * waiting donor stays at base. idle_inherited makes the target's manager,
 * and so its workers, inherit nice 16, which Linux will not lower. */
static int idle_background,idle_inherited;
/* First-touch control: runningboardd's measured request 12/donor 12/servicer
 * 16. The donor is created by main at the process nice. The servicer of key
 * runs a background request, so the adapter itself sets it to base+4; it then
 * names the idle target first and posts that target's default-QoS request. */
static int first_touch;
/* Relink controls: runningboardd's measured attach of a special reply that a
 * servicer already registered on its own loop. While the target loop's
 * servicer runs its callback, the first servicer registers the same reply on
 * the target (branch 6, link state WORKLOOP_KNOTE). relink_refusal raises the
 * target servicer above the donor's nice, so the relink must be refused and
 * must leave the first linkage in place. */
static int relink,relink_refusal;
static uint32_t relink_entered;
static int (*donation)(uint64_t,struct xsim_sync_ipc_bind_detail *);
static struct sender_state first_touch_state={.special=1};
static pthread_t first_touch_thread;
static int (*lineage)(uint64_t,struct xsim_workloop_lineage *);
static struct xsim_workloop_lineage *refused_lineage;
static struct xsim_workloop_lineage target_lineage;
static int target_lineage_error=-1;
static int print_lineage(const char *,uint64_t,struct xsim_workloop_lineage *);
static int idle_servicer_nice=-100;
static uint32_t idle_ready,idle_done,idle_reply;
static int idle_attached,idle_result;
static uint64_t idle_word;
static long change(uint64_t,struct xsim_kevent_qos *,int *);
static uint64_t pair(uint32_t,uint32_t);
static int idle_controls(void);
static void idle_target_callback(void)
{
    uint64_t actual[4]={0};
    uint64_t tid=(unsigned int)__linux_syscall(186,0,0,0,0,0,0);
    if(relink) {
        if(relink_refusal && __linux_syscall(141,0,0,19,0,0,0))idle_result=6;
        if(semaphore_signal(relink_entered))idle_result=7;
    }
    if(semaphore_timedwait(idle_ready,30)){idle_result=1;goto out;}
    if(idle_attached) {
        int checked=backend_inspect(destination_key,actual);
        idle_servicer_nice=20-__linux_syscall(140,0,0,0,0,0,0);
        printf("idle_target_servicer_bound tid=%llu inheritor=%llu notes=%llu bound=%llu nice=%d\n",(unsigned long long)tid,
            (unsigned long long)actual[2],(unsigned long long)actual[1],(unsigned long long)actual[3],idle_servicer_nice);
        if(checked || actual[1]!=1 || actual[2]!=tid)idle_result=2;
        if(first_touch)target_lineage_error=print_lineage("target_worker",destination_key,&target_lineage);
    }
    struct message msg={.payload=0x8877665544332211};
    if(mach_msg2_internal(&msg,1|(8ULL<<32),pair(18,32),pair(idle_reply,0),pair(0,0x4849),0,0,0))idle_result=3;
    if(idle_attached) {
        /* libdispatch _dispatch_sync_ipc_handoff_end on the target workloop. */
        struct xsim_kevent_qos e={.ident=idle_reply,.filter=-17,.flags=7,.fflags=0x80000000U,.udata=destination_key};
        int error=0;
        if(change(destination_key,&e,&error) || error)idle_result=4;
    }
out:
    if(semaphore_signal(idle_done))idle_result=5;
}
static void callback(uint64_t *k,void **list,int *n)
{
    (void)list;*n=0;
    if(idle_target) {
        if(*k==destination_key){idle_target_callback();return;}
        if(*k!=key || atomic_exchange(&callback_requested,2)!=1){atomic_store(&failed,1);return;}
        callback_result=idle_controls();
        if(semaphore_signal(callback_done))atomic_store(&failed,1);
        return;
    }
    if(foreign_servicer && *k==destination_key) {
        destination_mach=pthread_mach_thread_np(pthread_self());
        destination_tid=(unsigned int)__linux_syscall(186,0,0,0,0,0,0);
        if(foreign_priority && __linux_syscall(141,0,0,19,0,0,0))atomic_store(&failed,1);
        if(semaphore_signal(destination_ready) || semaphore_timedwait(destination_release,30) ||
           semaphore_signal(destination_done))atomic_store(&failed,1);
        return;
    }
    if(!require_attachment || *k!=key || atomic_exchange(&callback_requested,2)!=1){atomic_store(&failed,1);return;}
    if(owner_gate && (semaphore_signal(callback_active) || semaphore_timedwait(callback_owned,30)))atomic_store(&failed,1);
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
    state->tid=__linux_syscall(186,0,0,0,0,0,0);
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
/* A real waiter discovers the main thread as the loop owner while the
 * servicer's callback is active, then the owner ends ownership and wakes it. */
static void *ownership_waiter(void *unused)
{
    (void)unused;
    struct xsim_kevent_qos e={.ident=waiter_ident,.filter=-17,.flags=9,.fflags=4|0x80,
        .ext={0,(uintptr_t)&owner_word,UINT64_MAX,owner_word}};
    change(key,&e,&waiter_result);
    return 0;
}
static pthread_t owner_waiter;
static int own_loop(void)
{
    owner_name=pthread_mach_thread_np(pthread_self());owner_word=owner_name;
    if(semaphore_timedwait(callback_active,30) || pthread_create(&owner_waiter,0,ownership_waiter,0))return 1;
    for(int i=0;i<3000;i++) {
        struct xsim_workloop_snapshot state={0};
        if(!inspect(key,&state) && state.owner==owner_name) {
            printf("loop_owner_discovered owner=%u\n",owner_name);fflush(0);
            return semaphore_signal(callback_owned)!=0;
        }
        usleep(1000);
    }
    return 2;
}
static int release_owner(void)
{
    struct xsim_kevent_qos e={.ident=waiter_ident,.filter=-17,.flags=0xa,.fflags=8|0x20};
    int error=0;struct xsim_workloop_snapshot state={0};
    if(change(key,&e,&error) || error || pthread_join(owner_waiter,0) || waiter_result)return 1;
    if(inspect(key,&state) || state.owner)return 2;
    printf("loop_owner_released=1 waiter_result=%d\n",waiter_result);return 0;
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
    /* After the donor thread starts, the actual servicer raises its own
     * Linux nice above the donor's, as an inherited callback nice would. */
    if(special && current_priority && __linux_syscall(141,0,0,19,0,0,0))return 15;
    uint64_t target=foreign_servicer && special?destination_key:key;
    word=target;
    struct xsim_kevent_qos e={.ident=reply,.filter=-17,.flags=9,.udata=target,
        .fflags=0x80000100U,.ext={0,(uintptr_t)&word,UINT64_MAX,target}};
    uint64_t port_state=0;
    int validation=validate?validate(reply,&port_state):-1;
    struct xsim_workloop_snapshot initial={0};
    if(special && require_attachment && inspect(target,&initial))return 10;
    uint64_t recorded=refusal?refusal->count:0;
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
        int diagnosed=current_priority || owner_gate;
        int refused=(foreign_servicer && !foreign_attachment) || diagnosed;
        if(port_state!=0x10400040000ULL || error!=(refused?45:0) ||
           count!=(refused?1:0) || present || attached.notes!=initial.notes+!refused ||
           linked_state!=(refused?0x10400040000ULL:0x10200040000ULL) ||
           refs_error || linked_refs!=1)attachment_error=8;
        if(foreign_attachment) {
            uint64_t actual[4]={0};
            int checked=backend_inspect(target,actual);
            uint32_t caller=pthread_mach_thread_np(pthread_self());
            printf("foreign_attachment caller_mach=%u target_mach=%u target_tid=%llu inheritor=%llu actual_link=%d retained_notes=%llu\n",
                caller,destination_mach,(unsigned long long)destination_tid,(unsigned long long)actual[2],
                linked_state==0x10200040000ULL,(unsigned long long)actual[1]);
            if(checked || caller==destination_mach || actual[2]!=destination_tid || actual[1]!=1)attachment_error=12;
        }
        if(foreign_servicer)printf("foreign_servicer_control actual_special_reply=1 truthful_refusal=%d no_linkage_mutation=%d destination_callbacks=%u\n",
            error==45,linked_state==port_state,attached.callbacks);
        if(!attachment_error && !refused && priority_control("attached"))attachment_error=11;
        if(diagnosed && !refusal)printf("refusal_record_absent=1\n");
        else if(diagnosed) {
            struct xsim_sync_ipc_refusal r=*refusal;
            uint32_t self=pthread_mach_thread_np(pthread_self());
            int tid=__linux_syscall(186,0,0,0,0,0,0);
            printf("sync_ipc_refusal_record count=%llu branch=%d error=%d gate=0x%x ident=%llu flags=0x%x fflags=0x%x owner=%u servicer=%u current=%u validation=%d state=0x%llx backend=%d inspect=%d/%llu/%llu/%llu/%llu tid=%d servicer_tid=%d nice=%d servicer_nice=%d\n",
                (unsigned long long)r.count,r.branch,r.error,r.gate,(unsigned long long)r.ident,r.flags,r.fflags,
                r.owner,r.servicer,r.current,r.validation,(unsigned long long)r.port_state,r.backend,r.inspect_error,
                (unsigned long long)r.inspect[0],(unsigned long long)r.inspect[1],(unsigned long long)r.inspect[2],
                (unsigned long long)r.inspect[3],r.current_tid,r.servicer_tid,20-r.current_priority,20-r.servicer_priority);
            int common=r.magic!=XSIM_SYNC_IPC_REFUSAL_MAGIC || r.version!=XSIM_SYNC_IPC_REFUSAL_VERSION ||
                r.count!=recorded+1 || r.error!=45 || r.ident!=reply || r.flags!=9 || r.fflags!=0x80000100U ||
                r.current!=self || r.servicer!=self || r.active!=1 || r.validation!=45 ||
                r.port_state!=0x10400040000ULL || r.current_tid!=tid || r.servicer_tid!=tid;
            int shape=owner_gate?
                r.branch!=XSIM_SYNC_IPC_BRANCH_GATE || r.gate!=XSIM_SYNC_IPC_GATE_OWNER || r.owner!=owner_name ||
                    r.backend!=-1 || r.inspect_error!=-1:
                r.branch!=XSIM_SYNC_IPC_BRANCH_BACKEND || r.gate || r.owner || r.backend!=45 || r.inspect_error ||
                    r.inspect[0] || r.inspect[1] || r.current_priority!=1 || r.servicer_priority!=1;
            if(common || shape)attachment_error=13;
        }
    }
    /* Accepted answers (0, ENOENT) are never recorded. */
    if(refusal && !foreign_servicer && !(special && (current_priority || owner_gate)) && refusal->count!=recorded)attachment_error=14;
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

/* Direct-backend controls isolate target admission and retained donation from
 * callback bookkeeping. The public foreign callback mode separately proves
 * that kevent_id forwards the actual bound destination. */
extern int mach_msg(void *,uint32_t,uint32_t,uint32_t,uint32_t,uint32_t,uint32_t);
extern int task_get_special_port(uint32_t,int,uint32_t *),task_set_special_port(uint32_t,int,uint32_t);
struct held_target {uint32_t ready,release,mach;uint64_t tid;int nice,result;};
static void *hold_target(void *argument)
{
    struct held_target *target=argument;
    target->mach=pthread_mach_thread_np(pthread_self());
    target->tid=(unsigned int)__linux_syscall(186,0,0,0,0,0,0);
    if(target->nice && __linux_syscall(141,0,0,target->nice,0,0,0))target->result=1;
    if(semaphore_signal(target->ready) || semaphore_timedwait(target->release,10))target->result=2;
    return 0;
}
static int start_target(struct held_target *target,pthread_t *thread)
{
    return semaphore_create(mach_task_self_,&target->ready,0,0) ||
        semaphore_create(mach_task_self_,&target->release,0,0) ||
        pthread_create(thread,0,hold_target,target) || semaphore_timedwait(target->ready,10) || target->result;
}
static int finish_target(struct held_target *target,pthread_t thread)
{
    return semaphore_signal(target->release) || pthread_join(thread,0) || target->result ||
        semaphore_destroy(mach_task_self_,target->ready) || semaphore_destroy(mach_task_self_,target->release);
}
static int receive_request(struct sender_state *state,pthread_t *thread,uint32_t *reply)
{
    struct message request={0};
    if(pthread_create(thread,0,sender,state))return 1;
    int result=mach_msg2_internal(&request,2|0x100|(8ULL<<32),0,0,0,pair(0,service),pair(sizeof(request),0),5000);
    *reply=request.header.remote;
    return result || request.header.id!=0x4848 || request.payload!=0x1122334455667788;
}
static int finish_request(uint32_t reply,pthread_t thread,struct sender_state *state)
{
    struct message response={.payload=0x8877665544332211};
    return mach_msg2_internal(&response,1|(8ULL<<32),pair(18,32),pair(reply,0),pair(0,0x4849),0,0,0) ||
        pthread_join(thread,0) || state->result;
}
static int rejected_target(uint32_t reply,uint32_t target,const char *label)
{
    uint64_t raw=0,actual[4]={0};uint32_t refs=0;
    int error=backend(1,key,reply,target,0);
    int invalid=error!=45 || validate(reply,&raw)!=45 || raw!=0x10400040000ULL ||
        backend_inspect(key,actual) || actual[0] || actual[1] || actual[2] || actual[3] ||
        mach_port_get_refs(mach_task_self_,reply,2,&refs) || refs!=1;
    printf("target_rejected kind=%s target=%u result=%d state=0x%llx notes=%llu inheritor=%llu refs=%u no_mutation=%d\n",
        label,target,error,(unsigned long long)raw,(unsigned long long)actual[1],(unsigned long long)actual[2],refs,!invalid);fflush(0);
    return invalid;
}
struct transferred_thread {
    struct xsim_mach_header header;
    uint32_t count;
    struct {uint32_t name,pad;uint16_t pad2;uint8_t disposition,type;} port;
    uint32_t sender;
    unsigned char trailer[128];
};
static int foreign_task_target(uint32_t reply)
{
    uint32_t inbox=0;
    if(mach_port_allocate(mach_task_self_,1,&inbox) || mach_port_insert_right(mach_task_self_,inbox,inbox,20))return 1;
    /* Fork inherits task special ports rather than the parent's IPC names.
     * Use the same genuine seatbelt-port rendezvous as fileport_probe.c. */
    if(task_set_special_port(mach_task_self_,7,inbox))return 5;
    int child=fork();if(child<0)return 2;
    if(!child) {
        uint32_t inherited=0;
        if(task_get_special_port(mach_task_self_,7,&inherited) || !inherited)_exit(10);
        struct transferred_thread message={.header={.bits=0x80000000U|19U|(21U<<8),.size=44,.remote=inherited,.local=mach_reply_port(),.id=0x5353},
            .count=1,.port={.name=pthread_mach_thread_np(pthread_self()),.disposition=19},.sender=(uint32_t)getpid()};
        uint32_t ack=message.header.local;
        int error=mach_msg(&message,3|0x100,44,sizeof(message),ack,5000,0);
        _exit(error || message.header.id!=0x5354);
    }
    struct transferred_thread received={0};
    if(mach_msg(&received,2|0x100,0,sizeof(received),inbox,5000,0) ||
       received.header.id!=0x5353 || received.count!=1 || received.sender==(uint32_t)getpid())return 3;
    int refused=rejected_target(reply,received.port.name,"foreign_task");
    struct xsim_mach_header ack={.bits=18,.size=sizeof(ack),.remote=received.header.remote,.id=0x5354};
    int status=-1;
    if(mach_msg(&ack,1,sizeof(ack),0,0,0,0) || waitpid(child,&status,0)!=child || status ||
       mach_port_destroy(mach_task_self_,received.port.name) || mach_port_destroy(mach_task_self_,inbox))return 4;
    return refused;
}
struct attach_from_thread {uint32_t reply,target;int result;};
static void *attach_elsewhere(void *argument)
{
    struct attach_from_thread *request=argument;
    request->result=backend(1,key,request->reply,request->target,0);
    return 0;
}
static int foreign_backend_controls(int race,int task_exit)
{
    struct held_target target={0};pthread_t target_thread,waiting;
    struct sender_state sender_state={.special=1};uint32_t reply=0;
    if(start_target(&target,&target_thread))return 40;
    if(receive_request(&sender_state,&waiting,&reply))return 41;
    if(race) {
        unsigned int attached=0,refused=0;
        for(int i=0;i<16;i++) {
            struct attach_from_thread request={.reply=reply,.target=target.mach};pthread_t attaching;
            if(pthread_create(&attaching,0,attach_elsewhere,&request) || finish_target(&target,target_thread) || pthread_join(attaching,0))return 42;
            if(request.result!=0 && request.result!=45)return 43;
            if(request.result==0)++attached;else ++refused;
            uint64_t actual[4]={0};
            if(backend_inspect(key,actual) || actual[2] || actual[3])return 44;
            if(actual[1] && backend(2,key,reply,0,0))return 45;
            if(backend(5,key,0,0,0))return 46;
            if(i!=15) {target=(struct held_target){0};if(start_target(&target,&target_thread))return 47;}
        }
        if(finish_request(reply,waiting,&sender_state))return 48;
        printf("foreign_attach_exit_race_iterations=16 attached=%u refused=%u dead_target_never_retained=1 actual_reply=1 cleanup=1\n",attached,refused);return 0;
    }
    if(!task_exit) {
        if(rejected_target(reply,0x7fffff03U,"missing") || rejected_target(reply,service,"non_thread"))return 49;
        int transferred=foreign_task_target(reply);
        if(transferred){printf("foreign_task_control_error=%d\n",transferred);fflush(0);return 49;}
        uint32_t dead=target.mach;
        if(finish_target(&target,target_thread) || rejected_target(reply,dead,"dead"))return 50;
        target=(struct held_target){0};if(start_target(&target,&target_thread))return 51;
    }
    struct attach_from_thread request={.reply=reply,.target=target.mach};pthread_t attaching;
    if(pthread_create(&attaching,0,attach_elsewhere,&request) || pthread_join(attaching,0) || request.result)return 52;
    uint64_t actual[4]={0},raw=0;
    if(backend_inspect(key,actual) || actual[0]!=1 || actual[1]!=1 || actual[2]!=target.tid || actual[3]!=1 ||
       validate(reply,&raw)!=45 || raw!=0x10200040000ULL)return 53;
    printf("attaching_caller_joined=1 target_tid=%llu actual_inheritor=%llu real_link=1 notes1=1\n",
        (unsigned long long)target.tid,(unsigned long long)actual[2]);fflush(0);
    if(task_exit){printf("foreign_target_unclean_task_exit_with_attached_note=1\n");fflush(0);_exit(0);}
    if(finish_target(&target,target_thread))return 54;
    for(int i=0;i<1000;i++) {
        if(backend_inspect(key,actual))return 55;
        if(!actual[2])break;
        usleep(1000);
    }
    if(actual[0]!=1 || actual[1]!=1 || actual[2] || actual[3])return 56;
    printf("foreign_target_joined=1 inheritor0=1 retained_note1=1\n");
    int child=fork(),status=-1;if(child<0)return 57;
    if(!child) {uint64_t state[4]={0};_exit(backend_inspect(key,state) || state[0] || state[1] || state[2] || state[3]);}
    if(waitpid(child,&status,0)!=child || status)return 58;
    if(backend(3,key,0,pthread_mach_thread_np(pthread_self()),0) || backend_inspect(key,actual) ||
       actual[2]!=(unsigned int)__linux_syscall(186,0,0,0,0,0,0) || actual[1]!=1 || actual[3]!=1)return 59;
    if(backend(2,key,reply,0,0) || backend(5,key,0,0,0) || validate(reply,&raw)!=45 || raw!=0x10400040000ULL ||
       finish_request(reply,waiting,&sender_state) || backend_inspect(key,actual) || actual[0] || actual[1] || actual[2] || actual[3])return 60;
    printf("foreign_target_lifetimes=1 caller_exit_preserves_target=1 target_death_unbinds=1 fork_registry_empty=1 donor_revalidated_rebind=1 detach=1 actual_reply=1 loops0_notes0_bound0=1\n");
    return 0;
}

/* One handoff on the servicer of key. poke_first follows libdispatch: the
 * push's thread request on the target precedes the SYNC_IPC registration,
 * so whether the target's worker is already bound is a race. Otherwise the
 * registration deterministically sees the target idle. */
static int idle_handoff(int poke_first,int *bound_at_registration,int *receipt)
{
    struct sender_state state={.special=1};pthread_t thread;uint32_t reply=0;
    if(receive_request(&state,&thread,&reply))return 60;
    uint64_t initial=0,linked=0,actual[4]={0};
    int validation=validate(reply,&initial);
    struct xsim_kevent_qos request={.ident=destination_key,.filter=-17,.flags=1,.fflags=1,
        .qos=(int)_pthread_qos_class_encode(0x15,0,0)};
    int error=0;
    if(poke_first && (change(destination_key,&request,&error) || error))return 61;
    struct xsim_workloop_snapshot before={0};
    int existed=inspect(destination_key,&before);
    idle_word=destination_key;
    struct xsim_kevent_qos e={.ident=reply,.filter=-17,.flags=9,.udata=destination_key,
        .fflags=0x80000100U,.ext={0,(uintptr_t)&idle_word,UINT64_MAX,destination_key}};
    uint64_t recorded=refusal?refusal->count:0;
    long count=change(destination_key,&e,receipt);
    int linked_validation=validate(reply,&linked),checked=backend_inspect(destination_key,actual);
    uint32_t self=pthread_mach_thread_np(pthread_self());int tid=__linux_syscall(186,0,0,0,0,0,0);
    *bound_at_registration=!checked && actual[2]!=0;
    printf("idle_target_sync_ipc poke_first=%d caller_mach=%u caller_tid=%d reply=%u target_named=%d target_callbacks=%u "
        "validation=%d initial_state=0x%llx result=%ld receipt=%d linked_validation=%d linked_state=0x%llx "
        "backend=%d loops=%llu notes=%llu inheritor=%llu bound=%llu\n",
        poke_first,self,tid,reply,existed,before.callbacks,validation,(unsigned long long)initial,count,*receipt,
        linked_validation,(unsigned long long)linked,checked,(unsigned long long)actual[0],(unsigned long long)actual[1],
        (unsigned long long)actual[2],(unsigned long long)actual[3]);fflush(0);
    int invalid=validation!=45 || initial!=0x10400040000ULL || checked;
    if(*receipt==0)invalid|=count!=0 || linked!=0x10200040000ULL || actual[1]!=1 ||
        (refusal && refusal->count!=recorded);
    else if(*receipt==45) {
        invalid|=count!=1 || linked!=initial || actual[1];
        if(refusal) {
            struct xsim_sync_ipc_refusal r=*refusal;
            printf("idle_target_refusal_record count=%llu branch=%d error=%d gate=0x%x loop=0x%llx ident=%llu flags=0x%x "
                "fflags=0x%x owner=%u servicer=%u active=%d sched=%d current=%u validation=%d backend=%d state=0x%llx "
                "tid=%d servicer_tid=%d\n",(unsigned long long)r.count,r.branch,r.error,r.gate,(unsigned long long)r.loop_id,
                (unsigned long long)r.ident,r.flags,r.fflags,r.owner,r.servicer,r.active,r.sched_priority,r.current,
                r.validation,r.backend,(unsigned long long)r.port_state,r.current_tid,r.servicer_tid);
            if(!poke_first)invalid|=r.count!=recorded+1 || r.branch!=XSIM_SYNC_IPC_BRANCH_GATE || r.error!=45 ||
                r.gate!=(XSIM_SYNC_IPC_GATE_INACTIVE|XSIM_SYNC_IPC_GATE_NO_SERVICER) || r.loop_id!=destination_key ||
                r.ident!=reply || r.flags!=9 || r.fflags!=0x80000100U || r.xflags || r.owner || r.servicer || r.active ||
                r.sched_priority || r.current!=self || r.validation!=45 || r.backend!=-1 ||
                r.port_state!=0x10400040000ULL || r.current_tid!=tid || r.servicer_tid;
        }
    } else invalid=1;
    idle_attached=*receipt==0;idle_reply=reply;idle_result=0;
    if(!poke_first && (change(destination_key,&request,&error) || error))return 62;
    if(semaphore_signal(idle_ready) || semaphore_timedwait(idle_done,30) || idle_result)return 63;
    if(pthread_join(thread,0) || state.result)return 64;
    /* The target's worker unbinds after its callback; then the server loop
     * with no notes is released. */
    for(int i=0;i<1000;i++) {
        if(backend_inspect(destination_key,actual))return 65;
        if(!actual[0] && !actual[2])break;
        usleep(1000);
    }
    printf("idle_target_handoff_done receipt=%d actual_reply=1 sender_result=%d loops=%llu notes=%llu inheritor=%llu bound=%llu\n",
        *receipt,state.result,(unsigned long long)actual[0],(unsigned long long)actual[1],
        (unsigned long long)actual[2],(unsigned long long)actual[3]);fflush(0);
    if(actual[0] || actual[1] || actual[2] || actual[3])return 66;
    return invalid?67:0;
}
/* This process's Linux threads, read with raw syscalls (no adapter help). */
static int linux_threads(int *tids,int capacity)
{
    int fd=__linux_syscall(2,(long)"/proc/self/task",0x10000,0,0,0,0),count=0;
    if(fd<0)return fd;
    unsigned char buffer[4096];
    for(;;) {
        int n=__linux_syscall(217,fd,(long)buffer,sizeof(buffer),0,0,0);
        if(n<=0){if(n<0)count=n;break;}
        for(int at=0;at<n;) {
            unsigned short length=*(unsigned short *)(buffer+at+16);
            const char *name=(const char *)buffer+at+19;int tid=0;
            for(;*name>='0' && *name<='9';name++)tid=tid*10+(*name-'0');
            if(tid && count<capacity)tids[count++]=tid;
            at+=length;
        }
    }
    __linux_syscall(3,fd,0,0,0,0,0);
    return count;
}
/* /proc here is the container's: its TIDs are not this namespace's, so read
 * each thread's nice (stat field 19) and namespace TIDs (NSpid) from it. */
static int read_task_file(int tid,const char *leaf,char *buffer,int size)
{
    char path[64];int at=0;const char *prefix="/proc/self/task/";
    for(const char *c=prefix;*c;)path[at++]=*c++;
    char digits[12];int n=0;for(int v=tid;v;v/=10)digits[n++]=(char)('0'+v%10);
    while(n)path[at++]=digits[--n];
    path[at++]='/';for(const char *c=leaf;*c;)path[at++]=*c++;path[at]=0;
    int fd=__linux_syscall(2,(long)path,0,0,0,0,0);if(fd<0)return fd;
    int length=__linux_syscall(0,fd,(long)buffer,size-1,0,0,0);
    __linux_syscall(3,fd,0,0,0,0,0);
    if(length<0)return length;
    buffer[length]=0;return length;
}
static void print_thread(const char *label,int tid)
{
    char stat[512],status[2048];int nice=-100;const char *nspid="?";
    if(read_task_file(tid,"stat",stat,sizeof(stat))>0) {
        char *close=0;for(char *c=stat;*c;c++)if(*c==')')close=c;
        if(close) {
            /* After ") ": state is field 3, nice is field 19. */
            char *c=close+2;for(int field=3;field<19 && *c;c++)if(*c==' ')field++;
            int sign=1;if(*c=='-'){sign=-1;c++;}
            nice=0;for(;*c>='0' && *c<='9';c++)nice=nice*10+(*c-'0');nice*=sign;
        }
    }
    if(read_task_file(tid,"status",status,sizeof(status))>0) {
        for(char *c=status;*c;c++)if(c[0]=='N' && c[1]=='S' && c[2]=='p' && c[3]=='i' && c[4]=='d' && c[5]==':') {
            nspid=c+6;while(*nspid=='\t')nspid++;
            char *end=(char *)nspid;while(*end && *end!='\n'){if(*end=='\t')*end=',';end++;}*end=0;break;
        }
    }
    printf("%s_new_thread tid=%d nice=%d nspid=%s\n",label,tid,nice,nspid);
}
static void print_new_threads(const char *label,const int *before,int nbefore,const int *after,int nafter)
{
    int fresh=0;
    for(int i=0;i<nafter;i++) {
        int seen=0;for(int j=0;j<nbefore;j++)seen|=before[j]==after[i];
        if(seen)continue;
        ++fresh;print_thread(label,after[i]);
    }
    printf("%s_threads before=%d after=%d new=%d\n",label,nbefore,nafter,fresh);fflush(0);
}
static int print_lineage(const char *label,uint64_t id,struct xsim_workloop_lineage *l)
{
    if(!lineage){printf("%s_lineage absent=1\n",label);fflush(0);return -1;}
    int error=lineage(id,l);
    printf("%s_lineage error=%d requester_tid=%d requester_nice=%d creator_tid=%d creator_nice=%d manager_tid=%d manager_nice=%d "
        "worker_tid=%d worker_start_nice=%d worker_asked_nice=%d worker_setpriority=%d worker_nice=%d workers=%u\n",label,error,
        l->requester_tid,l->requester_nice,l->creator_tid,l->creator_nice,l->manager_tid,l->manager_nice,l->worker_tid,
        l->worker_start_nice,l->worker_asked_nice,l->worker_setpriority,l->worker_nice,l->workers);fflush(0);
    return error;
}
struct inherited_registration {uint32_t reply;long count;int receipt,nice,raise;};
/* The registration creates the target loop, so its manager inherits this
 * thread's nice. Raising nice needs no privilege. */
static void *register_target(void *argument)
{
    struct inherited_registration *r=argument;
    if(r->raise && __linux_syscall(141,0,0,16,0,0,0))r->nice=-100;
    else r->nice=20-__linux_syscall(140,0,0,0,0,0,0);
    struct xsim_kevent_qos e={.ident=r->reply,.filter=-17,.flags=9,.udata=destination_key,
        .fflags=0x80000100U,.ext={0,(uintptr_t)&idle_word,UINT64_MAX,destination_key}};
    r->count=change(destination_key,&e,&r->receipt);
    return 0;
}
static int background_handoff(void)
{
    struct sender_state local={.special=1},*donor=first_touch?&first_touch_state:&local;
    struct sender_state state;pthread_t thread;uint32_t reply=0;
    if(first_touch) {
        /* The donor was created by main before key's request was posted. */
        struct message request={0};
        int received=mach_msg2_internal(&request,2|0x100|(8ULL<<32),0,0,0,pair(0,service),pair(sizeof(request),0),5000);
        reply=request.header.remote;thread=first_touch_thread;
        if(received || request.header.id!=0x4848 || request.payload!=0x1122334455667788)return 80;
    } else if(receive_request(&local,&thread,&reply))return 80;
    uint64_t initial=0,actual[4]={0};
    int validation=validate(reply,&initial);
    idle_word=destination_key;
    struct inherited_registration r={.reply=reply,.receipt=-1,.raise=idle_inherited};
    uint64_t recorded=refusal?refusal->count:0;
    int threads_before[256],threads_after[256],nbefore=0,nafter=0;
    if(first_touch) {
        struct xsim_workloop_lineage key_lineage={0};
        print_lineage("key_servicer",key,&key_lineage);
        printf("first_touch_caller tid=%d nice=%d donor_tid=%d donor_nice=%d\n",(int)__linux_syscall(186,0,0,0,0,0,0),
            20-__linux_syscall(140,0,0,0,0,0,0),donor->tid,20-__linux_syscall(140,0,donor->tid,0,0,0,0));fflush(0);
        nbefore=linux_threads(threads_before,256);
    }
    if(idle_inherited) {
        pthread_t helper;
        if(pthread_create(&helper,0,register_target,&r) || pthread_join(helper,0))return 81;
    } else register_target(&r);
    if(first_touch) {
        nafter=linux_threads(threads_after,256);
        if(nbefore<0 || nafter<0)printf("target_manager_threads error=%d/%d\n",nbefore,nafter);
        else print_new_threads("target_manager",threads_before,nbefore,threads_after,nafter);
        struct xsim_workloop_lineage created={0};
        print_lineage("target_created",destination_key,&created);
    }
    state=*donor;
    int checked=backend_inspect(destination_key,actual);
    int donor_nice=20-__linux_syscall(140,0,state.tid,0,0,0,0);
    printf("background_target_sync_ipc inherited=%d registering_nice=%d reply=%u validation=%d initial_state=0x%llx result=%ld "
        "receipt=%d backend=%d loops=%llu notes=%llu inheritor=%llu donor_tid=%d donor_nice=%d\n",idle_inherited,r.nice,reply,
        validation,(unsigned long long)initial,r.count,r.receipt,checked,(unsigned long long)actual[0],
        (unsigned long long)actual[1],(unsigned long long)actual[2],state.tid,donor_nice);fflush(0);
    if(validation!=45 || initial!=0x10400040000ULL || r.count || r.receipt || checked || actual[1]!=1 || actual[2] ||
       r.nice!=(idle_inherited?16:first_touch?donor_nice+4:donor_nice))return 82;
    idle_attached=1;idle_reply=reply;idle_result=0;
    struct xsim_kevent_qos request={.ident=destination_key,.filter=-17,.flags=1,.fflags=1,
        .qos=(int)_pthread_qos_class_encode(first_touch?0x15:0x09,0,0)};
    int error=0;
    if(change(destination_key,&request,&error) || error || semaphore_signal(idle_ready))return 83;
    if(!semaphore_timedwait(idle_done,8)) {
        if(pthread_join(thread,0))return 84;
        state=*donor;
        for(int i=0;i<1000;i++) {
            if(backend_inspect(destination_key,actual))return 85;
            if(!actual[0] && !actual[2])break;
            usleep(1000);
        }
        printf("background_target_handoff_done callback=1 servicer_nice=%d donor_nice=%d actual_reply=%d sender_result=%d "
            "records=%llu loops=%llu notes=%llu inheritor=%llu bound=%llu\n",idle_servicer_nice,donor_nice,!state.result,state.result,
            (unsigned long long)(refusal?refusal->count-recorded:0),(unsigned long long)actual[0],(unsigned long long)actual[1],
            (unsigned long long)actual[2],(unsigned long long)actual[3]);fflush(0);
        if(idle_result || state.result || idle_servicer_nice>donor_nice || (refusal && refusal->count!=recorded) ||
           actual[0] || actual[1] || actual[2] || actual[3])return 86;
        /* Lineage, when the adapter has it: the manager and worker started at
         * the donor's (process) nice although a nice-16 thread named the loop. */
        if(first_touch && lineage && (target_lineage_error || target_lineage.requester_nice!=r.nice ||
           target_lineage.creator_tid==target_lineage.requester_tid || target_lineage.creator_nice!=donor_nice ||
           target_lineage.manager_nice!=donor_nice || target_lineage.worker_start_nice!=donor_nice ||
           target_lineage.worker_asked_nice!=donor_nice || target_lineage.worker_setpriority))return 88;
        return 0;
    }
    /* No callback within 8 s: the sender's own 5 s receive bound has passed. */
    struct xsim_workloop_snapshot snapshot={0};
    int present=inspect(destination_key,&snapshot);
    if(pthread_join(thread,0))return 87;
    state=*donor;
    printf("background_target_stall callback=0 sender_result=0x%x present=%d loop_error=%d callbacks=%u pending=%u\n",
        state.result,present,snapshot.error,snapshot.callbacks,snapshot.pending);
    if(refusal && refusal->count!=recorded) {
        struct xsim_sync_ipc_refusal x=*refusal;
        printf("background_bind_refusal_record version=%u count=%llu branch=%d error=%d backend=%d bind_check=%d ident=%llu "
            "request_nice=%d asked_nice=%d setpriority=%d servicer=%u current=%u owner=%u active=%d servicer_tid=%d servicer_nice=%d "
            "donor_tid=%u donor_nice=%d turnstile=%d base_pri=%d inspect=%d/%llu/%llu/%llu/%llu base_nice=%d\n",
            x.version,(unsigned long long)x.count,x.branch,x.error,x.backend,x.bind_check,(unsigned long long)x.ident,
            (int)x.flags-20,(int)x.xflags-20,(int)(uint32_t)x.port_state,x.servicer,x.current,x.owner,x.active,x.servicer_tid,
            20-x.servicer_priority,x.bind_donor_tid,x.validation>0?20-x.validation:-100,x.bind_turnstile&0xff,x.bind_turnstile>>8,
            x.inspect_error,(unsigned long long)x.inspect[0],(unsigned long long)x.inspect[1],(unsigned long long)x.inspect[2],
            (unsigned long long)x.inspect[3],x.base_nice);
    } else printf("background_bind_refusal_record absent=1\n");
    if(first_touch) {
        if(refused_lineage) {
            struct xsim_workloop_lineage *l=refused_lineage;
            printf("refused_lineage requester_tid=%d requester_nice=%d creator_tid=%d creator_nice=%d manager_tid=%d manager_nice=%d "
                "worker_tid=%d worker_start_nice=%d worker_asked_nice=%d worker_setpriority=%d worker_nice=%d workers=%u\n",
                l->requester_tid,l->requester_nice,l->creator_tid,l->creator_nice,l->manager_tid,l->manager_nice,l->worker_tid,
                l->worker_start_nice,l->worker_asked_nice,l->worker_setpriority,l->worker_nice,l->workers);
        } else printf("refused_lineage absent=1\n");
        fflush(0);
    }
    /* libdispatch _dispatch_sync_ipc_handoff_end; the sender's port is gone. */
    struct xsim_kevent_qos end={.ident=reply,.filter=-17,.flags=7,.fflags=0x80000000U,.udata=destination_key};
    int end_receipt=0;long end_count=change(destination_key,&end,&end_receipt);
    int checked_after=backend_inspect(destination_key,actual);
    int destroyed=mach_port_destroy(mach_task_self_,reply);
    printf("background_target_stall_cleanup end_result=%ld end_receipt=%d backend=%d loops=%llu notes=%llu inheritor=%llu "
        "bound=%llu reply_destroy=%d\n",end_count,end_receipt,checked_after,(unsigned long long)actual[0],
        (unsigned long long)actual[1],(unsigned long long)actual[2],(unsigned long long)actual[3],destroyed);fflush(0);
    return 70;
}
static int linked_donors(uint64_t id)
{
    struct xsim_sync_ipc_bind_detail d={-1,0,-1,-1,-1,-1,-1,-1};
    return donation(id,&d)?-1:d.check;
}
static int relinked_handoff(int iteration)
{
    struct sender_state state={.special=1};pthread_t thread;uint32_t reply=0;
    if(receive_request(&state,&thread,&reply))return 90;
    uint32_t self=pthread_mach_thread_np(pthread_self());
    int tid=__linux_syscall(186,0,0,0,0,0,0);
    uint64_t initial=0,first=0,relinked=0,kept=0,own[4]={0},target[4]={0};
    int validation=validate(reply,&initial);
    /* libdispatch _dispatch_sync_ipc_handoff_begin on this servicer's own loop. */
    word=key;
    struct xsim_kevent_qos begin={.ident=reply,.filter=-17,.flags=9,.udata=key,
        .fflags=0x80000100U,.ext={0,(uintptr_t)&word,UINT64_MAX,key}};
    int own_receipt=-1;long own_count=change(key,&begin,&own_receipt);
    int first_validation=validate(reply,&first),own_checked=backend_inspect(key,own);
    int own_donors=linked_donors(key);
    printf("relink_first iteration=%d caller_mach=%u caller_tid=%d reply=%u validation=%d initial_state=0x%llx result=%ld "
        "receipt=%d linked_state=0x%llx backend=%d loops=%llu notes=%llu inheritor=%llu bound=%llu linked_donors=%d\n",
        iteration,self,tid,reply,validation,(unsigned long long)initial,own_count,own_receipt,(unsigned long long)first,
        own_checked,(unsigned long long)own[0],(unsigned long long)own[1],(unsigned long long)own[2],
        (unsigned long long)own[3],own_donors);fflush(0);
    if(validation!=45 || initial!=0x10400040000ULL || own_count || own_receipt || first_validation!=45 ||
       first!=0x10200040000ULL || own_checked || own[1]!=1 || own[2]!=(uint64_t)tid || own_donors!=1)return 91;
    /* The target's servicer is bound and active in its callback. */
    struct xsim_kevent_qos request={.ident=destination_key,.filter=-17,.flags=1,.fflags=1,
        .qos=(int)_pthread_qos_class_encode(0x15,0,0)};
    int error=0;
    if(change(destination_key,&request,&error) || error || semaphore_timedwait(relink_entered,30))return 92;
    idle_word=destination_key;
    struct xsim_kevent_qos e={.ident=reply,.filter=-17,.flags=9,.udata=destination_key,
        .fflags=0x80000100U,.ext={0,(uintptr_t)&idle_word,UINT64_MAX,destination_key}};
    uint64_t recorded=refusal?refusal->count:0;
    int receipt=-1;long count=change(destination_key,&e,&receipt);
    int relinked_validation=validate(reply,&relinked);
    int target_checked=backend_inspect(destination_key,target),own_after=backend_inspect(key,own);
    int old_donors=linked_donors(key),new_donors=linked_donors(destination_key);
    printf("relink_target iteration=%d result=%ld receipt=%d validation=%d state=0x%llx target_backend=%d target_loops=%llu "
        "target_notes=%llu target_inheritor=%llu bound=%llu own_backend=%d own_notes=%llu own_inheritor=%llu "
        "old_linked_donors=%d new_linked_donors=%d records=%llu\n",iteration,count,receipt,relinked_validation,
        (unsigned long long)relinked,target_checked,(unsigned long long)target[0],(unsigned long long)target[1],
        (unsigned long long)target[2],(unsigned long long)target[3],own_after,(unsigned long long)own[1],
        (unsigned long long)own[2],old_donors,new_donors,(unsigned long long)(refusal?refusal->count-recorded:0));
    if(refusal && refusal->count!=recorded) {
        struct xsim_sync_ipc_refusal r=*refusal;
        printf("relink_refusal_record count=%llu branch=%d error=%d validation=%d backend=%d gate=0x%x loop=0x%llx ident=%llu "
            "flags=0x%x fflags=0x%x xflags=0x%x owner=%u servicer=%u current=%u active=%d sched=%d state=0x%llx "
            "inspect=%d/%llu/%llu/%llu/%llu tid=%d nice=%d servicer_tid=%d servicer_nice=%d base_nice=%d\n",
            (unsigned long long)r.count,r.branch,r.error,r.validation,r.backend,r.gate,(unsigned long long)r.loop_id,
            (unsigned long long)r.ident,r.flags,r.fflags,r.xflags,r.owner,r.servicer,r.current,r.active,r.sched_priority,
            (unsigned long long)r.port_state,r.inspect_error,(unsigned long long)r.inspect[0],(unsigned long long)r.inspect[1],
            (unsigned long long)r.inspect[2],(unsigned long long)r.inspect[3],r.current_tid,20-r.current_priority,
            r.servicer_tid,20-r.servicer_priority,r.base_nice);
    }
    fflush(0);
    int invalid=relinked_validation!=45 || relinked!=0x10200040000ULL || target_checked || own_after || own[1]!=1;
    int refused=receipt==45;
    if(receipt==0)invalid|=relink_refusal || count || target[1]!=1 || !target[2] || target[2]==(uint64_t)tid ||
        old_donors!=0 || new_donors!=1 || (refusal && refusal->count!=recorded);
    else if(refused) {
        invalid|=count!=1 || target[1] || target[2] || old_donors!=1 || new_donors!=0;
        if(refusal) {
            struct xsim_sync_ipc_refusal r=*refusal;
            invalid|=r.count!=recorded+1 || r.branch!=XSIM_SYNC_IPC_BRANCH_BACKEND || r.error!=45 || r.validation!=45 ||
                r.backend!=45 || r.gate || r.loop_id!=destination_key || r.ident!=reply || r.flags!=9 ||
                r.fflags!=0x80000100U || r.xflags || r.owner || !r.servicer || r.servicer==self || r.current!=self ||
                r.active!=1 || r.sched_priority || r.port_state!=0x10200040000ULL || r.inspect_error ||
                r.inspect[1] || r.inspect[2] || r.current_tid!=tid || r.servicer_tid==tid;
        }
    } else invalid=1;
    /* libdispatch _dispatch_sync_ipc_handoff_end on the first loop, before the
     * reply: the stale knote's detach must not break the target's linkage. */
    struct xsim_kevent_qos end={.ident=reply,.filter=-17,.flags=7,.fflags=0x80000000U,.udata=key};
    int end_receipt=-1;long end_count=change(key,&end,&end_receipt);
    int kept_validation=validate(reply,&kept),own_end=backend_inspect(key,own);
    int kept_donors=linked_donors(destination_key);
    printf("relink_stale_teardown iteration=%d result=%ld receipt=%d validation=%d state=0x%llx own_backend=%d own_notes=%llu "
        "target_linked_donors=%d\n",iteration,end_count,end_receipt,kept_validation,(unsigned long long)kept,own_end,
        (unsigned long long)own[1],kept_donors);fflush(0);
    if(end_count || end_receipt || kept_validation!=45 || own_end || own[1])invalid=1;
    if(receipt==0)invalid|=kept!=0x10200040000ULL || kept_donors!=1;
    else invalid|=kept!=0x10400040000ULL || kept_donors!=0;
    idle_attached=receipt==0;idle_reply=reply;idle_result=0;
    if(semaphore_signal(idle_ready) || semaphore_timedwait(idle_done,30) || idle_result)return 93;
    if(pthread_join(thread,0) || state.result)return 94;
    for(int i=0;i<1000;i++) {
        if(backend_inspect(destination_key,target))return 95;
        if(!target[1] && !target[2])break;
        usleep(1000);
    }
    printf("relink_handoff_done iteration=%d receipt=%d actual_reply=1 sender_result=%d target_notes=%llu target_inheritor=%llu\n",
        iteration,receipt,state.result,(unsigned long long)target[1],(unsigned long long)target[2]);fflush(0);
    if(target[1] || target[2])return 96;
    if(invalid)return 97;
    return refused && !relink_refusal?71:0;
}
static int idle_controls(void)
{
    int bound=0,receipt=-1;
    if(relink) {
        /* Two iterations: a second relink of a fresh reply after full teardown. */
        for(int i=1;i<=(relink_refusal?1:2);i++) {
            int error=relinked_handoff(i);
            if(error)return error;
        }
        return 0;
    }
    if(idle_background)return background_handoff();
    if(!idle_race) {
        int error=idle_handoff(0,&bound,&receipt);
        if(error)return error;
        if(receipt!=(idle_refusal?45:0) || bound)return 68;
        printf("idle_target_%s=1 caller_is_other_loop_servicer=1 target_owner0_active0_servicer0=1\n",
            idle_refusal?"truthful_refusal_branch4_gate6":"unbound_attachment_then_target_worker_bind");
        return 0;
    }
    unsigned int attached=0,refused=0,bound_count=0;
    for(int i=0;i<16;i++) {
        int error=idle_handoff(1,&bound,&receipt);
        if(error)return error;
        if(receipt==0)++attached;else ++refused;
        bound_count+=bound;
    }
    printf("idle_target_race iterations=16 attached=%u refused=%u bound_at_registration=%u\n",attached,refused,bound_count);
    return refused?69:0;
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
    else if(argc==3 && !strcmp(argv[2],"--foreign-backend-controls"))lifetime_mode=3;
    else if(argc==3 && !strcmp(argv[2],"--foreign-death-race"))lifetime_mode=4;
    else if(argc==3 && !strcmp(argv[2],"--foreign-task-exit"))lifetime_mode=5;
    else if(argc==3 && !strcmp(argv[2],"--foreign-servicer-control")){require_attachment=1;foreign_servicer=1;}
    else if(argc==3 && !strcmp(argv[2],"--require-foreign-attachment")){require_attachment=1;foreign_servicer=1;foreign_attachment=1;}
    else if(argc==3 && !strcmp(argv[2],"--foreign-priority-refusal")){require_attachment=1;foreign_servicer=1;foreign_priority=1;}
    else if(argc==3 && !strcmp(argv[2],"--current-priority-refusal")){require_attachment=1;current_priority=1;}
    else if(argc==3 && !strcmp(argv[2],"--owner-gate-refusal")){require_attachment=1;owner_gate=1;}
    else if(argc==3 && !strcmp(argv[2],"--idle-target-refusal")){require_attachment=1;idle_target=1;idle_refusal=1;}
    else if(argc==3 && !strcmp(argv[2],"--require-idle-target-attachment")){require_attachment=1;idle_target=1;}
    else if(argc==3 && !strcmp(argv[2],"--idle-target-race")){require_attachment=1;idle_target=1;idle_race=1;}
    else if(argc==3 && !strcmp(argv[2],"--background-target-handoff")){require_attachment=1;idle_target=1;idle_background=1;}
    else if(argc==3 && !strcmp(argv[2],"--background-servicer-first-touch")){require_attachment=1;idle_target=1;idle_background=1;first_touch=1;}
    else if(argc==3 && !strcmp(argv[2],"--background-inherited-refusal")){require_attachment=1;idle_target=1;idle_background=1;idle_inherited=1;}
    else if(argc==3 && !strcmp(argv[2],"--relinked-reply-handoff")){require_attachment=1;idle_target=1;relink=1;}
    else if(argc==3 && !strcmp(argv[2],"--relinked-reply-priority-refusal")){require_attachment=1;idle_target=1;relink=1;relink_refusal=1;}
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
    /* Optional: releases before v66 have no lineage. */
    lineage=(int (*)(uint64_t,struct xsim_workloop_lineage *))dlsym(p,"xsim_workloop_lineage");
    refused_lineage=(struct xsim_workloop_lineage *)dlsym(p,"xsim_workloop_refused_lineage");
    struct xsim_workqueue_config config={.version=2,.worker_callback=worker,.workloop_callback=callback};
    if(pthread_workqueue_setup(&config,sizeof(config))||mach_port_allocate(mach_task_self_,1,&service)||
       mach_port_insert_right(mach_task_self_,service,service,20))return 4;
    validate=(int (*)(uint32_t,uint64_t *))dlsym(p,"xsim_workloop_sync_ipc_validate");
    refusal=(struct xsim_sync_ipc_refusal *)dlsym(p,"xsim_workloop_sync_ipc_refusal");
    require_record=getenv("XSIM_SYNC_IPC_REQUIRE_RECORD")!=0;
    if(require_record && !refusal)return 19;
    if(owner_gate && (semaphore_create(mach_task_self_,&callback_active,0,0) ||
       semaphore_create(mach_task_self_,&callback_owned,0,0)))return 16;
    if(idle_target && (semaphore_create(mach_task_self_,&idle_ready,0,0) ||
       semaphore_create(mach_task_self_,&idle_done,0,0)))return 16;
    if(relink && semaphore_create(mach_task_self_,&relink_entered,0,0))return 16;
    if(lifetime_mode || foreign_attachment || idle_target) {
        backend=(int (*)(uint32_t,uint64_t,uint32_t,uint32_t,uint64_t))dlsym(p,"xsim_workloop_sync_ipc_backend_rpc");
        backend_inspect=(int (*)(uint64_t,uint64_t *))dlsym(p,"xsim_workloop_sync_ipc_backend_inspect");
        if(!backend || !backend_inspect || !validate)return 19;
    }
    if(relink) {
        donation=(int (*)(uint64_t,struct xsim_sync_ipc_bind_detail *))dlsym(p,"xsim_workloop_sync_ipc_donation");
        if(!donation)return 19;
    }
    if(lifetime_mode) {
        int error=lifetime_mode>=3?foreign_backend_controls(lifetime_mode==4,lifetime_mode==5):backend_lifetimes(lifetime_mode==2);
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
        if(first_touch) {
            printf("first_touch_main tid=%d nice=%d\n",(int)__linux_syscall(186,0,0,0,0,0,0),20-__linux_syscall(140,0,0,0,0,0,0));
            fflush(0);
            if(pthread_create(&first_touch_thread,0,sender,&first_touch_state))return 13;
        }
        struct xsim_kevent_qos request={.ident=key,.filter=-17,.flags=1,.fflags=1,
            .qos=(int)_pthread_qos_class_encode(first_touch?0x09:0x15,0,0)};
        int error=0;
        if(change(key,&request,&error)||error)return 13;
        if(owner_gate && own_loop())return 20;
        if(semaphore_timedwait(callback_done,30))return 13;
        if(owner_gate && release_owner())return 21;
        second=callback_result;
        request.flags=2;
        if(change(key,&request,&error)||error || destroy_loop(key) || semaphore_destroy(mach_task_self_,callback_done))return 14;
        if(idle_background && second==70) {
            /* Measured stall: report the latched target's teardown as is. */
            request.ident=destination_key;
            long deleted=change(destination_key,&request,&error);
            struct xsim_workloop_snapshot latched={0};
            int named=inspect(destination_key,&latched),destroyed=destroy_loop(destination_key);
            uint64_t actual[4]={0};int checked=backend_inspect(destination_key,actual);
            printf("background_stall_teardown request_delete=%ld receipt=%d named=%d loop_error=%d destroy=%d backend=%d "
                "loops=%llu notes=%llu inheritor=%llu bound=%llu\n",deleted,error,named,latched.error,destroyed,checked,
                (unsigned long long)actual[0],(unsigned long long)actual[1],(unsigned long long)actual[2],
                (unsigned long long)actual[3]);
            printf("pid=%d special=70 measured_bind_stall=1\n",getpid());fflush(0);
            return 70;
        }
        if(idle_target) {
            /* The target loop exists while its thread request note is registered. */
            request.ident=destination_key;
            if(change(destination_key,&request,&error) || error || destroy_loop(destination_key) ||
               semaphore_destroy(mach_task_self_,idle_ready) || semaphore_destroy(mach_task_self_,idle_done))return 18;
            if(relink && semaphore_destroy(mach_task_self_,relink_entered))return 18;
        }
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
    for(int i=0;present==0 && i<1000;i++) {
        usleep(1000);present=inspect(key,&state);
    }
    printf("pid=%d ordinary=%d special=%d named_state=%d notes=%u failure=%d\n",
        getpid(),first,second,present,state.notes,atomic_load(&failed));
    if(present!=2)return 34;
    if((foreign_servicer || idle_target) && inspect(destination_key,&state)!=2)return 35;
    if(idle_target) {
        uint64_t actual[4]={0};
        if(backend_inspect(destination_key,actual) || actual[0] || actual[1] || actual[2] || actual[3])return 36;
        printf("idle_target_public_queues_absent=1 backend_loops0_notes0_bound0=1\n");
    }
    if(foreign_attachment) {
        uint64_t actual[4]={0};
        if(backend_inspect(destination_key,actual) || actual[0] || actual[1] || actual[2] || actual[3])return 36;
        printf("foreign_public_queues_absent=1 backend_loops0_notes0_bound0=1\n");
    }
    if(relink && second==71) {
        /* Measured relink refusal: every resource was still torn down. */
        if(mach_port_destroy(mach_task_self_,service)||first||atomic_load(&failed))return 5;
        printf("relinked_attach_refused=1 cleanup=1\n");return 71;
    }
    if(mach_port_destroy(mach_task_self_,service)||first||second||atomic_load(&failed))return 5;
    printf("actual_sync_request_reply_threads=1 ordinary_send_once_ENOENT=1 attachment_required=%d cleanup=1\n",require_attachment);
    /* Lets a record-only observer read the adapter record from a live process. */
    if(getenv("XSIM_SYNC_IPC_HOLD")){printf("sync_ipc_probe_holding pid=%d\n",__linux_syscall(39,0,0,0,0,0,0));fflush(0);usleep(20000000);}
    return 0;
}
