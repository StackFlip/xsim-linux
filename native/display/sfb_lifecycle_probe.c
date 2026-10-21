/* One original platform7 SFB client lifetime against the real host listener:
 * check in, copy the display, create a swapchain, then either release every
 * object (swapchain destroy, connection teardown) or exit while still holding
 * them, as a terminated backboardd does. Component probe, not SpringBoard. */
#include "apple_image.h"
#include "bootstrap_legacy.h"

extern void *dlopen(const char *, int), *dlsym(void *, const char *);
extern int printf(const char *, ...), fflush(void *), strcmp(const char *, const char *);
extern int getpid(void), usleep(unsigned);
extern char *getenv(const char *);
extern long strtol(const char *, char **, int);
extern void _exit(int) __attribute__((noreturn));
extern uint32_t mach_task_self_;
extern int task_get_special_port(uint32_t, int, uint32_t *), mach_port_deallocate(uint32_t, uint32_t);
extern const void *CFStringCreateWithCString(const void *, const char *, unsigned);
extern unsigned char CFStringGetCString(const void *, char *, long, unsigned);
extern const void *CFCopyDescription(const void *);
extern long CFArrayGetCount(const void *);
extern const void *CFArrayGetValueAtIndex(const void *, long);
extern void CFRelease(const void *);
struct Size { double width, height; };

static void print_object(const char *label, const void *object)
{
    char text[512] = "none";
    const void *description = object ? CFCopyDescription(object) : 0;
    if (description) {
        if (!CFStringGetCString(description, text, sizeof(text), 0x08000100)) text[0] = 0;
        CFRelease(description);
    }
    printf("sfb_lifecycle pid=%d %s=%s\n", getpid(), label, text); fflush(0);
}

int main(int argc, char **argv)
{
    if (argc != 4 || (strcmp(argv[3], "release") && strcmp(argv[3], "abandon"))) {
        printf("Usage: sfb-lifecycle-probe-sim <platform7-SFB> <label> release|abandon\n");
        return 2;
    }
    printf("sfb_lifecycle pid=%d label=%s end=%s original_library_component=1 simulator_acceptance=0\n",
           getpid(), argv[2], argv[3]); fflush(0);
    void *sfb = dlopen(argv[1], 2);
    if (!sfb || !xsim_apple_image_uuid(dlsym(sfb, "SFBConnectionCreate"), "2558e10ed0373bedabcdf81a7285e6c9")) return 3;
    void (*set_server)(uint32_t) = dlsym(sfb, "_SFBSetServerPort");
    const void *(*create)(const void *, const void *) = dlsym(sfb, "SFBConnectionCreate");
    unsigned char (*connect)(const void *, const void **) = dlsym(sfb, "SFBConnectionConnect");
    const void *(*copy_displays)(const void *, const void **) = dlsym(sfb, "SFBConnectionCopyDisplays");
    const void *(*display_name)(const void *) = dlsym(sfb, "SFBDisplayGetName");
    uint32_t (*display_id)(const void *) = dlsym(sfb, "SFBDisplayGetID");
    const void *(*create_swapchain)(const void *, unsigned, struct Size, const void *, const void **) =
        dlsym(sfb, "SFBDisplayCreateSwapchain");
    uint32_t (*swapchain_id)(const void *) = dlsym(sfb, "SFBSwapchainGetID");
    if (!set_server || !create || !connect || !copy_displays || !display_name || !display_id ||
        !create_swapchain || !swapchain_id) return 4;
    uint32_t bootstrap = 0, port = 0;
    if (task_get_special_port(mach_task_self_, 4, &bootstrap) || !bootstrap) return 5;
    int lookup = xsim_bootstrap_legacy_lookup(bootstrap, "com.apple.CoreSimulator.SimFramebufferServer", &port);
    mach_port_deallocate(mach_task_self_, bootstrap);
    printf("sfb_lifecycle pid=%d host_sfb_lookup=%d port=%u\n", getpid(), lookup, port); fflush(0);
    if (lookup || !port) return 5;
    set_server(port); /* The original setter copies the send right. */
    mach_port_deallocate(mach_task_self_, port);
    const void *name = CFStringCreateWithCString(0, argv[2], 0x08000100), *error = 0;
    const void *connection = create(0, name);
    CFRelease(name);
    /* An owned probe-only window for a qualified signal observer to attach.
     * It changes no Apple function or data and is bounded to 30 seconds. */
    const char *holdText = getenv("XSIM_SFB_LIFECYCLE_CONNECT_HOLD_MS");
    if (holdText) {
        char *end = 0;
        long hold = strtol(holdText, &end, 10);
        if (!end || *end || hold < 0 || hold > 30000) return 2;
        printf("sfb_lifecycle pid=%d observer_hold_ms=%ld\n", getpid(), hold); fflush(0);
        usleep((unsigned)hold * 1000);
    }
    unsigned char connected = connection && connect(connection, &error);
    printf("sfb_lifecycle pid=%d connect=%u\n", getpid(), connected); fflush(0);
    if (!connected) {
        print_object("connect_error", error);
        /* Stay alive so the original library's own server-death handling,
         * if any, runs in this process and its outcome is recorded. */
        for (unsigned i = 0; i < 100; ++i) usleep(100000);
        printf("sfb_lifecycle pid=%d alive_after_connect_failure=1\n", getpid()); fflush(0);
        return 6;
    }
    const void *displays = copy_displays(connection, &error);
    long count = displays ? CFArrayGetCount(displays) : 0;
    printf("sfb_lifecycle pid=%d displays=%ld\n", getpid(), count); fflush(0);
    if (count != 1) { print_object("displays_error", error); return 7; }
    const void *display = CFArrayGetValueAtIndex(displays, 0);
    char text[128] = "";
    if (!display_name(display) || !CFStringGetCString(display_name(display), text, sizeof(text), 0x08000100)) return 7;
    printf("sfb_lifecycle pid=%d display_id=%u display_name=%s\n", getpid(), display_id(display), text); fflush(0);
    const void *swapchain = create_swapchain(display, 0, (struct Size){16, 16}, 0, &error);
    printf("sfb_lifecycle pid=%d swapchain=%u swapchain_id=%u\n", getpid(), swapchain != 0,
           swapchain ? swapchain_id(swapchain) : 0); fflush(0);
    if (!swapchain) { print_object("swapchain_error", error); return 8; }
    if (!strcmp(argv[3], "abandon")) {
        printf("sfb_lifecycle pid=%d end=abandon holding_connection=1 holding_swapchain=1\n", getpid()); fflush(0);
        _exit(0);
    }
    CFRelease(swapchain);
    CFRelease(displays);
    CFRelease(connection);
    set_server(0);
    printf("sfb_lifecycle pid=%d end=release\n", getpid()); fflush(0);
    return 0;
}
