/* Replay the captured SpringBoard184-byte request through original libc. */
#include "spawnattr.h"
#include <stdint.h>
#include <stddef.h>
extern uint32_t mach_task_self_;
extern int printf(const char*,...),fflush(void*),strcmp(const char*,const char*);
extern int fork(void),waitpid(int,int*,int),getpid(void);
extern void _exit(int) __attribute__((noreturn));
extern void* memcpy(void*,const void*,size_t);
extern void* dlsym(void*,const char*);
extern int posix_spawnattr_init(void*),posix_spawnattr_setspecialport_np(void*,uint32_t,int);
extern int posix_spawn_file_actions_init(void*),posix_spawn_file_actions_addopen(void*,int,const char*,int,unsigned);
extern int posix_spawn(int*,const char*,const void*,const void*,char*const*,char*const*);
extern int task_get_special_port(uint32_t,int,uint32_t*),task_set_special_port(uint32_t,int,uint32_t);
extern int task_policy_get(uint32_t,int,int*,unsigned*,int*);
extern int mach_msg(void*,unsigned,unsigned,unsigned,uint32_t,unsigned,uint32_t);
struct options {uint32_t flags,qlimit;uint64_t reserved[2];};
extern int mach_port_construct(uint32_t,const struct options*,uint64_t,uint32_t*);
extern int mach_port_destruct(uint32_t,uint32_t,int,uint64_t),mach_port_deallocate(uint32_t,uint32_t);
struct image_info {const char *path;const void *base;const char *symbol;const void *address;};
extern int dladdr(const void*,struct image_info*);
static int original_libc(void) {
 struct image_info image={0};static const unsigned char uuid[16]={0xf4,0xaa,0x8b,0x6f,0xd3,0x34,0x33,0xae,0x9a,0x49,0x1b,0x6f,0x37,0xf1,0x22,0x4b};
 if(!dladdr((void*)printf,&image))return 0;
 const unsigned char*h=image.base,*p=h+32;
 for(uint32_t i=0;i<*(const uint32_t*)(h+16);i++){uint32_t n=*(const uint32_t*)(p+4);if(n<8)return 0;if(*(const uint32_t*)p==0x1b){for(int k=0;k<16;k++)if(p[8+k]!=uuid[k])return 0;return 1;}p+=n;}return 0;
}

