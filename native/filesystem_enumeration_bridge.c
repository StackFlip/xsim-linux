/* Simulator canonical getfsstat has the INODE64 layout (2168 byte records).
 * Override the authored bridge's reexport, before Apple's resolver selects the
 * host raw syscall. Keep all descriptor/epoch/table refusals in the producer. */
#include <stddef.h>
#include <stdint.h>
extern long xsim_identity_getfsstat(void *,size_t,int,int);
extern long xsim_identity_fstat(int,void *,int);
extern int *__error(void);
int getfsstat(void *buffer,int bytes,int flags)
{
    long result=xsim_identity_getfsstat(buffer,(size_t)bytes,flags,1);
    if(result<0){*__error()=(int)-result;return -1;}
    return (int)result;
}
/* The Simulator's canonical fstat is INODE64, just like its root FSID
 * consumer. Define it here before the original shim's reexport can forward
 * to host syscall339. The producer pins the real descriptor and supplies
 * the entire checked144-byte record; this boundary only converts errno. */
int fstat(int fd,void *buffer)
{
    long result=xsim_identity_fstat(fd,buffer,1);
    if(result<0){*__error()=(int)-result;return -1;}
    return (int)result;
}
/* Canonical Simulator count ABI; the producer owns cookies and record copyout. */
struct xsim_attrs;
extern long xsim_sys_getattrlistbulk(int,const struct xsim_attrs *,void *,size_t,uint64_t);
int getattrlistbulk(int fd,const void *attributes,void *buffer,size_t bytes,
                   uint64_t options)
{
    long result=xsim_sys_getattrlistbulk(fd,attributes,buffer,bytes,options);
    if(result<0){*__error()=(int)-result;return -1;}
    return (int)result;
}
