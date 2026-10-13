/* Real close-driven named note lifetime, terminal delivery and fd reuse. */
#include "workqueue.h"
extern int pthread_workqueue_setup(const struct xsim_workqueue_config *,size_t);
extern int kevent_id(uint64_t,const struct xsim_kevent_qos *,int,struct xsim_kevent_qos *,int,void *,unsigned long *,unsigned int);
extern int pipe(int *),close(int),printf(const char *,...),fflush(void *);
extern long write(int,const void *,unsigned long),read(int,void *,unsigned long);
extern uint32_t mach_task_self_;
extern int semaphore_create(uint32_t,uint32_t *,int,int),semaphore_signal(uint32_t),semaphore_timedwait(uint32_t,uint64_t);
static uint32_t done;static int fds[2],mode,observed=-99;
static void worker(unsigned long p){(void)p;}
static void callback(uint64_t *id,void **list,int *count)
{
 for(int i=0;i<*count;i++) {
  struct xsim_kevent_qos event=((struct xsim_kevent_qos *)*list)[i];
  printf("delivery ident=%llu flags=0x%x filter=%d data=%lld\n",(unsigned long long)event.ident,event.flags,event.filter,(long long)event.data);
  if(event.filter!=-1)continue;
  int terminal=mode==2 || mode==4 || mode==5;char byte=0;
  long rd=terminal?0:read(fds[0],&byte,1);int closed=mode==1?close(fds[0]):-99;
  int valid=terminal?(event.flags==((mode==4 || (mode==5 && event.flags==0x192))?0x192:0x390) && event.udata==0xabc123 && event.data==0):(rd==1 && byte=='X' && event.udata==(mode==3?0xabc124:0xabc123));
  if(mode==5 && event.flags==0x390) {
   struct xsim_kevent_qos receipt[16]={0};event.flags=0x18e;
   int result=kevent_id(*id,&event,1,receipt,16,0,0,0x20403);
   printf("terminal_disabled_delete result=%d data=%lld\n",result,(long long)receipt[0].data);fflush(0);
   if(!valid || result!=1 || receipt[0].data!=36) {observed=99;semaphore_signal(done);continue;}
   event.flags=0x184;
   if(kevent_id(*id,&event,1,receipt,16,0,0,0x20403)) {observed=99;semaphore_signal(done);}
   continue;
  }
  event.flags=0x186;event.qos=(int)0x840008ff;event.fflags=1;event.data=1;event.ext[0]=event.ext[1]=event.ext[2]=event.ext[3]=0;
  struct xsim_kevent_qos receipt[16]={0};
  int result=kevent_id(*id,&event,1,receipt,16,0,0,0x20401);
  printf("delete mode=%d valid=%d read=%ld close=%d result=%d receipt_flags=0x%x receipt_data=%lld\n",mode,valid,rd,closed,result,receipt[0].flags,(long long)receipt[0].data);fflush(0);
  observed=valid && ((mode==4 || mode==5)?(result==1 && receipt[0].data==2):result==0)?0:99;
  semaphore_signal(done);
 }
 *count=0;
}
int main(int argc,char **argv)
{
 mode=argc>1?argv[1][0]-'0':0;
 struct xsim_workqueue_config cfg={.version=2,.worker_callback=worker,.workloop_callback=callback};
 if(pthread_workqueue_setup(&cfg,sizeof(cfg))||pipe(fds)||semaphore_create(mach_task_self_,&done,0,0))return 1;
 struct xsim_kevent_qos change={.ident=(uint64_t)fds[0],.filter=-1,.flags=(mode==3 || mode==4)?0x389:0x385,.qos=(int)0x840008ff,.udata=0xabc123,.fflags=1,.data=1},receipt[16]={0};
 int result=kevent_id(0x123abc,&change,1,receipt,16,0,0,0x403);
 printf("add fd=%d flags=0x%x result=%d receipt_data=%lld\n",fds[0],change.flags,result,(long long)receipt[0].data);fflush(0);
 if(result)return 2;
 if(mode>=2 && close(fds[0]))return 3;
 if(mode==3 || mode==4) {
  change.flags=mode==4?0x182:0x186;
  if(mode==3)change.udata=0xabcdef;
  result=kevent_id(0x123abc,&change,1,receipt,16,0,0,0x20403);
  printf("closed_change mode=%d result=%d data=%lld\n",mode,result,(long long)receipt[0].data);fflush(0);
  if(result!=1 || receipt[0].data!=(mode==4?36:2))return 4;
  if(mode==4) {
   change.flags=0x184;
   if(kevent_id(0x123abc,&change,1,receipt,16,0,0,0x20403))return 5;
  } else {
   int old=fds[0];close(fds[1]);
   if(pipe(fds)||fds[0]!=old)return 6;
   change.flags=0x385;change.udata=0xabc124;
   if(kevent_id(0x123abc,&change,1,receipt,16,0,0,0x20403))return 7;
   change.flags=0x186;change.udata=0xabc123;
   if(kevent_id(0x123abc,&change,1,receipt,16,0,0,0x20403))return 8;
   printf("fd_reuse=%d old_udata_deleted=1 new_udata=0xabc124\n",fds[0]);fflush(0);
  }
 }
 if((mode<2 || mode==3) && write(fds[1],"X",1)!=1)return 9;
 if(semaphore_timedwait(done,10))return 10;
 if(mode==0 || mode==3)close(fds[0]);close(fds[1]);
 return observed==0?0:11;
}
