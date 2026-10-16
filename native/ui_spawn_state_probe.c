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
struct message {uint32_t bits,size,remote,local,voucher;int id;uint32_t pid,nano,role,apptype,importance,fork_validated;char trailer[64];};
static const unsigned char captured[184]={64,66,0,0,0,0,0,0,0,0,0,0,0,0,0,0,7,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,1,0,0,0,0,0,0,0,0,0,0,0,255,255,255,255,255,255,255,255,255,255,255,255,0,0,0,0,0,0,0,0,2,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,255,255,255,255,255,255,255,255,255,255,255,255,255,255,255,255,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0};
int main(int argc,char**argv,char**env,char**apple) {
 if(!original_libc())return 90;
 if(argc>1&&!strcmp(argv[1],"child")) {
  struct message m={.bits=19,.size=48,.id=0x3131,.pid=(uint32_t)getpid()};
  int role=-1,def=0;unsigned count=1;
  if(task_policy_get(mach_task_self_,1,&role,&count,&def)||role!=7||count!=1)return 20;
  m.role=role;
  for(unsigned i=0;apple&&apple[i];i++)if(!strcmp(apple[i],"MallocNanoZone=1"))m.nano++;
  if(m.nano!=1)return 21;
  uint64_t type=99;typedef int(*rpc)(uint32_t,uint64_t,const uint32_t*,uint32_t,int32_t,uint64_t*);
  rpc query=(rpc)dlsym((void*)-2,"xsim_watchports_rpc");
  if(!query||query(9,0,0,0,0,&type))return 22;
  m.apptype=type;
  uint64_t importance=99;
  if(query(10,0,0,0,0,&importance))return 25;
  m.importance=importance;
  if(type==3) {
   if(importance!=4)return 26;
   int child=fork(),status=-1;if(child<0)return 27;
   if(!child) {
    uint64_t child_type=99,child_importance=99;int child_role=-1,child_default=0;unsigned child_count=1;
    if(query(9,0,0,0,0,&child_type)||query(10,0,0,0,0,&child_importance)||
       task_policy_get(mach_task_self_,1,&child_role,&child_count,&child_default))_exit(40);
    _exit(child_type==4&&!child_importance&&!child_role?0:41);
   }
   if(waitpid(child,&status,0)!=child||status)return 28;
   m.fork_validated=1;
  }
  if(task_get_special_port(mach_task_self_,4,&m.remote)||!m.remote)return 23;
  return mach_msg(&m,1,m.size,0,0,0,0)?24:0;
 }
 struct image_info binding={0};dladdr((void*)posix_spawn,&binding);
 printf("public_posix_spawn_image=%s\n",binding.path);fflush(0);
 uint32_t port=0;const uint64_t guard=0x3131737061776e;
 struct options options={.flags=0xb1};
 if(mach_port_construct(mach_task_self_,&options,guard,&port))return 1;
 typedef int(*rpc)(uint32_t,uint64_t,const uint32_t*,uint32_t,int32_t,uint64_t*);
 rpc inherited_query=(rpc)dlsym((void*)-2,"xsim_watchports_rpc");uint64_t inherited_type=99;
 if(!inherited_query||inherited_query(9,0,0,0,0,&inherited_type))return 17;
 printf("parent_inherited_apptype=%llu\n",(unsigned long long)inherited_type);fflush(0);
 uint32_t prior=0;
 if(task_get_special_port(mach_task_self_,4,&prior)||task_set_special_port(mach_task_self_,4,port))return 5;
 for(int adaptive=0;adaptive<3;adaptive++) {
  int pid=fork(),status=-1;if(pid<0)return 2;
  if(!pid) {
   uint32_t own=0;if(task_get_special_port(mach_task_self_,4,&own)||!own||task_set_special_port(mach_task_self_,4,0))_exit(15);
   void*attr=0,*files=0;if(posix_spawnattr_init(&attr)||posix_spawn_file_actions_init(&files))_exit(10);
   memcpy(attr,captured,sizeof(captured));
   ((struct xsim_spawnattr_legacy*)attr)->apptype=adaptive==1?0x600:adaptive==2?0x300:0;
   if(posix_spawnattr_setspecialport_np(&attr,own,4))_exit(11);
   for(int fd=0;fd<3;fd++)if(posix_spawn_file_actions_addopen(&files,fd,"/dev/null",0x20000,0666))_exit(12);
   char*args[]={argv[0],"child",0};
   int err=posix_spawn(0,argv[0],&files,&attr,args,env);
   printf("unexpected_setexec_return error=%d\n",err);fflush(0);_exit(13);
  }
  struct message m={0};int r=mach_msg(&m,2|0x100,0,sizeof(m),port,90000,0);
  int w=waitpid(pid,&status,0);
  printf("captured184_setexec adaptive=%d receive=%d pid=%u expected=%d nano=%u role=%u apptype=%u wait=%d status=%d importance_bits=%u adaptive_fork_checked=%u Task4_message=1 original_libc=1 scheduler_promotion=none\n",adaptive,r,m.pid,pid,m.nano,m.role,m.apptype,w,status,m.importance,m.fork_validated);fflush(0);
  if(r||m.pid!=(uint32_t)pid||m.nano!=1||m.role!=7||m.apptype!=(adaptive==1?3u:adaptive==2?2u:inherited_type)||w!=pid||status||m.importance!=(adaptive==1?4u:1u)||m.fork_validated!=(adaptive==1?1u:0u))return 3;
 }
 /* A failed image replacement must preserve actual role, apptype and Task4. */
 int failed=fork(),failure_status=-1;if(failed<0)return 7;
 if(!failed) {
  uint32_t own=0,after=99;void*attr=0;int role=-1,def=0;unsigned count=1;
  if(task_get_special_port(mach_task_self_,4,&own)||!own||task_set_special_port(mach_task_self_,4,0))_exit(30);
  if(posix_spawnattr_init(&attr))_exit(31);memcpy(attr,captured,sizeof(captured));
  ((struct xsim_spawnattr_legacy*)attr)->apptype=0x300;
  if(posix_spawnattr_setspecialport_np(&attr,own,4))_exit(32);
  char*args[]={argv[0],"child",0};
  ((struct xsim_spawnattr_legacy*)attr)->qos_clamp=1;
  int refused=posix_spawn(0,"/xsim-no-such-ui-exec",0,&attr,args,env);
  if(refused!=45||task_get_special_port(mach_task_self_,4,&after)||after)_exit(35);
  ((struct xsim_spawnattr_legacy*)attr)->qos_clamp=0;
  int error=posix_spawn(0,"/xsim-no-such-ui-exec",0,&attr,args,env);
  if(error!=2||task_get_special_port(mach_task_self_,4,&after)||after||
     task_policy_get(mach_task_self_,1,&role,&count,&def)||role)_exit(33);
  typedef int(*rpc)(uint32_t,uint64_t,const uint32_t*,uint32_t,int32_t,uint64_t*);
  rpc query=(rpc)dlsym((void*)-2,"xsim_watchports_rpc");uint64_t type=99;
  if(!query||query(9,0,0,0,0,&type)||type!=inherited_type)_exit(34);
  _exit(0);
 }
 if(waitpid(failed,&failure_status,0)!=failed||failure_status)return 8;
 printf("failed_setexec clamp_refusal=45 error=2 preserved_Task4=0 preserved_role=0 preserved_apptype=%llu child_reaped=1\n",(unsigned long long)inherited_type);fflush(0);
 if(task_set_special_port(mach_task_self_,4,prior))return 6;
 if(prior&&mach_port_deallocate(mach_task_self_,prior))return 9;
 return mach_port_destruct(mach_task_self_,port,-1,guard)?4:0;
}
