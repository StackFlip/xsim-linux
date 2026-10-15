/* Finite context-acquisition diagnostic. Never submits or executes a job.
 * Run under an external timeout; each marker is flushed before the real call. */
#include "bootstrap_legacy.h"
extern uint32_t mach_task_self_;
extern int task_get_special_port(uint32_t, int, uint32_t *);
extern int task_set_special_port(uint32_t, int, uint32_t);
extern int mach_port_deallocate(uint32_t, uint32_t);
extern int vproc_mig_swap_integer(uint32_t, uint32_t, uint32_t, int64_t, int64_t *);
extern int getpid(void), printf(const char *, ...), fflush(void *);
extern unsigned getuid(void), geteuid(void);

static void before(const char *phase)
{
    printf("context_probe phase=%s before\n", phase);
    fflush(0);
}

static void after(const char *phase, int result)
{
    printf("context_probe phase=%s after result=%d\n", phase, result);
    fflush(0);
}

int main(void)
{
    uint32_t parent = 0, context = 0;
    int64_t manager = -1;
    int result, failed = 0;
    printf("context_probe entered pid=%d uid=%u euid=%u\n", getpid(), getuid(), geteuid());
    fflush(0);

    before("get_bootstrap");
    result = task_get_special_port(mach_task_self_, 4, &parent);
    after("get_bootstrap", result);
    if (result) return 10;
    printf("context_probe parent=%u\n", parent);
    fflush(0);

    before("user_context_mig418");
    result = xsim_bootstrap_legacy_user_context(parent, &context);
    after("user_context_mig418", result);
    if (result) { failed = 11; goto release_parent; }
    printf("context_probe context=%u\n", context);
    fflush(0);

    before("manager_query");
    result = vproc_mig_swap_integer(context, 0, 4, 0, &manager);
    after("manager_query", result);
    if (result) { failed = 12; goto release_context; }
    printf("context_probe manager_pid=%lld\n", (long long)manager);
    fflush(0);

    before("set_own_bootstrap");
    result = task_set_special_port(mach_task_self_, 4, context);
    after("set_own_bootstrap", result);
    if (result) { failed = 13; goto release_context; }

    before("restore_own_bootstrap");
    result = task_set_special_port(mach_task_self_, 4, parent);
    after("restore_own_bootstrap", result);
    if (result) failed = 14;

release_context:
    before("release_context");
    result = mach_port_deallocate(mach_task_self_, context);
    after("release_context", result);
    if (result && !failed) failed = 15;
release_parent:
    before("release_parent");
    result = mach_port_deallocate(mach_task_self_, parent);
    after("release_parent", result);
    if (result && !failed) failed = 16;
    printf("context_probe complete exit=%d context_acquired=%d\n", failed, failed == 0);
    fflush(0);
    return failed;
}
