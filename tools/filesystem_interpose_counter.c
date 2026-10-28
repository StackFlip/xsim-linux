/* No logging, allocation, errno access or identity policy in a wrapper. */
typedef unsigned long u64;
struct tuple { void *replacement; void *original; };
volatile u64 xsim_fs_counts[14];
#define WRAP(id,name,decl,args) \
 extern int lower_##id decl __asm__("_" #name); \
 int xsim_fs_##name decl; \
 __attribute__((used,section("__DATA,__interpose"))) \
 static const struct tuple pair_##id = {(void*)xsim_fs_##name,(void*)lower_##id}; \
 __attribute__((noinline)) int xsim_fs_##name decl { \
 __atomic_fetch_add(&xsim_fs_counts[id],1,__ATOMIC_RELAXED); \
 return ((int (*) decl)((const volatile struct tuple*)&pair_##id)->original) args; }
WRAP(0,getfsstat,(void*b,int n,int f),(b,n,f))
#ifndef XSIM_SIMULATOR_PUBLIC
WRAP(1,getfsstat64,(void*b,int n,int f),(b,n,f))
#endif
WRAP(2,statfs,(const char*p,void*b),(p,b))
#ifndef XSIM_SIMULATOR_PUBLIC
WRAP(3,statfs64,(const char*p,void*b),(p,b))
#endif
WRAP(4,fstatfs,(int f,void*b),(f,b))
#ifndef XSIM_SIMULATOR_PUBLIC
WRAP(5,fstatfs64,(int f,void*b),(f,b))
#endif
WRAP(6,stat,(const char*p,void*b),(p,b))
#ifndef XSIM_SIMULATOR_PUBLIC
WRAP(7,stat64,(const char*p,void*b),(p,b))
#endif
WRAP(8,fstat,(int f,void*b),(f,b))
#ifndef XSIM_SIMULATOR_PUBLIC
WRAP(9,fstat64,(int f,void*b),(f,b))
#endif
WRAP(10,lstat,(const char*p,void*b),(p,b))
#ifndef XSIM_SIMULATOR_PUBLIC
WRAP(11,lstat64,(const char*p,void*b),(p,b))
#endif
WRAP(12,fstatat,(int f,const char*p,void*b,int flags),(f,p,b,flags))
#ifndef XSIM_SIMULATOR_PUBLIC
WRAP(13,fstatat64,(int f,const char*p,void*b,int flags),(f,p,b,flags))
#endif
u64 xsim_fs_count(int n){return n>=0&&n<14?__atomic_load_n(&xsim_fs_counts[n],__ATOMIC_RELAXED):0;}
#ifndef XSIM_SIMULATOR_PUBLIC
void *xsim_fs_original_getfsstat64(void){return ((const volatile struct tuple*)&pair_1)->original;}

#endif
