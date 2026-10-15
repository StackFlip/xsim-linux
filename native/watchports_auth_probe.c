/* Real RPC authority and retained-right lifetime controls. No modeled kernel. */
#include <stdint.h>
#include "watchports.h"
extern uint32_t mach_task_self_;
extern void *dlsym(void *,const char *);
extern int printf(const char *,...),fflush(void *),snprintf(char *,unsigned long,const char *,...);
extern int pipe(int *),fork(void),close(int),waitpid(int,int *,int),kill(int,int),getpid(void),execve(const char *,char *const *,char *const *),usleep(unsigned);
extern long read(int,void *,unsigned long),write(int,const void *,unsigned long);
extern void _exit(int);
extern unsigned long long strtoull(const char *,char **,int);
extern char **environ;
extern int mach_port_allocate(uint32_t,int,uint32_t *),mach_port_insert_right(uint32_t,uint32_t,uint32_t,int);
extern int mach_port_destroy(uint32_t,uint32_t),mach_port_deallocate(uint32_t,uint32_t);
extern int mach_port_request_notification(uint32_t,uint32_t,int,unsigned,uint32_t,int,uint32_t *);
extern int mach_msg(void *,unsigned,unsigned,unsigned,uint32_t,unsigned,uint32_t);
typedef int (*rpc_fn)(uint32_t,uint64_t,const uint32_t *,uint32_t,int32_t,uint64_t *);
static rpc_fn rpc;
struct actor {int pid,input,output;};
struct command {uint64_t token;char action;};
static const char *program;
static int send_result(int fd,int result) {return write(fd,&result,sizeof(result))==sizeof(result)?0:1;}
static struct actor actor(void) {
 int in[2],out[2];if(pipe(in)||pipe(out))return (struct actor){-1,0,0};
 int pid=fork();
 if(!pid) {
  close(in[1]);close(out[0]);struct command command;uint64_t value=0;
  while(read(in[0],&command,sizeof(command))==sizeof(command)) {
   if(command.action=='q')_exit(0);
   if(command.action=='e') {
    char token[32];snprintf(token,sizeof(token),"%llu",(unsigned long long)command.token);
    char *args[]={(char *)program,"reexec",token,0};execve(program,args,environ);_exit(95);
   }
   if(send_result(out[1],rpc(3,command.token,0,0,0,&value)))_exit(96);
  }
  _exit(97);
 }
 close(in[0]);close(out[1]);return (struct actor){pid,in[1],out[0]};
}
static int command(struct actor actor,uint64_t token,char action) {
 struct command command={token,action};int result=-999;
 if(write(actor.input,&command,sizeof(command))!=sizeof(command))return -998;
 if(action!='q'&&action!='e'&&read(actor.output,&result,sizeof(result))!=sizeof(result))return -997;
 return result;
}
static void finish(struct actor actor) {int status;command(actor,0,'q');waitpid(actor.pid,&status,0);close(actor.input);close(actor.output);}
static int notification(uint32_t port,unsigned timeout) {
 struct {uint32_t bits,size,remote,local,voucher;int id;char rest[96];} message={0};
 int code=mach_msg(&message,2|0x100,0,sizeof(message),port,timeout,0);
 return code?code:message.id;
}
static int idle(void) {
 uint64_t value=0;
 for(int i=0;i<100;i++) {if(rpc(5,0,0,0,0,&value))return 1;if(!(value>>32))return 0;usleep(20000);}
 return 1;
}
int main(int argc,char **argv) {
 program=argv[0];rpc=(rpc_fn)dlsym((void *)(intptr_t)-2,"xsim_watchports_rpc");
 if(!rpc)return 90;
 uint64_t value=0,token=0;int r;
 if(argc>2&&argv[1][0]=='r') {
  token=strtoull(argv[2],0,10);r=rpc(3,token,0,0,0,&value);
  printf("reexec stale-child-generation claim=%d expected=-1\n",r);fflush(0);return r==-1?0:91;
 }
 if(argc>2&&argv[1][0]=='p') {
  token=strtoull(argv[2],0,10);r=rpc(4,token,0,0,0,&value);
  printf("parent exec abort=%d expected=-22\n",r);fflush(0);return r==-22?0:92;
 }
 uint32_t port=0,notify=0,previous=0;
 if(mach_port_allocate(mach_task_self_,1,&port)||mach_port_insert_right(mach_task_self_,port,port,20)||mach_port_allocate(mach_task_self_,1,&notify))return 1;
 if(rpc(1,0,&port,1,0,&token))return 2;
 struct actor target=actor(),sibling=actor();if(target.pid<0||sibling.pid<0)return 3;
 int early=command(target,token,'c'),bound=rpc(2,token,0,0,target.pid,&value);
 int foreign=command(sibling,token,'c'),claim=command(target,token,'c'),replay=command(target,token,'c');
 printf("authority early=%d bind=%d sibling=%d claim=%d replay=%d\n",early,bound,foreign,claim,replay);fflush(0);
 if(early!=-35||bound||foreign!=-1||claim||replay!=-22) {finish(target);finish(sibling);return 4;}
 if(mach_port_request_notification(mach_task_self_,port,70,1,notify,21,&previous)||previous)return 5;
 if(mach_port_deallocate(mach_task_self_,port))return 6;
 int held=notification(notify,0);finish(target);
 int released=notification(notify,2000);
 printf("actual retained-send lifetime before-death=%x after-death=%d\n",held,released);fflush(0);
 if(held!=0x10004003||released!=70) {finish(sibling);return 7;}
 if(mach_port_insert_right(mach_task_self_,port,port,20)||rpc(1,0,&port,1,0,&token))return 8;
 int preexisting=rpc(2,token,0,0,sibling.pid,&value),abort=rpc(4,token,0,0,0,&value),abort_replay=rpc(4,token,0,0,0,&value);
 printf("preexisting bind=%d abort=%d abort-replay=%d\n",preexisting,abort,abort_replay);fflush(0);
 finish(sibling);if(preexisting!=-1||abort||abort_replay!=-22)return 9;
 if(rpc(1,0,&port,1,0,&token))return 10;
 target=actor();if(target.pid<0||rpc(2,token,0,0,target.pid,&value))return 11;
 command(target,token,'e');int status=-1;
 if(waitpid(target.pid,&status,0)!=target.pid||status||idle())return 12;
 close(target.input);close(target.output);
 /* A real parent image replacement invalidates all prepared tokens. */
 int pid=fork();if(!pid) {
  uint32_t own=0;uint64_t prepared=0;
  if(mach_port_allocate(mach_task_self_,1,&own)||mach_port_insert_right(mach_task_self_,own,own,20)||rpc(1,0,&own,1,0,&prepared))_exit(93);
  char number[32];snprintf(number,sizeof(number),"%llu",(unsigned long long)prepared);
  char *args[]={argv[0],"parent",number,0};execve(argv[0],args,environ);_exit(94);
 }
 if(pid<0||waitpid(pid,&status,0)!=pid||status)return 13;
 typedef long (*raw_fn)(int *,const char *,const void *,char **,char **,uint64_t);
 raw_fn raw=(raw_fn)dlsym((void *)(intptr_t)-2,"xsim_watchports_raw_spawn");if(!raw)return 14;
 char *args[]={argv[0],"unexpected",0};pid=-1;
 long failure=raw(&pid,argv[0],0,args,environ,UINT64_MAX);
 if(pid>0)waitpid(pid,&status,0);
 printf("actual bind failure returns=%ld child=%d status=%d\n",failure,pid,status);fflush(0);
 if(failure!=-22||pid<=0||status!=127*256||idle())return 15;
 if(mach_port_destroy(mach_task_self_,port)||mach_port_destroy(mach_task_self_,notify))return 16;
 printf("watchports authority and pending-right cleanup passed\n");return 0;
}
