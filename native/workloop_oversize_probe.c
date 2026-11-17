/* Deliberately leave an oversized Mach message queued after its callback. */
#include "workloop.h"
#include "mach_msg2.h"
#include <stdatomic.h>
extern int printf(const char *,...);
extern void *dlopen(const char *,int),*dlsym(void *,const char *);
extern int __linux_syscall(int,long,long,long,long,long,long);
extern uint32_t mach_task_self_;
extern unsigned long _pthread_qos_class_encode(unsigned int,int,unsigned long);
extern int mach_port_allocate(uint32_t,uint32_t,uint32_t *),mach_port_insert_right(uint32_t,uint32_t,uint32_t,uint32_t),mach_port_destroy(uint32_t,uint32_t);
extern int nanosleep(const void *,void *);
static atomic_int callbacks,wrong;
static unsigned char buffer[128];
static void callback(uint64_t *id,void **events,int *count)
{
    (void)id;for(int i=0;i<*count;i++)if(((struct xsim_kevent_qos *)*events)[i].fflags!=0x10004004U)atomic_fetch_add(&wrong,1);
    atomic_fetch_add(&callbacks,1);*count=0;
}
int main(int argc,char **argv)
{
    if(argc!=2)return 1;void *h=dlopen(argv[1],2);if(!h)return 2;
    int (*setup)(xsim_workloop_callback,int)=dlsym(h,"xsim_workloop_setup");
    long (*change)(uint64_t,const struct xsim_kevent_qos *,int,struct xsim_kevent_qos *,int,void *,unsigned long *,unsigned int)=dlsym(h,"xsim_sys_kevent_id");
    int (*destroy)(uint64_t)=dlsym(h,"xsim_workloop_destroy");
    if(!setup||!change||!destroy||setup(callback,20-__linux_syscall(140,0,0,0,0,0,0)))return 3;
    uint32_t port;if(mach_port_allocate(mach_task_self_,1,&port)||mach_port_insert_right(mach_task_self_,port,port,20))return 4;
    struct xsim_kevent_qos ev={.ident=port,.filter=-8,.flags=0x21,.fflags=6,.qos=(int)_pthread_qos_class_encode(0x15,0,0),.ext={(uintptr_t)buffer,sizeof(buffer)}},receipt;
    if(change(0x887767,&ev,1,&receipt,1,0,0,0x403))return 5;
    struct {struct xsim_mach_header header;char bytes[1024];} msg={0};
    if(mach_msg2_internal(&msg,1|(4ULL<<32),19|((uint64_t)sizeof(msg)<<32),port,((uint64_t)78<<32),0,0,0))return 6;
    struct {long s,n;} wait={0,200000000};nanosleep(&wait,0);
    int count=atomic_load(&callbacks);printf("oversize_callbacks_in_200ms=%d wrong_result=%d\n",count,atomic_load(&wrong));
    if(destroy(0x887767)||mach_port_destroy(mach_task_self_,port))return 7;
    return count==1 && !atomic_load(&wrong)?0:11;
}
