/* Public Mac/Simulator dispatch Mach receive regression. */
#include <stdint.h>
extern uint32_t mach_task_self_;
extern int mach_port_allocate(uint32_t,int,uint32_t *),mach_port_insert_right(uint32_t,uint32_t,uint32_t,int),mach_port_destroy(uint32_t,uint32_t);
extern int mach_msg(void *,uint32_t,uint32_t,uint32_t,uint32_t,uint32_t,uint32_t);
extern const unsigned char _dispatch_source_type_mach_recv;
extern void *dispatch_source_create(const void *,uintptr_t,unsigned long,void *),*dispatch_queue_create(const char *,void *),*dispatch_semaphore_create(long);
extern void dispatch_source_set_event_handler(void *,void (^)(void)),dispatch_resume(void *),dispatch_source_cancel(void *),dispatch_release(void *),dispatch_async(void *,void (^)(void));
extern long dispatch_semaphore_signal(void *),dispatch_semaphore_wait(void *,uint64_t);
extern uint64_t dispatch_time(uint64_t,int64_t);
extern int printf(const char *,...),fflush(void *);
static int failure;
int main(void){
 uint32_t port=0;int result=mach_port_allocate(mach_task_self_,1,&port);if(result)return 2;
 result=mach_port_insert_right(mach_task_self_,port,port,20);if(result)return 3;
 void *q=dispatch_queue_create("org.xsim.display.mach-source",0),*done=dispatch_semaphore_create(0);
 void *source=dispatch_source_create(&_dispatch_source_type_mach_recv,port,0,q);if(!source)return 4;
 dispatch_source_set_event_handler(source,^{
  printf("mach_source_callback_entered=1\n");fflush(0);
  uint32_t message[64]={0};int r=mach_msg(message,2|0x100,0,sizeof(message),port,1000,0);
  if(r||message[5]!=4242||message[6]!=0xfeed1234)failure=1;
  printf("mach_source_receive_result=%d message_id=%u payload=0x%x\n",r,message[5],message[6]);fflush(0);dispatch_semaphore_signal(done);
 });
 dispatch_resume(source);
 dispatch_async(q,^{printf("serial_callback_entered=1\n");fflush(0);});
 uint32_t message[7]={19,sizeof(message),port,0,0,4242,0xfeed1234};result=mach_msg(message,1|0x10,sizeof(message),0,0,1000,0);
 printf("actual_mach_send_result=%d port=%u\n",result,port);fflush(0);
 long waited=dispatch_semaphore_wait(done,dispatch_time(0,5000000000LL));
 printf("actual_mach_source_wait=%ld\n",waited);fflush(0);
 dispatch_source_cancel(source);mach_port_destroy(mach_task_self_,port);return waited||failure?5:0;
}
