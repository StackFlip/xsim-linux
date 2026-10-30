/* Simulator canonical getfsstat has the INODE64 layout (2168 byte records).
 * Override the authored bridge's reexport, before Apple's resolver selects the
 * host raw syscall. Keep all descriptor/epoch/table refusals in the producer. */
#include <stddef.h>
extern long xsim_identity_getfsstat(void *,size_t,int,int);
extern int *__error(void);
int getfsstat(void *buffer,int bytes,int flags)
{
    long result=xsim_identity_getfsstat(buffer,(size_t)bytes,flags,1);
    if(result<0){*__error()=(int)-result;return -1;}
    return (int)result;
}
