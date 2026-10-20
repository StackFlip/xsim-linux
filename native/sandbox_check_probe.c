/* Measure the original Sandbox query and exact syscall381 error path.
 * A zero exit confirms the current unsupported boundary, not policy support. */
#include <stdint.h>
extern int printf(const char *, ...), getpid(void), *__error(void);
extern void *dlopen(const char *, int), *dlsym(void *, const char *);
struct image_info { const char *path; const void *base; const char *symbol; const void *address; };
extern int dladdr(const void *, struct image_info *);
extern const void *_NSGetMachExecuteHeader(void);
typedef int (*check_fn)(int, const char *, int, ...);
typedef int (*backend_fn)(const char *, int, void *);
struct check_header { uint64_t result, pid, operation, filter, argument; unsigned char flags; unsigned char reserved[127]; };
static int check_public(check_fn check, const char *label, const char *operation, int filter, const char *service)
{
    *__error()=0;
    int result=check(getpid(),operation,filter,service),error=*__error();
    printf("%s result=%d errno=%d\n",label,result,error);
    return result!=-1 || error!=78;
}
int main(void)
{
    const unsigned char *header=_NSGetMachExecuteHeader(),*cursor=header+32;
    unsigned platform=0,count=*(const unsigned *)(header+16);
    for(unsigned i=0;i<count;i++) {
        if(*(const unsigned *)cursor==0x32)platform=*(const unsigned *)(cursor+8);
        cursor+=*(const unsigned *)(cursor+4);
    }
    if(platform!=7)return 2;
    void *library=dlopen("/usr/lib/system/libsystem_sandbox.dylib",2);
    if(!library)return 3;
    check_fn check=(check_fn)dlsym(library,"sandbox_check");
    backend_fn backend=(backend_fn)dlsym((void *)(intptr_t)-2,"__sandbox_ms");
    struct image_info sandbox={0},kernel={0},libc={0};
    if(!check || !backend || !dladdr((const void *)check,&sandbox) || !dladdr((const void *)backend,&kernel) || !dladdr((const void *)printf,&libc))return 4;
    printf("main_platform=%u pid=%d sandbox_provider=%s kernel_provider=%s libc_provider=%s\n",platform,getpid(),sandbox.path,kernel.path,libc.path);
    int failed=check_public(check,"public_mach_lookup_self","mach-lookup",0x40000002,"com.apple.runningboard");
    failed|=check_public(check,"public_confinement_self",0,0,0);
    uint64_t policy_result=0x1122334455667788ULL;
    struct check_header argument={.result=(uint64_t)(uintptr_t)&policy_result,.pid=(uint64_t)getpid(),.operation=(uint64_t)(uintptr_t)"mach-lookup",.filter=6,.argument=(uint64_t)(uintptr_t)"com.apple.runningboard",.flags=1};
    *__error()=0;
    int result=backend("Sandbox",2,&argument),error=*__error();
    printf("direct_sandbox_call2 result=%d errno=%d policy_result=0x%llx\n",result,error,(unsigned long long)policy_result);
    failed|=result!=-1 || error!=78 || policy_result!=0x1122334455667788ULL;
    *__error()=0;result=backend("xsim-no-such-policy",2,&argument);error=*__error();
    printf("direct_missing_policy result=%d errno=%d\n",result,error);
    failed|=result!=-1 || error!=78;
    printf("truthful_unsupported_boundary=%d policy_support_established=0\n",!failed);
    return failed?1:0;
}
