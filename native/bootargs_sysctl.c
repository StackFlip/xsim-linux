/* Register the same truthful bootargs value for Apple's genuine libc, whose
 * sysctlbyname calls name2oid then numeric sysctl instead of syscall274.
 * The emulation owns this new OID and both operations; every other lookup
 * uses the untouched original numeric sysctl backend. */
#include "bootargs.h"
#include "bootargs_sysctl.h"
#include <stdint.h>
extern long __linux_syscall(int,long,long,long,long,long,long);
#ifndef XSIM_SYSCTL_MIB_POINTER_DELTA
#error The builder must validate the original numeric sysctl handler address
#endif
static int copy_memory(void *destination,const void *source,size_t bytes,int write_remote)
{
    if(!bytes)return 0;
    struct {void *base;size_t length;} local={write_remote?(void *)source:destination,bytes},
        remote={write_remote?destination:(void *)source,bytes};
    long pid=__linux_syscall(39,0,0,0,0,0,0);
    long result=__linux_syscall(write_remote?311:310,pid,(long)&local,1,(long)&remote,1,0);
    return result==(long)bytes?0:14;
}
long xsim_sysctl_bootargs(const int *name,unsigned int count,void *old,size_t *old_length,
                         void *new_value,size_t new_length)
{
    static const char target[]="kern.bootargs";
    int mib[2];
    if(count==2) {
        if(copy_memory(mib,name,sizeof(mib),0))return -14;
        if(mib[0]==1 && mib[1]==XSIM_BOOTARGS_OID)
            return xsim_sysctlbyname_bootargs(target,sizeof(target)-1,old,old_length,new_value,new_length);
        if(mib[0]==0 && mib[1]==3 && new_length==sizeof(target)-1) {
            char text[sizeof(target)-1];
            if(copy_memory(text,new_value,sizeof(text),0))return -14;
            int match=1;
            for(size_t i=0;i<sizeof(text);i++)if(text[i]!=target[i])match=0;
            if(match) {
                if(!old_length)return old?-14:0;
                size_t size=sizeof(mib);
                if(!old)return copy_memory(old_length,&size,sizeof(size),1)?-14:0;
                size_t capacity=0;
                if(copy_memory(&capacity,old_length,sizeof(capacity),0))return -14;
                size_t copied=capacity<size?capacity:size;
                const int registered[2]={1,XSIM_BOOTARGS_OID};
                if(copy_memory(old,registered,copied,1) ||
                   copy_memory(old_length,&copied,sizeof(copied),1))return -14;
                return capacity<size?-12:0;
            }
        }
    }
    long (*original)(const int *,unsigned int,void *,size_t *,void *,size_t)=(void *)
        ((uintptr_t)&__linux_syscall+XSIM_SYSCTL_MIB_POINTER_DELTA);
    return original(name,count,old,old_length,new_value,new_length);
}
