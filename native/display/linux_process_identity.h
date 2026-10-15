#ifndef XSIM_LINUX_PROCESS_IDENTITY_H
#define XSIM_LINUX_PROCESS_IDENTITY_H
/* Opt-in fixture metadata, using only the already-loaded pinned Linux bridge.
 * No process memory, signal handling, privilege or provider changes. */
#include "apple_image.h"
extern int printf(const char *, ...), fflush(void *);
extern void *dlsym(void *, const char *);
typedef int (*xsim_linux_call_t)(int, long, long, long, long, long, long);
static int xsim_identity_read(xsim_linux_call_t call, const char *path,
                              char *buffer, unsigned capacity)
{
    int fd=call(2,(long)path,0,0,0,0,0);
    if(fd<0) return fd;
    int n=call(0,fd,(long)buffer,capacity-1,0,0,0);
    int closed=call(3,fd,0,0,0,0,0);
    if(n<=0 || (unsigned)n>=capacity-1 || closed<0) return -1;
    buffer[n]=0;
    return n;
}
static uint64_t xsim_identity_number(const char *text)
{
    uint64_t value=0;
    while(*text>='0' && *text<='9') value=value*10+(unsigned)(*text++-'0');
    return value;
}
static int xsim_linux_process_identity(const char *owner)
{
    printf("linux_identity entry owner=%s phase=before_bridge_resolution\n",owner); fflush(0);
    xsim_linux_call_t call=dlsym((void *)(intptr_t)-2,"__linux_syscall");
    struct xsim_dl_info image={0};
    if(!call || !dladdr(call,&image) ||
       !xsim_apple_image_uuid(call,"ada05cf3acfd380b8c1a3444bab7b1a4")) {
        printf("linux_identity failure owner=%s phase=bridge_identity\n",owner); fflush(0); return 1;
    }
    printf("linux_identity bridge owner=%s path=%s uuid=ada05cf3acfd380b8c1a3444bab7b1a4 expected_file_sha256=2b17a320b087f1322e4ac6f79654e7e9d1c5e7a41f2fe6365c69a46843928c96 external_file_hash_required=1\n",
           owner,image.path); fflush(0);
    int pid=call(39,0,0,0,0,0,0),ppid=call(110,0,0,0,0,0,0);
    char stat[4096],status[8192],namespace[128];
    int a=xsim_identity_read(call,"/proc/self/stat",stat,sizeof(stat));
    int b=xsim_identity_read(call,"/proc/self/status",status,sizeof(status));
    int c=call(89,(long)"/proc/self/ns/pid",(long)namespace,sizeof(namespace)-1,0,0,0);
    if(pid<=0 || a<0 || b<0 || c<=0 || (unsigned)c>=sizeof(namespace)-1) {
        printf("linux_identity failure owner=%s phase=proc_read raw_pid=%d stat=%d status=%d namespace=%d\n",owner,pid,a,b,c); fflush(0); return 2;
    }
    namespace[c]=0;
    const char *end=0;
    for(const char *p=stat;*p;++p) if(*p==')') end=p;
    if(!end || end[1]!=' ') return 3;
    const char *field=end+2;
    for(unsigned n=3;n<22;++n) {
        while(*field && *field!=' ' && *field!='\n') ++field;
        while(*field==' ') ++field;
    }
    uint64_t starttime=xsim_identity_number(field),proc_pid=xsim_identity_number(stat);
    if(!starttime || !proc_pid) return 3;
    printf("linux_identity ready owner=%s raw_pid=%d raw_ppid=%d proc_pid=%llu starttime=%llu namespace=%s\n",
           owner,pid,ppid,(unsigned long long)proc_pid,(unsigned long long)starttime,namespace); fflush(0);
    printf("linux_identity stat_begin owner=%s\n%s\nlinux_identity stat_end owner=%s\n",owner,stat,owner); fflush(0);
    printf("linux_identity status_begin owner=%s\n%s\nlinux_identity status_end owner=%s\n",owner,status,owner); fflush(0);
    return 0;
}
#endif
