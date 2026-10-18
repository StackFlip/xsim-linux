/* Self-contained platform-7 verification of the display host bridge for a
 * backboardd-ready domain. One process checks, in order: software-renderer
 * selection, SimFramebufferServer lookup plus one original CALayer/IOSurface
 * presentation (IOSurface.Remote sim-to-host XPC allocation included), and
 * Indigo registration plus original HID callbacks for injected events.
 *
 * Standalone (--parent-host-domain): the task bootstrap right is the actual
 * per-user host context. Child domain (default): the parent host right is the
 * original child's forwarded "com.apple.CoreSimulator.host.bootstrap_port".
 * This is a component probe. It is not backboardd, SpringBoard or an app. */
#include "apple_image.h"
#include "bootstrap_legacy.h"
#include "iosurface_export.h"
#include "protocol.h"

extern void *dlopen(const char *, int), *dlsym(void *, const char *);
extern const char *dlerror(void);
extern char *getenv(const char *);
extern int printf(const char *, ...), fflush(void *), getpid(void), usleep(unsigned);
extern unsigned getuid(void), geteuid(void);
extern uint32_t mach_task_self_;
extern int task_get_special_port(uint32_t, int, uint32_t *), mach_port_deallocate(uint32_t, uint32_t);
extern int mach_port_mod_refs(uint32_t, uint32_t, int, int);
extern int bootstrap_look_up(uint32_t, const char *, uint32_t *);
extern uint64_t mach_absolute_time(void), dispatch_time(uint64_t, int64_t);
extern void *objc_autoreleasePoolPush(void), *sel_registerName(const char *), *objc_msgSend(void *, void *, ...);
extern void objc_autoreleasePoolPop(void *);
extern const void *CFNumberCreate(const void *, int, const void *);
extern const void *CFDictionaryCreate(const void *, const void **, const void **, long, const void *, const void *);
extern const void *CFStringCreateWithCString(const void *, const char *, unsigned);
extern long CFArrayGetCount(const void *);
extern const void *CFArrayGetValueAtIndex(const void *, long);
extern void CFRelease(const void *), CFShow(const void *);
extern const void *CFRetain(const void *);
extern const unsigned char kCFTypeDictionaryKeyCallBacks, kCFTypeDictionaryValueCallBacks;
extern const void *kCFBooleanTrue, *kCFRunLoopDefaultMode;
extern int CFRunLoopRunInMode(const void *, double, unsigned char);
extern void *CFRunLoopGetMain(void);
extern void CFRunLoopStop(void *);
extern int pthread_main_np(void);
extern void *pthread_self(void);
extern uint32_t pthread_mach_thread_np(void *);
extern void exit(int) __attribute__((noreturn));

struct Size { double width, height; };
struct Rect { double x, y, width, height; };

#define SFB_SERVICE "com.apple.CoreSimulator.SimFramebufferServer"
#define INDIGO_SERVICE "IndigoHIDRegistrationPort"
#define PARENT_ENDPOINT "com.apple.CoreSimulator.host.bootstrap_port"

static int equal(const char *a, const char *b)
{ if (!a || !b) return 0; while (*a && *a == *b) { ++a; ++b; } return *a == *b; }

static int flag(const char *name)
{ const char *value = getenv(name); return value && value[0] == '1' && !value[1]; }

/* XSIM_RUNTIME_HOST_INIT=1 with XsimRuntimeHostInitSim.dylib inserted means the
 * constructor already configured the adapters and the SFB server port before
 * main; the probe must then neither reconfigure nor clear them. */
static int constructor_ready(void)
{
    int (*status)(void) = dlsym((void *)(intptr_t)-2, "xsim_runtime_host_status");
    return status && status() == 7;
}

static void *image(const char *path, const char *symbol, const char *uuid)
{
    void *library = dlopen(path, 2);
    void *address = library ? dlsym(library, symbol) : 0;
    int verified = address && xsim_apple_image_uuid(address, uuid);
    printf("ui_bridge image path=%s expected_uuid=%s loaded=%d verified=%d error=%s\n",
           path, uuid, library != 0, verified, library ? "none" : dlerror()); fflush(0);
    return verified ? library : 0;
}