/* Exact frozen original outer SpringBoard request; no port actions or Nano. */
static const unsigned char captured[184]={12,64,0,0,255,255,255,255,0,0,0,0,0,0,0,0,7,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,1,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,1,0,0,0,0,0,0,0,0,0,0,0,255,255,255,255,255,255,255,255,255,255,255,255,0,0,0,0,0,0,0,0,2,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,255,255,255,255,255,255,255,255,255,255,255,255,255,255,255,255,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0};
struct message {uint32_t bits,size,remote,local,voucher;int id;uint32_t pid,nano,role,apptype,importance,fork_validated;char trailer[64];};
typedef int(*rpc_type)(uint32_t,uint64_t,const uint32_t*,uint32_t,int32_t,uint64_t*);
int main(int argc,char**argv,char**env,char**apple) {
 if(!original_libc())return 90;
 rpc_type query=(rpc_type)dlsym((void*)-2,"xsim_watchports_rpc");
 if(!query)return 91;
 if(argc>1&&!strcmp(argv[1],"adaptive-child")) {
  uint64_t t=99,imp=99;int r=-1,d=0;unsigned n=1;
  if(query(9,0,0,0,0,&t)||query(10,0,0,0,0,&imp)||task_policy_get(mach_task_self_,1,&r,&n,&d))return 50;
  return t==3&&imp==4&&r==7?0:51;
 }
 if(argc>1&&!strcmp(argv[1],"child")) {
  struct message m={.bits=19,.size=48,.id=0x3232,.pid=(uint32_t)getpid()};
  int role=-1,def=0;unsigned count=1;uint64_t type=99,importance=99;
  if(task_policy_get(mach_task_self_,1,&role,&count,&def)||role!=7||count!=1)return 20;
  if(query(9,0,0,0,0,&type)||type!=5||query(10,0,0,0,0,&importance)||importance!=11)return 21;
  m.role=role;m.apptype=type;m.importance=importance;
  for(unsigned i=0;apple&&apple[i];i++)if(!strcmp(apple[i],"MallocNanoZone=1"))m.nano++;
  if(m.nano)return 22;
  int child=fork(),status=-1;if(child<0)return 23;
  if(!child) {
   uint64_t t=99,imp=99;int r=-1,d=0;unsigned n=1;
   if(query(9,0,0,0,0,&t)||query(10,0,0,0,0,&imp)||task_policy_get(mach_task_self_,1,&r,&n,&d))_exit(40);
   _exit(t==5&&imp==11&&!r?0:41);
  }
  if(waitpid(child,&status,0)!=child||status)return 24;
  m.fork_validated=1;
  /* A failed exec preserves the app's real state; unsupported clamp never
   * starts a replacement. Then a real app->Adaptive exec must clear denap
   * before enabling receiver state on its new IPC importance object. */
  void*attr=0;if(posix_spawnattr_init(&attr))return 27;
  memcpy(attr,captured,sizeof(captured));
  struct xsim_spawnattr_legacy *a=attr;a->flags=0x40;a->apptype=0x600;a->qos_clamp=1;
  uint32_t before=0,after=0;
  if(task_get_special_port(mach_task_self_,4,&before))return 28;
  char*args[]={argv[0],"adaptive-child",0};
  if(posix_spawn(0,"/xsim-no-such-app-exec",0,&attr,args,env)!=45)return 29;
  a->qos_clamp=0;
  if(posix_spawn(0,"/xsim-no-such-app-exec",0,&attr,args,env)!=2||
     query(9,0,0,0,0,&type)||type!=5||query(10,0,0,0,0,&importance)||importance!=11||
     task_policy_get(mach_task_self_,1,&role,&count,&def)||role!=7||
     task_get_special_port(mach_task_self_,4,&after)||after!=before)return 30;
  if(before&&mach_port_deallocate(mach_task_self_,before))return 31;
  if(after&&mach_port_deallocate(mach_task_self_,after))return 32;
  m.fork_validated|=4;
  child=fork();status=-1;if(child<0)return 33;
  if(!child){int error=posix_spawn(0,argv[0],0,&attr,args,env);(void)error;_exit(42);}
  if(waitpid(child,&status,0)!=child||status)return 34;
  m.fork_validated|=2;
  if(task_get_special_port(mach_task_self_,4,&m.remote)||!m.remote)return 25;
  return mach_msg(&m,1,m.size,0,0,0,0)?26:0;
 }
 void*attr=0,*files=0;
 if(posix_spawnattr_init(&attr)||posix_spawn_file_actions_init(&files))return 1;
 memcpy(attr,captured,sizeof(captured));
 for(int fd=0;fd<3;fd++)if(posix_spawn_file_actions_addopen(&files,fd,"/dev/null",fd,0))return 2;
 uint32_t port=0,prior=0;const uint64_t guard=0x3232737061776e;
 struct options options={.flags=0xb1};
 if(mach_port_construct(mach_task_self_,&options,guard,&port)||task_get_special_port(mach_task_self_,4,&prior)||task_set_special_port(mach_task_self_,4,port))return 3;
 int pid=-123,status=-1;char*args[]={argv[0],"child",0};
 int error=posix_spawn(&pid,argv[0],&files,&attr,args,env);
 printf("captured184_ordinary flags=0x400c apptype_request=0x100 darwin_role_request=2 qos_clamp=0 port_actions=0 open_actions=3 error=%d pid=%d original_libc=1 scheduler_promotion=none\n",error,pid);fflush(0);
 int baseline=argc>1&&!strcmp(argv[1],"baseline"),result=0;
 if(baseline) {if(error!=45||pid!=-123)result=4;}
 else if(error)result=5;
 else {
  struct message m={0};int r=mach_msg(&m,2|0x100,0,sizeof(m),port,120000,0);
  int w=waitpid(pid,&status,0);
  printf("app_default receive=%d child=%u expected=%d role=%u apptype=%u importance_bits=%u nano=%u fork_transition_failedexec_bits=%u wait=%d status=%d Task4_message=%d\n",r,m.pid,pid,m.role,m.apptype,m.importance,m.nano,m.fork_validated,w,status,!r);fflush(0);
  if(r||m.pid!=(uint32_t)pid||m.role!=7||m.apptype!=5||m.importance!=11||m.nano||m.fork_validated!=7||w!=pid||status)result=6;
 }
 if(task_set_special_port(mach_task_self_,4,prior))return 7;
 if(prior&&mach_port_deallocate(mach_task_self_,prior))return 8;
 if(mach_port_destruct(mach_task_self_,port,-1,guard))return 9;
 return result;
}
