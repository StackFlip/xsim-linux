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
static atomic_int spin_cpu_ms;
static uint64_t thread_cpu_ns(void)
{
    struct timespec ts;
    clock_gettime(CLOCK_THREAD_CPUTIME_ID, &ts);
    return (uint64_t)ts.tv_sec * 1000000000ULL + (uint64_t)ts.tv_nsec;
}
static void registry_callback(uint64_t *id, void **events, int *count)
{
    int ms = atomic_load(&spin_cpu_ms);
    if (ms > 0) {
        uint64_t target = thread_cpu_ns() + (uint64_t)ms * 1000000ULL;
        while (thread_cpu_ns() < target) __asm__ volatile("" ::: "memory");
    }
    callback(id, events, count);
}
static int wait_callbacks(uint64_t id, unsigned int want, int seconds)
{
    uint64_t deadline = now_ns() + (uint64_t)seconds * 1000000000ULL;
    for (;;) {
        struct xsim_workloop_snapshot s;
        if (!xsim_workloop_inspect(id, &s) && s.callbacks >= want) return 1;
        if (now_ns() > deadline) return 0;
        usleep(1000);
    }
}
int main(void)
{
    int base=getpriority(PRIO_PROCESS,0);
    CHECK(!xsim_workloop_setup(registry_callback,base),1);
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
    /* More than 64 concurrent notes on one workloop allocate extra slabs cleanly. */
    for(uint64_t i=1;i<=100;i++)user_note(0x60000,i,0x15);
    struct xsim_workloop_snapshot slab_snap;
    CHECK(!xsim_workloop_inspect(0x60000,&slab_snap),17);
    CHECK(slab_snap.notes==100,18);
    for(uint64_t i=1;i<=50;i++)remove_note(0x60000,i);
    for(uint64_t i=101;i<=150;i++)user_note(0x60000,i,0x15);
    CHECK(!xsim_workloop_inspect(0x60000,&slab_snap),19);
    CHECK(slab_snap.notes==100,20);
    CHECK(!xsim_workloop_destroy(0x60000),21);
    CHECK(xsim_workloop_inspect(0x60000,&gone)==2,22);
    puts("slab_notes_passed notes=100 churn=50");
    /* Truthful KQ_WORKLOOP_CREATE validation, policies (1,2,4), and CPU_PERCENT enforcement. */
    struct __attribute__((packed)) {
        int version,flags;uint64_t id;int priority,policy,percent,refill;uint32_t work_interval;
    } ctl_req={.version=36,.flags=7,.id=0x70000,.priority=56,.policy=2,.percent=90,.refill=50};
    /* Invalid arguments -> -22 (EINVAL); unknown flags -> -45 (ENOTSUP). */
    ctl_req.flags=0;CHECK(xsim_sys_kqueue_workloop_ctl(1,0,&ctl_req,sizeof(ctl_req))==-22L,23);
    ctl_req.flags=1;ctl_req.priority=0;CHECK(xsim_sys_kqueue_workloop_ctl(1,0,&ctl_req,sizeof(ctl_req))==-22L,24);
    ctl_req.flags=1;ctl_req.priority=64;CHECK(xsim_sys_kqueue_workloop_ctl(1,0,&ctl_req,sizeof(ctl_req))==-22L,25);
    ctl_req.flags=2;ctl_req.priority=31;ctl_req.policy=3;CHECK(xsim_sys_kqueue_workloop_ctl(1,0,&ctl_req,sizeof(ctl_req))==-22L,26);
    ctl_req.flags=4;ctl_req.policy=0;ctl_req.percent=0;ctl_req.refill=50;CHECK(xsim_sys_kqueue_workloop_ctl(1,0,&ctl_req,sizeof(ctl_req))==-22L,27);
    ctl_req.flags=4;ctl_req.percent=101;ctl_req.refill=50;CHECK(xsim_sys_kqueue_workloop_ctl(1,0,&ctl_req,sizeof(ctl_req))==-22L,28);
    ctl_req.flags=4;ctl_req.percent=50;ctl_req.refill=0;CHECK(xsim_sys_kqueue_workloop_ctl(1,0,&ctl_req,sizeof(ctl_req))==-22L,29);
    ctl_req.flags=4;ctl_req.percent=50;ctl_req.refill=0x1000000;CHECK(xsim_sys_kqueue_workloop_ctl(1,0,&ctl_req,sizeof(ctl_req))==-22L,30);
    ctl_req.flags=8;ctl_req.percent=0;ctl_req.refill=0;CHECK(xsim_sys_kqueue_workloop_ctl(1,0,&ctl_req,sizeof(ctl_req))==-45L,31);

    unsigned long outside_default_qos=_pthread_qos_class_encode(0x15,0,0x04000000);
    /* flags=1 (SCHED_PRI only -> defaults to POLICY_TIMESHARE=1). */
    ctl_req=(__typeof__(ctl_req)){.version=36,.flags=1,.id=0x70001,.priority=20};
    CHECK(xsim_sys_kqueue_workloop_ctl(1,0,&ctl_req,sizeof(ctl_req))==0,32);
    int idx=atomic_load(&nrecords);
    user_note(0x70001,1,0x15);fire(0x70001,1);CHECK(wait_callbacks(0x70001,1,5),33);
    int expected_nice20=base+11>19?19:base+11;
    CHECK(records[idx].nice==expected_nice20 && records[idx].qos==outside_default_qos,34);
    remove_note(0x70001,1);
    CHECK(xsim_sys_kqueue_workloop_ctl(2,0,&ctl_req,sizeof(ctl_req))==0,35);
    CHECK(xsim_workloop_inspect(0x70001,&gone)==2,36);

    ctl_req=(__typeof__(ctl_req)){.version=36,.flags=1,.id=0x70002,.priority=56};
    CHECK(xsim_sys_kqueue_workloop_ctl(1,0,&ctl_req,sizeof(ctl_req))==0,37);
    idx=atomic_load(&nrecords);
    user_note(0x70002,1,0x15);fire(0x70002,1);CHECK(wait_callbacks(0x70002,1,5),38);
    if(geteuid()==0)CHECK(records[idx].nice==-20,39);
    remove_note(0x70002,1);
    CHECK(xsim_sys_kqueue_workloop_ctl(2,0,&ctl_req,sizeof(ctl_req))==0,40);

    /* flags=4 (CPU_PERCENT only -> fast when under budget, nanosleep paced when over budget). */
    ctl_req=(__typeof__(ctl_req)){.version=36,.flags=4,.id=0x70004,.percent=20,.refill=50};
    CHECK(xsim_sys_kqueue_workloop_ctl(1,0,&ctl_req,sizeof(ctl_req))==0,41);
    user_note(0x70004,1,0x15);
    atomic_store(&spin_cpu_ms,0);
    uint64_t fast_t0=now_ns();
    for(unsigned int k=1;k<=5;k++){fire(0x70004,1);CHECK(wait_callbacks(0x70004,k,5),42);}
    uint64_t fast_ms=(now_ns()-fast_t0)/1000000ULL;
    CHECK(fast_ms<100,43);
    atomic_store(&spin_cpu_ms,25);
    uint64_t pace_t0=now_ns();
    for(unsigned int k=6;k<=8;k++){fire(0x70004,1);CHECK(wait_callbacks(0x70004,k,5),44);}
    uint64_t pace_ms=(now_ns()-pace_t0)/1000000ULL;
    atomic_store(&spin_cpu_ms,0);
    printf("workloop_ctl_cpupercent_enforced=1 fast_ms=%llu pace_ms=%llu\n",
           (unsigned long long)fast_ms,(unsigned long long)pace_ms);
    CHECK(pace_ms>=220,45);
    remove_note(0x70004,1);
    CHECK(xsim_sys_kqueue_workloop_ctl(2,0,&ctl_req,sizeof(ctl_req))==0,46);

    /* flags=5 (SCHED_PRI|CPU_PERCENT -> defaults to POLICY_TIMESHARE=1). */
    ctl_req=(__typeof__(ctl_req)){.version=36,.flags=5,.id=0x70005,.priority=25,.percent=50,.refill=40};
    CHECK(xsim_sys_kqueue_workloop_ctl(1,0,&ctl_req,sizeof(ctl_req))==0,47);
    idx=atomic_load(&nrecords);
    user_note(0x70005,1,0x15);fire(0x70005,1);CHECK(wait_callbacks(0x70005,1,5),48);
    CHECK(records[idx].nice==(base+6>19?19:base+6) && records[idx].qos==outside_default_qos,49);
    remove_note(0x70005,1);
    CHECK(xsim_sys_kqueue_workloop_ctl(2,0,&ctl_req,sizeof(ctl_req))==0,50);

    /* flags=7 with policy=1 (TIMESHARE), 2 (RR), 4 (FIFO). */
    ctl_req=(__typeof__(ctl_req)){.version=36,.flags=7,.id=0x70007,.priority=24,.policy=1,.percent=80,.refill=50};
    CHECK(xsim_sys_kqueue_workloop_ctl(1,0,&ctl_req,sizeof(ctl_req))==0,51);
    idx=atomic_load(&nrecords);
    user_note(0x70007,1,0x15);fire(0x70007,1);CHECK(wait_callbacks(0x70007,1,5),52);
    CHECK(records[idx].nice==(base+7>19?19:base+7) && records[idx].qos==outside_default_qos,53);
    remove_note(0x70007,1);
    CHECK(xsim_sys_kqueue_workloop_ctl(2,0,&ctl_req,sizeof(ctl_req))==0,54);

    for(int pol=2;pol<=4;pol+=2){
        ctl_req=(__typeof__(ctl_req)){.version=36,.flags=7,.id=0x70008+(uint64_t)pol,.priority=56,.policy=pol,.percent=90,.refill=50};
        long ctl_rc=xsim_sys_kqueue_workloop_ctl(1,0,&ctl_req,sizeof(ctl_req));
        CHECK(ctl_rc==(geteuid()==0?0L:-1L),55);
        if(geteuid()==0){
            user_note(ctl_req.id,1,0x15);fire(ctl_req.id,1);CHECK(wait_callbacks(ctl_req.id,1,5),56);
            remove_note(ctl_req.id,1);
            CHECK(xsim_sys_kqueue_workloop_ctl(2,0,&ctl_req,sizeof(ctl_req))==0,57);
        }else{
            CHECK(xsim_workloop_inspect(ctl_req.id,&gone)==2,58);
        }
    }
    puts("workloop_ctl_flags_policies=1");
    puts("workloop_ctl_cpupercent_eperm=1");

    xsim_fixture_disable_outside_qos=1;
    ctl_req=(__typeof__(ctl_req)){.version=36,.flags=1,.id=0x70010,.priority=31};
    CHECK(xsim_sys_kqueue_workloop_ctl(1,0,&ctl_req,sizeof(ctl_req))==-45L,59);
    ctl_req=(__typeof__(ctl_req)){.version=36,.flags=3,.id=0x70011,.priority=56,.policy=2};
    CHECK(xsim_sys_kqueue_workloop_ctl(1,0,&ctl_req,sizeof(ctl_req))==(geteuid()==0?-45L:-1L),60);
    ctl_req=(__typeof__(ctl_req)){.version=36,.flags=7,.id=0x70012,.priority=56,.policy=2,.percent=90,.refill=50};
    CHECK(xsim_sys_kqueue_workloop_ctl(1,0,&ctl_req,sizeof(ctl_req))==(geteuid()==0?-45L:-1L),61);
    ctl_req=(__typeof__(ctl_req)){.version=36,.flags=4,.id=0x70013,.percent=50,.refill=50};
    CHECK(xsim_sys_kqueue_workloop_ctl(1,0,&ctl_req,sizeof(ctl_req))==0L,62);
    CHECK(xsim_sys_kqueue_workloop_ctl(2,0,&ctl_req,sizeof(ctl_req))==0L,63);
    xsim_fixture_disable_outside_qos=0;
    puts("workloop_ctl_missing_outside_qos_eperm=1");
    /* EVFILT_VNODE (-4) is backed by libkqueue inotify and accepted on workloops; EVFILT_AIO (-3) stays ENOTSUP (45). */
    struct xsim_kevent_qos vnode_ev={.ident=42,.filter=-4,.flags=0x0025,.fflags=0x1f,.qos=0x1500};
    CHECK(xsim_sys_kevent_id(0x80000,&vnode_ev,1,&out,1,0,0,0x403)==0,70);
    struct xsim_workloop_snapshot vnode_snap;
    CHECK(!xsim_workloop_inspect(0x80000,&vnode_snap) && vnode_snap.notes==1,71);
    vnode_ev.flags=0x0002;
    CHECK(xsim_sys_kevent_id(0x80000,&vnode_ev,1,&out,1,0,0,0x403)==0,72);
    int destroy_rc=xsim_workloop_destroy(0x80000);
    CHECK(destroy_rc==0 || destroy_rc==2,73);
    struct xsim_kevent_qos fs_ev={.ident=1,.filter=-9,.flags=0x0025,.fflags=0x00000100,.qos=0x1500};
    CHECK(xsim_sys_kevent_id(0x80002,&fs_ev,1,&out,1,0,0,0x403)==0,75);
    struct xsim_workloop_snapshot fs_snap;
    CHECK(!xsim_workloop_inspect(0x80002,&fs_snap) && fs_snap.notes==1,76);
    fs_ev.flags=0x0002;
    CHECK(xsim_sys_kevent_id(0x80002,&fs_ev,1,&out,1,0,0,0x403)==0,77);
    int destroy_fs_rc=xsim_workloop_destroy(0x80002);
    CHECK(destroy_fs_rc==0 || destroy_fs_rc==2,78);
    struct xsim_kevent_qos aio_ev={.ident=1,.filter=-3,.flags=0x0005,.qos=0x1500};
    CHECK(xsim_sys_kevent_id(0x80001,&aio_ev,1,&out,1,0,0,0x403)==1 && (out.flags&0x4000) && out.data==45,74);
    puts("registry_passed simultaneous=160 reused=1000 allocation_failure=ENOMEM idle_retirement=1");
    return 0;
}
