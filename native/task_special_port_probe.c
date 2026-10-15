/* A guarded, immovable receive right still has a movable send right.
 * Exercise actual Task4 storage, queued messages and same-task SETEXEC. */
#include <stdint.h>
#include <stddef.h>
extern uint32_t mach_task_self_;
extern int printf(const char *,...),fflush(void *),strcmp(const char *,const char *);
extern int getpid(void),fork(void),waitpid(int,int *,int);
extern int usleep(unsigned);
extern long __linux_syscall(long,long,long,long,long,long,long);
extern void _exit(int) __attribute__((noreturn));
extern char **environ;
struct options {uint32_t flags,qlimit;uint64_t reserved[2];};
extern int mach_port_construct(uint32_t,const struct options *,uint64_t,uint32_t *);
extern int mach_port_destruct(uint32_t,uint32_t,int,uint64_t);
extern int mach_port_get_refs(uint32_t,uint32_t,int,uint32_t *);
extern int mach_port_deallocate(uint32_t,uint32_t);
extern int task_get_special_port(uint32_t,int,uint32_t *),task_set_special_port(uint32_t,int,uint32_t);
extern int mach_msg(void *,unsigned,unsigned,unsigned,uint32_t,unsigned,uint32_t);
extern int posix_spawnattr_init(void *),posix_spawnattr_destroy(void *);
extern int posix_spawnattr_setflags(void *,short),posix_spawnattr_setspecialport_np(void *,uint32_t,int);
extern int posix_spawnattr_set_darwin_role_np(const void *,uint64_t);
extern int posix_spawn(int *,const char *,const void *,const void *,char *const *,char *const *);
struct message {uint32_t bits,size,remote,local,voucher;int id;uint32_t pid,magic;char trailer[64];};
struct image_info {const char *path;const void *base;const char *symbol;const void *address;};
extern int dladdr(const void *,struct image_info *);
#ifdef XSIM_SIMULATOR
static int original_libc(void) {
 struct image_info image={0};static const unsigned char expected[16]={XSIM_APPLE_LIBC_UUID};
 if(!dladdr((const void *)printf,&image))return 0;
 const unsigned char *header=image.base,*cursor=header+32;
 if(*(const uint32_t *)header!=0xfeedfacfU)return 0;
 for(uint32_t i=0;i<*(const uint32_t *)(header+16);i++) {
  uint32_t kind=*(const uint32_t *)cursor,size=*(const uint32_t *)(cursor+4);
  if(size<8)return 0;
  if(kind==0x1b){for(int j=0;j<16;j++)if(cursor[8+j]!=expected[j])return 0;return 1;}
  cursor+=size;
 }
 return 0;
}
#endif

