/* Authored host component: original Mach delivery through the installed queue. */
#include "workloop.h"
#include "mach_msg2.h"
#include <stdatomic.h>
extern int printf(const char *,...);
extern void *dlopen(const char *,int),*dlsym(void *,const char *);
extern int __linux_syscall(int,long,long,long,long,long,long);
extern uint32_t mach_task_self_;
extern int mach_port_allocate(uint32_t,uint32_t,uint32_t *),mach_port_insert_right(uint32_t,uint32_t,uint32_t,uint32_t),mach_port_destroy(uint32_t,uint32_t);
extern int nanosleep(const void *,void *);
extern unsigned long _pthread_qos_class_encode(unsigned int,int,unsigned long);
static atomic_int received;
static uint64_t sent,latency[100];
static unsigned char buffer[256];
static uint64_t now(void){struct {long s,n;} t;if(__linux_syscall(228,1,(long)&t,0,0,0,0))__builtin_trap();return t.s*1000000000ULL+t.n;}
static void callback(uint64_t *id,void **events,int *count)
{(void)id;(void)events;int i=atomic_load(&received);if(*count!=1 || i>=100)__builtin_trap();latency[i]=now()-sent;*count=0;atomic_store(&received,i+1);}
int main(int argc,char **argv)
{
    if(argc!=2)return 1;
    void *h=dlopen(argv[1],2);if(!h)return 2;
    int (*setup)(xsim_workloop_callback,int)=dlsym(h,"xsim_workloop_setup");
    long (*change)(uint64_t,const struct xsim_kevent_qos *,int,struct xsim_kevent_qos *,int,void *,unsigned long *,unsigned int)=dlsym(h,"xsim_sys_kevent_id");
    int (*destroy)(uint64_t)=dlsym(h,"xsim_workloop_destroy");
    if(!setup||!change||!destroy)return 3;
    if(setup(callback,20-__linux_syscall(140,0,0,0,0,0,0)))return 4;
    uint32_t port;if(mach_port_allocate(mach_task_self_,1,&port)||mach_port_insert_right(mach_task_self_,port,port,20))return 5;
    struct xsim_kevent_qos ev={.ident=port,.filter=-8,.flags=0x21,.fflags=6,.qos=(int)_pthread_qos_class_encode(0x15,0,0),.ext={(uintptr_t)buffer,sizeof(buffer)}},receipt;
    if(change(0x887766,&ev,1,&receipt,1,0,0,0x403))return 6;
    for(int i=0;i<100;i++) {
        struct {long s,n;} delay={0,1000000+(i*7919%19000)*1000};nanosleep(&delay,0);
        struct xsim_mach_header msg={0};sent=now();
        if(mach_msg2_internal(&msg,1|(4ULL<<32),19|((uint64_t)sizeof(msg)<<32),port,((uint64_t)77<<32),0,0,0))return 7;
        uint64_t deadline=sent+2000000000ULL;
        while(atomic_load(&received)==i){struct {long s,n;} pause={0,100000};nanosleep(&pause,0);if(now()>deadline){int (*inspect)(uint64_t,struct xsim_workloop_snapshot *)=dlsym(h,"xsim_workloop_inspect");struct xsim_workloop_snapshot snapshot={0};if(inspect)inspect(0x887766,&snapshot);printf("timeout sample=%d error=%d pending=%u callbacks=%u\n",i,snapshot.error,snapshot.pending,snapshot.callbacks);return 8;}}
        printf("send_to_callback_ns=%llu\n",(unsigned long long)latency[i]);
    }
    if(destroy(0x887766))return 9;
    return mach_port_destroy(mach_task_self_,port)?10:0;
}
