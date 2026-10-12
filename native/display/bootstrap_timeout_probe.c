/* A completed bounded MIG request must not time out a later infinite receive. */
#include "bootstrap_legacy.h"
extern uint32_t mach_task_self_, bootstrap_port;
extern int mach_port_allocate(uint32_t,int,uint32_t *), mach_port_insert_right(uint32_t,uint32_t,uint32_t,int);
extern int mach_port_deallocate(uint32_t,uint32_t), mach_port_destroy(uint32_t,uint32_t);
extern int mach_msg(void *,uint32_t,uint32_t,uint32_t,uint32_t,uint32_t,uint32_t);
extern int pthread_create(void **,const void *,void *(*)(void *),void *), pthread_join(void *,void **);
extern int usleep(unsigned), strcmp(const char *,const char *), printf(const char *,...), fflush(void *);
extern uint64_t mach_absolute_time(void);
struct Header { uint32_t bits,size,remote,local,voucher; int32_t id; };
static uint32_t listener;
static int sender_result;
static void *sender(void *ignored)
{
    (void)ignored;
    usleep(8000000);
    struct Header message={19,24,listener,0,0,0x5853544d};
    sender_result=mach_msg(&message,1|0x10,sizeof(message),0,0,2000,0);
    return 0;
}
int main(int argc,char **argv)
{
    int with_context=argc==1;
    if(argc!=1 && (argc!=2 || strcmp(argv[1],"--without-context"))) return 2;
    uint32_t context=0;
    if(with_context) {
        int result=xsim_bootstrap_legacy_user_context(bootstrap_port,&context);
        printf("actual bounded context acquisition: result=%d context=%u\n",result,context); fflush(0);
        if(result) return 3;
        mach_port_deallocate(mach_task_self_,context);
    }
    if(mach_port_allocate(mach_task_self_,1,&listener) || mach_port_insert_right(mach_task_self_,listener,listener,20)) return 4;
    void *thread=0;
    if(pthread_create(&thread,0,sender,0)) return 5;
    unsigned char bytes[128]={0};
    uint64_t start=mach_absolute_time();
    int result=mach_msg(bytes,2,0,sizeof(bytes),listener,0,0);
    uint64_t elapsed=mach_absolute_time()-start;
    printf("actual infinite receive: options=2 timeout=0 result=0x%x ticks=%llu context_before=%d\n",
           result,(unsigned long long)elapsed,with_context); fflush(0);
    pthread_join(thread,0);
    struct Header *reply=(void *)bytes;
    int passed=!result && !sender_result && reply->size==24 && reply->id==0x5853544d;
    printf("actual delayed sender: result=0x%x exact_payload=%d\n",sender_result,passed); fflush(0);
    mach_port_destroy(mach_task_self_,listener);
    return passed ? 0 : 6;
}
