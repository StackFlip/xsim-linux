/* Verify that the MIG exports allocate, signal, and release real kernel objects. */
#include "eventlink.h"

extern uint32_t mach_task_self_;
extern uint32_t mach_thread_self(void);
extern int mach_port_deallocate(uint32_t, uint32_t);
extern int mach_eventlink_signal(uint32_t, uint64_t);
extern int mach_eventlink_wait_until(uint32_t, uint64_t *, uint32_t, uint32_t, uint64_t);
extern int printf(const char *, ...);

static int check(const char *operation, int result, int expected) {
    printf("%s=%d expected=%d\n", operation, result, expected);
    return result!=expected;
}

int main(void) {
    uint32_t pair[2]={0,0};
    int failed=check("invalid_create", mach_eventlink_create(mach_task_self_,0,pair),4);
    int result=mach_eventlink_create(mach_task_self_,1,pair);
    failed|=check("create",result,0);
    if (result) return 1;
    printf("ports=%u,%u\n",pair[0],pair[1]);
    if (!pair[0] || !pair[1] || pair[0]==pair[1]) failed=1;
    uint32_t thread=mach_thread_self();
    failed|=check("associate",mach_eventlink_associate(pair[0],thread,0,0,0,0,0),0);
    failed|=check("duplicate_associate",mach_eventlink_associate(pair[0],thread,0,0,0,0,0),13);
    int signal_result=mach_eventlink_signal(pair[1],1);
    failed|=check("signal",signal_result,0);
    if (!signal_result) {
        uint64_t count=0;
        failed|=check("wait",mach_eventlink_wait_until(pair[0],&count,1,1,0),0);
        printf("observed_count=%llu expected=1\n",(unsigned long long)count);
        if (count!=1) failed=1;
    }
    failed|=check("disassociate",mach_eventlink_disassociate(pair[0],0),0);
    failed|=check("destroy",mach_eventlink_destroy(pair[0]),0);
    /* destroy consumes the endpoint's send right; the peer remains a send right. */
    failed|=check("peer_deallocate",mach_port_deallocate(mach_task_self_,pair[1]),0);
    failed|=check("thread_deallocate",mach_port_deallocate(mach_task_self_,thread),0);
    return failed ? 1 : 0;
}
