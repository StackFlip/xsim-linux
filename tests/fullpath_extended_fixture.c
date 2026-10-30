#define _GNU_SOURCE
#include <stdint.h>
#include <stddef.h>
#include <stdio.h>
#include <string.h>
#include <errno.h>
#include <unistd.h>
#include <sys/syscall.h>
static const char *rename_from,*rename_to;
static int action,unexpand_error,legacy_calls,inversion,missing_type;
static int fail_number,fail_error;
static int overflow_links;
static int linux_raw(int n,long a,long b,long c,long d,long e,long f) {
    if(fail_number && n==fail_number){if(fail_error<0)*(volatile int*)0=1;return -fail_error;}
    long r=syscall(n,a,b,c,d,e,f);
    if(n==257 && r>=0 && action) {
        if(action==1)rename(rename_from,rename_to);
        else unlink(rename_from);
        action=0;
    }
    if(n==332 && r==0 && missing_type) *(uint32_t *)e &= ~1U;
    if(n==332 && r==0 && overflow_links) ((uint32_t *)e)[4]=65536;
    return r==-1?-errno:(int)r;
}
#ifdef XSIM_FILESYSTEM_IDENTITY
static long fixture_bulk_seek(int fd,int64_t offset,int whence) {long r=syscall(8,fd,offset,whence);return r==-1?-errno:r;}
#define XSIM_BULK_SEEK fixture_bulk_seek
#endif
#define __linux_syscall linux_raw
int *__error(void) {return &errno;}
static int fixture_atfd(int n) {return n==-2?-100:n;}
static int fixture_expand(void *p) {(void)p;return 0;}
static int fixture_unexpand(void *p) {
    if(inversion)strcpy(p,"sibling");
    return unexpand_error;
}
static int fixture_translate(int n) {return n;}
static long fixture_original(void) {legacy_calls++;return -45;}
#define XSIM_VCHROOT_POINTER_DELTA ((intptr_t)fixture_expand-(intptr_t)linux_raw)
#define XSIM_ATFD_POINTER_DELTA ((intptr_t)fixture_atfd-(intptr_t)linux_raw)
#define XSIM_UNEXPAND_POINTER_DELTA ((intptr_t)fixture_unexpand-(intptr_t)linux_raw)
#define XSIM_GETATTRLISTAT_POINTER_DELTA ((intptr_t)fixture_original-(intptr_t)linux_raw)
#define XSIM_ERRNO_POINTER_DELTA ((intptr_t)fixture_translate-(intptr_t)linux_raw)
#include "../native/filesystem.c"
long fixture_call(int fd,const char *path,const struct xsim_attrs *a,void *b,size_t n,unsigned long opt) {
    return xsim_sys_getattrlistat(fd,path,a,b,n,opt);
}
void fixture_action(int n,const char *from,const char *to) {action=n;rename_from=from;rename_to=to;}
void fixture_unexpand_error(int n){unexpand_error=n;}
void fixture_inversion(int n){inversion=n;}
int fixture_legacy_calls(void){return legacy_calls;}

void fixture_missing_type(int n){missing_type=n;}
void fixture_fail(int number,int error){fail_number=number;fail_error=error;}
void fixture_overflow_links(int enabled){overflow_links=enabled;}