/* Stage: software renderer. Mirrors ca_software_probe on the inserted adapter. */
static int stage_ca(void)
{
    if (!flag("XSIM_CA_SOFTWARE_RENDERER")) { printf("ui_bridge stage=ca selector_env_missing=1\n"); return 0; }
    int (*check)(const void *) = dlsym((void *)(intptr_t)-2, "xsim_ca_software_check_image");
    if (!check) { printf("ui_bridge stage=ca adapter_missing=1\n"); return 0; }
    void *library = dlopen("/System/Library/Frameworks/QuartzCore.framework/QuartzCore", 1);
    void *layerClass = library ? dlsym(library, "OBJC_CLASS_$_CALayer") : 0;
    struct xsim_dl_info info = {0};
    if (!layerClass || !dladdr(layerClass, &info) || check(info.base) ||
        !xsim_apple_image_uuid(layerClass, "cfc8fddc7c8a337e85119c201e360279")) {
        printf("ui_bridge stage=ca unsupported_quartzcore=1\n"); return 0;
    }
    /* Checked private CAMetalContextCreate; the adapter declines at 0x2ed2a7. */
    void *(*create)(void) = (void *)((unsigned char *)info.base + 0x2ed293);
    void *device = create();
    printf("ui_bridge stage=ca quartzcore=%s metal_context_null=%d software_renderer_selected=%d\n",
           info.path, device == 0, device == 0); fflush(0);
    return device == 0;
}

/* Stage: name lookups. Public lookups are reported, not required: in a child
 * domain they resolve only once the names are registered into launchd_sim. */
static void report_lookup(const char *route, uint32_t bootstrap, const char *name, int legacy)
{
    uint32_t port = 0;
    int result = legacy ? xsim_bootstrap_legacy_lookup(bootstrap, name, &port) : bootstrap_look_up(bootstrap, name, &port);
    printf("ui_bridge lookup route=%s name=%s result=%d port=%u\n", route, name, result, port); fflush(0);
    if (!result && port) mach_port_deallocate(mach_task_self_, port);
}