static int send(uint32_t port) {
 struct message m={.bits=19,.size=32,.remote=port,.id=0x2731,.pid=(uint32_t)getpid(),.magic=0x52494748};
 return mach_msg(&m,1,32,0,0,0,0);
}
static int receive(uint32_t port,int expected) {
 struct message m={0};int r=mach_msg(&m,2|0x100,0,sizeof(m),port,1000,0);
 printf("actual_receive result=%d pid=%u expected=%d magic=%x\n",r,m.pid,expected,m.magic);fflush(0);
 return r||m.id!=0x2731||m.magic!=0x52494748||m.pid!=(uint32_t)expected;
}
int main(int argc,char **argv) {
#ifdef XSIM_SIMULATOR
 if(!original_libc())return 90;
#endif
 if(argc>1&&!strcmp(argv[1],"child")) {
  uint32_t port=0;int r=task_get_special_port(mach_task_self_,4,&port);
  if(r||!port||send(port)||mach_port_deallocate(mach_task_self_,port))return 20;
  return 0;
 }
 int baseline=argc>1&&!strcmp(argv[1],"baseline");
 uint32_t old=0,port=0,got=0,refs=0;const uint64_t guard=UINT64_C(0x73656e6472696768);
 struct options options={.flags=0xb1};
 if(task_get_special_port(mach_task_self_,4,&old))return 1;
 uint32_t inspect=0,unchanged=0;
 if(task_get_special_port(mach_task_self_,5,&inspect)||!inspect)return 30;
 printf("actual_inspect_right linux_pid=%ld port=%u\n",__linux_syscall(39,0,0,0,0,0,0),inspect);fflush(0);
 if(argc>1&&!strcmp(argv[1],"inspect-hold"))usleep(10000000);
 int denied=task_set_special_port(mach_task_self_,4,inspect);
 if(task_get_special_port(mach_task_self_,4,&unchanged)||unchanged!=old)return 31;
 printf("actual_immovable_send_rejection result=%d unchanged_Task4=%u\n",denied,unchanged);fflush(0);
 if(denied!=17||mach_port_deallocate(mach_task_self_,inspect))return 32;
 if(unchanged&&mach_port_deallocate(mach_task_self_,unchanged))return 33;
 if(mach_port_construct(mach_task_self_,&options,guard,&port))return 2;
 if(mach_port_get_refs(mach_task_self_,port,0,&refs)||refs!=1)return 3;
 int result=task_set_special_port(mach_task_self_,4,port);
 printf("actual_guarded_task4_set result=%d port=%u construction_flags=%x initial_send_refs=%u\n",result,port,options.flags,refs);fflush(0);
 if(baseline) {
  if(result!=17||task_get_special_port(mach_task_self_,4,&got)||got!=old)return 4;
  if(got&&mach_port_deallocate(mach_task_self_,got))return 5;
 } else {
  if(result||task_get_special_port(mach_task_self_,4,&got)||got!=port)return 6;
  if(mach_port_get_refs(mach_task_self_,port,0,&refs)||refs!=2)return 7;
  if(send(got)||receive(port,getpid())||mach_port_deallocate(mach_task_self_,got))return 8;
  if(task_set_special_port(mach_task_self_,999,port)!=4)return 9;
  for(int mode=0;mode<3;++mode) {
   void *attr=0;int pid=717;
   if(posix_spawnattr_init(&attr)||posix_spawnattr_setflags(&attr,mode==1?0x40:0x4240)||
      posix_spawnattr_set_darwin_role_np(&attr,mode==0?0:2)||
      posix_spawnattr_setspecialport_np(&attr,0,4))return 34;
   char *args[]={argv[0],"child",0};
   int r=posix_spawn(&pid,argv[0],0,&attr,args,environ);
   uint32_t after=0;
   if(task_get_special_port(mach_task_self_,4,&after))return 35;
   printf("actual_unsupported_setexec mode=%d result=%d pid=%d Task4=%u\n",mode,r,pid,after);fflush(0);
   if(r!=45||pid!=717||after!=port||mach_port_deallocate(mach_task_self_,after)||posix_spawnattr_destroy(&attr))return 36;
   if(mach_port_get_refs(mach_task_self_,port,0,&refs)||refs!=1)return 37;
  }
  /* Failed exec restores the NULL prior Task4. Successful exec sends to the
   * real parent's receive queue through the supplied child send right. */
  for(int failed=1;failed>=0;--failed) {
   int pid=fork(),status=-1;if(pid<0)return 10;
   if(!pid) {
    uint32_t own=0,after=99;void *attr=0;
    if(task_get_special_port(mach_task_self_,4,&own)||!own||task_set_special_port(mach_task_self_,4,0))_exit(21);
    if(posix_spawnattr_init(&attr)||posix_spawnattr_setflags(&attr,0x40)||posix_spawnattr_setspecialport_np(&attr,own,4))_exit(22);
    char *args[]={argv[0],"child",0};
    int r=posix_spawn(0,failed?"/xsim-no-such-guarded-spawn":argv[0],0,&attr,args,environ);
    if(!failed)_exit(23);
    int g=task_get_special_port(mach_task_self_,4,&after);
    printf("actual_guarded_failed_exec result=%d get=%d restored=%u\n",r,g,after);fflush(0);
    if(posix_spawnattr_destroy(&attr)||mach_port_deallocate(mach_task_self_,own))_exit(24);
    _exit(r==2&&!g&&!after?0:25);
   }
   if(waitpid(pid,&status,0)!=pid||status)return 11;
   if(!failed&&receive(port,pid))return 12;
  }
  if(task_set_special_port(mach_task_self_,4,old))return 13;
 }
 if(old&&mach_port_deallocate(mach_task_self_,old))return 14;
 if(mach_port_get_refs(mach_task_self_,port,0,&refs)||refs!=1)return 15;
 if(mach_port_destruct(mach_task_self_,port,-1,guard))return 16;
 printf("actual_guarded_port_cleanup send_refs_before_destruct=%u baseline=%d\n",refs,baseline);fflush(0);
 return 0;
}
