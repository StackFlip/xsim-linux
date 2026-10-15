/* Parameterized-workloop control boundary used by original IOKit.
 * This probe does not establish worker scheduling or original HID adoption.
 * XNU xnu-12377.1.9: bsd/pthread/workqueue_syscalls.h:79 and
 * bsd/kern/kern_event.c:4856,5055. The observed pthread ABI is 32 bytes. */
#include "apple_image.h"
extern long syscall(long, ...);
extern int *__error(void);
extern int printf(const char *, ...), fflush(void *);

struct params {
    int version, flags;
    uint64_t id;
    int priority, policy, percent, refill;
} __attribute__((packed));
_Static_assert(sizeof(struct params) == 32, "observed pthread request size");
_Static_assert(offsetof(struct params, id) == 8, "observed workloop id offset");
_Static_assert(offsetof(struct params, priority) == 16, "observed priority offset");

static int call(const char *name, unsigned command, const void *p, unsigned size,
                int expected, int enforce)
{
    *__error() = 0;
    long result = syscall(530, (unsigned long)command, 0UL, p, (unsigned long)size);
    int error = result == -1 ? *__error() : 0;
    printf("{\"case\":\"%s\",\"command\":%u,\"size\":%u,\"result\":%ld,\"errno\":%d,\"expected_errno_if_supported\":%d}\n",
           name, command, size, result, error, expected);
    fflush(0);
    if (result != 0 && result != -1) return -1;
    return enforce && error != expected ? -1 : error;
}

int main(void)
{
    if (!xsim_apple_image_uuid((const void *)printf, XSIM_APPLE_LIBC_UUID)) return 3;
    printf("{\"original_libc_uuid_verified\":true,\"probe\":\"ctl530\",\"worker_scheduling_verified\":false,\"original_hid_adoption_verified\":false}\n");
    struct params p = {32, 3, 0x5853494d43544c31ULL, 63, 2, 0, 0};
    int created = call("observed-hid-create", 1, &p, sizeof(p), 0, 0);
    if (created < 0) return 4;
    int unsupported = created == 78 || created == 45;
    if (created && !unsupported) return 5;
    int failed = 0;
    if (!created) {
        failed |= call("duplicate-create", 1, &p, sizeof(p), 17, 1) < 0;
        failed |= call("destroy-empty-retained", 2, &p, sizeof(p), 0, 1) < 0;
        failed |= call("destroy-absent", 2, &p, sizeof(p), 2, 1) < 0;
        failed |= call("recreate-released-id", 1, &p, sizeof(p), 0, 1) < 0;
        failed |= call("destroy-recreated", 2, &p, sizeof(p), 0, 1) < 0;
    }
    failed |= call("short-version", 1, &p, 3, 22, !unsupported) < 0;
    p.version = 31;
    failed |= call("version-size-mismatch", 1, &p, sizeof(p), 22, !unsupported) < 0;
    p.version = 32;
    failed |= call("invalid-address", 1, (const void *)1, sizeof(p), 14, !unsupported) < 0;
    p.flags = 0;
    failed |= call("empty-flags", 1, &p, sizeof(p), 22, !unsupported) < 0;
    p.flags = 3; p.priority = 0;
    failed |= call("priority-zero", 1, &p, sizeof(p), 22, !unsupported) < 0;
    p.priority = 64;
    failed |= call("priority-too-large", 1, &p, sizeof(p), 22, !unsupported) < 0;
    p.priority = 63; p.policy = 0;
    failed |= call("invalid-policy", 1, &p, sizeof(p), 22, !unsupported) < 0;
    p.policy = 2; p.id = 0;
    failed |= call("invalid-id-zero", 1, &p, sizeof(p), 22, !unsupported) < 0;
    p.id = UINT64_MAX;
    failed |= call("invalid-id-minus-one", 1, &p, sizeof(p), 22, !unsupported) < 0;
    printf("{\"control_supported\":%s,\"control_cases_passed\":%s,\"worker_scheduling_verified\":false,\"original_hid_adoption_verified\":false}\n",
           unsupported ? "false" : "true", !unsupported && !failed ? "true" : "false");
    return failed ? 6 : unsupported ? 78 : 0;
}
