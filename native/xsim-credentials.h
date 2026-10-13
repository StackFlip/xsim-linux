#ifndef XSIM_CREDENTIALS_H
#define XSIM_CREDENTIALS_H
#include <stdint.h>
enum xsim_credential_operation {
    XSIM_GETUID,XSIM_GETEUID,XSIM_GETGID,XSIM_GETEGID,
    XSIM_SETUID,XSIM_SETEUID,XSIM_SETGID,XSIM_SETEGID,
    XSIM_SETREUID,XSIM_SETREGID
};
enum { XSIM_REAL_ID,XSIM_EFFECTIVE_ID,XSIM_SAVED_ID };
struct xsim_credentials {uint32_t uid[3],gid[3],changed;};
int xsim_credentials_apply(struct xsim_credentials *,uint32_t,uint32_t,uint32_t,uint32_t *);
void xsim_credentials_exec(struct xsim_credentials *);
#endif
