/* Reuse the real-thread/Mach-stand-in fixture; test the actual registry code. */
#define main lifecycle_fixture_main
#include "workloop_lifecycle_fixture.c"
#undef main
static _Thread_local int fail_allocation;
void *xsim_fixture_calloc(size_t count, size_t size)
{
    if(fail_allocation && !--fail_allocation)return NULL;
    return calloc(count,size);
}
int main(void)
{
    CHECK(!xsim_workloop_setup(callback,getpriority(PRIO_PROCESS,0)),1);
    /* A manager allocation fails after publication: rollback must unlink and
     * release the new queue's semaphore and descriptor before returning. */
    struct xsim_kevent_qos ev={.ident=1,.filter=-10,.flags=5,.qos=0x1500},out;
    struct xsim_workloop_snapshot gone;
    int before_sems=atomic_load(&sem_live);
    fail_allocation=2;
    CHECK(xsim_sys_kevent_id(0x50000,&ev,1,&out,1,0,0,0x403)==-12,13);
    CHECK(xsim_workloop_inspect(0x50000,&gone)==2,14);
    CHECK(atomic_load(&sem_live)==before_sems,15);
    user_note(0x50000,1,0x15);CHECK(!xsim_workloop_destroy(0x50000),16);
    /* Keep 160 distinct queues alive together, then exercise deletion/reuse. */
    for(uint64_t i=0;i<160;i++)user_note(0x10000+i,1,0x15);
    for(uint64_t i=0;i<160;i++) {
        struct xsim_workloop_snapshot before,after;
        CHECK(!xsim_workloop_inspect(0x10000+i,&before),2);
        user_note(0x10000+i,1,0x15);
        CHECK(!xsim_workloop_inspect(0x10000+i,&after),3);
        CHECK(before.descriptor==after.descriptor && after.notes==1,4);
    }
    for(uint64_t i=0;i<160;i++)CHECK(!xsim_workloop_destroy(0x10000+i),5);
    for(uint64_t i=0;i<1000;i++) {
        user_note(0x20000,1,0x15);
        CHECK(!xsim_workloop_destroy(0x20000),6);
        struct xsim_workloop_snapshot gone;
        CHECK(xsim_workloop_inspect(0x20000,&gone)==2,7);
    }
    /* Failed allocation publishes no ID; a retry with the same ID succeeds. */
    fail_allocation=1;
    CHECK(xsim_sys_kevent_id(0x30000,&ev,1,&out,1,0,0,0x403)==-12,8);
    CHECK(xsim_workloop_inspect(0x30000,&gone)==2,9);
    user_note(0x30000,1,0x15);
    CHECK(!xsim_workloop_destroy(0x30000),10);
    /* Ordinary removal lets the manager retire the ID without explicit destroy. */
    user_note(0x40000,1,0x15);remove_note(0x40000,1);
    for(int i=0;i<1000 && !xsim_workloop_inspect(0x40000,&gone);i++)usleep(2000);
    CHECK(xsim_workloop_inspect(0x40000,&gone)==2,11);
    user_note(0x40000,1,0x15);CHECK(!xsim_workloop_destroy(0x40000),12);
    puts("registry_passed simultaneous=160 reused=1000 allocation_failure=ENOMEM idle_retirement=1");
    return 0;
}
