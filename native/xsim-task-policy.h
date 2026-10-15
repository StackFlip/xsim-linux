#ifndef XSIM_TASK_POLICY_H
#define XSIM_TASK_POLICY_H

#include <stdint.h>

/* Server creation authority, never a client-supplied spawn attribute. ROOT
 * requires an authenticated fresh launch record. Merely discovering a
 * parentless Linux process is EXTERNAL and establishes no prior policy. */
enum dtape_task_creation_reason {
    DTAPE_TASK_CREATE_KERNEL,
    DTAPE_TASK_CREATE_EXTERNAL,
    DTAPE_TASK_CREATE_ROOT,
    DTAPE_TASK_CREATE_FORK,
    DTAPE_TASK_CREATE_EXEC
};

enum {
    XSIM_TASK_POLICY_KNOWN_ROLE = 1u,
    XSIM_TASK_POLICY_KNOWN_APPTYPE = 2u,
    XSIM_TASK_POLICY_KNOWN_BACKGROUND = 4u,
    XSIM_TASK_POLICY_KNOWN_CLAMP = 8u,
    XSIM_TASK_POLICY_KNOWN_SUPPRESSION = 16u,
    XSIM_TASK_POLICY_KNOWN_IMPORTANCE = 32u,
    XSIM_TASK_POLICY_KNOWN_SCHEDULER = 64u,
    XSIM_TASK_POLICY_EFFECT_LEGACY_CEILING = 1u
};

/* These masks distinguish stored requested fields from implemented effects.
 * Neither a zeroed XNU structure nor one known category authorizes policy. */
struct xsim_task_policy_provenance {
    uint64_t generation;
    uint32_t known_fields;
    uint32_t implemented_effects;
    enum dtape_task_creation_reason creation_reason;
    uint32_t known_effective_fields;
};

struct dtape_task_policy_thread_snapshot {
    uint64_t generation;
    uint32_t known_fields;
    uint32_t implemented_effects;
    int32_t apptype;
    int32_t qos_ceiling;
};

#endif
