#define _GNU_SOURCE
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <unistd.h>
#include <sys/syscall.h>
#include <pthread.h>
#include <errno.h>
#include <assert.h>
extern long xsim_sys_proc_info(uint32_t,int32_t,uint32_t,uint64_t,void *,int32_t);
long __linux_syscall(long n,long a,long b,long c,long d,long e,long f){if(getenv("TRACE_IO_FAIL")&&(n==1||n==228))return -9;return syscall(n,a,b,c,d,e,f);}
long xsim_retained_proc_info(uint32_t call,int32_t pid,uint32_t flavor,uint64_t arg,void *buf,int32_t size){
    assert(call==2||call==99);assert(pid==-123);assert(arg==0xfedcba9876543210ULL);assert(size==4||size==-1);
    if(buf==(void *)1||size<0)return -14;
    if(call==99)return -22;
    if(flavor==30)return -45;
    *(uint32_t *)buf=0x12345678;return 4;
}
static void *worker(void *unused){(void)unused;for(int i=0;i<50;i++)assert(xsim_sys_proc_info(2,-123,30,0xfedcba9876543210ULL,(void *)1,4)==-14);return 0;}
int main(void){
    uint32_t out=0xaaaaaaaa;uint64_t arg=0xfedcba9876543210ULL;
    assert(xsim_sys_proc_info(2,-123,13,arg,&out,4)==4&&out==0x12345678);
    out=0xaaaaaaaa;
    long r=xsim_sys_proc_info(2,-123,30,arg,&out,4);assert(r==-45&&out==0xaaaaaaaa);
    /* Exact retained client negative-errno/public proc_pidinfo translation. */
    long internal=r<0?(errno=(int)-r,-1):r;int public=internal==-1?0:(int)internal;
    assert(public==0&&errno==45);
    assert(xsim_sys_proc_info(99,-123,30,arg,&out,4)==-22&&out==0xaaaaaaaa);
    assert(xsim_sys_proc_info(2,-123,30,arg,&out,-1)==-14&&out==0xaaaaaaaa);
    pthread_t t[4];for(int i=0;i<4;i++)assert(!pthread_create(t+i,0,worker,0));for(int i=0;i<4;i++)pthread_join(t[i],0);
    return 0;
}
