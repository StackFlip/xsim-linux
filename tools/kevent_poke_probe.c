/* Reproduce libdispatch 0x23e3b's raw workloop poke without a retry loop. */
#include "workqueue.h"
extern int printf(const char *, ...);
extern int *__error(void);
extern int pthread_workqueue_setup(const struct xsim_workqueue_config *, size_t);
extern int kevent_id(uint64_t,const struct xsim_kevent_qos *,int,struct xsim_kevent_qos *,int,void *,unsigned long *,unsigned int);
extern unsigned long _pthread_qos_class_encode(unsigned int,int,unsigned long);
static void worker(unsigned long priority) {(void)priority;}
static void callback(uint64_t *id,void **events,int *count) {(void)id;(void)events;*count=0;}
int main(void) {
    struct xsim_workqueue_config config={.version=2,.worker_callback=worker,.workloop_callback=callback};
    int setup=pthread_workqueue_setup(&config,sizeof(config));
    printf("setup=%d\n",setup);if(setup)return 1;
    for(unsigned int i=0;i<66;i++) {
        uint64_t id=0xabc000+i, state=1;
        struct xsim_kevent_qos event={.ident=id,.filter=-17,.flags=5,
            .qos=(int)_pthread_qos_class_encode(0x15,0,0),.udata=id,.fflags=0x111,
            .ext={0,(uintptr_t)&state,0x3700000001ULL,1}},receipt={0};
        *__error()=0;
        int result=kevent_id(id,&event,1,&receipt,1,0,0,0x403);
        int error=*__error();
        printf("poke=%u id=%llx filter=%d flags=%x fflags=%x result=%d errno=%d receipt=%lld\n",
            i+1,(unsigned long long)id,event.filter,event.flags,event.fflags,result,error,(long long)receipt.data);
        if(result<0)return error==12?12:2;
        if(result && receipt.data)return 3;
    }
    return 0;
}
