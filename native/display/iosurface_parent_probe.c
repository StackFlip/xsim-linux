/* Verify actual parent-port authority checks and exact retained-right cleanup. */
#include "iosurface_host_compat.h"
extern uint32_t mach_task_self_;
extern int xsim_iosurface_host_diagnose(void);
extern int task_get_special_port(uint32_t,int,uint32_t *), mach_port_get_refs(uint32_t,uint32_t,int,uint32_t *);
extern int mach_port_allocate(uint32_t,int,uint32_t *), mach_port_destroy(uint32_t,uint32_t);
extern int mach_port_deallocate(uint32_t,uint32_t), printf(const char *,...), fflush(void *);
int main(void)
{
    uint32_t parent=0, receive=0, before=0, retained=0, after=0;
    if(xsim_iosurface_host_diagnose() || task_get_special_port(mach_task_self_,4,&parent) || !parent ||
       mach_port_get_refs(mach_task_self_,parent,0,&before) || mach_port_allocate(mach_task_self_,1,&receive)) return 2;
    int result=xsim_iosurface_host_use_parent_port(0)==0 ||
        xsim_iosurface_host_use_parent_port(UINT32_MAX)==0 ||
        xsim_iosurface_host_use_parent_port(receive)==0;
    if(xsim_iosurface_host_use_parent_port(parent) ||
       mach_port_get_refs(mach_task_self_,parent,0,&retained) || retained!=before+1 ||
       xsim_iosurface_host_use_parent_port(parent)==0) result=1;
    xsim_iosurface_host_clear_parent_port();
    xsim_iosurface_host_clear_parent_port();
    for(unsigned i=0;i<64;++i) {
        if(xsim_iosurface_host_use_parent_port(parent)) result=1;
        xsim_iosurface_host_clear_parent_port();
    }
    if(mach_port_get_refs(mach_task_self_,parent,0,&after) || after!=before) result=1;
    printf("Original-provider parent contract: invalid/receive-only/repeated rejected=%d before=%u retained=%u after64=%u\n",
           !result,before,retained,after); fflush(0);
    mach_port_destroy(mach_task_self_,receive);
    mach_port_deallocate(mach_task_self_,parent);
    return result ? 3 : 0;
}
