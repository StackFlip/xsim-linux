#include "device_identity_fixture.c"
#include <fcntl.h>
static int store_open(const char *path,int flags,...)
{
    (void)flags;return open(path,O_CREAT|O_EXCL|O_RDWR,0600);
}
static int store_getattr(const char *p,const void *a,void *b,size_t n,unsigned long o)
{
    long r=xsim_sys_getattrlist(p,a,b,n,o);
    if(r<0){errno=(int)-r;return -1;}return (int)r;
}
static int store_swap(const char *a,const char *b,unsigned flags)
{
    long r=xsim_sys_renameatx_np(-2,a,-2,b,flags);
    if(r<0){errno=(int)-r;return -1;}return (int)r;
}
#define open store_open
#define getattrlist store_getattr
#define renamex_np store_swap
#define fstatat fixture_public_fstatat
#include "../native/store_replace_probe.c"
