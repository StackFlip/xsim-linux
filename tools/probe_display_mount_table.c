/* Offline Linux harness: production table walker, real syscalls, no Apple code. */
#define _GNU_SOURCE
#include <errno.h>
#include <stdint.h>
#include <stdio.h>
#include <unistd.h>
#include <sys/syscall.h>
int __linux_syscall(int n,long a,long b,long c,long d,long e,long f) {
 long r=syscall(n,a,b,c,d,e,f);int error=errno;
 if(r==-1 && n==257)fprintf(stderr,"open path=%s linux_errno=%d\n",(char*)b,error);
 return r==-1?-error:(int)r;
}
static int host_atfd(int n){return n==-2?-100:n;}
static int host_path(void *p){(void)p;return 0;}
static int host_errno(int n){switch(-n){case EOPNOTSUPP:return -45;case ENOSYS:return -78;case ESTALE:return -70;case EOVERFLOW:return -84;default:return n;}}
#define XSIM_ATFD_POINTER_DELTA ((intptr_t)host_atfd-(intptr_t)__linux_syscall)
#define XSIM_VCHROOT_POINTER_DELTA ((intptr_t)host_path-(intptr_t)__linux_syscall)
#define XSIM_UNEXPAND_POINTER_DELTA ((intptr_t)host_path-(intptr_t)__linux_syscall)
#define XSIM_ERRNO_POINTER_DELTA ((intptr_t)host_errno-(intptr_t)__linux_syscall)
#include "../native/filesystem_private_dispatch.c"
int main(void){
 unsigned char *table=malloc(2168*4096);
 if(!table)return 2;
 long invalid=xsim_identity_getfsstat(NULL,0,0,1);
 long count=xsim_identity_getfsstat(NULL,0,2,1);
 long fill=xsim_identity_getfsstat(table,2168*4096,2,1);
 printf("{\"invalid\":%ld,\"count\":%ld,\"fill\":%ld}\n",invalid,count,fill);
 free(table);return invalid!=-22 || (count>=0 && count!=fill);
}
