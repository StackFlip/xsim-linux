#include "spawn_ports.h"
#include "spawnattr.h"
#include "watchports.h"
#include <assert.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
static int effects,forbidden_reads,backend_calls,local_errno;
uint32_t mach_task_self_=259;
struct vector {void* base;size_t size;};
long __linux_syscall(long n,long a,long b,long c,long d,long e,long f) {
 (void)a;(void)c;(void)e;(void)f;
 if(n==39)return 99;
 if(n==14){if(c)*(uint64_t*)c=0;return 0;}
 if(n==127){*(uint64_t*)a=0;return 0;}
 if(n==1)return c;
 assert(n==310);struct vector* local=(void*)b;struct vector* remote=(void*)d;
 if(remote->base==(void*)1){forbidden_reads++;return -14;}
 assert(local->size==remote->size);memcpy(local->base,remote->base,local->size);return local->size;
}
int mach_port_mod_refs(uint32_t t,uint32_t p,int r,int d){(void)t;(void)p;(void)r;(void)d;effects++;return 17;}
int mach_port_deallocate(uint32_t t,uint32_t p){(void)t;(void)p;effects++;return 0;}
int task_get_special_port(uint32_t t,int w,uint32_t* p){(void)t;(void)w;(void)p;effects++;return 17;}
int task_set_special_port(uint32_t t,int w,uint32_t p){(void)t;(void)w;(void)p;effects++;return 17;}
int xsim_watchports_rpc(uint32_t op,uint64_t token,const uint32_t* names,uint32_t count,int32_t child,uint64_t* value){(void)op;(void)token;(void)names;(void)count;(void)child;(void)value;effects++;return -1;}
long xsim_watchports_raw_spawn(int* pid,const char* path,const void* desc,char** argv,char** env,uint64_t token){(void)pid;(void)path;(void)desc;(void)argv;(void)env;(void)token;effects++;return -1;}
int __iopolicysys(int command,void* request){(void)command;(void)request;return -1;}
int* __error(void){return &local_errno;}
static long backend(int* pid,const char* path,const void* desc,char** argv,char** env){(void)pid;(void)path;(void)desc;(void)argv;(void)env;backend_calls++;return -2;}
int main(void) {
 struct xsim_spawnattr_legacy attr={0};
 struct {size_t attr_size;void* attr;size_t file_size;void* files;size_t port_size;void* ports;} desc={sizeof(attr),&attr,3128,(void*)1,32,(void*)1};
 attr.apptype=0x500;
 for(int mode=0;mode<2;mode++){
  attr.flags=mode?0x40:0x400c;
  struct xsim_spawnattr_legacy before=attr;int pid=717;
  assert(xsim_spawn_ports_invoke(backend,&pid,"must-not-run",&desc,NULL,NULL)==-45);
  assert(pid==717&&!effects&&forbidden_reads==0&&!backend_calls);
  assert(!memcmp(&attr,&before,sizeof(attr)));
 }
 /* Unknown roles must fail before inaccessible actions on both routes. */
 attr.apptype=0x100;
 const int rejected_roles[]={-1,5,6,7,2147483647};
 for(unsigned i=0;i<sizeof(rejected_roles)/sizeof(rejected_roles[0]);i++){
  attr.darwin_role=rejected_roles[i];
  for(int watched=0;watched<2;watched++){
   attr.flags=0x400c;
   desc.port_size=watched?32:0;desc.ports=watched?(void*)1:NULL;
   struct xsim_spawnattr_legacy before=attr;int pid=717;
   assert(xsim_spawn_ports_invoke(backend,&pid,"unsupported-role",&desc,NULL,NULL)==-45);
   assert(pid==717&&!effects&&forbidden_reads==0&&!backend_calls);
   assert(!memcmp(&attr,&before,sizeof(attr)));
  }
 }
 puts("unknown_roles_rejected_before_ordinary_or_watched_actions=1");
 attr.darwin_role=0;
 /* AppNonUI (0x200) is admitted on both ordinary and watched non-SETEXEC paths. */
 attr.apptype=0x200;
 attr.flags=0x400c;
 attr.priority=attr.memlimit_active=attr.memlimit_inactive=-1;
 for(int i=0;i<4;i++)attr.subcpuprefs[i]=-1;
 desc.file_size=0;desc.files=NULL;desc.port_size=0;desc.ports=NULL;
 effects=0;forbidden_reads=0;backend_calls=0;
 assert(xsim_spawn_ports_invoke(backend,NULL,"app-nonui-ordinary",&desc,NULL,NULL)==-1);
 assert(effects==1&&forbidden_reads==0&&backend_calls==0);
 struct { int32_t allocated, count; struct { uint32_t type, mask, port, behavior, flavor; int32_t which; } action; } watch_ports = {
  1, 1, {3, 0, 777, 0, 0, 0}
 };
 desc.port_size=sizeof(watch_ports);desc.ports=&watch_ports;
 effects=0;forbidden_reads=0;backend_calls=0;
 assert(xsim_spawn_ports_invoke(backend,NULL,"app-nonui-watched",&desc,NULL,NULL)==-1);
 assert(effects==1&&forbidden_reads==0&&backend_calls==0);
 attr.apptype=0x700;
 {
  int pid=717;
  effects=0;forbidden_reads=0;backend_calls=0;
  assert(xsim_spawn_ports_invoke(backend,&pid,"unsupported-driver-watched",&desc,NULL,NULL)==-45);
  assert(pid==717&&!effects&&forbidden_reads==0&&!backend_calls);
 }
 memset(&attr,0,sizeof(attr));
 desc.file_size=0;desc.files=NULL;desc.port_size=0;desc.ports=NULL;
 effects=0;forbidden_reads=0;backend_calls=0;
 assert(xsim_spawn_ports_invoke(backend,NULL,"ordinary",&desc,NULL,NULL)==-2&&backend_calls==1);
 assert(!effects&&forbidden_reads==0);
 puts("daemon_policy_rejected_before_actions_and_rights=1 app_nonui_admitted=1 ordinary_default_delegates=1");
 return 0;
}
