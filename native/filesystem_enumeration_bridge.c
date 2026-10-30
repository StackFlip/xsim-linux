/* Simulator canonical getfsstat has the INODE64 layout (2168 byte records).
 * Override the authored bridge's reexport, before Apple's resolver selects the
 * host raw syscall. Keep all descriptor/epoch/table refusals in the producer. */
#include <stddef.h>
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
