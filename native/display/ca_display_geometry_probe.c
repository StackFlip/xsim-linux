/* Original-library component: create Apple's local CAWindowServer over the
 * real host SFB right, then read its original display bounds. Not backboardd. */
#include "apple_image.h"
#include "bootstrap_legacy.h"
#include "protocol.h"
extern void *dlopen(const char *, int), *dlsym(void *, const char *);
extern const char *dlerror(void);
extern int printf(const char *, ...), fflush(void *);
extern uint32_t mach_task_self_;
extern int task_get_special_port(uint32_t, int, uint32_t *), mach_port_deallocate(uint32_t, uint32_t);
extern void *objc_autoreleasePoolPush(void), *sel_registerName(const char *), *objc_msgSend(void *, void *, ...);
extern void objc_msgSend_stret(void *, void *, void *, ...);
extern const void *CFDictionaryCreate(const void *, const void **, const void **, long, const void *, const void *);
extern const void *CFStringCreateWithCString(const void *, const char *, unsigned);
extern long CFArrayGetCount(const void *);
extern const void *CFArrayGetValueAtIndex(const void *, long);
extern const unsigned char kCFTypeDictionaryKeyCallBacks, kCFTypeDictionaryValueCallBacks;
extern const void *kCFBooleanTrue;
extern void CFRelease(const void *);
struct Size { double width, height; };
struct Rect { double x, y, width, height; };

