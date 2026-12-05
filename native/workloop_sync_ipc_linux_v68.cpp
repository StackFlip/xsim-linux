/* The measured operation needs no priority change when the actual normal
 * worker already has at least its waiting donor's priority. The caller holds
 * the backend admission mutex through this check and attachment publication.
 * Guest BSD priority mutations remain unsupported, while internal callback
 * scheduler changes precede BIND or follow UNBIND.
 * v68: when a normal donor holds higher Linux priority (values[3] > values[1]),
 * attempt setpriority(PRIO_PROCESS, values[0], 20 - values[3]) to boost the
 * SCHED_OTHER servicer before refusing; map EACCES (-13) to 0 via
 * xsim_workloop_nice_error(-errno) while still refusing ESRCH/other failures.
 */
#include <darlingserver/thread.hpp>
#if __has_include(<xsim/workloop_priority.h>)
#include <xsim/workloop_priority.h>
#else
#include "workloop_priority.h"
#endif
#include <sched.h>
#include <sys/resource.h>
#include <cerrno>

/* Linux raw priority 20-nice of a live SCHED_OTHER thread, or nonzero. */
extern "C" int dtape_sync_ipc_linux_priority(void *context,int *tid,int *priority)
{
    auto thread=static_cast<DarlingServer::Thread *>(context);
    if(!thread || thread->isDead() || thread->id()<=0)return 45;
    *tid=thread->id();
    if(sched_getscheduler(thread->id())!=SCHED_OTHER)return 45;
    errno=0;
    int nice=getpriority(PRIO_PROCESS,thread->id());
    if(errno)return 45;
    *priority=20-nice;
    return 0;
}

/* 0, 3 servicer policy, 5 donor policy or 6 donor nice below the servicer's
 * (the check codes of native/workloop_sync_ipc_refusal.h). */
extern "C" int dtape_sync_ipc_linux_check(void *owner_context,void *donor_context,int values[4])
{
    if(dtape_sync_ipc_linux_priority(owner_context,&values[0],&values[1]))return 3;
    if(!donor_context)return 0;
    if(dtape_sync_ipc_linux_priority(donor_context,&values[2],&values[3]))return 5;
    if(values[3]>values[1]) {
        if(setpriority(PRIO_PROCESS,static_cast<id_t>(values[0]),20-values[3])==0) {
            values[1]=values[3];
            return 0;
        }
        int err=errno;
        return (err && xsim_workloop_nice_error(-err)==0) ? 0 : 6;
    }
    return 0;
}

extern "C" int dtape_sync_ipc_linux_policy(void *owner_context,void *donor_context)
{
    int values[4]={-1,-1,-1,-1};
    return dtape_sync_ipc_linux_check(owner_context,donor_context,values)?45:0;
}
