/* Optional public boundary for the authored producers. The build must emit one
 * tuple per distinct replacee address; 64 and $INODE64 are aliases on the pinned
 * host. Simulator canonical names use the 64-bit layout. Private direct calls
 * are outside this boundary until the authored dispatch is integrated. */
#include "filesystem_private_dispatch.h"
extern int *__error(void);
static int public_result(long value) {if(value<0){*__error()=(int)-value;return -1;}return (int)value;}
struct tuple {void *replacement,*original;};
#ifdef XSIM_SIMULATOR_PUBLIC
#define LEGACY_ABI 1
#else
#define LEGACY_ABI 0
#endif
#ifdef XSIM_DISABLE_PUBLIC_INTERPOSE
#define EMIT_TUPLE(name)
#else
#define EMIT_TUPLE(name) \
 __attribute__((used,section("__DATA,__interpose"))) \
 static const struct tuple pair_##name={(void *)xsim_identity_public_##name,(void *)original_##name};
#endif
#define WRAP(name,decl,body) \
 extern int original_##name decl __asm__("_" #name); \
 int xsim_identity_public_##name decl {return public_result(body);} \
 EMIT_TUPLE(name)
WRAP(stat,(const char *p,void *b),xsim_identity_statat(-2,p,b,0,LEGACY_ABI))
WRAP(lstat,(const char *p,void *b),xsim_identity_statat(-2,p,b,0x20,LEGACY_ABI))
WRAP(fstat,(int f,void *b),xsim_identity_fstat(f,b,LEGACY_ABI))
WRAP(fstatat,(int f,const char *p,void *b,int flags),xsim_identity_statat(f,p,b,flags,LEGACY_ABI))
WRAP(statfs,(const char *p,void *b),xsim_identity_statfs(p,b,LEGACY_ABI))
WRAP(fstatfs,(int f,void *b),xsim_identity_fstatfs(f,b,LEGACY_ABI))
WRAP(getfsstat,(void *b,int n,int flags),xsim_identity_getfsstat(b,(size_t)n,flags,LEGACY_ABI))
#ifndef XSIM_SIMULATOR_PUBLIC
WRAP(stat64,(const char *p,void *b),xsim_identity_statat(-2,p,b,0,1))
WRAP(lstat64,(const char *p,void *b),xsim_identity_statat(-2,p,b,0x20,1))
WRAP(fstat64,(int f,void *b),xsim_identity_fstat(f,b,1))
WRAP(fstatat64,(int f,const char *p,void *b,int flags),xsim_identity_statat(f,p,b,flags,1))
WRAP(statfs64,(const char *p,void *b),xsim_identity_statfs(p,b,1))
WRAP(fstatfs64,(int f,void *b),xsim_identity_fstatfs(f,b,1))
WRAP(getfsstat64,(void *b,int n,int flags),xsim_identity_getfsstat(b,(size_t)n,flags,1))
#endif
/* The known CSI public metadata route. */
extern long xsim_sys_getattrlist(const char *,const void *,void *,size_t,unsigned long);
extern long xsim_sys_getattrlistat(int,const char *,const void *,void *,size_t,unsigned long);
WRAP(getattrlist,(const char *p,const void *a,void *b,size_t n,unsigned long o),xsim_sys_getattrlist(p,a,b,n,o))
WRAP(getattrlistat,(int f,const char *p,const void *a,void *b,size_t n,unsigned long o),xsim_sys_getattrlistat(f,p,a,b,n,o))
