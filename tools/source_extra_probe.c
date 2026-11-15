/* Authored host probe for the public remap and mk_timer entry points. */
#include <stdint.h>
extern uint32_t mach_task_self_;
extern int printf(const char *,...);
extern int mach_vm_allocate(uint32_t,uint64_t *,uint64_t,int);
extern int mach_vm_deallocate(uint32_t,uint64_t,uint64_t);
extern int mach_vm_remap(uint32_t,uint64_t *,uint64_t,uint64_t,int,uint32_t,uint64_t,int,int *,int *,int);
extern uint32_t mk_timer_create(void);
extern int mk_timer_arm(uint32_t,uint64_t),mk_timer_cancel(uint32_t,uint64_t *),mk_timer_destroy(uint32_t);
extern uint64_t mach_absolute_time(void);
int main(void) {
 uint64_t source=0,target=0,remaining=0;int cur=0,max=0;
 int a=mach_vm_allocate(mach_task_self_,&source,4096,1);printf("allocate=%d\n",a);
 if(!a){*(volatile unsigned char *)(uintptr_t)source=73;
 int r=mach_vm_remap(mach_task_self_,&target,4096,0,1,mach_task_self_,source,0,&cur,&max,2);
 printf("remap=%d cur=%d max=%d shared_value=%d\n",r,cur,max,r?-1:*(volatile unsigned char *)(uintptr_t)target);
 if(!r)mach_vm_deallocate(mach_task_self_,target,4096);mach_vm_deallocate(mach_task_self_,source,4096);}
 uint32_t t=mk_timer_create();printf("timer_created=%d\n",t!=0);
 if(t){int arm=mk_timer_arm(t,mach_absolute_time()+1000000000);int cancel=mk_timer_cancel(t,&remaining);int destroy=mk_timer_destroy(t);printf("arm=%d cancel=%d remaining_nonzero=%d destroy=%d\n",arm,cancel,remaining!=0,destroy);}
 return 0;
}
