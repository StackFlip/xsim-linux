/* Real XNU preallocated timer messages through installed public platform7
 * calls. No timer result is synthesized by this probe. */
#include "mach_msg2.h"
extern int printf(const char *,...),fflush(void *);
extern uint32_t mach_task_self_;
extern uint32_t mk_timer_create(void);
extern int mk_timer_arm(uint32_t,uint64_t),mk_timer_cancel(uint32_t,uint64_t *),mk_timer_destroy(uint32_t);
extern uint64_t mach_absolute_time(void);
struct timebase {uint32_t numer,denom;};
extern int mach_timebase_info(struct timebase *);
extern int mach_port_type(uint32_t,uint32_t,uint32_t *),mach_port_allocate(uint32_t,int,uint32_t *);
extern int mach_port_insert_right(uint32_t,uint32_t,uint32_t,int),mach_port_destroy(uint32_t,uint32_t);
extern int mach_msg(void *,uint32_t,uint32_t,uint32_t,uint32_t,uint32_t,uint32_t);
struct expiry {struct xsim_mach_header header;uint64_t unused[3];};
struct image_info {const char *path;void *base;const char *symbol;void *address;};
extern int dladdr(const void *,struct image_info *);
extern const void *_NSGetMachExecuteHeader(void);
static uint64_t ticks_per_second;
static uint64_t pack(uint32_t low,uint32_t high){return low|((uint64_t)high<<32);}
static int provenance(void)
{
    struct image_info kernel={0},libc={0};
    if(!dladdr((void *)mk_timer_create,&kernel)||!dladdr((void *)printf,&libc))return 1;
    printf("mk_timer_provider=%s libc_provider=%s\n",kernel.path,libc.path);
    const unsigned char *header=_NSGetMachExecuteHeader(),*cursor=header+32;
    unsigned int commands=*(const unsigned int *)(header+16);int sim=0,match=0;
    for(unsigned int i=0;i<commands;i++){if(*(const unsigned int *)cursor==0x32&&*(const unsigned int *)(cursor+8)==7)sim=1;cursor+=*(const unsigned int *)(cursor+4);}
    static const unsigned char expected[16]={XSIM_APPLE_LIBC_UUID};
    header=libc.base;cursor=header+32;commands=*(const unsigned int *)(header+16);
    for(unsigned int i=0;i<commands;i++){if(*(const unsigned int *)cursor==0x1b){match=1;for(int j=0;j<16;j++)if(cursor[8+j]!=expected[j])match=0;}cursor+=*(const unsigned int *)(cursor+4);}
    printf("main_platform7=%d genuine_apple_libc_uuid=%d\n",sim,match);return !sim||!match;
}
static int receive_expiry(uint32_t timer,uint64_t deadline)
{
    unsigned char bytes[256]={0};
    int result=mach_msg(bytes,2|4|0x100,0,sizeof(bytes),timer,1000,0);
    struct expiry *message=(void *)bytes;
    uint64_t observed=mach_absolute_time();
    int valid=!result&&message->header.size==sizeof(*message)&&!message->header.id&&
        !message->unused[0]&&!message->unused[1]&&!message->unused[2]&&observed>=deadline;
    printf("actual_timer_receive=%#x size=%u id=%d zeros=%d deadline_reached=%d\n",result,message->header.size,message->header.id,
           !message->unused[0]&&!message->unused[1]&&!message->unused[2],observed>=deadline);fflush(0);
    return !valid;
}
int main(void)
{
    if(provenance())return 30;
    struct timebase timebase={0};
    if(mach_timebase_info(&timebase)||!timebase.numer||!timebase.denom)return 31;
    ticks_per_second=1000000000ULL*timebase.denom/timebase.numer;
    if(!ticks_per_second)return 32;
    uint32_t timer=mk_timer_create(),type=0;
    if(!timer||mach_port_type(mach_task_self_,timer,&type)||!(type&0x20000))return 1;
    printf("timer_create_real_receive_right=1 timer=%u type=%#x timebase=%u/%u\n",timer,type,timebase.numer,timebase.denom);fflush(0);
    for(int i=0;i<2;i++) {
        uint64_t deadline=mach_absolute_time()+ticks_per_second/20;
        if(mk_timer_arm(timer,deadline)||receive_expiry(timer,deadline))return 2;
    }
    uint64_t deadline=mach_absolute_time()+2*ticks_per_second,cancelled=0;
    if(mk_timer_arm(timer,deadline)||mk_timer_cancel(timer,&cancelled)||cancelled!=deadline)return 3;
    unsigned char bytes[256]={0};
    int result=mach_msg(bytes,2|4|0x100,0,sizeof(bytes),timer,100,0);
    printf("cancel_actual_deadline=%d empty_receive_result=%#x\n",cancelled==deadline,result);fflush(0);
    if(result!=0x10004003)return 4;
    cancelled=UINT64_MAX;
    if(mk_timer_cancel(timer,&cancelled)||cancelled)return 5;
    deadline=mach_absolute_time()+ticks_per_second/20;
    if(mk_timer_arm(timer,deadline)||receive_expiry(timer,deadline))return 6;
    cancelled=UINT64_MAX;
    if(mk_timer_cancel(timer,&cancelled)||cancelled)return 7;
    if(mk_timer_destroy(timer)||!mach_port_type(mach_task_self_,timer,&type))return 8;
    int arm_after_destroy=mk_timer_arm(timer,mach_absolute_time());
    if(arm_after_destroy!=15)return 9;
    for(int i=0;i<32;i++) {
        timer=mk_timer_create();
        if(!timer||mk_timer_arm(timer,mach_absolute_time()+2*ticks_per_second)||mk_timer_destroy(timer))return 10;
    }
    uint32_t ordinary=0;
    if(mach_port_allocate(mach_task_self_,1,&ordinary)||mach_port_insert_right(mach_task_self_,ordinary,ordinary,20))return 11;
    if(mk_timer_arm(ordinary,mach_absolute_time())!=4||mk_timer_cancel(ordinary,0)!=4||mk_timer_destroy(ordinary)!=4)return 12;
    struct {struct xsim_mach_header header;uint32_t value;} payload={.value=0x71ae1234};
    result=mach_msg2_internal(&payload,1|(4ULL<<32),pack(19,sizeof(payload)),pack(ordinary,0),pack(0,1988),0,0,0);
    if(result||mach_msg(bytes,2|4|0x100,0,sizeof(bytes),ordinary,1000,0))return 13;
    const struct xsim_mach_header *header=(void *)bytes;
    if(header->id!=1988||*(const uint32_t *)(bytes+sizeof(*header))!=0x71ae1234||mach_port_destroy(mach_task_self_,ordinary))return 14;
    printf("timer_expiry_messages=3 preallocated_message_reuse=1 cancel_actual_deadline=1 empty_receive_timed_out=1 active_timer_destroy_cycles=32 non_timer_rejected=1 destroyed_port_invalid=1 server_transport_after_timer_cleanup=1\n");
    return 0;
}
