/* Simulator work-interval instance ABI and the Linux scheduling adapter seam.
 * The parent handle layout is Darling's pinned libsyscall/work_interval.c ABI.
 * Instance storage is private to this module; callers use only these functions.
 */
#ifndef XSIM_WORK_INTERVAL_H
#define XSIM_WORK_INTERVAL_H

#include <stdint.h>

typedef struct work_interval *work_interval_t;
typedef struct work_interval_instance *work_interval_instance_t;

work_interval_instance_t work_interval_instance_alloc(work_interval_t interval);
void work_interval_instance_clear(work_interval_instance_t instance);
void work_interval_instance_free(work_interval_instance_t instance);
void work_interval_instance_set_start(work_interval_instance_t instance, uint64_t start);
void work_interval_instance_set_deadline(work_interval_instance_t instance, uint64_t deadline);
void work_interval_instance_set_finish(work_interval_instance_t instance, uint64_t finish);
void work_interval_instance_set_complexity(work_interval_instance_t instance, uint64_t complexity);
int work_interval_instance_start(work_interval_instance_t instance);
int work_interval_instance_update(work_interval_instance_t instance);
int work_interval_instance_finish(work_interval_instance_t instance);

enum xsim_work_interval_state {
    XSIM_WORK_INTERVAL_READY = 0,
    XSIM_WORK_INTERVAL_RUNNING = 1,
    XSIM_WORK_INTERVAL_FINISHED = 2
};

enum xsim_work_interval_operation {
    XSIM_WORK_INTERVAL_START = 1,
    XSIM_WORK_INTERVAL_UPDATE = 2,
    XSIM_WORK_INTERVAL_FINISH = 3
};

enum xsim_work_interval_fields {
    XSIM_WORK_INTERVAL_HAS_START = 1,
    XSIM_WORK_INTERVAL_HAS_DEADLINE = 2,
    XSIM_WORK_INTERVAL_HAS_FINISH = 4,
    XSIM_WORK_INTERVAL_HAS_COMPLEXITY = 8
};

/* Requested metadata, plus the state and generation of the last successful
 * backend operation. Pending setters are not evidence of kernel scheduling.
 */
struct xsim_work_interval_snapshot {
    uint64_t interval_id;
    uint64_t creating_thread_id;
    uint64_t start;
    uint64_t deadline;
    uint64_t finish;
    uint64_t complexity;
    uint64_t generation;
    uint32_t create_flags;
    uint32_t parent_port;
    uint32_t fields;
    uint32_t state;
};

/* Return 0 only after the operation really succeeds; otherwise return a
 * positive Darwin errno. The module maps errors to -1 and *__error(). The
 * backend receives borrowed data valid only during the callback. Registration
 * is per instance and cannot change while it is running. No backend means
 * ENOTSUP, rather than reporting success without scheduling any work.
 */
typedef int (*xsim_work_interval_backend)(enum xsim_work_interval_operation,
                                        const struct xsim_work_interval_snapshot *, void *);
int xsim_work_interval_instance_set_backend(work_interval_instance_t instance,
                                           xsim_work_interval_backend backend, void *context);
int xsim_work_interval_instance_snapshot(work_interval_instance_t instance,
                                        struct xsim_work_interval_snapshot *snapshot);

#endif
