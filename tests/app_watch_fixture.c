#define _GNU_SOURCE
#include "spawn_ports.h"
#include "spawnattr.h"
#include <assert.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <unistd.h>
#include <sys/syscall.h>
#include <errno.h>
#include <signal.h>
uint32_t mach_task_self_=259;
static int effects;
long __linux_syscall(long n,long a,long b,long c,long d,long e,long f) {
 assert(!(n==SYS_write && a==2)); /* Caller fd 2 must never receive diagnostics. */
 long r=syscall(n,a,b,c,d,e,f);return r<0?-errno:r;
}
int mach_port_mod_refs(uint32_t a,uint32_t b,int c,int d){(void)a;(void)b;(void)c;(void)d;assert(0);return 0;}
int mach_port_deallocate(uint32_t a,uint32_t b){(void)a;(void)b;assert(0);return 0;}
int task_get_special_port(uint32_t a,int b,uint32_t*c){(void)a;(void)b;(void)c;assert(0);return 0;}
int task_set_special_port(uint32_t a,int b,uint32_t c){(void)a;(void)b;(void)c;assert(0);return 0;}
int __iopolicysys(int a,void*b){(void)a;(void)b;return -1;}
int *__error(void){return &errno;}
int xsim_watchports_rpc(uint32_t op,uint64_t token,const uint32_t *names,uint32_t count,int32_t child,uint64_t *value){
 (void)child;effects++;
 if(op==1){assert(count==1&&names[0]==123);*value=42;return 0;}
 assert(op==4&&token==42);return 0;
}
long xsim_watchports_raw_spawn(int *pid,const char *path,const void *desc,char **argv,char **env,uint64_t token){
 (void)pid;(void)path;(void)desc;(void)argv;(void)env;assert(token==42 || token==0);
 const struct {size_t as;const struct xsim_spawnattr_legacy*a;size_t fs;void*f;size_t ps;void*p;} *d=desc;
 assert(d->a->apptype==0x100 && (d->a->darwin_role>=0 && d->a->darwin_role<=4));
 assert(!d->ps && !d->p);effects++;return -2;
}
static long backend(int*a,const char*b,const void*c,char**d,char**e){(void)a;(void)b;(void)c;(void)d;(void)e;assert(0);return 0;}
int main(int argc,char**argv){
 (void)argv;
 struct xsim_spawnattr_legacy base={0};base.flags=0x400c;base.apptype=0x100;
 base.priority=base.memlimit_active=base.memlimit_inactive=-1;
 for(int i=0;i<4;i++)base.subcpuprefs[i]=-1;
 struct {int allocated,count;uint32_t type,mask,port,behavior,flavor;int which;} ports={1,1,3,0,123,0,0,0};
 struct {size_t as;void*a;size_t fs;void*f;size_t ps;void*p;} desc={sizeof(base),&base,0,0,sizeof(ports),&ports};
 if(argc>1){int fds[2];assert(!pipe(fds));close(fds[0]);assert(dup2(fds[1],2)==2);close(fds[1]);signal(SIGPIPE,SIG_DFL);}
 assert(xsim_spawn_ports_invoke(backend,0,"missing",&desc,0,0)==-2&&effects==3);
 for(int role=1;role<=4;role++){
  base.darwin_role=role; effects=0;
  assert(xsim_spawn_ports_invoke(backend,0,"missing",&desc,0,0)==-2&&effects==3);
  for(int policy=0;policy<=2;policy++) {
   base.options=XSIM_SPAWN_OPTION_DATALESS_IOPOLICY;base.dataless_iopolicy=policy;effects=0;
   assert(xsim_spawn_ports_invoke(backend,0,"missing",&desc,0,0)==-2&&effects==3);
  }
  base.options=0;
  size_t saved=desc.ps; void *saved_ports=desc.p;
  desc.ps=0; desc.p=0; effects=0;
  assert(xsim_spawn_ports_invoke(backend,0,"missing",&desc,0,0)==-2&&effects==1);
  desc.ps=saved; desc.p=saved_ports;
 }
 base.darwin_role=2;
 for(int role=1;role<=4;role++) for(int i=0;i<8;i++){
  struct xsim_spawnattr_legacy attr=base;attr.darwin_role=role;desc.a=&attr;effects=0;
  switch(i){case 0:attr.darwin_role=5;break;case 1:attr.qos_clamp=1;break;
   case 2:attr.jetsam_flags=1;break;case 3:attr.mac_extensions=(void*)1;break;
   case 4:attr.subcpuprefs[0]=0;break;case 5:attr.flags|=0x80;break;case 6:attr.options=0x8000;break;
   case 7:attr.thread_limit=1;break;}
  assert(xsim_spawn_ports_invoke(backend,0,"missing",&desc,0,0)==-45&&effects==0);
 }
 puts("app_watch_missing_target=2 unsupported_fields=45 closed_stderr_survived=1");return 0;
}
