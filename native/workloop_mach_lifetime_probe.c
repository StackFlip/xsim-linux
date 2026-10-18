/* A real Mach receive stays owned until a disabled DISPATCH2 registration's
 * deletion is acknowledged. No Apple object layouts are used by this probe. */
#include "workloop.h"
#include "mach_msg2.h"
#include <stdatomic.h>
extern int printf(const char *,...),fflush(void *),pthread_workqueue_setup(const struct xsim_workqueue_config *,size_t);
extern int kevent_id(uint64_t,const struct xsim_kevent_qos *,int,struct xsim_kevent_qos *,int,void *,unsigned long *,unsigned int);
extern int *__error(void);
extern uint32_t mach_task_self_;
extern int semaphore_create(uint32_t,uint32_t *,int,int),semaphore_signal(uint32_t),semaphore_wait(uint32_t),semaphore_timedwait(uint32_t,uint64_t),semaphore_destroy(uint32_t,uint32_t);
extern int mach_port_allocate(uint32_t,uint32_t,uint32_t *),mach_port_insert_right(uint32_t,uint32_t,uint32_t,uint32_t),mach_port_destroy(uint32_t,uint32_t);
extern unsigned long _pthread_qos_class_encode(unsigned int,int,unsigned long);
extern void *dlsym(void *,const char *);
static const uint64_t key=0xabc44321,token=0x12345678;
static uint32_t port,entered,resume,done;
static atomic_int calls,failure;
static int mode;
static void worker(unsigned long priority){(void)priority;atomic_store(&failure,1);}
static void callback(uint64_t *id,void **list,int *count)
{
    int call=atomic_fetch_add(&calls,1);
    struct xsim_kevent_qos *event=*list;
    if(*id!=key || *count!=1 || event->filter!=-8 || event->ident!=port || event->udata!=token)atomic_store(&failure,1);
    printf("mach_callback=%d flags=0x%x fflags=0x%x udata=%llx\n",call,event->flags,event->fflags,(unsigned long long)event->udata);fflush(0);
    if(call==0) {
        if(event->fflags || !event->ext[0])atomic_store(&failure,1);
        semaphore_signal(entered);semaphore_wait(resume);
    } else if(call==1) {
        if(mode==4) {
            if(event->flags!=0x181 || event->fflags || !event->ext[0] ||
               ((struct xsim_mach_header *)(uintptr_t)event->ext[0])->id!=1988)atomic_store(&failure,1);
        } else if(event->flags!=0x192 || event->fflags || event->ext[0] || event->ext[1])atomic_store(&failure,1);
        semaphore_signal(done);
    } else atomic_store(&failure,1);
    *count=0;
}
int main(int argc,char **argv)
{
    mode=argc>1?argv[1][0]-'0':0;
    int oneshot=mode==1 || mode==2 || mode==5;
    struct xsim_workqueue_config config={.version=2,.worker_callback=worker,.workloop_callback=callback};
    if(pthread_workqueue_setup(&config,sizeof(config)) || semaphore_create(mach_task_self_,&entered,0,0) ||
       semaphore_create(mach_task_self_,&resume,0,0) || semaphore_create(mach_task_self_,&done,0,0) ||
       mach_port_allocate(mach_task_self_,1,&port) || mach_port_insert_right(mach_task_self_,port,port,20))return 2;
    struct xsim_kevent_qos change={.ident=port,.filter=-8,.flags=oneshot?0x195:0x185,.fflags=0x07000a0e,
        .qos=(int)_pthread_qos_class_encode(0x15,0,0x80000000UL),.udata=token},receipt={0};
    if(mode==5) {change.flags=0x395;change.fflags=0x0700020e;}
    if(kevent_id(key,&change,1,&receipt,1,0,0,0x403))return 3;
    struct xsim_mach_header message={0};
    if(mach_msg2_internal(&message,1|(4ULL<<32),19|((uint64_t)sizeof(message)<<32),port,((uint64_t)1987<<32),0,0,0) || semaphore_timedwait(entered,10))return 4;
    int result=0;
    if(mode==3) {
        change.flags=0x82;change.udata=token+1;
        result=kevent_id(key,&change,1,&receipt,1,0,0,0x403);
        printf("wrong_udata_delete_count=%d receipt_errno=%lld expected_errno=2\n",result,(long long)receipt.data);fflush(0);
        if(result!=1 || !(receipt.flags&0x4000) || receipt.data!=2)return 5;
        change.udata=token;
    }
    if(mode!=2 && mode!=4) {
        change.flags=mode==5?0x192:0x82;
        result=kevent_id(key,&change,1,&receipt,1,0,0,0x403);
        printf("disabled_dispatch2_delete_count=%d receipt_flags=0x%x receipt_errno=%lld expected_errno=36\n",result,receipt.flags,(long long)receipt.data);fflush(0);
        if(result!=1 || !(receipt.flags&0x4000) || receipt.data!=36) {
            semaphore_signal(resume);return 5;
        }
    }
    /* Neither deferred deletion nor its terminal acknowledgement may consume
     * the next real message from the still-owned receive right. */
    if(mach_msg2_internal(&message,1|(4ULL<<32),19|((uint64_t)sizeof(message)<<32),port,((uint64_t)1988<<32),0,0,0))return 5;
    change.flags=0x184;
    result=kevent_id(key,&change,1,&receipt,1,0,0,0x403);
    printf("deferred_delete_reenable=%d\n",result);fflush(0);
    semaphore_signal(resume);
    if(result || semaphore_timedwait(done,10) || atomic_load(&failure) || atomic_load(&calls)!=2)return 6;
    if(mode==4) {
        change.flags=0x186;
        result=kevent_id(key,&change,1,&receipt,1,0,0,0x403);
        printf("normal_rearm_second_real_message=1 delete_enable_ack=%d\n",result);fflush(0);
        if(result)return 6;
    } else {
        unsigned char received[128]={0};
        result=mach_msg2_internal(received,2|0x100,0,0,0,(uint64_t)port<<32,sizeof(received),1000);
        printf("post_ack_real_receive=%d preserved_message_id=%d\n",result,((struct xsim_mach_header *)received)->id);fflush(0);
        if(result || ((struct xsim_mach_header *)received)->id!=1988)return 6;
    }
    int (*destroy)(uint64_t)=dlsym((void *)(intptr_t)-2,"xsim_workloop_destroy");
    if(!destroy || destroy(key) || mach_port_destroy(mach_task_self_,port) ||
       semaphore_destroy(mach_task_self_,entered) || semaphore_destroy(mach_task_self_,resume) || semaphore_destroy(mach_task_self_,done))return 7;
    printf("real_mach_dispatch2_deferred_delete=1 callback_lifetime_preserved=1 terminal_ack=1 cleanup=1\n");return 0;
}