static int stage_sfb(uint32_t parent, int *iosurface_remote)
{
    *iosurface_remote = 0;
    int (*useProvider)(const char *) = dlsym((void *)(intptr_t)-2, "xsim_xpc_shmem_use_provider");
    int (*useParent)(uint32_t) = dlsym((void *)(intptr_t)-2, "xsim_iosurface_host_use_parent_port");
    void (*clearParent)(void) = dlsym((void *)(intptr_t)-2, "xsim_iosurface_host_clear_parent_port");
    const char *framework = getenv("SIMULATOR_FRAMEBUFFER_FRAMEWORK");
    printf("ui_bridge stage=sfb shmem_adapter=%d iosurface_adapter=%d host_bridge_env=%d framework=%s\n",
           useProvider != 0, useParent != 0 && clearParent != 0, flag("XSIM_IOSURFACE_HOST_BRIDGE"),
           framework ? framework : "unset"); fflush(0);
    if (!useProvider || !useParent || !clearParent || !flag("XSIM_IOSURFACE_HOST_BRIDGE") || !framework) return 0;
    int preconfigured = constructor_ready();
    if (!preconfigured && useProvider("/usr/lib/system/libxpc.dylib")) { printf("ui_bridge stage=sfb xpc_provider_rejected=1\n"); return 0; }
    if (preconfigured) { useParent = 0; clearParent = 0; }
    printf("ui_bridge stage=sfb constructor_preconfigured=%d\n", preconfigured); fflush(0);
    void *io = image("/System/Library/Frameworks/IOSurface.framework/IOSurface", "IOSurfaceClientCreate_Emulated", "de6d901187273941ae180012fc708e0f");
    void *sfb = image(framework, "SFBConnectionCreate", "2558e10ed0373bedabcdf81a7285e6c9");
    void *ca = image("/System/Library/Frameworks/QuartzCore.framework/QuartzCore", "OBJC_CLASS_$_CALayer", "cfc8fddc7c8a337e85119c201e360279");
    void *cg = image("/System/Library/Frameworks/CoreGraphics.framework/CoreGraphics", "CGBitmapContextCreate", "da0e11a09ab03e0c9f9ae6170ff121fc");
    if (!io || !sfb || !ca || !cg) return 0;
    if (useParent && useParent(parent)) { printf("ui_bridge stage=sfb parent_right_rejected=1\n"); return 0; }
    uint32_t server = 0;
    int result = xsim_bootstrap_legacy_lookup(parent, SFB_SERVICE, &server);
    printf("ui_bridge lookup route=parent-legacy name=%s result=%d port=%u\n", SFB_SERVICE, result, server); fflush(0);
    if (result || !server) { if (clearParent) clearParent(); return 0; }
    void (*setServer)(uint32_t) = dlsym(sfb, "_SFBSetServerPort");
    uint32_t (*getServer)(void) = dlsym(sfb, "_SFBGetServerPort");
    if (!setServer || !getServer) { if (clearParent) clearParent(); return 0; }
    if (!preconfigured) setServer(server); /* The original setter copies the actual send right. */
    uint32_t retained = getServer();
    mach_port_deallocate(mach_task_self_, server);
    printf("ui_bridge stage=sfb preseeded_server_port=%u original_retains=%d preseeded_by=%s\n", retained, retained != 0,
           preconfigured ? "constructor" : "probe"); fflush(0);
    if (!retained) { if (clearParent) clearParent(); return 0; }
    const void *(*createConnection)(const void *, const void *) = dlsym(sfb, "SFBConnectionCreate");
    unsigned char (*connect)(const void *, const void **) = dlsym(sfb, "SFBConnectionConnect");
    const void *(*displays)(const void *, const void **) = dlsym(sfb, "SFBConnectionCopyDisplays");
    const void *(*createSwapchain)(const void *, unsigned, struct Size, const void *, const void **) = dlsym(sfb, "SFBDisplayCreateSwapchain");
    unsigned char (*begin)(const void *, uint64_t) = dlsym(sfb, "SFBSwapchainSwapBegin");
    unsigned char (*add)(const void *, xsim_iosurface_ref, struct Rect, struct Rect, uint64_t, uint64_t, const void **) = dlsym(sfb, "SFBSwapchainSwapAddSurface");
    unsigned char (*submit)(const void *, const void **) = dlsym(sfb, "SFBSwapchainSwapSubmit");
    unsigned char (*fence)(const void *, xsim_iosurface_ref, uint64_t) = dlsym(sfb, "SFBSwapchainAcquireSurfaceFence");
    xsim_iosurface_ref (*createSurface)(const void *) = dlsym(io, "IOSurfaceCreate");
    struct xsim_iosurface_api api = {dlsym(io, "IOSurfaceLock"), dlsym(io, "IOSurfaceUnlock"),
        dlsym(io, "IOSurfaceGetWidth"), dlsym(io, "IOSurfaceGetHeight"), dlsym(io, "IOSurfaceGetBytesPerRow"),
        dlsym(io, "IOSurfaceGetPixelFormat"), dlsym(io, "IOSurfaceGetBaseAddress")};
    void *(*colorSpace)(const void *) = dlsym(cg, "CGColorSpaceCreateWithName");
    const void **spaceName = dlsym(cg, "kCGColorSpaceSRGB");
    void *(*createColor)(const void *, const double *) = dlsym(cg, "CGColorCreate");
    void *(*bitmap)(void *, size_t, size_t, size_t, size_t, const void *, uint32_t) = dlsym(cg, "CGBitmapContextCreate");
    void (*releaseColor)(void *) = dlsym(cg, "CGColorRelease");
    void (*releaseSpace)(void *) = dlsym(cg, "CGColorSpaceRelease");
    void (*releaseContext)(void *) = dlsym(cg, "CGContextRelease");
    if (!createConnection || !connect || !displays || !createSwapchain || !begin || !add || !submit || !fence ||
        !createSurface || !api.lock || !api.unlock || !api.width || !api.height || !api.stride || !api.format ||
        !api.pixels || !colorSpace || !spaceName || !*spaceName || !createColor || !bitmap || !releaseColor || !releaseSpace || !releaseContext) {
        printf("ui_bridge stage=sfb original_symbols_missing=1\n"); if (clearParent) clearParent(); return 0;
    }
    const void *name = CFStringCreateWithCString(0, "XsimUIBridgeProbe", 0x08000100), *error = 0;
    const void *connection = createConnection(0, name); CFRelease(name);
    int connected = connection && connect(connection, &error);
    printf("ui_bridge stage=sfb connection=%d connected=%d\n", connection != 0, connected); fflush(0);
    if (!connected) { if (error) CFShow(error); if (clearParent) clearParent(); return 0; }
    const void *array = displays(connection, &error);
    long count = array ? CFArrayGetCount(array) : -1;
    printf("ui_bridge stage=sfb displays=%ld\n", count); fflush(0);
    if (count != 1) { if (error) CFShow(error); if (clearParent) clearParent(); return 0; }
    const void *fenceKey = CFStringCreateWithCString(0, "UseFences", 0x08000100);
    const void *options = CFDictionaryCreate(0, &fenceKey, &kCFBooleanTrue, 1, &kCFTypeDictionaryKeyCallBacks, &kCFTypeDictionaryValueCallBacks);
    const void *swapchain = createSwapchain(CFArrayGetValueAtIndex(array, 0), 0, (struct Size){16, 16}, options, &error);
    CFRelease(options); CFRelease(fenceKey);
    printf("ui_bridge stage=sfb swapchain=%d use_fences=1\n", swapchain != 0); fflush(0);
    if (!swapchain) { if (error) CFShow(error); if (clearParent) clearParent(); return 0; }
    const char *names[] = {"kIOSurfaceWidth", "kIOSurfaceHeight", "kIOSurfaceBytesPerRow", "kIOSurfaceBytesPerElement", "kIOSurfacePixelFormat", "kIOSurfaceAllocSize"};
    int32_t numbers[] = {16, 16, 64, 4, XSIM_FRAME_BGRA, 1024};
    const void *keys[6], *values[6];
    for (unsigned i = 0; i < 6; ++i) {
        const void **key = dlsym(io, names[i]); if (!key) { if (clearParent) clearParent(); return 0; }
        keys[i] = *key; values[i] = CFNumberCreate(0, 3, &numbers[i]);
    }
    const void *properties = CFDictionaryCreate(0, keys, values, 6, &kCFTypeDictionaryKeyCallBacks, &kCFTypeDictionaryValueCallBacks);
    /* Original IOSurfaceCreate reaches com.apple.IOSurface.Remote over the
     * adapter-routed sim-to-host XPC connection. */
    xsim_iosurface_ref surface = createSurface(properties); CFRelease(properties);
    for (unsigned i = 0; i < 6; ++i) CFRelease(values[i]);
    uint32_t seed = 0;
    int mapped = surface && !api.lock(surface, 0, &seed) && api.width(surface) == 16 && api.height(surface) == 16 &&
        api.stride(surface) == 64 && api.format(surface) == XSIM_FRAME_BGRA && api.pixels(surface);
    printf("ui_bridge stage=iosurface remote_allocation=%d surface=%d width=%lu height=%lu stride=%lu format=0x%x seed=%u\n",
           mapped, surface != 0, surface ? (unsigned long)api.width(surface) : 0ul, surface ? (unsigned long)api.height(surface) : 0ul,
           surface ? (unsigned long)api.stride(surface) : 0ul, surface ? api.format(surface) : 0u, seed); fflush(0);
    if (!mapped) { if (clearParent) clearParent(); return 0; }
    *iosurface_remote = 1;
    void *space = colorSpace(*spaceName);
    void *context = space ? bitmap(api.pixels(surface), 16, 16, 8, 64, space, 0x2002) : 0;
    double redValues[] = {1, 0, 0, 1}, blueValues[] = {0, 0, 1, 1};
    void *red = createColor(space, redValues), *blue = createColor(space, blueValues);
    if (!space || !context || !red || !blue) { if (clearParent) clearParent(); return 0; }
    void *layerClass = dlsym(ca, "OBJC_CLASS_$_CALayer");
    void *root = objc_msgSend(layerClass, sel_registerName("layer"));
    void *child = objc_msgSend(layerClass, sel_registerName("layer"));
    void (*setRect)(void *, void *, struct Rect) = (void *)objc_msgSend;
    setRect(root, sel_registerName("setFrame:"), (struct Rect){0, 0, 16, 16});
    setRect(child, sel_registerName("setFrame:"), (struct Rect){4, 4, 8, 8});
    objc_msgSend(root, sel_registerName("setBackgroundColor:"), red);
    objc_msgSend(child, sel_registerName("setBackgroundColor:"), blue);
    objc_msgSend(root, sel_registerName("addSublayer:"), child);
    objc_msgSend(root, sel_registerName("renderInContext:"), context);
    releaseContext(context); releaseColor(red); releaseColor(blue); releaseSpace(space);
    const unsigned char *pixels = api.pixels(surface);
    unsigned mismatches = 0;
    for (unsigned y = 0; y < 16; ++y) for (unsigned x = 0; x < 16; ++x) {
        const unsigned char *pixel = pixels + y * 64 + x * 4;
        int center = x >= 4 && x < 12 && y >= 4 && y < 12;
        if (pixel[0] != (center ? 255 : 0) || pixel[1] || pixel[2] != (center ? 0 : 255) || pixel[3] != 255) ++mismatches;
    }
    int unlocked = !api.unlock(surface, 0, &seed);
    printf("ui_bridge stage=sfb calayer_pixels=256 mismatches=%u unlocked=%d seed=%u\n", mismatches, unlocked, seed); fflush(0);
    if (!unlocked || mismatches) { if (clearParent) clearParent(); return 0; }
    struct Rect full = {0, 0, 16, 16};
    int presented = begin(swapchain, mach_absolute_time()) && add(swapchain, surface, full, full, 0, 0, &error) && submit(swapchain, &error);
    printf("ui_bridge stage=sfb presented=%d\n", presented); fflush(0);
    if (!presented) { if (error) CFShow(error); if (clearParent) clearParent(); return 0; }
    int fenced = fence(swapchain, surface, dispatch_time(0, 2000000000));
    printf("ui_bridge stage=sfb reuse_fence=%d\n", fenced); fflush(0);
    if (!fenced) { if (clearParent) clearParent(); return 0; }
    CFRelease(surface); CFRelease(swapchain); CFRelease(array); CFRelease(connection);
    if (!preconfigured) { setServer(0); clearParent(); }
    printf("ui_bridge stage=sfb cleanup=normal\n"); fflush(0);
    return 1;
}

