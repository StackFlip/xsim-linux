#include "fullpath_extended_fixture.c"
long xsim_sys_getuid(void){return getuid();}
long xsim_sys_getgid(void){return getgid();}
long xsim_sys_gettid(uint32_t *u,uint32_t *g){(void)u;(void)g;return -3;}
long xsim_sys_getgroups(uint32_t n,uint32_t *g){
    if(!n)return getgroups(0,0)+1;
    int count=getgroups((int)n-1,(gid_t *)(g+1));
    if(count<0)return -errno;
    g[0]=getegid();return count+1;
}
