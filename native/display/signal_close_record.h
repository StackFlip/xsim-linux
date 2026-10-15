#ifndef XSIM_DISPLAY_SIGNAL_CLOSE_RECORD_H
#define XSIM_DISPLAY_SIGNAL_CLOSE_RECORD_H
#ifdef XSIM_HID_CLOSE_SIGNAL_RECORD
#if !defined(XSIM_HID_PUBLIC_STOP_CONTROL) || !defined(XSIM_LINUX_PROCESS_IDENTITY)
#error Close recorder requires the public-stop and actual Linux identity fixtures
#endif
#define XSIM_SIGNAL_CONTEXT_TERMINATING 1
#include "signal_context_record.h"
extern int sigaction(int, const struct xsim_signal_action *, struct xsim_signal_action *);
extern int sigprocmask(int, const uint32_t *, uint32_t *), *__error(void);
extern uint32_t _dyld_image_count(void);
extern const void *_dyld_get_image_header(uint32_t);
extern intptr_t _dyld_get_image_vmaddr_slide(uint32_t);
extern const char *_dyld_get_image_name(uint32_t);
static struct xsim_signal_action xsim_close_prior;
static uint32_t xsim_close_mask;
static int xsim_close_registered;
static int xsim_close_phase(const char *name, int result)
{
    int error = *__error();
    printf("hid_signal phase=%s result=%d errno=%d errno_valid=%d\n", name, result, error, result < 0);
    fflush(0); *__error() = error; return result;
}
/* Ordinary setup only: public dyld metadata and bounded Mach-O load commands.
 * These image addresses are never inspected from the signal handler. */