/* Stage: Indigo registration and original HID callbacks. */
static unsigned (*event_type)(const void *);
static long (*event_integer)(const void *, uint32_t);
static double (*event_float)(const void *, uint32_t);
static _Atomic unsigned observed, stop_requested;
static unsigned required_callbacks = 7;
static void *main_runloop;

static uint32_t observe_event(void *target, void *refcon, void *sender, void *event)
{
    (void)refcon; (void)sender;
    if (target != &observed || !event) return 0;
    unsigned type = event_type(event), bit = 0;
    if (type == 3 && event_integer(event, 0x30000) == 7 && event_integer(event, 0x30001) == 4) {
        long down = event_integer(event, 0x30002); bit = down ? 1 : 2;
        printf("ui_bridge hid callback=keyboard page=7 usage=4 down=%ld thread_port=%u main=%d\n",
               down, pthread_mach_thread_np(pthread_self()), pthread_main_np());
    } else if (type == 11) {
        long range = event_integer(event, 0xb0008), touch = event_integer(event, 0xb0009);
        bit = touch ? 4 : (required_callbacks == 15 && !range ? 8 : 0);
        printf("ui_bridge hid callback=digitizer x=%f y=%f range=%ld touch=%ld thread_port=%u main=%d\n",
               event_float(event, 0xb0000), event_float(event, 0xb0001), range,
               touch, pthread_mach_thread_np(pthread_self()), pthread_main_np());
    }
    if (bit) {
        unsigned mask = __c11_atomic_fetch_or(&observed, bit, __ATOMIC_ACQ_REL) | bit;
        fflush(0);
        /* Public stop control: the measured v6 behavior is that the timed
         * main RunInMode does not return on its own after callbacks. */
        if (mask == required_callbacks && !__c11_atomic_exchange(&stop_requested, 1, __ATOMIC_ACQ_REL)) {
            printf("ui_bridge hid public_stop mask=%u\n", mask); fflush(0);
            CFRunLoopStop(main_runloop);
        }
    }
    return 0;
}

