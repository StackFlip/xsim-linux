/* Descriptor-relative FIFO creation using Darling's actual path translator
 * and Linux mknodat. Private helper offsets are validated against the pinned
 * host image by the build, preserving its namespace and errno conventions.
 */
#include <stddef.h>
#include <stdint.h>

extern int __linux_syscall(int, long, long, long, long, long, long);
extern int *__error(void);
extern int fcntl(int, int, ...);

/* XNU kern_descrip.c:6035-6049 rejects failed typed FILEPORT copyin with
 * EINVAL. Original logd passes MACH_PORT_NULL here. No descriptor backend
 * exists for other names; preserve a truthful unsupported result for them.
 * This is a raw BSD syscall-table entry, so return negative Darwin errno.
 */
#ifndef XSIM_FILEPORT_BACKEND
long xsim_sys_fileport_makefd(uint32_t port)
{
    if (port == 0 || port == UINT32_MAX) return -22;
    return -45;
}
#endif

#ifndef XSIM_VCHROOT_POINTER_DELTA
#error The build must validate filesystem helper offsets
#endif

struct xsim_vchroot_args {
    char path[4096];
    unsigned int flags;
    int directory;
};

static int failure(int error)
{
    *__error() = error;
    return -1;
}

static int create_node(int directory, const char *path, unsigned short mode, uint64_t device)
{
    if (!path) return failure(14);
    /* Relative lookup requires a valid descriptor. The pinned path translator
     * otherwise converts an invalid descriptor into an ENOENT path failure.
     * Absolute paths ignore directory as required by the at-style API.
     */
    if (path[0] != '/' && directory != -2 && fcntl(directory, 1) == -1) return -1;
    struct xsim_vchroot_args arguments;
    size_t index;
    for (index = 0; index < sizeof(arguments.path); index++) {
        arguments.path[index] = path[index];
        if (!path[index]) break;
    }
    if (index == sizeof(arguments.path)) return failure(63);
    int (*atfd)(int) = (int (*)(int))((uintptr_t)&__linux_syscall + XSIM_ATFD_POINTER_DELTA);
    int (*expand)(struct xsim_vchroot_args *) =
        (int (*)(struct xsim_vchroot_args *))((uintptr_t)&__linux_syscall + XSIM_VCHROOT_POINTER_DELTA);
    int (*translate_errno)(int) =
        (int (*)(int))((uintptr_t)&__linux_syscall + XSIM_ERRNO_POINTER_DELTA);
    arguments.flags = 0;
    arguments.directory = atfd(directory);
    int result = expand(&arguments);
    if (result < 0) return failure(-translate_errno(result));
    result = __linux_syscall(259, arguments.directory, (long)arguments.path,
                            mode, device, 0, 0);
    return result < 0 ? failure(-translate_errno(result)) : result;
}

int mkfifoat(int directory, const char *path, unsigned short mode)
{
    return create_node(directory, path, (mode & 07777) | 0010000, 0);
}

int mknodat(int directory, const char *path, unsigned short mode, int device)
{
    uint64_t major = (uint32_t)device >> 24;
    uint64_t minor = (uint32_t)device & 0xffffff;
    uint64_t translated = ((major & 0xfff) << 8) | (minor & 0xff) |
                          ((major & ~0xfffULL) << 32) | ((minor & ~0xffULL) << 12);
    return create_node(directory, path, mode, translated);
}

int openat_authenticated_np(int directory, const char *path, int flags, int authentication)
{
    (void)directory;
    /* Published XNU wrapper validation. O_DP_AUTHENTICATE requires an actual
     * data-protection backend even when AUTH_OPEN_NOAUTHFD is supplied; a
     * normal openat would falsely claim an authenticated file descriptor.
     */
    if (flags & 0x200) return failure(22);
    if (authentication < -1) return failure(9);
    if (!path) return failure(14);
    return failure(45);
}

/* Full-path attributes are resolved from a pinned Linux object, then converted
 * by the checked Darling inverse namespace helper. Other attribute sets retain
 * the original backend. These entry points return raw negative Darwin errors. */
