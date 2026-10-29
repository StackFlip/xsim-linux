#include "filesystem_identity.h"
extern int xsim_filesystem_identity_rpc(int, uint64_t, uint64_t *, uint32_t *, uint32_t *);
/* Shared across threads, inherited by fork, never reset after disconnect.
 * Exec drops this state together with the executable's filesystem caches. */
static uint64_t owner_epoch;
int xsim_filesystem_identity(int fd, uint32_t pair[2])
{
    uint64_t expected=__atomic_load_n(&owner_epoch,__ATOMIC_ACQUIRE), observed=0;
    uint32_t low=0, high=0;
    if(!pair)return -14;
    int code=xsim_filesystem_identity_rpc(fd,expected,&observed,&low,&high);
    if(code)return (code>0 || code < -106)?-5:code;
    if(!observed || !low)return -5;
    if(!expected) {
        uint64_t zero=0;
        if(!__atomic_compare_exchange_n(&owner_epoch,&zero,observed,0,
                                       __ATOMIC_ACQ_REL,__ATOMIC_ACQUIRE) && zero!=observed)
            return -70; /* Darwin ESTALE */
    } else if(expected!=observed)return -70;
    pair[0]=low;pair[1]=high;
    return 0;
}
