/* Typed current-process identity requests to the actual kernel state. */
#include "xsim-credentials.h"
extern uint32_t mach_task_self_,mig_get_reply_port(void),task_self_trap(void),mach_reply_port(void);
extern void mig_put_reply_port(uint32_t),mig_dealloc_reply_port(uint32_t);
extern int mach_msg(void *,uint32_t,uint32_t,uint32_t,uint32_t,uint32_t,uint32_t);
extern int mach_port_mod_refs(uint32_t,uint32_t,uint32_t,int32_t);
extern void mach_msg_destroy(void *);
extern long __linux_syscall(long,long,long,long,long,long,long);
struct credential_header {uint32_t bits,size,remote,local,voucher;int32_t id;};
#pragma pack(push,4)
struct credential_request {struct credential_header header;unsigned char ndr[8];uint32_t operation,first,second;};
struct credential_reply {struct credential_header header;unsigned char ndr[8];int32_t code,result;uint32_t value;};
struct thread_request {struct credential_header header;unsigned char ndr[8];uint32_t operation,first,second;uint64_t address,extra;};
#pragma pack(pop)
_Static_assert(sizeof(struct credential_request)==44,"typed credential MIG request");
_Static_assert(sizeof(struct credential_reply)==44,"typed credential MIG reply");
_Static_assert(sizeof(struct thread_request)==60,"thread credential MIG request");
static long credentials(uint32_t operation,uint32_t first,uint32_t second)
{
    union {struct credential_request request;struct credential_reply reply;unsigned char bytes[128];} message={0};
    uint32_t port=mig_get_reply_port();
    uint32_t task=mach_task_self_?mach_task_self_:task_self_trap();
    message.request.header=(struct credential_header){19|(21<<8),44,task,port,0,716209};
    message.request.ndr[4]=1;message.request.operation=operation;message.request.first=first;message.request.second=second;
    int result=mach_msg(&message,1|2,44,sizeof(message),port,0,0);
    if(result) {
        if(result==0x10000002||result==0x10000003||result==0x10000010)mig_put_reply_port(port);
        else mig_dealloc_reply_port(port);
        return -5;
    }
    if(message.reply.header.id!=716309||message.reply.header.remote||(message.reply.header.bits&0x80000000U)||
       message.reply.header.size!=44||message.reply.ndr[4]!=1||message.reply.code) {
        mach_msg_destroy(&message);return -45;
    }
    return message.reply.result?message.reply.result:(long)message.reply.value;
}
long xsim_sys_getuid(void){return credentials(XSIM_GETUID,0,0);}
long xsim_sys_geteuid(void){return credentials(XSIM_GETEUID,0,0);}
long xsim_sys_getgid(void){return credentials(XSIM_GETGID,0,0);}
long xsim_sys_getegid(void){return credentials(XSIM_GETEGID,0,0);}
long xsim_sys_setuid(uint32_t uid){return credentials(XSIM_SETUID,uid,0);}
long xsim_sys_seteuid(uint32_t uid){return credentials(XSIM_SETEUID,uid,0);}
long xsim_sys_setgid(uint32_t gid){return credentials(XSIM_SETGID,gid,0);}
long xsim_sys_setegid(uint32_t gid){return credentials(XSIM_SETEGID,gid,0);}
long xsim_sys_setreuid(uint32_t real,uint32_t effective){return credentials(XSIM_SETREUID,real,effective);}
long xsim_sys_setregid(uint32_t real,uint32_t effective){return credentials(XSIM_SETREGID,real,effective);}

/* Calling-thread requests. The server copies user memory, so a bad address
 * is EFAULT rather than a fault in this library. */
