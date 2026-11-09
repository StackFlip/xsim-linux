static dtape_task_t *current;
static _Thread_local dtape_thread_t thread;
static int local_errno;
int *__error(void) {return &local_errno;}
int __iopolicysys(int command,void *param) {
 long r=xsim_sys_iopolicysys(command,param);
 if(r<0){local_errno=-r;return -1;}return r;
}
long __linux_syscall(long n,long a,long b,long c,long d,long e,long f) {
 return syscall(n,a,b,c,d,e,f);
}
int xsim_watchports_rpc(uint32_t op,uint64_t token,const uint32_t *names,
 uint32_t scope,int32_t value,uint64_t *out) {
 (void)token;(void)names;
 return dtape_task_dataless_policy(current,&thread,op-10,scope,value,out);
}
static int policy(int command,int scope,int value) {
 struct {int scope,type,policy;} param={scope,3,value};
 int r=xsim_sys_iopolicysys(command,&param);
 return r?r:param.policy;
}
static void *new_thread(void *unused) {
 (void)unused;assert(policy(1,1,77)==0);
 assert(policy(2,1,2)==2);assert(policy(1,1,99)==2);return NULL;
}
#include <pthread.h>
int main(int argc,char **argv) {
 if(argc==3) {
  int fd=atoi(argv[2]);
  current=mmap(NULL,sizeof(*current),PROT_READ|PROT_WRITE,MAP_SHARED,fd,0);
  assert(current!=MAP_FAILED && policy(1,0,-1)==2);
  assert(policy(1,1,-1)==0);return 0;
 }
 char name[]="/tmp/xsim-policy-XXXXXX";int fd=mkstemp(name);assert(fd>=0);unlink(name);
 assert(!ftruncate(fd,sizeof(*current)));
 current=mmap(NULL,sizeof(*current),PROT_READ|PROT_WRITE,MAP_SHARED,fd,0);
 assert(current!=MAP_FAILED);replace(current,NULL,100);
 assert(policy(1,0,999)==1 && policy(1,1,999)==0);
 for(int scope=0;scope<2;scope++)for(int v=0;v<=2;v++) {
  assert(policy(2,scope,v)==v);
  assert(policy(1,scope,999)==(!scope && !v?1:v));
 }
 for(int v=-2;v<=4;v++)if(v<0||v>2)assert(policy(2,0,v)==-22);
 assert(policy(1,2,0)==-22);assert(policy(9,0,0)==-22);
 struct {int scope,type,policy;} other={0,0,2};
 for(int type=0;type<12;type++)if(type!=3){other.type=type;assert(xsim_sys_iopolicysys(2,&other)==-45);}
 assert(xsim_sys_iopolicysys(1,(void*)1)==-14);
 assert(policy(2,1,1)==1);
 pthread_t t;assert(!pthread_create(&t,NULL,new_thread,NULL));assert(!pthread_join(t,NULL));
 assert(policy(1,1,0)==1); /* other thread must not overwrite this thread */
 for(int v=0;v<=2;v++) {
  struct xsim_spawnattr_legacy attr={0};attr.options=XSIM_SPAWN_OPTION_DATALESS_IOPOLICY;
  attr.dataless_iopolicy=v;
  uint64_t out=0;assert(!dtape_task_ui_spawn_metadata(current,6,xsim_spawnattr_metadata_flags(&attr),0,0,&out));
  dtape_task_t child;replace(&child,current,100);*current=child;
  assert(policy(1,0,0)==(v==2?2:1));
  replace(&child,current,101);assert(child.dataless_policy==current->dataless_policy);
 }
 /* Invalid metadata must neither stage nor change process state. */
 for(int flags=12;flags<16;flags++) {
  uint64_t untouched=999;dtape_task_t before=*current;
  assert(dtape_task_ui_spawn_metadata(current,6,flags,0,0,&untouched)==-45);
  assert(!memcmp(current,&before,sizeof(before)) && untouched==999);
 }
 /* Failed exec cancels pending metadata without altering the process. */
 uint64_t out=0;assert(!dtape_task_ui_spawn_metadata(current,6,2,0,0,&out));
 assert(!dtape_task_ui_spawn_metadata(current,7,0,0,0,&out));
 dtape_task_t child;replace(&child,current,100);assert(child.dataless_policy==2);
 pid_t pid=fork();assert(pid>=0);
 if(!pid){char number[32];snprintf(number,sizeof(number),"%d",fd);execl(argv[0],argv[0],"read-after-exec",number,NULL);_exit(99);}
 int status;assert(waitpid(pid,&status,0)==pid && status==0);
 assert(!munmap(current,sizeof(*current)));close(fd);return 0;
}