int main(int argc, char **argv)
{
    if (argc != 2 && argc != 3) return 2;
    printf("ca_geometry_probe original_library_component=1 simulator_acceptance=0\n"); fflush(0);
    int (*use_xpc)(const char *) = dlsym((void *)(intptr_t)-2, "xsim_xpc_shmem_use_provider");
    int (*use_parent)(uint32_t) = dlsym((void *)(intptr_t)-2, "xsim_iosurface_host_use_parent_port");
    if (!use_xpc || !use_parent || use_xpc("/usr/lib/system/libxpc.dylib")) return 3;
    objc_autoreleasePoolPush();
    void *sfb = dlopen(argv[1], 2);
    void *ca = dlopen("/System/Library/Frameworks/QuartzCore.framework/QuartzCore", 2);
    void *server_class = ca ? dlsym(ca, "OBJC_CLASS_$_CAWindowServer") : 0;
    if (!sfb || !server_class || !xsim_apple_image_uuid(server_class, "cfc8fddc7c8a337e85119c201e360279") ||
        !xsim_apple_image_uuid(dlsym(sfb, "SFBConnectionCreate"), "2558e10ed0373bedabcdf81a7285e6c9")) return 4;
    /* The frozen bootstrap-context-exec launcher selects the real managed
     * host context before exec. Preserve that inherited right unchanged. */
    uint32_t bootstrap = 0, port = 0;
    if (task_get_special_port(mach_task_self_, 4, &bootstrap) || !bootstrap) return 5;
    printf("ca_geometry_probe actual_inherited_host_context=%u\n", bootstrap); fflush(0);
    if (use_parent(bootstrap)) return 5;
    int result = xsim_bootstrap_legacy_lookup(bootstrap, "com.apple.CoreSimulator.SimFramebufferServer", &port);
    mach_port_deallocate(mach_task_self_, bootstrap);
    if (result) { printf("ca_geometry_probe real_sfb_lookup=%d\n", result); return 5; }
    void (*set_server)(uint32_t) = dlsym(sfb, "_SFBSetServerPort");
    if (!set_server) return 6;
    set_server(port);
    mach_port_deallocate(mach_task_self_, port);
    if (argc == 3) {
        const void *(*create)(const void *, const void *) = dlsym(sfb, "SFBConnectionCreate");
        unsigned char (*connect)(const void *, const void **) = dlsym(sfb, "SFBConnectionConnect");
        const void *(*copy_displays)(const void *, const void **) = dlsym(sfb, "SFBConnectionCopyDisplays");
        long (*mode_count)(const void *) = dlsym(sfb, "SFBDisplayGetModeCount");
        void (*current_mode)(const void *, void *) = dlsym(sfb, "SFBDisplayGetCurrentMode");
        struct Size (*device_size)(const void *) = dlsym(sfb, "SFBDisplayGetDeviceSize");
        struct Size (*canvas_size)(const void *) = dlsym(sfb, "SFBDisplayGetCurrentCanvasSize");
        if (!create || !connect || !copy_displays || !mode_count || !current_mode || !device_size || !canvas_size) return 6;
        const void *error = 0;
        const void *name = CFStringCreateWithCString(0, "OriginalSFBModeComponent", 0x08000100);
        const void *connection = create(0, name); CFRelease(name);
        if (!connection || !connect(connection, &error)) return 7;
        const void *array = copy_displays(connection, &error);
        long count = array ? CFArrayGetCount(array) : 0;
        if (count != 1) return 7;
        const void *display = CFArrayGetValueAtIndex(array, 0);
        unsigned char mode[35] = {0};
        current_mode(display, mode);
        struct Size device = device_size(display), canvas = canvas_size(display);
        printf("ca_geometry_probe original_sfb_mode count=%ld id=%u width=%u height=%u scale=%u hdr=%u format=0x%x colorspace=%u refresh_centihz=%u preferred=%u current=%u device=%.17gx%.17g canvas=%.17gx%.17g\n",
               mode_count(display), xsim_read_u32(mode), xsim_read_u32(mode + 4), xsim_read_u32(mode + 8),
               xsim_read_u32(mode + 12), xsim_read_u32(mode + 16), xsim_read_u32(mode + 20),
               xsim_read_u32(mode + 24), xsim_read_u32(mode + 28), mode[32], mode[34],
               device.width, device.height, canvas.width, canvas.height); fflush(0);
        CFRelease(array); CFRelease(connection);
        return xsim_read_u32(mode + 28) ? 0 : 20;
    }
    const void *key = CFStringCreateWithCString(0, "local", 0x08000100);
    const void *options = CFDictionaryCreate(0, &key, &kCFBooleanTrue, 1,
        &kCFTypeDictionaryKeyCallBacks, &kCFTypeDictionaryValueCallBacks);
    printf("ca_geometry_probe original_server_begin=1\n"); fflush(0);
    void *server = objc_msgSend(server_class, sel_registerName("serverWithOptions:"), options);
    CFRelease(options); CFRelease(key);
    printf("ca_geometry_probe original_server_return=%p\n", server); fflush(0);
    /* The original local option skips both discovery and registration. Call
     * the same original discovery method explicitly in this component, while
     * leaving the original bootstrap global and registration untouched. */
    unsigned char (*send_bool)(void *, void *) = (void *)objc_msgSend;
    unsigned char detected = send_bool(server, sel_registerName("_detectSimDisplays"));
    printf("ca_geometry_probe original_detect_sim_displays_return=%u\n", detected); fflush(0);
    const void *displays = objc_msgSend(server, sel_registerName("displays"));
    long count = displays ? CFArrayGetCount(displays) : 0;
    printf("ca_geometry_probe original_display_count=%ld\n", count); fflush(0);
    if (count != 1) return 7;
    void *display = (void *)CFArrayGetValueAtIndex(displays, 0);
    struct Rect bounds = {0};
    objc_msgSend_stret(&bounds, display, sel_registerName("bounds"));
    double (*get_double)(void *, void *) = (void *)objc_msgSend;
    double scale = get_double(display, sel_registerName("scale"));
    printf("ca_geometry_probe original_display=%p bounds=%.17g,%.17g,%.17g,%.17g scale=%.17g\n",
           display, bounds.x, bounds.y, bounds.width, bounds.height, scale); fflush(0);
    void (*stop)(void) = dlsym(ca, "CARenderServerShutdown");
    if (stop) stop();
    printf("ca_geometry_probe original_render_thread_shutdown=1\n"); fflush(0);
    return bounds.width > 0 && bounds.height > 0 ? 0 : 20;
}
