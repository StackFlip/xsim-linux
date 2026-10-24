/* Raw Darwin fcntl entry inside the project-built Darling kernel library.
 * XNU reference: xnu-12377.1.9, bsd/kern/kern_descrip.c:4370-4444.
 * Linux filesystems have no Darwin data-protection class backend. */
#include <stdint.h>
#include <stddef.h>
static long linux_call(long number,long a,long b,long c,long d)
{
    register long fourth __asm__("r10")=d;
    long result;
    __asm__ volatile("syscall":"=a"(result):"a"(number),"D"(a),"S"(b),"d"(c),"r"(fourth):"rcx","r11","memory");
    return result;
}
/* Linux x86_64 fstat layout, independent of the Darwin build headers. */
struct linux_stat {
    uint64_t device,inode,links;
    uint32_t mode,uid,gid,pad;
    uint64_t rdev;int64_t size,blksize,blocks;
    uint64_t times[6],reserved[3];
};
_Static_assert(sizeof(struct linux_stat)==144,"Linux x86_64 stat ABI");
__attribute__((section(".text.xsim.entry"),visibility("hidden")))
long xsim_fcntl_protection(int fd,int cmd,long arg)
{
    if(cmd!=63&&cmd!=64){
#ifdef XSIM_FCNTL_HOST_TEST
        return 1234567+fd+cmd+arg;
#else
        uintptr_t slide=(uintptr_t)&xsim_fcntl_protection-XSIM_ENTRY_ADDRESS;
        long (*original)(int,int,long)=(void *)(slide+XSIM_TRAMPOLINE_ADDRESS);
        return original(fd,cmd,arg);
#endif
    }
    struct linux_stat st;
    long result=linux_call(5,fd,(long)&st,0,0);
    if(result<0)return result; /* fstat EBADF precedes the command contract. */
    unsigned type=st.mode&0170000;
    /* XNU :4371-4374 and :4405-4408 reject non-vnode descriptors first.
     * Named FIFOs are vnodes; anonymous pipes are not. */
    if(type==0140000||!type)return -9;
    if(type==0010000){
        char path[64]="/proc/self/fd/",target[64];unsigned at=14;
        unsigned value=(unsigned)fd;char digits[12];unsigned n=0;
        do {digits[n++]=(char)('0'+value%10);value/=10;}while(value);
        while(n)path[at++]=digits[--n];
        path[at]=0;
        result=linux_call(89,(long)path,(long)target,sizeof(target),0);
        if(result<0)return -45;
        if(result>=6&&target[0]=='p'&&target[1]=='i'&&target[2]=='p'&&target[3]=='e'&&target[4]==':'&&target[5]=='[')return -9;
    }
    if(cmd==64){
        /* XNU :4418-4423 authorizes WRITE_DATA on the vnode, independent of
         * O_ACCMODE. Ask the Linux VFS, including ACLs and read-only mounts,
         * using the calling thread's actual effective filesystem identity. */
        const char empty[1]={0};
        result=linux_call(439,fd,(long)empty,2,0x1000|0x200);
        if(result==-38)return -45; /* unavailable authorization backend */
        if(result<0)return -9;
    }
    /* Getter :4386-4394 refuses an unsupported va_dataprotect_class.
     * Setter :4438-4441 requests that attribute from the filesystem. */
    return -45;
}
