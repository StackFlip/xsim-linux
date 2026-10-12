/* A successful finite Mach wait must not time out a later infinite wait. */
#include <stdint.h>
#include <stddef.h>
extern uint32_t mach_task_self_;
extern int mach_port_allocate(uint32_t,int,uint32_t *),mach_port_insert_right(uint32_t,uint32_t,uint32_t,int);
extern int mach_port_destroy(uint32_t,uint32_t),mach_msg(void *,uint32_t,uint32_t,uint32_t,uint32_t,uint32_t,uint32_t);
extern int pthread_create(void **,const void *,void *(*)(void *),void *),pthread_join(void *,void **);
extern int usleep(unsigned int),printf(const char *,...),fflush(void *);
struct timeval {long seconds,microseconds;};
extern int gettimeofday(struct timeval *,void *);
struct message {uint32_t bits,size,remote,local,voucher;int32_t id;uint32_t payload;};
static uint32_t port;
static int send_error;
static long long milliseconds(void)
{struct timeval now;gettimeofday(&now,0);return now.seconds*1000LL+now.microseconds/1000;}
static void *sender(void *unused)
{
    (void)unused;
    for(unsigned int i=0;i<2;++i){
        usleep(i?1200000:100000);
        struct message message={19,sizeof(message),port,0,0,0x58535400+(int)i,0xabc00000U+i};
        int result=mach_msg(&message,1,sizeof(message),0,0,0,0);
        if(result){send_error=result;break;}
    }
    return 0;
}
int main(void)
{
    if(mach_port_allocate(mach_task_self_,1,&port)||mach_port_insert_right(mach_task_self_,port,port,20))return 1;
    void *thread=0;
    if(pthread_create(&thread,0,sender,0))return 2;
    union {struct message message;unsigned char storage[256];} buffer={0};
    long long start=milliseconds();
    int first=mach_msg(&buffer,2|0x100,0,sizeof(buffer),port,500,0);
    long long first_elapsed=milliseconds()-start;
    int first_payload=buffer.message.payload==0xabc00000U&&buffer.message.id==0x58535400;
    printf("finite_receive=%#x elapsed_ms=%lld payload_ok=%d\n",first,first_elapsed,first_payload);fflush(0);
    start=milliseconds();
    int second=mach_msg(&buffer,2,0,sizeof(buffer),port,0,0);
    long long second_elapsed=milliseconds()-start;
    int second_payload=buffer.message.payload==0xabc00001U&&buffer.message.id==0x58535401;
    printf("infinite_receive=%#x elapsed_ms=%lld payload_ok=%d\n",second,second_elapsed,second_payload);fflush(0);
    int join_error=pthread_join(thread,0);
    /* If a stale timer won, drain the sender's actual second message so
     * descriptor cleanup is still tested, without counting it as a pass. */
    int drain=0;
    if(second)drain=mach_msg(&buffer,2|0x100,0,sizeof(buffer),port,1000,0);
    start=milliseconds();
    int timeout=mach_msg(&buffer,2|0x100,0,sizeof(buffer),port,250,0);
    long long timeout_elapsed=milliseconds()-start;
    int cleanup=mach_port_destroy(mach_task_self_,port);
    printf("intentional_timeout=%#x elapsed_ms=%lld sender=%d join=%d drain=%d cleanup=%d\n",timeout,timeout_elapsed,send_error,join_error,drain,cleanup);fflush(0);
    return first||!first_payload||second||!second_payload||second_elapsed<1000||timeout!=0x10004003||timeout_elapsed<200||send_error||join_error||drain||cleanup?3:0;
}
