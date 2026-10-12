#ifndef XSIM_KERNEL_INIT_H
#define XSIM_KERNEL_INIT_H
#include <stddef.h>
#include <stdint.h>

/* Apple's version 1–4 prefix is unchanged. Darling appended private callbacks
 * at the location later used by Apple's version 5 typed allocation callbacks.
 * This declaration describes the old Darling table, not the modern Apple one.
 */
struct xsim_kernel_functions {
    unsigned long version;
    uintptr_t callbacks[12];
    int (*dyld_func_lookup)(const char *, void **);
    void (*posix_spawn_prepare)(void);
    void (*posix_spawn_parent)(void);
    void (*posix_spawn_child)(void);
};

const struct xsim_kernel_functions *xsim_kernel_functions_prepare(
    const struct xsim_kernel_functions *, const char *const []);

#endif
