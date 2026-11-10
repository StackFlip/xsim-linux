#include <assert.h>
#include <stdint.h>
#include <string.h>
static long old_info(uint32_t,int32_t,uint32_t,uint64_t,void*,int32_t);
static int error_convert(int);
#define XSIM_PROC_INFO_CONTINUATION ((intptr_t)(void*)old_info-(intptr_t)(void*)__linux_syscall)
#define XSIM_ERRNO_DELTA ((intptr_t)(void*)error_convert-(intptr_t)(void*)__linux_syscall)
#include "process_lifecycle.c"
uint32_t mach_task_self_=33;
static unsigned operation, calls, destroyed, put, dropped;
static int result, mode;
static uint64_t argument;
uint32_t mig_get_reply_port(void) { return 44; }
void mig_put_reply_port(uint32_t p) { assert(p==44); ++put; }
void mig_dealloc_reply_port(uint32_t p) { assert(p==44); ++dropped; }
void mach_msg_destroy(void *p) { (void)p; ++destroyed; }
int mach_msg(void *ptr,uint32_t option,uint32_t size,uint32_t cap,uint32_t receive,uint32_t timeout,uint32_t notify) {
    struct lifecycle_request *q=ptr;
    assert(option==3 && size==48 && cap==128 && receive==44 && !timeout && !notify);
    assert(q->header.id==716212 && q->header.remote==33 && q->header.local==44);
    assert(q->ndr[4]==1 && q->pid==77 && q->operation==operation && q->argument==argument);
    ++calls;
    if(mode==1) return 0x10000002;
    if(mode==2) return 0x10004003;
    memset(ptr,0,cap);struct lifecycle_reply *r=ptr;
    r->header.id=716312;r->header.size=40;r->ndr[4]=1;r->result=result;
    if(mode==3) r->header.size=36;
    if(mode==4) r->header.bits=0x80000000U;
    return 0;
}
long __linux_syscall(long n,long pid,long sig,long d,long e,long f,long g) {
    assert(n==62 && pid==0 && sig==15 && !d && !e && !f && !g);return -3;
}
static int error_convert(int error) { assert(error==-3);return -3; }
static long old_info(uint32_t call,int32_t pid,uint32_t flavor,uint64_t arg,void *buffer,int32_t size) {
    assert(call==7 && pid==77 && !flavor && !arg && !buffer && !size);return 15;
}
int main(void) {
    for(operation=1;operation<=4;++operation) {
        argument=0x1234567800000007ULL;result=operation==3?15:0;
        assert(xsim_process_info(8,77,operation,argument,0,0)==result);
    }
    assert(calls==4);
    assert(xsim_process_info(8,77,0x100,0,0,0)==-45 && calls==4);
    assert(xsim_process_info(7,77,0,0,0,0)==15);
    operation=0x100;argument=15;result=0;
    assert(xsim_process_kill(77,15,1)==0);
    argument=0;assert(xsim_process_kill(77,0,1)==0);
    assert(xsim_process_kill(77,7,1)==-22 && xsim_process_kill(77,32,1)==-22);
    assert(xsim_process_kill(0,15,1)==-3);
    operation=3;argument=0;result=-3;
    assert(xsim_process_info(8,77,3,0,0,0)==-3);
    for(mode=1;mode<=4;++mode) assert(xsim_process_info(8,77,3,0,0,0)==-5);
    assert(put==1 && dropped==1 && destroyed==2);
}
