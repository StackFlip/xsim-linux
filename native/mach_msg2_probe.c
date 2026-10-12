/* A real scalar/vector message round trip through Darling's kernel server. */
#include "mach_msg2.h"

extern uint32_t mach_task_self_;
extern int mach_port_allocate(uint32_t,uint32_t,uint32_t *);
extern int mach_port_insert_right(uint32_t,uint32_t,uint32_t,uint32_t);
extern int mach_port_destroy(uint32_t,uint32_t);
extern int printf(const char *,...);

struct payload { struct xsim_mach_header header; uint32_t value,extra; };
union receive_buffer { struct payload payload; uint8_t bytes[128]; };

static uint64_t pack(uint32_t low,uint32_t high) { return low|((uint64_t)high<<32); }

int main(void) {
    uint32_t port=0;
    int result=mach_port_allocate(mach_task_self_,1,&port);
    printf("allocate=%d port=%u\n",result,port);
    if (result) return 1;
    result=mach_port_insert_right(mach_task_self_,port,port,20);
    printf("insert_send_right=%d\n",result);
    if (result) return 1;
    struct payload send={.value=0x12345678,.extra=0x87654321};
    result=mach_msg2_internal(&send,1|(4ULL<<32),pack(19,sizeof(send)),
                              pack(port,0),pack(0,123),0,0,0);
    printf("scalar_send=%d\n",result);
    int failed=result!=0;
    union receive_buffer received={0};
    if (!result) {
        result=mach_msg2_internal(&received,2|0x100,0,0,0,pack(0,port),sizeof(received),1000);
        printf("scalar_receive=%d id=%d value=%x extra=%x\n",result,
               received.payload.header.id,received.payload.value,received.payload.extra);
        failed|=result!=0 || received.payload.header.id!=123 ||
                received.payload.value!=0x12345678 || received.payload.extra!=0x87654321;
    }
    struct xsim_mach_vector vector={.data=(uintptr_t)&send,
        .receive_address=(uintptr_t)&received,.send_size=sizeof(send),
        .receive_size=sizeof(received)};
    send.value=0xcafebabe;
    result=mach_msg2_internal(&vector,3|0x100|(5ULL<<32),pack(19,1),pack(port,0),
                              pack(0,456),pack(0,port),1,1000);
    printf("vector_roundtrip=%d id=%d value=%x\n",result,
            received.payload.header.id,received.payload.value);
    failed|=result!=0 || received.payload.header.id!=456 || received.payload.value!=0xcafebabe;
    result=mach_port_destroy(mach_task_self_,port);
    printf("destroy_port=%d\n",result);
    return failed || result ? 1 : 0;
}