static int xsim_close_images(void)
{
    uint32_t count = _dyld_image_count();
    printf("hid_signal images count=%u maximum=512\n", count); fflush(0);
    if (!count || count > 512) return 1;
    for (uint32_t i = 0; i < count; ++i) {
        const uint32_t *header = _dyld_get_image_header(i);
        const char *name = _dyld_get_image_name(i);
        intptr_t slide = _dyld_get_image_vmaddr_slide(i);
        if (!header || !name || header[0] != 0xfeedfacf || header[1] != 0x01000007 ||
            header[4] > 256 || header[5] > 1048576) return 1;
        const unsigned char *cursor = (const void *)(header + 8), *end = cursor + header[5];
        char uuid[33] = {0}; uint64_t text_vmaddr = 0, text_size = 0;
        unsigned uuid_count = 0, text_count = 0;
        for (uint32_t j = 0; j < header[4]; ++j) {
            if ((size_t)(end - cursor) < 8) return 1;
            const uint32_t *command = (const void *)cursor;
            if (command[1] < 8 || command[1] > (size_t)(end - cursor)) return 1;
            if (command[0] == 0x1b && command[1] == 24) {
                const char *hex = "0123456789abcdef";
                for (unsigned k = 0; k < 16; ++k) {
                    uuid[k * 2] = hex[cursor[8 + k] >> 4];
                    uuid[k * 2 + 1] = hex[cursor[8 + k] & 15];
                }
                ++uuid_count;
            }
            if (command[0] == 0x19 && command[1] >= 72 &&
                cursor[8] == '_' && cursor[9] == '_' && cursor[10] == 'T' &&
                cursor[11] == 'E' && cursor[12] == 'X' && cursor[13] == 'T' && cursor[14] == 0) {
                const uint64_t *segment = (const void *)cursor;
                text_vmaddr = segment[3]; text_size = segment[4]; ++text_count;
            }
            cursor += command[1];
        }
        printf("hid_signal image index=%u header=0x%llx slide=0x%llx uuid=%s uuid_count=%u text_vmaddr=0x%llx text_size=0x%llx text_count=%u path=%s\n",
               i, (unsigned long long)(uintptr_t)header, (unsigned long long)slide,
               uuid_count == 1 ? uuid : "unavailable", uuid_count,
               (unsigned long long)text_vmaddr, (unsigned long long)text_size, text_count, name); fflush(0);
        if (uuid_count > 1 || text_count != 1) return 1;
    }
    if (_dyld_image_count() != count) return 1;
    return 0;
}
static int xsim_close_action(const char *phase, const struct xsim_signal_action *actual,
                             const struct xsim_signal_action *requested)
{
    unsigned expected = (unsigned)requested->flags | 0x400u;
    int match = actual->function == requested->function && actual->mask == requested->mask &&
        (unsigned)actual->flags == expected;
    printf("hid_signal action=%s actual_function=0x%llx expected_function=0x%llx function_equal=%d actual_mask=0x%x expected_mask=0x%x actual_flags=0x%x expected_provider_flags=0x%x raw_flags_equal=%d provider_match=%d\n",
           phase, (unsigned long long)(uintptr_t)actual->function,
           (unsigned long long)(uintptr_t)requested->function, actual->function == requested->function,
           actual->mask, requested->mask, actual->flags, expected, actual->flags == requested->flags, match); fflush(0);
    return match;
}
static int xsim_close_disarm(void)
{
    struct xsim_signal_action actual = {0}; uint32_t mask = 0; int ok = 1;
    if (!xsim_close_registered) return 0;
    if (xsim_close_phase("query_before_disarm", sigaction(11, 0, &actual)) ||
        actual.function != xsim_signal_record_handler) return 1;
    if (xsim_close_phase("restore_action", sigaction(11, &xsim_close_prior, 0))) return 1;
    xsim_close_registered = 0;
    if (xsim_close_phase("verify_restored_action", sigaction(11, 0, &actual)) ||
        !xsim_close_action("restored", &actual, &xsim_close_prior)) ok = 0;
    if (xsim_close_phase("verify_restored_mask", sigprocmask(2, 0, &mask)) || mask != xsim_close_mask) ok = 0;
    printf("hid_signal disarmed limited_restoration=%d actual_thread_mask=0x%x saved_thread_mask=0x%x natural_fatal_semantics_claimed=0\n",
           ok, mask, xsim_close_mask); fflush(0);
    return !ok;
}
static int xsim_close_arm(const void *close_function)
{
    printf("hid_signal prepare before_close=1 diagnostic_exit=211 concurrent_exit=212 normal_teardown_on_signal=0\n"); fflush(0);
    if (xsim_signal_record_prepare() ||
        !xsim_apple_image_uuid(close_function, "1bf481cdb4ff359bbeeee9ec17c6ef3c") ||
        !xsim_apple_image_uuid(sigaction, "f4aa8b6fd33433ae9a491b6f37f1224b") ||
        !xsim_apple_image_uuid(dlsym((void *)(intptr_t)-2, "__platform_sigaction"), "b6f7fb4815643eafbf9a58f26682fdde") ||
        xsim_close_images()) return 1;
    if (xsim_close_phase("query_mask", sigprocmask(2, 0, &xsim_close_mask)) ||
        xsim_close_phase("query_prior", sigaction(11, 0, &xsim_close_prior))) return 1;
    printf("hid_signal prior function=0x%llx action_mask=0x%x flags=0x%x thread_mask=0x%x\n",
           (unsigned long long)(uintptr_t)xsim_close_prior.function, xsim_close_prior.mask,
           xsim_close_prior.flags, xsim_close_mask); fflush(0);
    if (xsim_close_prior.function || xsim_close_prior.flags || (xsim_close_mask & (1u << 10))) return 1;
    struct xsim_signal_action requested = {xsim_signal_record_handler, 0, 0x40}, actual = {0};
    if (xsim_close_phase("install", sigaction(11, &requested, 0))) return 1;
    xsim_close_registered = 1;
    uint32_t actual_mask = 0;
    if (xsim_close_phase("query_installed", sigaction(11, 0, &actual)) ||
        !xsim_close_action("installed", &actual, &requested) ||
        xsim_close_phase("query_armed_mask", sigprocmask(2, 0, &actual_mask)) || actual_mask != xsim_close_mask) {
        int restore_error = xsim_close_disarm();
        printf("hid_signal refused restore_error=%d\n", restore_error); fflush(0); return 1;
    }
    printf("hid_signal armed signal=11 any_thread=1 actual_thread_mask=0x%x context_is_delivered_not_original_fault=1\n", actual_mask); fflush(0);
    return 0;
}
#endif
#endif
