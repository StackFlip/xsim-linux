/* Fault injection wraps only this executable's copy of the frozen raw spawn
 * source. All fork, callback, RPC, fd and exec operations remain real. */
#include <stdint.h>
extern int printf(const char *,...),fflush(void *),waitpid(int,int *,int),getpid(void),atoi(const char *);
extern void *dlsym(void *,const char *);
extern char **environ;
extern void (*signal(int,void (*)(int)))(int);
extern uint32_t mach_task_self_;
extern int mach_port_allocate(uint32_t,int,uint32_t *),mach_port_insert_right(uint32_t,uint32_t,uint32_t,int),mach_port_destroy(uint32_t,uint32_t);
extern long xsim_raw_sys_read(int,void *,unsigned long),xsim_raw_sys_write(int,const void *,unsigned long);
extern long xsim_raw_linux_syscall(long,long,long,long,long,long,int);
extern long fixture_raw_spawn(int *,const char *,const void *,char **,char **,uint64_t);
typedef int (*rpc_fn)(uint32_t,uint64_t,const uint32_t *,uint32_t,int32_t,uint64_t *);
static rpc_fn rpc;
static uint64_t token;
static int parent_pid,read_calls,write_calls,mode,abort_result=99;
int fixture_rpc(uint32_t operation,uint64_t value,const uint32_t *names,uint32_t count,int32_t child,uint64_t *reply) {
 return rpc(operation,value,names,count,child,reply);
}
long fixture_read(int fd,void *buffer,unsigned long count) {
 if(++read_calls==1)return -4;
 if(mode==1&&getpid()==parent_pid&&read_calls==2)return -14;
 return xsim_raw_sys_read(fd,buffer,count);
}
long fixture_write(int fd,const void *buffer,unsigned long count) {
 if(++write_calls==1)return -4;
 return xsim_raw_sys_write(fd,buffer,count);
}
long fixture_linux_syscall(long a,long b,long c,long d,long e,long f,int number) {
 if(number==44&&getpid()==parent_pid&&c==sizeof(int)&&d==0x4000) {
  uint64_t ignored=0;
  /* Parent bind succeeded. Abort before sending admission, so the actual
   * child claim fails and exercises its error-pipe path after a real fork. */
  abort_result=rpc(4,token,0,0,0,&ignored);
 }
 return xsim_raw_linux_syscall(a,b,c,d,e,f,number);
}
int main(int argc,char **argv) {
 mode=argc>1?atoi(argv[1]):0;parent_pid=getpid();
 signal(13,(void (*)(int))1);
 printf("fixture-start mode=%d pid=%d\n",mode,parent_pid);fflush(0);
 rpc=(rpc_fn)dlsym((void *)(intptr_t)-2,"xsim_watchports_rpc");if(!rpc)return 1;
 uint32_t port=0;
 if(mach_port_allocate(mach_task_self_,1,&port)||mach_port_insert_right(mach_task_self_,port,port,20)||rpc(1,0,&port,1,0,&token))return 2;
 int child=-1,status=-1;char *args[]={argv[0],"unexpected-exec",0};
 long result=fixture_raw_spawn(&child,argv[0],0,args,environ,token);
 if(child>0)waitpid(child,&status,0);
 uint64_t state=0;int inspected=rpc(5,0,0,0,0,&state);
 printf("mode=%d real_parent=%d child=%d abort=%d raw_result=%ld parent_read_calls=%d child_status=%d pending=%llu\n",mode,parent_pid,child,abort_result,result,read_calls,status,(unsigned long long)(state>>32));fflush(0);
 if(mach_port_destroy(mach_task_self_,port)||inspected||state||abort_result||child<1||read_calls<2)return 3;
 return mode?result==-14?0:4:result==-22&&status==127*256?0:5;
}
