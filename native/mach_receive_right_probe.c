/* Actual MOVE_RECEIVE through the installed Mach kqueue filter.
 * The sender retains a send right and sends a payload through the receiver's
 * transferred receive right. No XNU workloop turnstile is claimed. */
#include <stdint.h>
#include <stddef.h>
extern uint32_t mach_task_self_;
extern int mach_port_allocate(uint32_t,int,uint32_t *),mach_port_insert_right(uint32_t,uint32_t,uint32_t,int);
extern int mach_port_destroy(uint32_t,uint32_t),mach_port_type(uint32_t,uint32_t,uint32_t *);
extern int mach_msg(void *,uint32_t,uint32_t,uint32_t,uint32_t,uint32_t,uint32_t);
extern int kqueue(void),close(int),getpid(void);
extern int printf(const char *,...),fflush(void *);
struct header { uint32_t bits,size,remote,local,voucher; int32_t id; };
struct port { uint32_t name,pad; uint16_t pad2; uint8_t disposition,type; };
struct transfer { struct header header; uint32_t count; struct port descriptor; uint32_t sender; };
struct payload { struct header header; uint32_t value; };
struct event { uint64_t ident; int16_t filter; uint16_t flags; uint32_t fflags; int64_t data; uint64_t udata,ext[2]; };
struct interval { int64_t sec,nsec; };
extern int kevent64(int,const struct event *,int,struct event *,int,unsigned int,const struct interval *);
_Static_assert(sizeof(struct transfer)==44,"Mach port descriptor layout");
_Static_assert(sizeof(struct event)==48,"Darwin kevent64 layout");
int main(void)
{
    uint32_t inbox=0;
    if(mach_port_allocate(mach_task_self_,1,&inbox)||mach_port_insert_right(mach_task_self_,inbox,inbox,20))return 1;
    int queue=kqueue();if(queue<0)return 2;
    unsigned char buffer[1024]={0};
    struct event change={.ident=inbox,.filter=-8,.flags=0x21,.fflags=0x07000a06,.udata=0x1234,.ext={(uintptr_t)buffer,sizeof(buffer)}};
    struct interval immediate={0,0};
    if(kevent64(queue,&change,1,0,0,1,&immediate)<0)return 3;
    uint32_t receive=0,type=0;
    if(mach_port_allocate(mach_task_self_,1,&receive)||mach_port_insert_right(mach_task_self_,receive,receive,20))return 10;
    struct transfer sent={.header={0x80000000U|19,sizeof(sent),inbox,0,0,2468},.count=1,.descriptor={.name=receive,.disposition=16},.sender=(uint32_t)getpid()};
    if(mach_msg(&sent,1,sizeof(sent),0,0,0,0))return 11;
    if(mach_port_type(mach_task_self_,receive,&type)||type!=0x10000)return 12;
    struct payload queued={.header={19,sizeof(queued),receive,0,0,2469},.value=0xfeed1234};
    if(mach_msg(&queued,1,sizeof(queued),0,0,0,0))return 13;
    fflush(0);
    struct event event={0};struct interval timeout={5,0};
    int count=kevent64(queue,0,0,&event,1,0,&timeout);
    printf("actual_kqueue_receive_result=%d filter=%d mach_result=%#x received=%llu\n",count,event.filter,event.fflags,(unsigned long long)event.ext[1]);fflush(0);
    if(count!=1||event.filter!=-8||event.fflags||event.ext[0]!=(uintptr_t)buffer||event.ext[1]<sizeof(struct transfer))return 5;
    struct transfer *message=(void *)buffer;uint32_t right=message->descriptor.name;
    if(message->header.id!=2468||message->count!=1||message->descriptor.disposition!=16||message->sender!=(uint32_t)getpid()||mach_port_type(mach_task_self_,right,&type)||!(type&0x20000))return 6;
    unsigned char received[512]={0};struct payload *body=(void *)received;
    if(mach_msg(body,2|0x100,0,sizeof(received),right,5000,0)||body->header.id!=2469||body->value!=0xfeed1234)return 8;
    if(close(queue)||mach_port_destroy(mach_task_self_,right)||mach_port_destroy(mach_task_self_,inbox))return 9;
    printf("actual_move_receive=1 sender=%d receive_type=%#x retained_send_payload=%#x kqueue_and_port_cleanup=1\n",getpid(),type,body->value);return 0;
}
