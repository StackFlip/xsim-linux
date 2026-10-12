/* Real Apple CALayer rendering into its original IOSurface, presented by the
 * original platform7 SFB client. This is a component check, not SpringBoard. */
#include "apple_image.h"
#include "bootstrap_legacy.h"
#include "iosurface_export.h"
#include "protocol.h"

extern void *dlopen(const char *, int), *dlsym(void *, const char *);
extern const char *dlerror(void);
extern int printf(const char *, ...), fflush(void *);
extern uint32_t mach_task_self_;
extern int task_get_special_port(uint32_t, int, uint32_t *), mach_port_deallocate(uint32_t, uint32_t);
extern uint64_t mach_absolute_time(void), dispatch_time(uint64_t, int64_t);
extern void *objc_autoreleasePoolPush(void), *sel_registerName(const char *), *objc_msgSend(void *, void *, ...);
extern void objc_autoreleasePoolPop(void *);
extern const void *CFNumberCreate(const void *, int, const void *);
extern const void *CFDictionaryCreate(const void *, const void **, const void **, long, const void *, const void *);
extern const void *CFStringCreateWithCString(const void *, const char *, unsigned);
extern long CFArrayGetCount(const void *);
extern const void *CFArrayGetValueAtIndex(const void *, long);
extern void CFRelease(const void *), CFShow(const void *);
extern const unsigned char kCFTypeDictionaryKeyCallBacks, kCFTypeDictionaryValueCallBacks;
extern const void *kCFBooleanTrue;
struct Size { double width, height; };
struct Rect { double x, y, width, height; };

static void *image(const char *path, const char *symbol, const char *uuid)
{
    void *library = dlopen(path, 2);
    if (!library || !xsim_apple_image_uuid(dlsym(library, symbol), uuid)) {
        printf("Original image validation failed: %s (%s)\n", path, dlerror()); fflush(0); return 0;
    }
    printf("Original image verified: %s UUID=%s\n", path, uuid); fflush(0);
    return library;
}

