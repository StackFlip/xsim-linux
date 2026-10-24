#define _GNU_SOURCE
#include <stdint.h>
#include <stddef.h>
#include <stdio.h>
#include <string.h>
#include <errno.h>
#include <unistd.h>
#include <sys/syscall.h>
#include <assert.h>
static int linux_raw(int n,long a,long b,long c,long d,long e,long f) {
    long r=syscall(n,a,b,c,d,e,f);return r==-1?-errno:(int)r;
}
#define __linux_syscall linux_raw
int *__error(void) {return &errno;}
static int fixture_atfd(int n) {return n==-2?-100:n;}
static int fixture_expand(void *p) {(void)p;return 0;}
static int fixture_unexpand(void *p) {(void)p;return 0;}
static int fixture_translate(int n) {return n;}
static long fixture_original(void) {return -45;}
#define XSIM_VCHROOT_POINTER_DELTA ((intptr_t)fixture_expand-(intptr_t)linux_raw)
#define XSIM_ATFD_POINTER_DELTA ((intptr_t)fixture_atfd-(intptr_t)linux_raw)
#define XSIM_UNEXPAND_POINTER_DELTA ((intptr_t)fixture_unexpand-(intptr_t)linux_raw)
#define XSIM_GETATTRLISTAT_POINTER_DELTA ((intptr_t)fixture_original-(intptr_t)linux_raw)
#define XSIM_ERRNO_POINTER_DELTA ((intptr_t)fixture_translate-(intptr_t)linux_raw)
#include "../native/filesystem.c"
int main(int argc,char **argv) {
    assert(argc==2);
    struct xsim_attrs a={5,0,0x08000000,0,0,0,0};
    unsigned char plain[4120]={0},extended[4120]={0};
    assert(xsim_sys_getattrlist(argv[1],&a,plain,sizeof(plain),0)==0);
    for(unsigned long opts=0x20;opts<=0x25;opts++) {
        if(opts&2)continue;
        assert(xsim_sys_getattrlist(argv[1],&a,extended,sizeof(extended),opts)==0);
        assert(!memcmp(plain,extended,*(uint32_t *)plain));
    }
    for(unsigned bit=0;bit<32;bit++) {
        a.fork=1U<<bit;
        assert(xsim_sys_getattrlist(argv[1],&a,extended,sizeof(extended),0x20)==-45);
        a.fork=0;
        unsigned long opt=1UL<<bit;
        if(!(opt&0x25))assert(xsim_sys_getattrlist(argv[1],&a,extended,sizeof(extended),opt|0x20)==-45);
    }
    assert(xsim_sys_getattrlist(argv[1],&a,extended,3,0x20)==-34);
    puts("extended FULLPATH matches plain; nonzero extended attributes and other options refused");
}
