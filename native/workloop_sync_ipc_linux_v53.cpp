/* The measured operation needs no priority change when the actual normal
 * worker already has at least its waiting donor's priority. The caller holds
 * the backend admission mutex through this check and attachment publication.
 * Guest BSD priority mutations remain unsupported, while internal callback
 * scheduler changes precede BIND or follow UNBIND.
 */
#include <darlingserver/thread.hpp>
#include <sched.h>
#include <sys/resource.h>
#include <cerrno>

extern "C" int dtape_sync_ipc_linux_policy(void *owner_context,void *donor_context)
{
    auto owner=static_cast<DarlingServer::Thread *>(owner_context);
    if(!owner || owner->isDead() || owner->id()<=0 || sched_getscheduler(owner->id())!=SCHED_OTHER)return 45;
    errno=0;
    int priority=getpriority(PRIO_PROCESS,owner->id());
    if(errno)return 45;
    int owner_priority=priority;
    if(!donor_context)return 0;
    auto donor=static_cast<DarlingServer::Thread *>(donor_context);
    if(donor->isDead() || donor->id()<=0 || sched_getscheduler(donor->id())!=SCHED_OTHER)return 45;
    errno=0;
    priority=getpriority(PRIO_PROCESS,donor->id());
    return errno || priority<owner_priority ? 45 : 0;
}
