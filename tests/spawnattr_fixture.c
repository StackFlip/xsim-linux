#include "spawnattr.h"
#include "kernel_init.h"
#include <assert.h>
#include <limits.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>


static int observed_errno;
int *__error(void) { return &observed_errno; }
int __iopolicysys(int command, void *request) {
    long result = xsim_sys_iopolicysys(command, request);
    if (result < 0) { observed_errno = (int)-result; return -1; }
    return (int)result;
}
extern int xsim_getiopolicy_np(int, int);

static unsigned int delegated;
long xsim_test_original_spawn(int *pid, const char *path, const void *description,
                             char **argv, char **envp)
{
    (void)pid; (void)path; (void)description; (void)argv; (void)envp;
    ++delegated;
    return -2;
}

int main(void)
{
    assert(xsim_getiopolicy_np(3, 0) == -1 && observed_errno == 45);
    unsigned char policy_request[32], policy_before[32];
    memset(policy_request, 0xa5, sizeof(policy_request));
    memcpy(policy_before, policy_request, sizeof(policy_request));
    assert(xsim_sys_iopolicysys(1, policy_request) == -45);
    assert(xsim_sys_iopolicysys(2, policy_request) == -45);
    assert(xsim_sys_iopolicysys(0, policy_request) == -22);
    assert(!memcmp(policy_request, policy_before, sizeof(policy_request)));

    unsigned char *object = malloc(0xb8);
    assert(object);
    memset(object, 0xa5, 0xb8);
    int32_t inherited_apptype = 0;
    memcpy(object + offsetof(struct xsim_spawnattr_legacy, apptype),
           &inherited_apptype, sizeof(inherited_apptype));
    memcpy(object + offsetof(struct xsim_spawnattr_legacy, darwin_role),
           &inherited_apptype, sizeof(inherited_apptype));
    uint64_t absent_clamp=0;
    memcpy(object + offsetof(struct xsim_spawnattr_legacy, qos_clamp), &absent_clamp, sizeof(absent_clamp));
    uint32_t options = 1;
    memcpy(object + 0x80, &options, sizeof(options));
    void *attribute = object;
    struct {size_t size; void *object;} description = {0xb8, object};
    unsigned char before[0xb8];
    memcpy(before, object, sizeof(before));
    assert(posix_spawnattr_setdataless_iopolicy_np(NULL, 2) == 22);
    void *invalid = NULL;
    assert(posix_spawnattr_setdataless_iopolicy_np(&invalid, 2) == 22);
    assert(xsim_spawnattr_check_description(NULL) == 0);
    /* Poisoned padding is ignored while the option is absent. */
    assert(xsim_sys_posix_spawn(NULL, "missing", &description, NULL, NULL) == -2);
    assert(delegated == 1);
    int policies[] = {0, 1, 2, -1, 3, INT_MIN, INT_MAX};
    for (size_t i = 0; i < sizeof(policies)/sizeof(policies[0]); ++i) {
        assert(posix_spawnattr_setdataless_iopolicy_np(&attribute, policies[i]) == 0);
        int stored;
        memcpy(&stored, object + 0x84, sizeof(stored));
        assert(stored == policies[i]);
        memcpy(&options, object + 0x80, sizeof(options));
        assert(options == 5);
        for (size_t byte = 0; byte < 0xb8; ++byte)
            if (byte < 0x80 || byte >= 0x88) assert(object[byte] == before[byte]);
        int pid = 717;
        int expected = policies[i] >= 0 && policies[i] <= 2 ? -45 : -22;
        assert(xsim_sys_posix_spawn(&pid, "must-not-run", &description, NULL, NULL) == expected);
        assert(pid == 717 && delegated == 1);
        /* Opaque handle assignment keeps the same object. A byte copy also
         * preserves this inline field; it introduces no second ownership. */
        void *alias = attribute;
        assert(posix_spawnattr_setdataless_iopolicy_np(&alias, policies[i]) == 0);
        unsigned char copy[0xb8];
        memcpy(copy, object, sizeof(copy));
        description.object = copy;
        assert(xsim_spawnattr_check_description(&description) == -expected);
        description.object = object;
    }
    uint16_t setexec = 0x40;
    memcpy(object, &setexec, sizeof(setexec));
    assert(posix_spawnattr_setdataless_iopolicy_np(&attribute, 1) == 0);
    memcpy(before, object, sizeof(before));
    assert(xsim_sys_posix_spawn(NULL, "must-not-exec", &description, NULL, NULL) == -45);
    assert(memcmp(before, object, sizeof(before)) == 0);
    assert(delegated == 1);
    struct xsim_spawnattr_legacy request = {0};
    struct {size_t size; void *object;} scoped = {sizeof(request), &request};
    request.flags = 0x40;
    assert(xsim_spawnattr_check_description(&scoped) == 0);
    for (int mode = 0; mode < 3; ++mode) {
        request.flags = mode == 1 ? 0x40 : 0x4240;
        request.darwin_role = mode == 0 ? 0 : 2;
        assert(xsim_spawnattr_check_description(&scoped) == 0);
    }
    request.qos_clamp=1;
    assert(xsim_spawnattr_check_description(&scoped)==45);
    request.qos_clamp=0;
    request.apptype=0x100;
    assert(xsim_spawnattr_check_description(&scoped)==0);
    request.qos_clamp=1;
    assert(xsim_spawnattr_check_description(&scoped)==45);
    request.qos_clamp=0;
    request.apptype=0x200;
    assert(xsim_spawnattr_check_description(&scoped)==0);
    request.qos_clamp=1;
    assert(xsim_spawnattr_check_description(&scoped)==45);
    request.qos_clamp=0;
    int32_t unsupported_types[] = {0x500, 0x700, -1};
    request.darwin_role = 0;
    for (int setexec_mode = 0; setexec_mode < 2; ++setexec_mode) {
        request.flags = setexec_mode ? 0x40 : 0;
        for (size_t i = 0; i < sizeof(unsupported_types)/sizeof(unsupported_types[0]); ++i) {
            request.apptype = unsupported_types[i];
            struct xsim_spawnattr_legacy saved = request;
            int pid = 928;
            assert(xsim_sys_posix_spawn(&pid, "must-not-run-policy", &scoped, NULL, NULL) == -45);
            assert(pid == 928 && delegated == 1);
            assert(!memcmp(&saved, &request, sizeof(request)));
        }
    }
    request.apptype = 0;
    assert(xsim_spawnattr_check_description(&scoped) == 0);
    description.object = NULL;
    assert(xsim_spawnattr_check_description(&description) == 14);
    description.size = 0;
    assert(xsim_spawnattr_check_description(&description) == 0);
    description.object = object;
    assert(xsim_spawnattr_check_description(&description) == 22);
    /* Unknown sizes must be rejected without reading the purported object. */
    description.object = (void *)(uintptr_t)1;
    size_t sizes[] = {1, 0x84, 0xb7, 0xb9, 0x100, SIZE_MAX};
    for (size_t i = 0; i < sizeof(sizes)/sizeof(sizes[0]); ++i) {
        description.size = sizes[i];
        assert(xsim_spawnattr_check_description(&description) == 45);
    }
    free(object);
    puts("bounded_inline_storage=1 absent_option_ignores_padding=1 policy_validation_deferred=1");
    puts("unsupported_before_backend=1 pid_unchanged=1 setexec_rejected=1 unknown_layout_no_read=1");
    return 0;
}
