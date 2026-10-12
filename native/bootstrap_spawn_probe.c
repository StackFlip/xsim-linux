/* Genuine SETEXEC failure, actual task-port restoration and send-right refs. */
#include "bootstrap_spawn.h"
extern uint32_t mach_task_self_;
extern int mach_port_allocate(uint32_t,uint32_t,uint32_t *),mach_port_insert_right(uint32_t,uint32_t,uint32_t,uint32_t);
extern int mach_port_get_refs(uint32_t,uint32_t,int,unsigned int *),mach_port_destroy(uint32_t,uint32_t),mach_port_deallocate(uint32_t,uint32_t);
extern int task_get_special_port(uint32_t,int,uint32_t *);
extern int posix_spawnattr_init(void *),posix_spawnattr_setflags(void *,short),posix_spawnattr_destroy(void *);
extern int posix_spawn(int *,const char *,const void *,const void *,char *const *,char *const *);
extern int printf(const char *,...);
static uint32_t expected;
static int observed;
static int observing_original(int *pid,const char *path,const void *files,const void *attributes,char *const *arguments,char *const *environment)
{
    uint32_t port=0;
    if(!task_get_special_port(mach_task_self_,4,&port)&&port==expected)observed=1;
    if(port&&mach_port_deallocate(mach_task_self_,port))return 5;
    return posix_spawn(pid,path,files,attributes,arguments,environment);
}
static int refs(uint32_t port,unsigned int expected_refs)
{unsigned int count=0;return mach_port_get_refs(mach_task_self_,port,0,&count)||count!=expected_refs;}
int main(void)
{
    uint32_t old=0,target=0,other=0;
    void *attributes=0;
    if(task_get_special_port(mach_task_self_,4,&old)||!old||posix_spawnattr_init(&attributes)||posix_spawnattr_setflags(&attributes,0x40))return 1;
    if(mach_port_allocate(mach_task_self_,1,&target)||mach_port_insert_right(mach_task_self_,target,target,20)||
       mach_port_allocate(mach_task_self_,1,&other)||mach_port_insert_right(mach_task_self_,other,other,20))return 2;
    if(refs(target,1)||xsim_bootstrap_spawn_capture(&attributes,target,4)||refs(target,2)||
       xsim_bootstrap_spawn_capture(&attributes,other,4)||refs(target,1)||refs(other,2)||
       xsim_bootstrap_spawn_cancel(&attributes)||refs(other,1)||xsim_bootstrap_spawn_pending())return 3;
    if(xsim_bootstrap_spawn_capture(&attributes,0xfffffff3U,4)!=22||xsim_bootstrap_spawn_pending()||
       xsim_bootstrap_spawn_capture(&attributes,target,5)!=45||refs(target,1))return 4;
    if(xsim_bootstrap_spawn_capture(&attributes,target,4))return 5;
    expected=target;int pid=-1;
    char *arguments[]={"missing-setexec-target",0};char *environment[]={0};
    int result=xsim_bootstrap_spawn_invoke(observing_original,&pid,"/Volumes/SystemRoot/workspace/.cache/native-bootstrap/target-does-not-exist",0,&attributes,arguments,environment);
    uint32_t restored=0;if(task_get_special_port(mach_task_self_,4,&restored))return 6;
    printf("actual_setexec_failure=%d action_observed_before_original=%d old_bootstrap=%u restored=%u pending=%u\n",result,observed,old,restored,xsim_bootstrap_spawn_pending());
    if(result!=2||!observed||restored!=old||refs(target,1)||xsim_bootstrap_spawn_pending())return 7;
    if(mach_port_deallocate(mach_task_self_,restored)||mach_port_deallocate(mach_task_self_,old)||
       mach_port_destroy(mach_task_self_,target)||mach_port_destroy(mach_task_self_,other)||posix_spawnattr_destroy(&attributes))return 8;
    printf("real_right_retention_replacement_cancel=1 invalid_right22=1 unsupported_type45=1 original_exec_error2=1 actual_restore=1 cleanup=1\n");return 0;
}
