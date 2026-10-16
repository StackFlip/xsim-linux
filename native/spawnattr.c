#include "spawnattr.h"

enum { DARWIN_EFAULT = 14, DARWIN_EINVAL = 22, DARWIN_ENOTSUP = 45 };

#ifdef XSIM_SPAWNATTR_TRACE
extern long __linux_syscall(long, long, long, long, long, long, long);
static void trace_request(unsigned int event, size_t size, uint32_t options, int policy)
{
    char line[224]; size_t used = 0;
    const char *labels[] = {"xsim_spawnattr event=", " linux_pid=", " attr_size=", " options=", " policy_bits="};
    uint64_t values[] = {event, (uint64_t)__linux_syscall(39, 0, 0, 0, 0, 0, 0), size, options, (uint32_t)policy};
    for (size_t field = 0; field < sizeof(values)/sizeof(values[0]); ++field) {
        for (const char *p = labels[field]; *p; ++p) line[used++] = *p;
        line[used++] = '0'; line[used++] = 'x';
        int started = 0;
        for (int shift = 60; shift >= 0; shift -= 4) {
            unsigned digit = (values[field] >> shift) & 15;
            if (digit || started || !shift) { line[used++] = "0123456789abcdef"[digit]; started = 1; }
        }
    }
    line[used++] = '\n';
    /* Diagnostic-only direct write. It cannot alter Darwin errno or policy. */
    (void)__linux_syscall(1, 2, (long)line, (long)used, 0, 0, 0);
}
#else
#define trace_request(event, size, options, policy) ((void)0)
#endif

/* Use byte access to an existing opaque allocation. Its effective C type
 * belongs to the unchanged host library, not our layout declaration. */
int posix_spawnattr_setdataless_iopolicy_np(void **restrict attr, int policy)
{
    if (!attr || !*attr) return DARWIN_EINVAL;
    unsigned char *object = *attr;
    uint32_t options;
    int32_t stored_policy = policy;
    __builtin_memcpy(&options, object + offsetof(struct xsim_spawnattr_legacy, options), sizeof(options));
    __builtin_memcpy(object + offsetof(struct xsim_spawnattr_legacy, dataless_iopolicy), &stored_policy, sizeof(stored_policy));
    options |= XSIM_SPAWN_OPTION_DATALESS_IOPOLICY;
    __builtin_memcpy(object + offsetof(struct xsim_spawnattr_legacy, options), &options, sizeof(options));
    trace_request(1, sizeof(struct xsim_spawnattr_legacy), options, policy);
    /* Apple's public setter stores every integer. Validation belongs to
     * spawn, not attribute construction. No process policy is applied here. */
    return 0;
}

int xsim_spawnattr_check_description(const void *description)
{
    if (!description) return 0;
    struct descriptor_prefix { size_t size; const unsigned char *object; } prefix;
    __builtin_memcpy(&prefix, description, sizeof(prefix));
    if (!prefix.size) return prefix.object ? DARWIN_EINVAL : 0;
    if (!prefix.object) return DARWIN_EFAULT;
    /* Reject unrecognized allocation layouts before reading an attribute.
     * The unchanged public host wrapper describes precisely 0xb8 bytes. */
    if (prefix.size != sizeof(struct xsim_spawnattr_legacy)) {
        trace_request(3, prefix.size, 0, 0);
        return DARWIN_ENOTSUP;
    }
    uint16_t flags;
    int32_t role, apptype;
    __builtin_memcpy(&flags, prefix.object + offsetof(struct xsim_spawnattr_legacy, flags), sizeof(flags));
    __builtin_memcpy(&role, prefix.object + offsetof(struct xsim_spawnattr_legacy, darwin_role), sizeof(role));
    __builtin_memcpy(&apptype, prefix.object + offsetof(struct xsim_spawnattr_legacy, apptype), sizeof(apptype));
    /* v31 implements the measured own-task UI role, app and daemon state.
     * Scheduling stays at the accepted uniform model (promotion: none). */
    trace_request(4, prefix.size, flags, apptype);
    if (apptype && apptype != 0x100 && apptype != 0x400 && apptype != 0x300 && apptype != 0x600) return DARWIN_ENOTSUP;
    if (role && role != 2) return DARWIN_ENOTSUP;
    uint64_t qos_clamp;
    __builtin_memcpy(&qos_clamp, prefix.object + offsetof(struct xsim_spawnattr_legacy, qos_clamp), sizeof(qos_clamp));
    /* XNU kern_exec.c:2621-2641/task_policy.c:2175-2176: a clamp
     * needs a separate backend; reject before any port or file effect. */
    if (qos_clamp) return DARWIN_ENOTSUP;
    uint32_t options;
    __builtin_memcpy(&options, prefix.object + offsetof(struct xsim_spawnattr_legacy, options), sizeof(options));
    if (!(options & XSIM_SPAWN_OPTION_DATALESS_IOPOLICY)) {
        trace_request(2, prefix.size, options, 0);
        return 0;
    }
    int32_t policy;
    __builtin_memcpy(&policy, prefix.object + offsetof(struct xsim_spawnattr_legacy, dataless_iopolicy), sizeof(policy));
    trace_request(2, prefix.size, options, policy);
    if (policy < 0 || policy > 2) return DARWIN_EINVAL;
    /* DEFAULT=0 means process OFF=1. An absent option means inheritance.
     * None of these explicit requests can use Darling's iopolicysys, which
     * currently returns success without recording or enforcing a policy.
     * Reject before delegation until a real process/filesystem backend exists. */
    return DARWIN_ENOTSUP;
}

/* The pinned direct policy syscall has no process/thread or filesystem
 * backend. Preserve the request bytes and report that fact to the original
 * libc wrappers instead of acknowledging a policy that was never applied. */
long xsim_sys_iopolicysys(int command, void *request)
{
    (void)request;
    if (command != 1 && command != 2) return -DARWIN_EINVAL;
    return -DARWIN_ENOTSUP;
}

extern int __iopolicysys(int, void *);
extern int *__error(void);

/* The pinned host GET wrapper overwrites errno with -1 after the standard
 * syscall stub has already converted a negative kernel error. Keep that
 * conversion intact; only a successful backend may supply a policy value. */
int xsim_getiopolicy_np(int type, int scope)
{
    struct { int scope, type, policy; } request = {scope, type, 0};
    int result = __iopolicysys(1, &request);
    if (result == -1) return -1;
    if (result != 0) { *__error() = result; return -1; }
    return request.policy;
}
