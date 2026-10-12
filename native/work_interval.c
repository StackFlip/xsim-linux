/* Work-interval instance metadata for native Darwin processes on Linux.
 * Scheduling start/update/finish require an actual backend. The default reports
 * Darwin ENOTSUP. It never prints a stub message or fabricates a successful
 * scheduling transition.
 */
#include "work_interval.h"
#include <stddef.h>
#include <stdatomic.h>

extern void *malloc(size_t size);
extern void free(void *pointer);
extern int *__error(void);

enum {
    XSIM_EIO = 5, XSIM_ENOMEM = 12, XSIM_EBUSY = 16,
    XSIM_EINVAL = 22, XSIM_EALREADY = 37, XSIM_ENOTSUP = 45
};

/* Exact layout from the official Darling release's libsyscall wrapper. */
struct work_interval {
    uint64_t thread_id;
    uint64_t work_interval_id;
    uint32_t create_flags;
    uint32_t wi_port;
};

_Static_assert(sizeof(struct work_interval) == 24, "Darling work-interval parent ABI changed");
_Static_assert(offsetof(struct work_interval, work_interval_id) == 8, "unexpected interval ID offset");
_Static_assert(offsetof(struct work_interval, create_flags) == 16, "unexpected flags offset");
_Static_assert(offsetof(struct work_interval, wi_port) == 20, "unexpected Mach port offset");

struct work_interval_instance {
    atomic_flag lock;
    struct xsim_work_interval_snapshot metadata;
    xsim_work_interval_backend backend;
    void *backend_context;
};

static int fail(int error)
{
    *__error() = error;
    return -1;
}

static int acquire(work_interval_instance_t instance)
{
    if (!instance) return fail(XSIM_EINVAL);
    if (atomic_flag_test_and_set_explicit(&instance->lock, memory_order_acquire))
        return fail(XSIM_EBUSY);
    return 0;
}

static void release(work_interval_instance_t instance)
{
    atomic_flag_clear_explicit(&instance->lock, memory_order_release);
}

work_interval_instance_t work_interval_instance_alloc(work_interval_t interval)
{
    if (!interval) {
        fail(XSIM_EINVAL);
        return NULL;
    }
    work_interval_instance_t instance = malloc(sizeof(*instance));
    if (!instance) {
        fail(XSIM_ENOMEM);
        return NULL;
    }
    instance->lock = (atomic_flag)ATOMIC_FLAG_INIT;
    instance->metadata = (struct xsim_work_interval_snapshot){
        .interval_id = interval->work_interval_id,
        .creating_thread_id = interval->thread_id,
        .create_flags = interval->create_flags,
        .parent_port = interval->wi_port,
        .state = XSIM_WORK_INTERVAL_READY
    };
    instance->backend = NULL;
    instance->backend_context = NULL;
    return instance;
}

void work_interval_instance_clear(work_interval_instance_t instance)
{
    if (acquire(instance)) return;
    if (instance->metadata.state == XSIM_WORK_INTERVAL_RUNNING) {
        release(instance);
        fail(XSIM_EBUSY);
        return;
    }
    instance->metadata.start = 0;
    instance->metadata.deadline = 0;
    instance->metadata.finish = 0;
    instance->metadata.complexity = 0;
    instance->metadata.fields = 0;
    instance->metadata.state = XSIM_WORK_INTERVAL_READY;
    release(instance);
}

void work_interval_instance_free(work_interval_instance_t instance)
{
    /* Caller owns the instance and must exclude concurrent users before free.
     * There is no kernel success claim or implicit finish on this void API.
     */
    if (instance) free(instance);
}

static void set_field(work_interval_instance_t instance, uint32_t field, uint64_t value)
{
    if (acquire(instance)) return;
    if (field == XSIM_WORK_INTERVAL_HAS_START &&
        instance->metadata.state == XSIM_WORK_INTERVAL_RUNNING) {
        release(instance);
        fail(XSIM_EBUSY);
        return;
    }
    switch (field) {
    case XSIM_WORK_INTERVAL_HAS_START: instance->metadata.start = value; break;
    case XSIM_WORK_INTERVAL_HAS_DEADLINE: instance->metadata.deadline = value; break;
    case XSIM_WORK_INTERVAL_HAS_FINISH: instance->metadata.finish = value; break;
    case XSIM_WORK_INTERVAL_HAS_COMPLEXITY: instance->metadata.complexity = value; break;
    }
    instance->metadata.fields |= field;
    release(instance);
}