static long send_thread_request(uint32_t task,uint32_t port,uint32_t operation,uint32_t first,uint32_t second,uint64_t address,uint64_t extra)
{
    union {struct thread_request request;struct credential_reply reply;unsigned char bytes[128];} message={0};
    message.request.header=(struct credential_header){19|(21<<8),60,task,port,0,716210};
    message.request.ndr[4]=1;message.request.operation=operation;message.request.first=first;message.request.second=second;
    message.request.address=address;message.request.extra=extra;
    int result=mach_msg(&message,1|2,60,sizeof(message),port,0,0);
    /* Transport failures are distinct from every server errno. */
    if(result)return result==0x10000002||result==0x10000003||result==0x10000010?-0x10000:-0x10001;
    if(message.reply.header.id!=716310||message.reply.header.remote||(message.reply.header.bits&0x80000000U)||
       message.reply.header.size!=44||message.reply.ndr[4]!=1||message.reply.code) {
        mach_msg_destroy(&message);return -45;
    }
    return message.reply.result?message.reply.result:(long)message.reply.value;
}
static long thread_credentials(uint32_t operation,uint32_t first,uint32_t second,uint64_t address,uint64_t extra)
{
    uint32_t port=mig_get_reply_port();
    long result=send_thread_request(mach_task_self_?mach_task_self_:task_self_trap(),port,operation,first,second,address,extra);
    if(result==-0x10000){mig_put_reply_port(port);return -5;}
    if(result==-0x10001){mig_dealloc_reply_port(port);return -5;}
    return result;
}
/* No thread of this image has had an override until settid succeeds; only
 * then can creation or fork need to carry one (overrides end at exec). */
static uint32_t overrides_seen;
long xsim_sys_gettid(uint32_t *uid,uint32_t *gid){return thread_credentials(XSIM_GETTID,0,0,(uintptr_t)uid,(uintptr_t)gid);}
long xsim_sys_settid(uint32_t uid,uint32_t gid)
{
    long result=thread_credentials(XSIM_SETTID,uid,gid,0,0);
    if(!result&&uid!=XSIM_ID_NONE)__atomic_store_n(&overrides_seen,1,__ATOMIC_RELEASE);
    return result;
}
long xsim_sys_getgroups(uint32_t size,uint32_t *groups){return thread_credentials(XSIM_GETGROUPS,size,0,(uintptr_t)groups,0);}
long xsim_sys_setgroups(uint32_t size,const uint32_t *groups){return thread_credentials(XSIM_SETGROUPS,size,0,(uintptr_t)groups,0);}
long xsim_sys_initgroups(uint32_t size,const uint32_t *groups,uint32_t gmuid)
{return thread_credentials(XSIM_INITGROUPS,size,gmuid,(uintptr_t)groups,0);}
#ifndef XSIM_BSDTHREAD_CREATE_POINTER_DELTA
#error build against a checked original bsdthread_create implementation
#endif
/* This library's own workqueue, workloop and manager threads. XNU gives
 * workqueue threads the process credential (kern_fork.c:1340-1346). The
 * creating Linux thread is marked only during its own synchronous creation;
 * a start routine's address says nothing about who created the thread. */
#define CREATORS 64
static long workqueue_creators[CREATORS];
extern int pthread_create(void *,const void *,void *(*)(void *),void *);
int xsim_workqueue_pthread_create(void *thread,void *(*start)(void *),void *argument)
{
    long tid=__linux_syscall(186,0,0,0,0,0,0);
    for(unsigned i=0;i<CREATORS;i++) {
        long expected=0;
        if(__atomic_compare_exchange_n(&workqueue_creators[i],&expected,tid,0,__ATOMIC_ACQ_REL,__ATOMIC_ACQUIRE)) {
            int result=pthread_create(thread,0,start,argument);
            __atomic_store_n(&workqueue_creators[i],0,__ATOMIC_RELEASE);
            return result;
        }
    }
    return 35; /* EAGAIN: never create one unmarked */
}
static int workqueue_creation(void)
{
    long tid=__linux_syscall(186,0,0,0,0,0,0);
    for(unsigned i=0;i<CREATORS;i++)if(__atomic_load_n(&workqueue_creators[i],__ATOMIC_ACQUIRE)==tid)return 1;
    return 0;
}
/* The new thread claims its creator's record by this pthread object when it
 * publishes its handles, before libpthread runs any user code. */
