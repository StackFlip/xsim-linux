#include <stdint.h>
extern void *dlsym(void *,const char *);
extern uint32_t mach_task_self_;
extern int printf(const char *,...),fflush(void *);
extern int mach_port_allocate(uint32_t,int,uint32_t *),mach_port_insert_right(uint32_t,uint32_t,uint32_t,int),mach_port_destroy(uint32_t,uint32_t),mach_port_deallocate(uint32_t,uint32_t);
extern int mach_port_request_notification(uint32_t,uint32_t,int,unsigned,uint32_t,int,uint32_t *),mach_msg(void *,unsigned,unsigned,unsigned,uint32_t,unsigned,uint32_t);
typedef int (*rpc_fn)(uint32_t,uint64_t,const uint32_t *,uint32_t,int32_t,uint64_t *);
int main(void) {
 rpc_fn rpc=(rpc_fn)dlsym((void *)(intptr_t)-2,"xsim_watchports_rpc");if(!rpc)return 1;
 uint32_t port=0,notify=0,previous=0;
 if(mach_port_allocate(mach_task_self_,1,&port)||mach_port_insert_right(mach_task_self_,port,port,20)||mach_port_allocate(mach_task_self_,1,&notify))return 2;
 uint64_t token=0,state=0;int result=rpc(1,0,&port,1,0,&token),query=rpc(5,0,0,0,0,&state);
 if(result==0)rpc(4,token,0,0,0,&token);
 if(mach_port_request_notification(mach_task_self_,port,70,1,notify,21,&previous)||previous||mach_port_deallocate(mach_task_self_,port))return 3;
 struct {uint32_t bits,size,remote,local,voucher;int id;char rest[96];} message={0};
 int received=mach_msg(&message,2|0x100,0,sizeof(message),notify,1000,0);
 printf("injected allocation result=%d query=%d state=%llu no-senders=%x id=%d\n",result,query,(unsigned long long)state,received,message.id);fflush(0);
 int cleanup=mach_port_destroy(mach_task_self_,port)|mach_port_destroy(mach_task_self_,notify);
 return result==-12&&!query&&!state&&!received&&message.id==70&&!cleanup?0:4;
}
