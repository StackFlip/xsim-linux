/* Public short-BSD metadata is copied through the real calling task backend.
 * Typed credentials mutate only the actual current task under its task lock. */
#include <darlingserver/duct-tape.h>
#include <darlingserver/duct-tape/task.h>
#include <darlingserver/duct-tape/hooks.internal.h>
#include <kern/task.h>
#include <xsim-credentials.h>
#include <stdint.h>
extern int xsim_registered_short_bsd_info(void *,int32_t,uint64_t,int32_t);
kern_return_t xsim_proc_short_bsd_info(task_t task,int32_t pid,uint64_t address,int32_t size,int32_t *result)
{
    if(task==TASK_NULL||task!=current_task())return KERN_INVALID_ARGUMENT;
    dtape_task_t *caller=dtape_task_for_xnu_task(task);
    *result=xsim_registered_short_bsd_info(caller->context,pid,address,size);
    return KERN_SUCCESS;
}
kern_return_t xsim_task_credentials(task_t task,uint32_t operation,uint32_t first,uint32_t second,int32_t *result,uint32_t *value)
{
    if(task==TASK_NULL||task!=current_task())return KERN_INVALID_ARGUMENT;
    *value=0;
    *result=dtape_task_credentials(dtape_task_for_xnu_task(task),operation,first,second,value);
    return KERN_SUCCESS;
}
