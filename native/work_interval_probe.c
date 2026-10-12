/* Metadata/lifecycle diagnostic. The parent is an ABI fixture, not a kernel
 * work interval. No scheduling backend is installed, so start must report
 * ENOTSUP. This does not claim that kernel scheduling works.
 */
#include "work_interval.h"
#include <stddef.h>

extern int printf(const char *format, ...);
extern int *__error(void);

struct parent_fixture {
    uint64_t thread_id;
    uint64_t interval_id;
    uint32_t flags;
    uint32_t port;
};

int main(void)
{
    struct parent_fixture parent = {42, 1234, 1, 99};
    work_interval_instance_t instance = work_interval_instance_alloc((work_interval_t)&parent);
    if (!instance) {
        printf("metadata_alloc_failed errno=%d\n", *__error());
        return 1;
    }
    work_interval_instance_set_start(instance, 0);
    work_interval_instance_set_deadline(instance, 100);
    work_interval_instance_set_finish(instance, 50);
    work_interval_instance_set_complexity(instance, UINT64_MAX);
    struct xsim_work_interval_snapshot snapshot;
    if (xsim_work_interval_instance_snapshot(instance, &snapshot)) return 1;
    printf("metadata_alloc=non_null interval=%llu start=%llu deadline=%llu complexity=%llu\n",
           (unsigned long long)snapshot.interval_id, (unsigned long long)snapshot.start,
           (unsigned long long)snapshot.deadline, (unsigned long long)snapshot.complexity);
    if (snapshot.interval_id != 1234 || snapshot.creating_thread_id != 42 ||
        snapshot.parent_port != 99 || snapshot.start != 0 || snapshot.deadline != 100 ||
        snapshot.complexity != UINT64_MAX || snapshot.fields != 15) return 1;

    int status = work_interval_instance_start(instance);
    printf("start_without_backend=%d errno=%d expected=-1,45\n", status, *__error());
    if (status != -1 || *__error() != 45) return 1;
    if (xsim_work_interval_instance_snapshot(instance, &snapshot) || snapshot.state != 0 ||
        snapshot.generation != 0) return 1;
    work_interval_instance_clear(instance);
    if (xsim_work_interval_instance_snapshot(instance, &snapshot) || snapshot.fields ||
        snapshot.start || snapshot.deadline || snapshot.finish || snapshot.complexity ||
        snapshot.interval_id != 1234 || snapshot.parent_port != 99) return 1;
    work_interval_instance_free(instance);
    work_interval_instance_free(NULL);
    printf("metadata_clear=ok metadata_free=ok kernel_scheduling_verified=false\n");
    return 0;
}
