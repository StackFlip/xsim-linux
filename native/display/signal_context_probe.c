/* Source-owned signal control. Both modes are disabled by default. */
#ifndef XSIM_SIGNAL_CONTEXT_CONTROL
int main(void) { return 77; }
#else
#ifdef XSIM_SIGNAL_CONTEXT_TERMINATION_CONTROL
#define XSIM_SIGNAL_CONTEXT_TERMINATING 1
#endif
#include "signal_context_record.h"
#if defined(XSIM_SIGNAL_CONTEXT_V6_VALIDATION_BIT) && defined(XSIM_SIGNAL_CONTEXT_REGISTRATION_ONLY)
#error "The limited caught criterion must not alter the strict registration-only control"
#endif
extern int sigaction(int, const struct xsim_signal_action *, struct xsim_signal_action *);
extern int sigemptyset(uint32_t *), sigaddset(uint32_t *, int);
extern int sigprocmask(int, const uint32_t *, uint32_t *);
extern int getpid(void), kill(int, int), usleep(unsigned), *__error(void);
static int phase(const char *name, int result)
{
    int error = *__error();
    printf("signal_context phase=%s result=%d captured_errno=%d errno_valid=%d\n",
           name, result, error, result < 0); fflush(0);
    *__error() = error;
    return result;
}
static int image_binding(const char *name, const void *symbol, const char *uuid)
{
    struct xsim_dl_info info = {0};
    int located = symbol && dladdr(symbol, &info);
    int match = located && xsim_apple_image_uuid(symbol, uuid);
    printf("signal_context binding=%s address=0x%llx image=%s expected_uuid=%s match=%d\n",
           name, (unsigned long long)(uintptr_t)symbol,
           located && info.path ? info.path : "unknown", uuid, match); fflush(0);
    return match;
}
static int action_readback(const char *name, const struct xsim_signal_action *actual,
                           const struct xsim_signal_action *expected)
{
    int function_equal = actual->function == expected->function;
    int mask_equal = actual->mask == expected->mask;
    int flags_equal = actual->flags == expected->flags;
    printf("signal_context action=%s actual_function=0x%llx expected_function=0x%llx function_equal=%d actual_mask=0x%x expected_mask=0x%x mask_equal=%d actual_flags=0x%x expected_flags=0x%x flags_equal=%d extra_flags=0x%x missing_flags=0x%x\n",
           name, (unsigned long long)(uintptr_t)actual->function,
           (unsigned long long)(uintptr_t)expected->function, function_equal,
           actual->mask, expected->mask, mask_equal, actual->flags, expected->flags,
           flags_equal, actual->flags & ~expected->flags, expected->flags & ~actual->flags); fflush(0);
    return function_equal && mask_equal && flags_equal;
}
/* This opt-in accepts only the one measured private bit on the pinned v6
 * provider. It does not discard unknown flags or claim XNU readback parity. */
