/* Public sysctl response evidence; XSIM_BOOTARGS_INSTALLED enables checks for
 * the truthful empty Darwin-emulation boot arguments and original fallthrough. */
#include <stddef.h>
extern int printf(const char *,...);
extern int *__error(void);
extern int sysctlbyname(const char *,void *,size_t *,void *,size_t);
extern int sysctlnametomib(const char *,int *,size_t *);
extern int __sysctlbyname(const char *,size_t,void *,size_t *,void *,size_t);
#ifdef XSIM_BOOTARGS_SIMULATOR
struct image_info {const char *path;void *base;const char *symbol;void *address;};
extern int dladdr(const void *,struct image_info *);
extern const void *_NSGetMachExecuteHeader(void);
static int provenance(void)
{
    struct image_info raw={0},libc={0};
    if(!dladdr((const void *)__sysctlbyname,&raw)||!dladdr((const void *)printf,&libc))return 1;
    printf("raw274_provider=%s libc_provider=%s\n",raw.path,libc.path);
    const unsigned char *header=_NSGetMachExecuteHeader(),*cursor=header+32;
    unsigned int commands=*(const unsigned int *)(header+16);int simulator=0;
    for(unsigned int i=0;i<commands;i++) {
        unsigned int kind=*(const unsigned int *)cursor,size=*(const unsigned int *)(cursor+4);
        if(kind==0x32&&*(const unsigned int *)(cursor+8)==7)simulator=1;
        cursor+=size;
    }
    static const unsigned char expected[16]={XSIM_APPLE_LIBC_UUID};
    header=libc.base;commands=*(const unsigned int *)(header+16);cursor=header+32;int match=0;
    for(unsigned int i=0;i<commands;i++) {
        unsigned int kind=*(const unsigned int *)cursor,size=*(const unsigned int *)(cursor+4);
        if(kind==0x1b){match=1;for(int j=0;j<16;j++)if(cursor[8+j]!=expected[j])match=0;}
        cursor+=size;
    }
    printf("main_platform7=%d genuine_apple_libc_uuid=%d\n",simulator,match);return !simulator||!match;
}
#endif
#ifdef XSIM_BOOTARGS_DIRECT
#include "bootargs.h"
static long raw_original(const char *name,size_t size,void *old,size_t *old_size,void *new_value,size_t new_size)
{
    int result=__sysctlbyname(name,size,old,old_size,new_value,new_size);
    return result<0?-*__error():result;
}
static int adapted(const char *name,void *old,size_t *old_size,void *new_value,size_t new_size)
{
    size_t size=0;while(name[size])++size;
    long result=xsim_sysctlbyname_bootargs(name,size,old,old_size,new_value,new_size);
    if(result<0){*__error()=(int)-result;return -1;}return (int)result;
}
#define sysctlbyname adapted
#endif
int main(void)
{
#ifdef XSIM_BOOTARGS_SIMULATOR
    if(provenance())return 11;
#endif
#ifdef XSIM_BOOTARGS_DIRECT
    if(xsim_bootargs_set_fallback(raw_original))return 10;
#endif
    size_t length=0;*__error()=0;
    int result=sysctlbyname("kern.bootargs",0,&length,0,0);
    printf("public_size_result=%d errno=%d length=%llu\n",result,*__error(),(unsigned long long)length);
#ifndef XSIM_BOOTARGS_INSTALLED
    int mib[8]={0};size_t count=8;*__error()=0;
    int lookup=sysctlnametomib("kern.bootargs",mib,&count);
    printf("mib_lookup_result=%d errno=%d count=%llu",lookup,*__error(),(unsigned long long)count);
    if(!lookup)for(size_t i=0;i<count;i++)printf(" oid%llu=%d",(unsigned long long)i,mib[i]);
    printf("\n");
    length=0;*__error()=0;result=__sysctlbyname("kern.bootargs",13,0,&length,0,0);
    printf("raw274_size_result=%d errno=%d length=%llu\n",result,*__error(),(unsigned long long)length);
    return 0;
#else
    if(result||length!=1)return 1;
    char output[4]={'X','Y','Z','W'};length=sizeof(output);
    if(sysctlbyname("kern.bootargs",output,&length,0,0)||length!=1||output[0]||output[1]!='Y')return 2;
    length=0;output[0]='S';*__error()=0;
    if(sysctlbyname("kern.bootargs",output,&length,0,0)!=-1||*__error()!=12||length!=0||output[0]!='S')return 3;
    length=1;*__error()=0;
    if(sysctlbyname("kern.bootargs",(void *)8,&length,0,0)!=-1||*__error()!=14)return 4;
    *__error()=0;
    if(sysctlbyname("kern.bootargs",0,0,0,0))return 5;
    *__error()=0;
    if(sysctlbyname("kern.bootargs",0,(size_t *)8,0,0)!=-1||*__error()!=14)return 8;
    length=1;*__error()=0;
    if(sysctlbyname("kern.bootargs",output,&length,"-v",2)!=-1||*__error()!=1)return 6;
    char version[64]={0};length=sizeof(version);*__error()=0;
    if(sysctlbyname("kern.osrelease",version,&length,0,0)||!version[0])return 7;
    length=sizeof(version);*__error()=0;
    if(sysctlbyname("xsim.nonexist",version,&length,0,0)!=-1||*__error()!=2)return 9;
    printf("read_empty_nul=1 exact_length=1 short_errno12=1 invalid_errno14=1 read_only_errno1=1 original_osrelease=%s\n",version);
    return 0;
#endif
}
