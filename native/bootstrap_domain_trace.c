/* Transparent observation of the supplied host launch_sim bridge RPC. */
#include <stdint.h>
extern int mach_msg(void *,uint32_t,uint32_t,uint32_t,uint32_t,uint32_t,uint32_t);
extern int printf(const char *,...),fflush(void *);
struct header {uint32_t bits,size,remote,local,voucher;int32_t id;};
typedef int (*mach_function)(void *,uint32_t,uint32_t,uint32_t,uint32_t,uint32_t,uint32_t);
struct interpose {mach_function replacement,original;};
static int observe(void *,uint32_t,uint32_t,uint32_t,uint32_t,uint32_t,uint32_t);
__attribute__((used,section("__DATA,__interpose")))
static const struct interpose record={observe,mach_msg};
static int observe(void *message,uint32_t options,uint32_t send,uint32_t receive,uint32_t port,uint32_t timeout,uint32_t notify)
{
    struct header before=*(struct header *)message;
    int relevant=(options&1)&&before.id>=700&&before.id<=706;
    if(relevant){printf("original_bridge_send id=%d size=%u bits=%#x remote=%u options=%#x timeout=%u\n",before.id,before.size,before.bits,before.remote,options,timeout);fflush(0);}
    int result=((const volatile struct interpose *)&record)->original(message,options,send,receive,port,timeout,notify);
    if(relevant){
        struct header *reply=message;
        int error=reply->size==36&&!(reply->bits&0x80000000U)?((int32_t *)message)[8]:0;
        printf("original_bridge_reply request=%d transport=%#x id=%d size=%u bits=%#x server_error=%d\n",before.id,result,reply->id,reply->size,reply->bits,error);fflush(0);
    }
    return result;
}
