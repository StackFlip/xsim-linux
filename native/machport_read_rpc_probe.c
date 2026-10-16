#include <stdint.h>
#include <stddef.h>
#include "kqchan_rpc.h"
struct event64 {uint64_t ident;int16_t filter;uint16_t flags;uint32_t fflags;int64_t data;uint64_t udata,ext[2];};
extern uint32_t mach_task_self_;
extern int mach_port_allocate(uint32_t,int,uint32_t *),mach_port_insert_right(uint32_t,uint32_t,uint32_t,int),mach_port_destroy(uint32_t,uint32_t);
extern int mach_msg(void *,uint32_t,uint32_t,uint32_t,uint32_t,uint32_t,uint32_t);
extern int kqueue(void),kevent64(int,const struct event64 *,int,struct event64 *,int,unsigned int,const void *),printf(const char *,...),fflush(void *),close(int),getpid(void);
extern void *dlsym(void *,const char *);
struct message {uint32_t bits,size,remote,local,voucher,id,value;};

static int handle_controls(void) {
 int (*open_channel)(uint32_t,void *,uint64_t,uint64_t,int *,uint64_t *)=dlsym((void *)(intptr_t)-2,"xsim_kqchan_open");
 int (*read_channel)(uint64_t,uint64_t,uint64_t,struct xsim_kqchan_event *)=dlsym((void *)(intptr_t)-2,"xsim_kqchan_read");
 if(!open_channel||!read_channel)return 20;
 uint32_t port=0;if(mach_port_allocate(mach_task_self_,1,&port)||mach_port_insert_right(mach_task_self_,port,port,20))return 21;
 unsigned char buffers[3][32768]={{0}};int sockets[3]={-1,-1,-1};uint64_t handles[3]={0};
 for(int i=0;i<2;i++)if(open_channel(port,buffers[i],sizeof(buffers[i]),0x0700080e,&sockets[i],&handles[i]))return 22;
 if(!handles[0]||!handles[1]||handles[0]==handles[1])return 23;
 struct xsim_kqchan_event event={0};
 if(read_channel(0,0,0,&event)!=-2||read_channel(UINT64_MAX,0,0,&event)!=-2)return 24;
 extern int fork(void),waitpid(int,int *,int);extern void _exit(int);
 int child=fork(),status=-1;if(child<0)return 25;
 if(!child)_exit(read_channel(handles[0],0,0,&event)==-2?0:1);
 if(waitpid(child,&status,0)!=child||status)return 26;
 if(close(sockets[0])||read_channel(handles[0],0,0,&event)!=-2)return 27;
 if(open_channel(port,buffers[2],sizeof(buffers[2]),0x0700080e,&sockets[2],&handles[2])||!handles[2]||handles[2]==handles[0]||handles[2]==handles[1])return 28;
 struct message m={.bits=19,.size=sizeof(m),.remote=port,.id=0x3303,.value=0x55667788};
 if(mach_msg(&m,1|0x10,sizeof(m),0,0,1000,0))return 29;
 unsigned char notification[12];extern long read(int,void *,unsigned long);
 if(read(sockets[1],notification,sizeof(notification))!=sizeof(notification))return 30;
 if(read_channel(handles[1],0,UINT64_MAX,&event)!=-22)return 31;
 if(read_channel(handles[1],0,0,&event)||event.ext[0]!=(uintptr_t)buffers[1]||event.fflags)return 32;
 struct message *actual=(void *)(uintptr_t)event.ext[0];if(actual->id!=m.id||actual->value!=m.value)return 33;
 m.id++;m.value++;
 if(mach_msg(&m,1|0x10,sizeof(m),0,0,1000,0)||read_channel(handles[0],0,0,&event)!=-2)return 34;
 if(read(sockets[2],notification,sizeof(notification))!=sizeof(notification))return 35;
 if(read_channel(handles[2],0,0,&event)||event.ext[0]!=(uintptr_t)buffers[2]||event.fflags)return 36;
 actual=(void *)(uintptr_t)event.ext[0];if(actual->id!=m.id||actual->value!=m.value)return 37;
 if(read_channel(handles[2],0,0,&event)!=0xdead)return 38;
 if(close(sockets[1])||close(sockets[2])||read_channel(handles[2],0,0,&event)!=-2)return 39;
 if(mach_port_destroy(mach_task_self_,port))return 40;
 printf("handle_controls=1 same_port_distinct_notes=1 nonreused_reopen=1 stale_closed_foreign_zero_unknown_rejected=1 rejected_read_preserves_message=1 empty_read_recovered=1 exact_messages=2 child_status=0\n");fflush(0);return 0;
}
int main(int argc,char **argv) {
 if(argc>1&&argv[1][0]=='h')return handle_controls();
 unsigned char buffer[32768]={0}; int complex=argc>1, rpc=argc>2;
 uint32_t port=0; int r=mach_port_allocate(mach_task_self_,1,&port);if(r)return 1;
 if(mach_port_insert_right(mach_task_self_,port,port,20))return 2;
 int q=kqueue();if(q<0)return 3;
 struct event64 change={.ident=port,.filter=-8,.flags=1|0x20,.fflags=0x0700080e,.udata=0x331122,.ext={(uintptr_t)buffer,sizeof(buffer)}}, actual={0};
 r=kevent64(q,&change,1,0,0,0,0);printf("registered pid=%d port=%u queue=%d result=%d filter=-8 fflags=0x0700080e buffer=explicit size=32768\n",getpid(),port,q,r);fflush(0);if(r)return 4;
 struct message m={.bits=19,.size=sizeof(m),.remote=port,.id=0x3301,.value=0x1234abcd};
 if(complex) {
  extern int mach_vm_allocate(uint32_t,uint64_t *,uint64_t,int);
  struct __attribute__((packed,aligned(4))) {uint32_t bits,size,remote,local,voucher,id,count;uint64_t address;uint8_t dealloc,copy,pad,type;uint32_t length;uint32_t name,pad1;uint16_t pad2;uint8_t disposition,porttype;} request={0};
  uint64_t address=0;if(mach_vm_allocate(mach_task_self_,&address,24576,1))return 7;
  for(int i=0;i<24576;i++)((unsigned char *)(uintptr_t)address)[i]=(unsigned char)(i*17+5);
  request.bits=0x80000013;request.size=sizeof(request);request.remote=port;request.id=0x3302;request.count=2;request.address=address;request.dealloc=1;request.copy=1;request.type=1;request.length=24576;request.name=port;request.disposition=19;
  r=mach_msg(&request,1|0x10,sizeof(request),0,0,1000,0);
 } else r=mach_msg(&m,1|0x10,sizeof(m),0,0,1000,0);printf("sent result=%d complex=%d inline_id=0x3301 OOL_id=0x3302\n",r,complex);fflush(0);if(r)return 5;
 struct {long sec,nsec;} timeout={2,0};
 if(rpc) {
  r=mach_msg(buffer,0x0700090e,0,sizeof(buffer),port,1000,0);
  actual.ident=port;actual.filter=-8;actual.fflags=(uint32_t)r;actual.ext[0]=(uintptr_t)buffer;actual.ext[1]=sizeof(buffer);r=r?0:1;
 } else r=kevent64(q,0,0,&actual,1,0,&timeout);
 struct message *answer=(void *)(uintptr_t)actual.ext[0];
 printf("received count=%d ident=%llu filter=%d fflags=%#x bytes=%llu id=%#x payload=%#x\n",r,(unsigned long long)actual.ident,actual.filter,actual.fflags,(unsigned long long)actual.ext[1],answer?answer->id:0,answer?answer->value:0);fflush(0);
 int ool_exact=0;
 if(complex&&r==1&&!actual.fflags&&answer) {
  unsigned char *raw=(void *)answer;uint64_t address=0;uint32_t length=0,count=0;
  __builtin_memcpy(&address,raw+28,8);__builtin_memcpy(&length,raw+40,4);__builtin_memcpy(&count,raw+24,4);
  ool_exact=count==2&&length==24576&&address;
  if(ool_exact)for(int i=0;i<24576;i++)if(((unsigned char *)(uintptr_t)address)[i]!=(unsigned char)(i*17+5))ool_exact=0;
  printf("complex_ool_exact=%d descriptors=%u bytes=%u via_actual_rpc=%d\n",ool_exact,count,length,rpc);fflush(0);
  if(address&&length){extern int mach_vm_deallocate(uint32_t,uint64_t,uint64_t);mach_vm_deallocate(mach_task_self_,address,length);}
 }
 int good=r==1&&actual.ident==port&&actual.filter==-8&&!actual.fflags&&answer&&answer->id==(complex?0x3302:0x3301)&&(!complex?answer->value==0x1234abcd:ool_exact);
 change.flags=2;kevent64(q,&change,1,0,0,0,0);close(q);mach_port_destroy(mach_task_self_,port);return good?0:6;
}
