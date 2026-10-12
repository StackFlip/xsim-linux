/* Installed public modern-vector transport, actual rights and payloads. */
#include "mach_msg2.h"
#include <stddef.h>
extern uint32_t mach_task_self_;
extern int mach_port_allocate(uint32_t,int,uint32_t *),mach_port_insert_right(uint32_t,uint32_t,uint32_t,int);
extern int mach_port_destroy(uint32_t,uint32_t),mach_port_type(uint32_t,uint32_t,uint32_t *);
extern int mach_port_deallocate(uint32_t,uint32_t);
extern int mach_msg(void *,uint32_t,uint32_t,uint32_t,uint32_t,uint32_t,uint32_t);
extern int printf(const char *,...),fflush(void *),memcmp(const void *,const void *,size_t);
struct descriptor {uint32_t name,pad;uint16_t pad2;uint8_t disposition,type;};
struct main_message {struct xsim_mach_header header;uint32_t count;struct descriptor ports[2];};
struct auxiliary {uint32_t size,reserved;uint8_t bytes[32];};
struct payload {struct xsim_mach_header header;uint32_t value;};
_Static_assert(sizeof(struct main_message)==52,"observed complex message size");
_Static_assert(sizeof(struct auxiliary)==40,"observed auxiliary size");
static uint64_t pack(uint32_t low,uint32_t high){return low|((uint64_t)high<<32);}
static int make_port(uint32_t *port)
{return mach_port_allocate(mach_task_self_,1,port)||mach_port_insert_right(mach_task_self_,*port,*port,20);}
static int send(uint32_t inbox,struct main_message *main,struct auxiliary *aux)
{
    struct xsim_mach_vector vectors[2]={
        {.data=(uintptr_t)main,.send_size=sizeof(*main)},
        {.data=(uintptr_t)aux,.send_size=sizeof(*aux)}};
    return mach_msg2_internal(vectors,0x500000031ULL,pack(0x80000013U,2),pack(inbox,0),
                              pack(0,0x77303074),pack(2,0),0,0);
}
static int receive(uint32_t inbox,void *main,void *aux,uint32_t aux_size)
{
    struct xsim_mach_vector vectors[2]={
        {.receive_address=(uintptr_t)main,.receive_size=256},
        {.receive_address=(uintptr_t)aux,.receive_size=aux_size}};
    return mach_msg2_internal(vectors,2|0x100|4|(1ULL<<32),0,0,0,pack(0,inbox),2,1000);
}
int main(void)
{
    uint32_t inbox=0,moved=0,make=0,type=0;
    if(make_port(&inbox)||make_port(&moved)||make_port(&make))return 1;
    struct main_message message={.count=2,.ports={{.name=moved,.disposition=16},{.name=make,.disposition=20}}};
    struct auxiliary auxiliary={.size=0xdeadbeef,.reserved=0xffffffff,
        .bytes={0xfa,0xce,0x90,3,0,0,0,0,0x30,0,0,0,0,0,0,0x80}};
    /* Actual invalid copyin occurs before MOVE_RECEIVE; no operation sent. */
    int result=send(inbox,&message,(void *)8);
    if(result!=0x10000002||mach_port_type(mach_task_self_,moved,&type)||type!=0x30000)return 2;
    printf("invalid_auxiliary_copyin=%#x source_receive_right_preserved=1\n",result);
    result=send(inbox,&message,&auxiliary);
    printf("observed_main52_aux40_send=%#x\n",result);fflush(0);
    if(result||mach_port_type(mach_task_self_,moved,&type)||type!=0x10000)return 3;
    unsigned char bytes[256]={0};struct auxiliary received={0};
    result=receive(inbox,bytes,&received,8);
    if(result!=0x10004004||received.size!=40)return 4;
    printf("small_auxiliary_receive=%#x required_auxiliary=%u real_message_preserved=1\n",result,received.size);
    result=receive(inbox,bytes,&received,sizeof(received));
    struct main_message *body=(void *)bytes;
    if(result||body->header.id!=0x77303074||body->count!=2||received.size!=40||received.reserved||
       memcmp(received.bytes,auxiliary.bytes,32)||body->ports[0].disposition!=16||body->ports[1].disposition!=17||
       mach_port_type(mach_task_self_,body->ports[0].name,&type)||!(type&0x20000))return 5;
    printf("vector_receive=%d exact_opaque_bytes32=1 normalized_size40_reserved0=1 actual_descriptors2=1\n",result);
    struct payload sent={.header={19,sizeof(sent),moved,0,0,2470},.value=0xfeed1234};
    if(mach_msg(&sent,1,sizeof(sent),0,0,0,0)||
       mach_msg(bytes,2|0x100,0,sizeof(bytes),body->ports[0].name,1000,0))return 6;
    struct payload *payload=(void *)bytes;
    if(payload->header.id!=2470||payload->value!=0xfeed1234)return 7;
    printf("retained_send_actual_payload=%#x moved_receive_delivery=1\n",payload->value);
    if(mach_port_deallocate(mach_task_self_,make))return 8;
    if(mach_port_destroy(mach_task_self_,moved)||mach_port_destroy(mach_task_self_,make))return 9;
    /* Legacy receiver consumes the primary with genuine omission of aux. */
    struct payload primary={.value=0x12345678};
    struct xsim_mach_vector vector[2]={{.data=(uintptr_t)&primary,.send_size=sizeof(primary)},
        {.data=(uintptr_t)&auxiliary,.send_size=40}};
    if(mach_msg2_internal(vector,1|(5ULL<<32),pack(19,2),pack(inbox,0),pack(0,2471),0,0,0)||
       mach_msg(bytes,2|0x100,0,sizeof(bytes),inbox,1000,0)||payload->header.id!=2471||payload->value!=0x12345678)return 10;
    printf("legacy_primary_delivery=1 auxiliary_omitted_on_actual_consumption=1\n");
    /* A receive copyout failure is reported after actual message consumption. */
    if(mach_msg2_internal(vector,1|(5ULL<<32),pack(19,2),pack(inbox,0),pack(0,2472),0,0,0))return 11;
    result=receive(inbox,bytes,(void *)8,40);
    if(result!=0x10004008)return 12;
    printf("invalid_auxiliary_copyout=%#x\n",result);
    /* Copyin failure after allocation and queued port destruction both free
     * real owned storage. Counters are verified externally in the server. */
    for(int i=0;i<100;i++) {
        if(mach_msg2_internal(vector,1|(5ULL<<32),pack(19,2),pack(0xffffff,0),pack(0,2473),0,0,0)!=0x10000003)return 13;
        uint32_t doomed=0;if(make_port(&doomed))return 14;
        if(mach_msg2_internal(vector,1|(5ULL<<32),pack(19,2),pack(doomed,0),pack(0,2474),0,0,0)||mach_port_destroy(mach_task_self_,doomed))return 15;
    }
    if(mach_port_destroy(mach_task_self_,inbox))return 16;
    printf("invalid_destination_cycles100=1 queued_auxiliary_port_destruction100=1 normal_right_cleanup=1\n");
    return 0;
}