struct xsim_attrs {
    uint16_t count, reserved;
    uint32_t common, volume, directory, file, fork;
};
static int attr_copy(void *destination,const void *source,size_t bytes,int output)
{
    struct {void *base;size_t size;} local={output?(void *)source:destination,bytes},
                                  remote={output?destination:(void *)source,bytes};
    int pid=__linux_syscall(39,0,0,0,0,0,0);
    return __linux_syscall(output?311:310,pid,(long)&local,1,(long)&remote,1,0)==(int)bytes?0:14;
}
static int attr_path(char *destination,const char *source)
{
    /* Page-bounded reads do not fault on an inaccessible page past the NUL. */
    for(size_t i=0;i<4096;) {
        size_t n=4096-(((uintptr_t)source+i)&4095);
        if(n>4096-i)n=4096-i;
        if(attr_copy(destination+i,source+i,n,0))return 14;
        for(size_t j=0;j<n;j++)if(!destination[i+j])return 0;
        i+=n;
    }
    return 63;
}
long xsim_sys_getattrlistat(int directory,const char *path,const struct xsim_attrs *attributes,
                           void *buffer,size_t capacity,unsigned long options)
{
    struct xsim_attrs a;
    if(attr_copy(&a,attributes,sizeof(a),0))return -14;
    if(!(a.common&0x08000000)) {
        long (*original)(int,const char *,const struct xsim_attrs *,void *,size_t,unsigned long)=
            (void *)((uintptr_t)&__linux_syscall+XSIM_GETATTRLISTAT_POINTER_DELTA);
        return original(directory,path,attributes,buffer,capacity,options);
    }
    struct xsim_vchroot_args lookup;
    int error=attr_path(lookup.path,path);
    if(error)return -error;
    if(!lookup.path[0])return -2;
    int (*atfd)(int)=(void *)((uintptr_t)&__linux_syscall+XSIM_ATFD_POINTER_DELTA);
    int (*expand)(struct xsim_vchroot_args *)=(void *)((uintptr_t)&__linux_syscall+XSIM_VCHROOT_POINTER_DELTA);
    int (*translate)(int)=(void *)((uintptr_t)&__linux_syscall+XSIM_ERRNO_POINTER_DELTA);
    int (*unexpand)(void *)=(void *)((uintptr_t)&__linux_syscall+XSIM_UNEXPAND_POINTER_DELTA);
    lookup.directory=atfd(directory);
    if(lookup.path[0]!='/' && __linux_syscall(72,lookup.directory,1,0,0,0,0)<0 && lookup.directory!=-100)return -9;
    /* NOFOLLOW_ANY requires a separate traversal backend. Do not silently
     * weaken that request to final-component NOFOLLOW. */
    /* XNU vfs_attrlist.c:3267,3347-3358 interprets fork as common extended
     * attributes under FSOPT_ATTR_CMN_EXTENDED (attr.h:56). With a zero
     * word it adds no attributes; the FULLPATH record is unchanged. Other
     * options still require their own backend (vfs_attrlist.c:3366-3372,
     * 3420,3552-3556); do not claim those semantics here. */
    if(options&~0x25UL)return -45; /* NOFOLLOW, REPORT_FULLSIZE, CMN_EXTENDED */
    lookup.flags=(options&1)?0:1;
    error=expand(&lookup);
    if(error<0)return translate(error);
    int fd=__linux_syscall(257,lookup.directory,(long)lookup.path,
                           0x200000|0x80000|((options&1)?0x20000:0),0,0,0);
    if(fd<0)return translate(fd);
    /* Linux x86-64 struct stat: st_nlink at offset 16. A deleted object's
     * procfs pseudo-name must not become a purported Darwin filesystem path. */
    uint64_t status[18];
    error=__linux_syscall(5,fd,(long)status,0,0,0,0);
    char canonical[4120]={0};
    if(error>=0 && !status[2])error=-2;
    if(error>=0) {
        char linkname[48]="/proc/self/fd/", digits[12], hostpath[4096];
        size_t count=0, pos=sizeof("/proc/self/fd/")-1;
        unsigned value=(unsigned)fd;
        do {digits[count++]=(char)('0'+value%10);value/=10;} while(value);
        while(count)linkname[pos++]=digits[--count];
        linkname[pos]=0;
        int length=__linux_syscall(89,(long)linkname,(long)hostpath,sizeof(hostpath)-1,0,0,0);
        if(length<0)error=length;
        else if(length==(int)sizeof(hostpath)-1)error=-36;
        else {
            hostpath[length]=0;
            for(int i=0;i<=length;i++)canonical[i]=hostpath[i];
            /* unexpand reads no filesystem state: map this single checked
             * object path using the namespace initialized by expand above.
             * Its historical implementation may prepend 19 bytes without a
             * capacity check; the zeroed scratch has room for that maximum. */
            error=unexpand(canonical);
            /* The pinned helper predates its prefix component-boundary fix.
             * A sibling prefix produces a relative suffix; preserve the real
             * outside object under the helper's /Volumes/SystemRoot namespace. */
            if(error>=0 && canonical[0]!='/') {
                static const char outside[]="/Volumes/SystemRoot";
                if(sizeof(outside)+(size_t)length>sizeof(canonical))error=-36;
                else {
                    for(size_t i=0;i<sizeof(outside)-1;i++)canonical[i]=outside[i];
                    for(int i=0;i<=length;i++)canonical[sizeof(outside)-1+i]=hostpath[i];
                }
            }
            if(error>=0)error=__linux_syscall(5,fd,(long)status,0,0,0,0);
            if(error>=0 && !status[2])error=-2;
        }
    }
    __linux_syscall(3,fd,0,0,0,0,0);
    if(error<0)return translate(error);
    if(capacity<4)return -34;
    if(a.count!=5)return -22;
    /* Nonzero fork still asks for unimplemented attributes, including in
     * extended mode. XNU vfs_attrlist.c:3347-3358 distinguishes the two
     * meanings; neither is provided by this FULLPATH-only backend. */
    if(a.common!=0x08000000 || a.volume || a.directory || a.file || a.fork)return -45;
    size_t length=0;
    while(length<4096 && canonical[length])length++;
    if(length==4096)return -63;
    length++;
    union {uint32_t words[1027];unsigned char bytes[4108];} packed={0};
    size_t total=12+((length+3)&~(size_t)3);
    packed.words[0]=(uint32_t)total;
    packed.words[1]=8;
    packed.words[2]=(uint32_t)length;
    for(size_t i=0;i<length;i++)packed.bytes[12+i]=(unsigned char)canonical[i];
    if(capacity>total)capacity=total;
    return attr_copy(buffer,packed.bytes,capacity,1)?-14:0;
}
long xsim_sys_getattrlist(const char *path,const struct xsim_attrs *attributes,
                         void *buffer,size_t capacity,unsigned long options)
{
    return xsim_sys_getattrlistat(-2,path,attributes,buffer,capacity,options);
}