long xsim_sys_bsdthread_create(void *function,void *argument,void *stack,void *pthread,uint32_t flags)
{
    long (*original)(void *,void *,void *,void *,uint32_t)=
        (void *)((uintptr_t)(void *)__linux_syscall+(intptr_t)XSIM_BSDTHREAD_CREATE_POINTER_DELTA);
    int recorded=__atomic_load_n(&overrides_seen,__ATOMIC_ACQUIRE);
    if(recorded) {
        long result=thread_credentials(XSIM_THREAD_CREATE_PREPARE,workqueue_creation(),0,(uintptr_t)pthread,0);
        if(result)return result;
    }
    long result=original(function,argument,stack,pthread,flags);
    if(recorded&&result<0&&result>-4096)thread_credentials(XSIM_THREAD_CREATE_ABORT,0,0,(uintptr_t)pthread,0);
    return result;
}
/* The accepted fork entry keeps its per-fork state on the forking thread's
 * stack; that address names the same fork in the child's copied memory. */
#define FORKS 32
static struct {uintptr_t key;uint64_t token;} forks[FORKS];
static uint32_t unrecorded_forks;
void xsim_credential_fork_prepare(const void *key)
{
    if(!__atomic_load_n(&overrides_seen,__ATOMIC_ACQUIRE))return;
    uint64_t token=0;
    if(thread_credentials(XSIM_FORK_PREPARE,0,0,(uintptr_t)&token,0)||!token)return;
    for(unsigned i=0;i<FORKS;i++) {
        uintptr_t expected=0;
        if(__atomic_compare_exchange_n(&forks[i].key,&expected,(uintptr_t)key,0,__ATOMIC_ACQ_REL,__ATOMIC_ACQUIRE)) {
            forks[i].token=token;return;
        }
    }
    /* A child that cannot find its record reports an unresolved claim. This
     * stays set for the image: later children also fail closed. */
    __atomic_add_fetch(&unrecorded_forks,1,__ATOMIC_ACQ_REL);
    thread_credentials(XSIM_FORK_RETIRE,0,0,token,0);
}
static void fork_child_claim(uint64_t token)
{
    /* The child's IPC space is new. The parent's cached task and reply port
     * names stay invalid here until libSystem reinitializes Mach. */
    uint32_t task=task_self_trap(),port=mach_reply_port();
    if(!task||!port)return;
    send_thread_request(task,port,XSIM_FORK_CLAIM,0,0,token,0);
    mach_port_mod_refs(task,port,1,-1); /* MACH_PORT_RIGHT_RECEIVE */
    mach_port_mod_refs(task,task,0,-1); /* task_self_trap's send reference */
}
void xsim_credential_fork_finish(const void *key,long result)
{
    /* Other parent threads' creation marks are not this child's threads. */
    if(!result)for(unsigned i=0;i<CREATORS;i++)workqueue_creators[i]=0;
    if(!__atomic_load_n(&overrides_seen,__ATOMIC_ACQUIRE))return;
    uint64_t token=0;
    for(unsigned i=0;i<FORKS;i++)if(__atomic_load_n(&forks[i].key,__ATOMIC_ACQUIRE)==(uintptr_t)key) {
        token=forks[i].token;
        if(result){forks[i].token=0;__atomic_store_n(&forks[i].key,0,__ATOMIC_RELEASE);}
        break;
    }
    if(result<0){if(token)thread_credentials(XSIM_FORK_RETIRE,0,0,token,0);return;}
    if(result>0)return; /* the parent's record stays for the child's claim, then expires */
    uint32_t unrecorded=__atomic_load_n(&unrecorded_forks,__ATOMIC_ACQUIRE);
    for(unsigned i=0;i<FORKS;i++){forks[i].key=0;forks[i].token=0;}
    unrecorded_forks=0;
    if(token||unrecorded)fork_child_claim(token);
}
