/* Linux's Darwin compatibility environment has no Darwin kernel boot flags.
 * Return its real empty argument string with complete BSD copyout semantics;
 * Linux /proc/cmdline is a different interface and is not passed off as Darwin
 * boot configuration. Unrelated sysctls retain the actual original backend. */
#include "bootargs.h"
#include <stdatomic.h>
#include <stdint.h>
extern long __linux_syscall(int,long,long,long,long,long,long);
static _Atomic(xsim_sysctlbyname_function) original;
static int copy_memory(void *destination,const void *source,size_t bytes,int remote_write)
{
    struct {void *base;size_t size;} local={remote_write?(void *)source:destination,bytes},
                                  remote={remote_write?destination:(void *)source,bytes};
    long pid=__linux_syscall(39,0,0,0,0,0,0);
    long result=__linux_syscall(remote_write?311:310,pid,(long)&local,1,(long)&remote,1,0);
    return result==(long)bytes?0:14;
}
int xsim_bootargs_set_fallback(xsim_sysctlbyname_function function)
{
    if(!function || function==xsim_sysctlbyname_bootargs)return 22;
    xsim_sysctlbyname_function empty=0;
    if(atomic_compare_exchange_strong_explicit(&original,&empty,function,memory_order_release,memory_order_acquire))return 0;
    return empty==function?0:16;
}
long xsim_sysctlbyname_bootargs(const char *name,size_t name_length,void *old,size_t *old_length,
                              void *new_value,size_t new_length)
{
    static const char target[]="kern.bootargs";
    int match=0;
    if(name_length==sizeof(target)-1) {
        char copied[sizeof(target)-1];
        if(copy_memory(copied,name,sizeof(copied),0))return -14;
        match=1;for(size_t i=0;i<sizeof(copied);i++)if(copied[i]!=target[i])match=0;
    }
    if(!match) {
        xsim_sysctlbyname_function fallback=atomic_load_explicit(&original,memory_order_acquire);
#ifdef XSIM_SYSCTL_POINTER_DELTA
        if(!fallback)fallback=(xsim_sysctlbyname_function)((uintptr_t)__linux_syscall+XSIM_SYSCTL_POINTER_DELTA);
#endif
        if(!fallback)return -78;
        return fallback(name,name_length,old,old_length,new_value,new_length);
    }
    if(new_value)return -1; /* read-only emulated kernel argument string */
    if(new_length)return -22;
    if(!old_length)return old?-14:0; /* no old or new value requested */
    size_t actual=1;
    if(!old)return copy_memory(old_length,&actual,sizeof(actual),1)?-14:0;
    size_t capacity=0;
    if(copy_memory(&capacity,old_length,sizeof(capacity),0))return -14;
    if(!capacity) {
        actual=0;
        if(copy_memory(old_length,&actual,sizeof(actual),1))return -14;
        return -12; /* ENOMEM, amount copied is zero */
    }
    const char nul=0;
    if(copy_memory(old,&nul,1,1))return -14;
    if(copy_memory(old_length,&actual,sizeof(actual),1))return -14;
    return 0;
}