int main(int argc, char **argv)
{
    if (argc != 6) {
        printf("Usage: runtime-sfb-probe <original-IOSurface> <platform7-SFB> <original-QuartzCore> <original-CoreGraphics> <active-XPC>\n");
        return 2;
    }
    printf("Original CALayer/SFB component probe entered main; SpringBoard verification=false\n"); fflush(0);
    int (*useProvider)(const char *) = dlsym((void *)(intptr_t)-2, "xsim_xpc_shmem_use_provider");
    if (!useProvider || useProvider(argv[5])) return 3;
    void *pool = objc_autoreleasePoolPush();
    void *io = image(argv[1], "IOSurfaceClientCreate_Emulated", "de6d901187273941ae180012fc708e0f");
    void *sfb = image(argv[2], "SFBConnectionCreate", "2558e10ed0373bedabcdf81a7285e6c9");
    void *ca = image(argv[3], "OBJC_CLASS_$_CALayer", "cfc8fddc7c8a337e85119c201e360279");
    void *cg = image(argv[4], "CGBitmapContextCreate", "da0e11a09ab03e0c9f9ae6170ff121fc");
    if (!io || !sfb || !ca || !cg) return 4;
    uint32_t bootstrap = 0, server = 0;
    int result = task_get_special_port(mach_task_self_, 4, &bootstrap);
    if (result || !bootstrap) return 5;
    int (*useParent)(uint32_t) = dlsym((void *)(intptr_t)-2, "xsim_iosurface_host_use_parent_port");
    void (*clearParent)(void) = dlsym((void *)(intptr_t)-2, "xsim_iosurface_host_clear_parent_port");
    if (useParent && useParent(bootstrap)) return 5;
    result = xsim_bootstrap_legacy_lookup(bootstrap, "com.apple.CoreSimulator.SimFramebufferServer", &server);
    mach_port_deallocate(mach_task_self_, bootstrap);
    if (result) { printf("Actual SFB service lookup failed: %d\n", result); return 5; }
    void (*setServer)(uint32_t) = dlsym(sfb, "_SFBSetServerPort");
    uint32_t (*getServer)(void) = dlsym(sfb, "_SFBGetServerPort");
    if (!setServer || !getServer) return 6;
    setServer(server); /* Original setter copies the actual send right. */
    mach_port_deallocate(mach_task_self_, server);
    if (getServer() != server) return 6;
    printf("Original SFB retains the real host service send right: %u\n", server); fflush(0);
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
        !api.pixels || !colorSpace || !spaceName || !*spaceName || !createColor || !bitmap || !releaseColor || !releaseSpace || !releaseContext) return 6;
    const void *name = CFStringCreateWithCString(0, "OriginalAppleLayerComponent", 0x08000100), *error = 0;
    const void *connection = createConnection(0, name); CFRelease(name);
    if (!connection || !connect(connection, &error)) { if (error) CFShow(error); return 7; }
    const void *array = displays(connection, &error);
    if (!array || CFArrayGetCount(array) != 1) { if (error) CFShow(error); return 7; }
    const void *fenceKey = CFStringCreateWithCString(0, "UseFences", 0x08000100);
    const void *options = CFDictionaryCreate(0, &fenceKey, &kCFBooleanTrue, 1,
        &kCFTypeDictionaryKeyCallBacks, &kCFTypeDictionaryValueCallBacks);
    const void *swapchain = createSwapchain(CFArrayGetValueAtIndex(array, 0), 0, (struct Size){16, 16}, options, &error);
    CFRelease(options); CFRelease(fenceKey);
    if (!swapchain) { if (error) CFShow(error); return 7; }
    const char *names[] = {"kIOSurfaceWidth", "kIOSurfaceHeight", "kIOSurfaceBytesPerRow", "kIOSurfaceBytesPerElement", "kIOSurfacePixelFormat", "kIOSurfaceAllocSize"};
    int32_t numbers[] = {16, 16, 64, 4, XSIM_FRAME_BGRA, 1024};
    const void *keys[6], *values[6];
    for (unsigned i = 0; i < 6; ++i) {
        const void **key = dlsym(io, names[i]); if (!key) return 6;
        keys[i] = *key; values[i] = CFNumberCreate(0, 3, &numbers[i]);
    }
    const void *properties = CFDictionaryCreate(0, keys, values, 6,
        &kCFTypeDictionaryKeyCallBacks, &kCFTypeDictionaryValueCallBacks);
    xsim_iosurface_ref surface = createSurface(properties); CFRelease(properties);
    for (unsigned i = 0; i < 6; ++i) CFRelease(values[i]);
    uint32_t seed = 0;
    if (!surface || api.lock(surface, 0, &seed) || api.width(surface) != 16 || api.height(surface) != 16 ||
        api.stride(surface) != 64 || api.format(surface) != XSIM_FRAME_BGRA || !api.pixels(surface)) return 8;
    printf("Original IOSurface allocation mapped: width=%lu height=%lu stride=%lu format=0x%x seed=%u\n",
        (unsigned long)api.width(surface), (unsigned long)api.height(surface),
        (unsigned long)api.stride(surface), api.format(surface), seed); fflush(0);
    void *space = colorSpace(*spaceName);
    void *context = space ? bitmap(api.pixels(surface), 16, 16, 8, 64, space, 0x2002) : 0;
    double redValues[] = {1, 0, 0, 1}, blueValues[] = {0, 0, 1, 1};
    void *red = createColor(space, redValues), *blue = createColor(space, blueValues);
    if (!space || !context || !red || !blue) return 8;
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
    if (api.unlock(surface, 0, &seed) || mismatches) {
        printf("Original CALayer pixel comparison failed: mismatches=%u\n", mismatches); fflush(0); return 9;
    }
    printf("Original CALayer rendered 256 pixels into original IOSurface; mismatches=0 seed=%u\n", seed); fflush(0);
    struct Rect full = {0, 0, 16, 16};
    if (!begin(swapchain, mach_absolute_time()) || !add(swapchain, surface, full, full, 0, 0, &error) || !submit(swapchain, &error)) {
        if (error) CFShow(error); return 10;
    }
    if (!fence(swapchain, surface, dispatch_time(0, 2000000000))) {
        printf("Original platform7 SFB consumer reuse fence timed out\n"); fflush(0); return 11;
    }
    printf("Original platform7 SFB presented the Apple-rendered component and received its reuse fence\n"); fflush(0);
    CFRelease(surface); CFRelease(swapchain); CFRelease(array); CFRelease(connection);
    setServer(0); /* Clear the original retained service right after teardown. */
    objc_autoreleasePoolPop(pool);
    if (clearParent) clearParent();
    printf("Original platform7 SFB/CALayer normal cleanup completed; SpringBoard verification=false\n"); fflush(0);
    return 0;
}
