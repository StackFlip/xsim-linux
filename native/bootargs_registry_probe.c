/* Verify the registered property's public name and numeric lookup agree. */
#include "bootargs_sysctl.h"
extern int sysctlnametomib(const char *,int *,size_t *);
extern int sysctl(const int *,unsigned int,void *,size_t *,void *,size_t);
extern int __sysctl(const int *,unsigned int,void *,size_t *,void *,size_t);
extern int *__error(void),dprintf(int,const char *,...);
#define printf(...) dprintf(2,__VA_ARGS__)
int main(void)
{
    printf("registry_probe_main=1\n");
    int mib[2]={0};size_t count=2;
    int lookup=sysctlnametomib("kern.bootargs",mib,&count);
    printf("name2oid_result=%d errno=%d mib=%d,%#x count=%lu\n",lookup,*__error(),mib[0],mib[1],(unsigned long)count);
    if(lookup||count!=2||mib[0]!=1||mib[1]!=XSIM_BOOTARGS_OID)return 1;
    printf("registered_mib=%d,%#x count=%lu\n",mib[0],mib[1],(unsigned long)count);
    size_t size=0;
    int fetched=sysctl(mib,2,0,&size,0,0);
    printf("numeric_size_result=%d errno=%d size=%lu\n",fetched,*__error(),(unsigned long)size);
    if(fetched||size!=1)return 2;
    char value[2]={'X','Y'};size=sizeof(value);
    fetched=sysctl(mib,2,value,&size,0,0);
    printf("numeric_copy_result=%d errno=%d size=%lu bytes=%d,%d\n",fetched,*__error(),(unsigned long)size,value[0],value[1]);
    if(fetched||size!=1||value[0]||value[1]!='Y')return 3;
    fetched=sysctl(mib,2,0,&size,"x",1);
    printf("write_result=%d errno=%d\n",fetched,*__error());
    if(fetched!=-1||*__error()!=1)return 4;
    count=1;
    fetched=sysctlnametomib("kern.bootargs",mib,&count);
    printf("short_mib_result=%d errno=%d count=%lu\n",fetched,*__error(),(unsigned long)count);
    if(fetched!=-1||*__error()!=12||count!=1)return 5;
    count=2;
    fetched=sysctlnametomib("kern.bootargs.extra",mib,&count);
    printf("unknown_name_result=%d errno=%d count=%lu\n",fetched,*__error(),(unsigned long)count);
    if(fetched!=-1||*__error()!=2)return 6;
    /* Apple libc sysctl dereferences name[0] before its kernel call. Test
     * kernel EFAULT through its public syscall wrapper instead. */
    fetched=__sysctl((int *)8,2,0,&size,0,0);
    printf("invalid_mib_result=%d errno=%d\n",fetched,*__error());
    if(fetched!=-1||*__error()!=14)return 7;
    const int real_release[2]={1,2};char release[64]={0};size=sizeof(release);
    fetched=sysctl(real_release,2,release,&size,0,0);
    printf("original_numeric_result=%d errno=%d size=%lu value=%s\n",fetched,*__error(),(unsigned long)size,release);
    if(fetched||!release[0])return 8;
    printf("numeric_empty_nul=1 write_errno1=1 short_mib_errno12=1 unknown_errno2=1 invalid_errno14=1 original_numeric_osrelease=%s\n",release);
    return 0;
}