static int stage_hid(uint32_t parent, int *close_attempted)
{
    *close_attempted = 0;
    required_callbacks = flag("XSIM_UI_BRIDGE_REQUIRE_POINTER_UP") ? 15 : 7;
    printf("ui_bridge stage=hid required_callbacks_mask=%u pointer_up_required=%d\n",
           required_callbacks, required_callbacks == 15); fflush(0);
    const char *manager = getenv("SIMULATOR_HID_SYSTEM_MANAGER");
    int (*use_parent)(uint32_t) = dlsym((void *)(intptr_t)-2, "xsim_hid_host_use_parent_port");
    void (*clear_parent)(void) = dlsym((void *)(intptr_t)-2, "xsim_hid_host_clear_parent_port");
    printf("ui_bridge stage=hid adapter=%d manager=%s main_thread=%d\n", use_parent != 0 && clear_parent != 0,
           manager ? manager : "unset", pthread_main_np()); fflush(0);
    if (!use_parent || !clear_parent || !manager || !pthread_main_np()) return 0;
    int preconfigured = constructor_ready();
    if (preconfigured) { use_parent = 0; clear_parent = 0; }
    void *client = image("/System/Library/PrivateFrameworks/SimulatorClient.framework/SimulatorClient", "IndigoHIDSystemSpawnLoopback", "1a696fea8dad3a52bab993d2c1b75c0f");
    void *io = image("/System/Library/Frameworks/IOKit.framework/IOKit", "IOHIDEventSystemCreate", "1bf481cdb4ff359bbeeee9ec17c6ef3c");
    if (!client || !io) return 0;
    unsigned char (*spawn)(void *) = dlsym(client, "IndigoHIDSystemSpawnLoopback");
    void *(*create)(const void *) = dlsym(io, "IOHIDEventSystemCreate");
    unsigned char (*open_system)(void *, void *, void *, void *, uint32_t) = dlsym(io, "IOHIDEventSystemOpen");
    void (*set_callback)(void *, void *, void *, void *) = dlsym(io, "IOHIDEventSystemSetCallback");
    void (*close_system)(void *, uint32_t) = dlsym(io, "IOHIDEventSystemClose");
    event_type = dlsym(io, "IOHIDEventGetType");
    event_integer = dlsym(io, "IOHIDEventGetIntegerValue");
    event_float = dlsym(io, "IOHIDEventGetFloatValue");
    if (!spawn || !create || !open_system || !set_callback || !close_system || !event_type || !event_integer || !event_float) return 0;
    if (use_parent && use_parent(parent)) { printf("ui_bridge stage=hid parent_right_rejected=1\n"); return 0; }
    main_runloop = (void *)CFRetain(CFRunLoopGetMain());
    void *system = create(0);
    printf("ui_bridge stage=hid event_system=%d\n", system != 0); fflush(0);
    if (!system) { if (clear_parent) clear_parent(); return 0; }
    unsigned char opened = open_system(system, 0, 0, 0, 0);
    printf("ui_bridge stage=hid opened=%u\n", opened); fflush(0);
    if (!opened) { CFRelease(system); if (clear_parent) clear_parent(); return 0; }
    set_callback(system, observe_event, &observed, 0);
    /* Original SimulatorClient loads the SimulatorHID bundle, whose checked
     * registration lookup the adapter forwards to the parent host context. */
    unsigned char spawned = spawn(system);
    printf("ui_bridge stage=hid spawned=%u indigo_registration=%u\n", spawned, spawned); fflush(0);
    unsigned iterations = 0;
    if (spawned) for (; iterations < 400 && __c11_atomic_load(&observed, __ATOMIC_ACQUIRE) != required_callbacks; ++iterations) {
        int result = CFRunLoopRunInMode(kCFRunLoopDefaultMode, 0.05, 1);
        printf("ui_bridge hid runloop iteration=%u result=%d mask=%u\n", iterations, result,
               __c11_atomic_load(&observed, __ATOMIC_ACQUIRE)); fflush(0);
        if (__c11_atomic_load(&observed, __ATOMIC_ACQUIRE) != required_callbacks) usleep(50000);
    }
    unsigned mask = __c11_atomic_load(&observed, __ATOMIC_ACQUIRE);
    set_callback(system, 0, 0, 0);
    printf("ui_bridge stage=hid callbacks_mask=%u callback_removed=1 iterations=%u\n", mask, iterations); fflush(0);
    if (flag("XSIM_UI_BRIDGE_HID_CLOSE")) {
        /* Opt-in only: IOHIDEventSystemClose is the measured close fault. */
        *close_attempted = 1;
        printf("ui_bridge stage=hid close=before\n"); fflush(0);
        close_system(system, 0);
        printf("ui_bridge stage=hid close=after\n"); fflush(0);
        CFRelease(system);
    } else {
        printf("ui_bridge stage=hid close=skipped policy=process-lifetime reason=measured-close-fault\n"); fflush(0);
    }
    if (clear_parent) clear_parent();
    CFRelease(main_runloop);
    return spawned && mask == required_callbacks;
}

