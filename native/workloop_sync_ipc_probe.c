/* Real request/reply threads around libdispatch's exact SYNC_IPC kevent. */
#include "workloop.h"
#include "mach_msg2.h"
#include <stdatomic.h>
extern int printf(const char *,...),fflush(void *);
extern int strcmp(const char *,const char *);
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
extern void *dlopen(const char *,int),*dlsym(void *,const char *);
static int (*inspect)(uint64_t,struct xsim_workloop_snapshot *);
static uint32_t service;
static int (*validate)(uint32_t,uint64_t *);
static atomic_int failed;
static int require_attachment;
static uint64_t word;
static const uint64_t key=0xabcdef004848;
struct message {struct xsim_mach_header header;uint64_t payload;unsigned char trailer[128];};
struct sender_state {int special;uint32_t reply;int result;};
static void worker(unsigned long p){(void)p;atomic_store(&failed,1);}
static void callback(uint64_t *k,void **list,int *n)
{(void)k;(void)list;*n=0;atomic_store(&failed,1);}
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
static int roundtrip(int special)
{
    struct sender_state state={.special=special};pthread_t thread;
    if(pthread_create(&thread,0,sender,&state))return 1;
    struct message msg={0};
    int recv=mach_msg2_internal(&msg,2|0x100|(8ULL<<32),0,0,0,pair(0,service),pair(sizeof(msg),0),5000);
    if(recv||msg.header.id!=0x4848||msg.payload!=0x1122334455667788)return 2;
    uint32_t reply=msg.header.remote,type=0,refs=0;
    if(mach_port_type(mach_task_self_,reply,&type)||mach_port_get_refs(mach_task_self_,reply,2,&refs))return 3;
    word=key;
    struct xsim_kevent_qos e={.ident=reply,.filter=-17,.flags=9,.udata=key,
        .fflags=0x80000100U,.ext={0,(uintptr_t)&word,UINT64_MAX,key}};
    uint64_t port_state=0;
    int validation=validate?validate(reply,&port_state):-1;
    int error=-1;long count=change(key,&e,&error);
    printf("server_validation=%d actual_port_state=0x%llx\n",validation,(unsigned long long)port_state);
    printf("sync_ipc special=%d request_id=%d reply_name=%u actual_type=0x%x refs=%u result=%ld receipt=%d\n",
        special,msg.header.id,reply,type,refs,count,error);fflush(0);
    int attachment_error=0;
    if(special && require_attachment) {
        struct xsim_workloop_snapshot attached={0};
        uint64_t linked_state=0;
        int present=inspect(key,&attached);
        int linked_validation=validate?validate(reply,&linked_state):-1;
        uint32_t linked_refs=0;
        int refs_error=mach_port_get_refs(mach_task_self_,reply,2,&linked_refs);
        printf("attachment_required=1 initial_state=0x%llx receipt=%d named_state=%d notes=%u linked_validation=%d linked_state=0x%llx linked_refs=%u refs_error=%d\n",
            (unsigned long long)port_state,error,present,attached.notes,linked_validation,
            (unsigned long long)linked_state,linked_refs,refs_error);
        /* A client-side note alone cannot prove a real server attachment.
         * Match the actual original state-4 special reply and require XNU's
         * WORKLOOP_KNOTE state, retaining the real send-once right. */
        if(port_state!=0x10400040000ULL || error || count || present || attached.notes!=1 ||
           linked_state!=0x10200040000ULL || refs_error || linked_refs!=1)attachment_error=8;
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
        if(change(key,&e,&error)||error)return 7;
    }
    if(special && require_attachment) {
        struct xsim_workloop_snapshot detached={0};
        int present=inspect(key,&detached);
        printf("attachment_cleanup named_state=%d notes=%u\n",present,detached.notes);
        if((present!=0 && present!=2) || detached.notes)attachment_error=9;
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
    if(argc==3) {
        if(strcmp(argv[2],"--require-attachment"))return 1;
        require_attachment=1;
    }
    void *p=dlopen(argv[1],2);if(!p)return 2;
    inspect=(int (*)(uint64_t,struct xsim_workloop_snapshot *))dlsym(p,"xsim_workloop_inspect");if(!inspect)return 3;
    struct xsim_workqueue_config config={.version=2,.worker_callback=worker,.workloop_callback=callback};
    if(pthread_workqueue_setup(&config,sizeof(config))||mach_port_allocate(mach_task_self_,1,&service)||
       mach_port_insert_right(mach_task_self_,service,service,20))return 4;
    validate=(int (*)(uint32_t,uint64_t *))dlsym(p,"xsim_workloop_sync_ipc_validate");
    int first=roundtrip(0),second=roundtrip(1);
    struct xsim_workloop_snapshot state={0};int present=inspect(key,&state);
    printf("pid=%d ordinary=%d special=%d named_state=%d notes=%u failure=%d\n",
        getpid(),first,second,present,state.notes,atomic_load(&failed));
    if(mach_port_destroy(mach_task_self_,service)||first||second||atomic_load(&failed))return 5;
    printf("actual_sync_request_reply_threads=1 ordinary_send_once_ENOENT=1 attachment_required=%d cleanup=1\n",require_attachment);
    return 0;
}