static int provider_action_match(const char *name, const struct xsim_signal_action *actual,
                                 const struct xsim_signal_action *requested)
{
    unsigned expected_flags = (unsigned)requested->flags;
#ifdef XSIM_SIGNAL_CONTEXT_V6_VALIDATION_BIT
    expected_flags |= 0x400u;
#endif
    int match = actual->function == requested->function && actual->mask == requested->mask &&
        (unsigned)actual->flags == expected_flags;
    printf("signal_context provider_action=%s actual_flags=0x%x expected_flags=0x%x exact_provider_match=%d raw_flags_equal=%d\n",
           name, actual->flags, expected_flags, match, actual->flags == requested->flags); fflush(0);
    return match;
}
static int mask_readback(const char *name, uint32_t actual, uint32_t expected)
{
    printf("signal_context mask=%s actual=0x%x expected=0x%x equal=%d\n",
           name, actual, expected, actual == expected); fflush(0);
    return actual == expected;
}
int main(void)
{
    if (xsim_linux_process_identity("control")) return 2;
    if (xsim_signal_record_prepare()) return 3;
    if (!image_binding("public_sigaction", sigaction, "f4aa8b6fd33433ae9a491b6f37f1224b") ||
        !image_binding("platform_sigaction", dlsym((void *)(intptr_t)-2, "__platform_sigaction"),
                       "b6f7fb4815643eafbf9a58f26682fdde")) return 3;
    uint32_t set = 0, saved_mask = 0, actual_mask = 0;
    struct xsim_signal_action prior = {0}, installed = {0}, actual = {0};
    const struct xsim_signal_action default_action = {0};
    int mask_saved = 0, registered = 0, success = 0, restored = 1, limited_restored = 1;
    int registration_exact = 0, registration_provider_match = 0, restore_function = -1, restore_action_mask = -1;
    int restore_flags = -1, restore_thread_mask = -1;
#ifdef XSIM_SIGNAL_CONTEXT_V6_VALIDATION_BIT
    printf("signal_context mode=caught_v6_private_validation_bit expected_extra_flags=0x400 full_xnu_readback_parity_claimed=0\n"); fflush(0);
#endif
#ifdef XSIM_SIGNAL_CONTEXT_REGISTRATION_ONLY
    printf("signal_context mode=registration_only signal_requested=0 predicted_installed_flags=0x440 predicted_restored_flags=0x400\n"); fflush(0);
#endif
    if (phase("emptyset", sigemptyset(&set)) || phase("addset", sigaddset(&set, 30))) return 4;
    if (phase("save_mask_block_control", sigprocmask(1, &set, &saved_mask))) return 4;
    mask_saved = 1;
    if (phase("query_blocked_mask", sigprocmask(2, 0, &actual_mask))) goto restore;
    if (!mask_readback("blocked", actual_mask, saved_mask | set)) goto restore;
    if (phase("query_prior", sigaction(30, 0, &prior))) goto restore;
    action_readback("prior_against_default", &prior, &default_action);
    /* Preserve saved values. Decline existing handlers or flags, without
     * claiming that a nonempty default disposition mask is unsupported. */
    if (prior.function || prior.flags) goto restore;
    installed.function = xsim_signal_record_handler;
    installed.mask = 0; /* No general BSD-to-Linux handler-mask fidelity claim. */
    installed.flags = 0x40; /* Darwin SA_SIGINFO. */
    if (phase("install", sigaction(30, &installed, 0))) goto restore;
    registered = 1;
    if (phase("query_installed", sigaction(30, 0, &actual))) goto restore;
    registration_exact = action_readback("installed", &actual, &installed);
    registration_provider_match = provider_action_match("installed", &actual, &installed);
#ifdef XSIM_SIGNAL_CONTEXT_REGISTRATION_ONLY
    success = registration_exact;
    goto restore; /* No unblock, signal request or handler wait in this binary. */
#else
    if (!registration_provider_match) goto restore;
    if (phase("unblock_control", sigprocmask(2, &set, 0)) ||
        phase("query_mask", sigprocmask(2, 0, &actual_mask))) goto restore;
    if (!mask_readback("active", actual_mask, saved_mask & ~set)) goto restore;
    int self = getpid();
    if (self <= 0) goto restore;
#ifdef XSIM_SIGNAL_CONTEXT_TERMINATION_CONTROL
    printf("signal_context termination_control expected_diagnostic_exit=211 natural_signal_status_claimed=0 normal_cleanup_on_signal=0\n"); fflush(0);
#endif
    printf("signal_context request_before self_pid=%d signal=30\n", self); fflush(0);
    if (phase("request_return", kill(self, 30))) goto restore;
    for (unsigned i = 0; i < 200 && !atomic_load_explicit(&xsim_signal_done, memory_order_acquire); ++i) usleep(10000);
    if (atomic_load_explicit(&xsim_signal_done, memory_order_acquire)) {
        int seen = atomic_load_explicit(&xsim_signal_seen, memory_order_relaxed);
        printf("signal_context observed count=%d signal=%d info_signal=%d linux_code=%d rip_valid=%d delivered_rip=0x%llx written=%d expected=%u\n",
               seen, xsim_signal_number, xsim_signal_info_number, xsim_signal_code,
               xsim_signal_rip_valid, (unsigned long long)xsim_signal_rip, xsim_signal_written, xsim_signal_length); fflush(0);
        success = seen == 1 && xsim_signal_number == 30 && xsim_signal_info_number == 30 &&
            xsim_signal_rip_valid && xsim_signal_rip && xsim_signal_written == (int)xsim_signal_length;
    }
#ifdef XSIM_SIGNAL_CONTEXT_TERMINATION_CONTROL
    /* The expected result is actual observer wait211. Reaching this point is
     * failed termination instrumentation, even if a record was published. */
    printf("signal_context termination_control unexpected_survival=1\n"); fflush(0);
    success = 0;
#endif
#endif
restore:
    if (mask_saved && phase("block_before_restore", sigprocmask(1, &set, 0))) restored = limited_restored = 0;
    if (registered) {
        if (phase("query_before_restore", sigaction(30, 0, &actual))) restored = limited_restored = 0;
        else {
            action_readback("before_restore", &actual, &installed);
            if (actual.function != installed.function) restored = limited_restored = 0;
            else if (phase("restore_action", sigaction(30, &prior, 0))) restored = limited_restored = 0;
            else if (phase("verify_action", sigaction(30, 0, &actual))) restored = limited_restored = 0;
            else {
                restore_function = actual.function == prior.function;
                restore_action_mask = actual.mask == prior.mask;
                restore_flags = actual.flags == prior.flags;
                if (!action_readback("restored", &actual, &prior)) restored = 0;
                if (!provider_action_match("restored", &actual, &prior)) limited_restored = 0;
            }
        }
    }
    if (mask_saved) {
        if (phase("restore_mask", sigprocmask(3, &saved_mask, 0))) restored = limited_restored = 0;
        else if (phase("verify_mask", sigprocmask(2, 0, &actual_mask))) restored = limited_restored = 0;
        else {
            restore_thread_mask = mask_readback("restored", actual_mask, saved_mask);
            if (!restore_thread_mask) restored = limited_restored = 0;
        }
    }
    printf("signal_context complete success=%d registration_exact=%d registration_provider_match=%d restore_function=%d restore_action_mask=%d restore_flags=%d restore_thread_mask=%d restored_exact=%d restored_provider_criterion=%d normal_return=%d linux_code_origin=1 original_fault_pc_claimed=0\n",
           success, registration_exact, registration_provider_match, restore_function, restore_action_mask,
           restore_flags, restore_thread_mask, restored, limited_restored, success && limited_restored); fflush(0);
    return success && limited_restored ? 0 : 7;
}
#endif