int main(int argc, char **argv)
{
    int standalone = 0, want_ca = 1, want_sfb = 1, want_hid = 1;
    for (int i = 1; i < argc; ++i) {
        if (equal(argv[i], "--parent-host-domain")) standalone = 1;
        else if (equal(argv[i], "--skip-ca")) want_ca = 0;
        else if (equal(argv[i], "--skip-sfb")) want_sfb = 0;
        else if (equal(argv[i], "--skip-hid")) want_hid = 0;
        else { printf("Usage: ui-bridge-probe-sim [--parent-host-domain] [--skip-ca] [--skip-sfb] [--skip-hid]\n"); return 2; }
    }
    printf("ui_bridge entered pid=%d uid=%u euid=%u namespace=%s backboardd=0 springboard=0 application_input=0\n",
           getpid(), getuid(), geteuid(), standalone ? "standalone-parent-host" : "child-forwarded-parent"); fflush(0);
    void *pool = objc_autoreleasePoolPush();
    uint32_t bootstrap = 0, parent = 0;
    if (task_get_special_port(mach_task_self_, 4, &bootstrap) || !bootstrap) { printf("ui_bridge bootstrap_port=0\n"); return 3; }
    int result = 0;
    if (standalone) { parent = bootstrap; result = mach_port_mod_refs(mach_task_self_, parent, 0, 1); }
    else result = bootstrap_look_up(bootstrap, PARENT_ENDPOINT, &parent);
    printf("ui_bridge parent_right bootstrap=%u parent=%u result=%d route=%s constructor_ready=%d\n", bootstrap, parent, result,
           standalone ? "task-bootstrap" : PARENT_ENDPOINT, constructor_ready()); fflush(0);
    if (result || !parent) { mach_port_deallocate(mach_task_self_, bootstrap); return 4; }
    report_lookup("public-task-bootstrap", bootstrap, SFB_SERVICE, 0);
    report_lookup("public-task-bootstrap", bootstrap, INDIGO_SERVICE, 0);
    report_lookup("parent-legacy", parent, INDIGO_SERVICE, 1);
    int ca = want_ca ? stage_ca() : -1, sfb = -1, iosurface = -1, hid = -1, close_attempted = 0;
    if (want_sfb) { sfb = stage_sfb(parent, &iosurface); }
    if (want_hid) hid = stage_hid(parent, &close_attempted);
    mach_port_deallocate(mach_task_self_, parent);
    mach_port_deallocate(mach_task_self_, bootstrap);
    objc_autoreleasePoolPop(pool);
    int passed = ca != 0 && sfb != 0 && iosurface != 0 && hid != 0;
    printf("ui_bridge result software_renderer=%d sfb_presentation=%d iosurface_remote=%d indigo_hid=%d hid_close_attempted=%d passed=%d simulator_boot=0 springboard_frame=0\n",
           ca, sfb, iosurface, hid, close_attempted, passed); fflush(0);
    /* Explicit process end: with HID close skipped, the original event-system
     * threads remain until exit. */
    exit(passed ? 0 : 5);
}