void work_interval_instance_set_start(work_interval_instance_t instance, uint64_t value)
{
    set_field(instance, XSIM_WORK_INTERVAL_HAS_START, value);
}

void work_interval_instance_set_deadline(work_interval_instance_t instance, uint64_t value)
{
    set_field(instance, XSIM_WORK_INTERVAL_HAS_DEADLINE, value);
}

void work_interval_instance_set_finish(work_interval_instance_t instance, uint64_t value)
{
    set_field(instance, XSIM_WORK_INTERVAL_HAS_FINISH, value);
}

void work_interval_instance_set_complexity(work_interval_instance_t instance, uint64_t value)
{
    set_field(instance, XSIM_WORK_INTERVAL_HAS_COMPLEXITY, value);
}

static int perform(work_interval_instance_t instance, enum xsim_work_interval_operation operation)
{
    if (acquire(instance)) return -1;
    struct xsim_work_interval_snapshot *metadata = &instance->metadata;
    int error = 0;
    if (operation == XSIM_WORK_INTERVAL_START && metadata->state == XSIM_WORK_INTERVAL_RUNNING) {
        error = XSIM_EALREADY;
    } else if (operation != XSIM_WORK_INTERVAL_START && metadata->state != XSIM_WORK_INTERVAL_RUNNING) {
        error = XSIM_EINVAL;
    } else if ((metadata->fields & (XSIM_WORK_INTERVAL_HAS_START | XSIM_WORK_INTERVAL_HAS_DEADLINE)) !=
               (XSIM_WORK_INTERVAL_HAS_START | XSIM_WORK_INTERVAL_HAS_DEADLINE) ||
               metadata->deadline < metadata->start) {
        error = XSIM_EINVAL;
    } else if (operation == XSIM_WORK_INTERVAL_FINISH &&
               (!(metadata->fields & XSIM_WORK_INTERVAL_HAS_FINISH) || metadata->finish < metadata->start)) {
        error = XSIM_EINVAL;
    } else if (!instance->backend) {
        error = XSIM_ENOTSUP;
    } else {
        /* Copy into a borrowed immutable snapshot. Reentrant access fails with
         * EBUSY instead of deadlocking or mutating an in-flight request.
         */
        struct xsim_work_interval_snapshot request = *metadata;
        error = instance->backend(operation, &request, instance->backend_context);
        if (error < 0) error = XSIM_EIO;
    }
    if (!error) {
        metadata->state = operation == XSIM_WORK_INTERVAL_FINISH ?
                          XSIM_WORK_INTERVAL_FINISHED : XSIM_WORK_INTERVAL_RUNNING;
        metadata->generation++;
    }
    release(instance);
    return error ? fail(error) : 0;
}

int work_interval_instance_start(work_interval_instance_t instance)
{
    return perform(instance, XSIM_WORK_INTERVAL_START);
}

int work_interval_instance_update(work_interval_instance_t instance)
{
    return perform(instance, XSIM_WORK_INTERVAL_UPDATE);
}

int work_interval_instance_finish(work_interval_instance_t instance)
{
    return perform(instance, XSIM_WORK_INTERVAL_FINISH);
}

int xsim_work_interval_instance_set_backend(work_interval_instance_t instance,
                                           xsim_work_interval_backend backend, void *context)
{
    if (acquire(instance)) return -1;
    if (instance->metadata.state == XSIM_WORK_INTERVAL_RUNNING) {
        release(instance);
        return fail(XSIM_EBUSY);
    }
    instance->backend = backend;
    instance->backend_context = context;
    release(instance);
    return 0;
}

int xsim_work_interval_instance_snapshot(work_interval_instance_t instance,
                                        struct xsim_work_interval_snapshot *snapshot)
{
    if (!snapshot) return fail(XSIM_EINVAL);
    if (acquire(instance)) return -1;
    *snapshot = instance->metadata;
    release(instance);
    return 0;
}
