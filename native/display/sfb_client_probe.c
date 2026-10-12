/* Exercise the original Apple's public SFB client, including control RPCs. */
#include "iosurface_export.h"
#include "protocol.h"
#include <stdint.h>

extern void *dlopen(const char *, int);
extern void *dlsym(void *, const char *);
extern const char *dlerror(void);
extern int printf(const char *, ...);
extern int fflush(void *);
extern long strtol(const char *, char **, int);
extern int strcmp(const char *, const char *);
extern char *getenv(const char *);
extern void *objc_autoreleasePoolPush(void);
extern void objc_autoreleasePoolPop(void *);
extern const void *kCFBooleanTrue;
extern uint64_t dispatch_time(uint64_t, int64_t);
extern const void *kIOSurfaceWidth, *kIOSurfaceHeight, *kIOSurfaceBytesPerRow;
extern const void *kIOSurfaceBytesPerElement, *kIOSurfacePixelFormat;
extern const unsigned char kCFTypeDictionaryKeyCallBacks, kCFTypeDictionaryValueCallBacks;
extern const void *CFNumberCreate(const void *, int, const void *);
extern const void *CFDictionaryCreate(const void *, const void **,
                                    const void **, long, const void *, const void *);
extern const void *CFStringCreateWithCString(const void *, const char *, unsigned);
extern long CFArrayGetCount(const void *);
extern const void *CFArrayGetValueAtIndex(const void *, long);
extern void CFRelease(const void *);
extern void CFShow(const void *);
extern void _exit(int) __attribute__((noreturn));
extern uint64_t mach_absolute_time(void);
extern xsim_iosurface_ref IOSurfaceCreate(const void *);
extern int IOSurfaceLock(xsim_iosurface_ref, uint32_t, uint32_t *);
extern int IOSurfaceUnlock(xsim_iosurface_ref, uint32_t, uint32_t *);
extern void *IOSurfaceGetBaseAddress(xsim_iosurface_ref);

struct Size { double width, height; };
struct Rect { double x, y, width, height; };

int main(int argc, char **argv)
{
    if (argc < 2 || argc > 4) { printf("Usage: sfb-client-probe <Apple-SFB-library> [frame-count] [--fences]\n"); return 2; }
    long frames = argc >= 3 ? strtol(argv[2], 0, 10) : 1;
    int fences = argc == 4 && !strcmp(argv[3], "--fences");
    if (argc == 4 && !fences) return 2;
    if (frames <= 0 || frames > 16) return 2;
    int64_t fenceTimeout = 2000000000;
    if (getenv("XSIM_SFB_FENCE_TIMEOUT_NS")) {
        fenceTimeout = strtol(getenv("XSIM_SFB_FENCE_TIMEOUT_NS"), 0, 10);
        if (fenceTimeout <= 0 || fenceTimeout > 2000000000) return 2;
    }
    void *pool = objc_autoreleasePoolPush();
    void *library = dlopen(argv[1], 2);
    if (!library) { printf("Apple SFB load failed: %s\n", dlerror()); return 3; }
    if (fences) {
        int (*prepare)(void *) = dlsym((void *)(intptr_t)-2, "xsim_sfb_prepare_fences");
        if (!prepare || prepare(library)) {
            printf("Verified Apple SFB fence compatibility ABI unavailable\n"); return 11;
        }
    }
    const void *(*create)(const void *, const void *) = dlsym(library, "SFBConnectionCreate");
    unsigned char (*connect)(const void *, const void **) = dlsym(library, "SFBConnectionConnect");
    const void *(*displays)(const void *, const void **) = dlsym(library, "SFBConnectionCopyDisplays");
    const void *(*swapchain)(const void *, unsigned, struct Size, const void *, const void **) =
        dlsym(library, "SFBDisplayCreateSwapchain");
    unsigned char (*begin)(const void *, uint64_t) = dlsym(library, "SFBSwapchainSwapBegin");
    unsigned char (*add)(const void *, xsim_iosurface_ref, struct Rect, struct Rect,
               uint64_t, uint64_t, const void **) = dlsym(library, "SFBSwapchainSwapAddSurface");
    unsigned char (*submit)(const void *, const void **) = dlsym(library, "SFBSwapchainSwapSubmit");
    unsigned char (*acquireFence)(const void *, xsim_iosurface_ref, uint64_t) =
        dlsym(library, "SFBSwapchainAcquireSurfaceFence");
    if (!create || !connect || !displays || !swapchain || !begin || !add || !submit || !acquireFence) return 4;
    const void *name = CFStringCreateWithCString(0, "LinuxDisplayClientProbe", 0x08000100);
    const void *connection = create(0, name), *error = 0;
    CFRelease(name);
    if (!connect(connection, &error)) { if (error) CFShow(error); return 5; }
    printf("Apple SFBConnectionConnect succeeded\n"); fflush(0);
    const void *array = displays(connection, &error);
    if (!array || CFArrayGetCount(array) != 1) { if (error) CFShow(error); return 6; }
    printf("Apple SFB enumerated one display\n"); fflush(0);
    const void *key = CFStringCreateWithCString(0, "UseFences", 0x08000100);
    const void *options = fences ? CFDictionaryCreate(0, &key, &kCFBooleanTrue, 1,
        &kCFTypeDictionaryKeyCallBacks, &kCFTypeDictionaryValueCallBacks) : 0;
    const void *sc = swapchain(CFArrayGetValueAtIndex(array, 0), 0,
                              (struct Size){16, 16}, options, &error);
    if (options) CFRelease(options);
    CFRelease(key);
    if (!sc) { if (error) CFShow(error); return 7; }
    printf("Apple SFBDisplayCreateSwapchain succeeded\n"); fflush(0);
    const void *keys[] = {kIOSurfaceWidth, kIOSurfaceHeight, kIOSurfaceBytesPerRow,
                         kIOSurfaceBytesPerElement, kIOSurfacePixelFormat};
    int32_t integers[] = {16, 16, 64, 4, XSIM_FRAME_BGRA};
    const void *values[5];
    for (unsigned i = 0; i < 5; ++i) values[i] = CFNumberCreate(0, 3, &integers[i]);
    const void *properties = CFDictionaryCreate(0, keys, values, 5,
        &kCFTypeDictionaryKeyCallBacks, &kCFTypeDictionaryValueCallBacks);
    xsim_iosurface_ref surface = IOSurfaceCreate(properties);
    CFRelease(properties);
    for (unsigned i = 0; i < 5; ++i) CFRelease(values[i]);
    uint32_t seed;
    for (long frame = 0; frame < frames; ++frame) {
    void *framePool = objc_autoreleasePoolPush();
    if (!surface || IOSurfaceLock(surface, 0, &seed)) return 8;
    unsigned char *pixels = IOSurfaceGetBaseAddress(surface);
    for (unsigned y = 0; y < 16; ++y) for (unsigned x = 0; x < 16; ++x) {
        unsigned char *p = pixels + y * 64 + x * 4;
        p[0] = x * 16; p[1] = y * 16; p[2] = (unsigned char)(128 + frame); p[3] = 255;
    }
    if (IOSurfaceUnlock(surface, 0, &seed) || !begin(sc, mach_absolute_time())) return 8;
    struct Rect rect = {0, 0, 16, 16};
    if (!add(sc, surface, rect, rect, 0, 0, &error) || !submit(sc, &error)) {
        if (error) CFShow(error); return 9;
    }
    printf("Apple SFBSwapchainSwapSubmit succeeded\n"); fflush(0);
    if (fences) {
        if (!acquireFence(sc, surface, dispatch_time(0, fenceTimeout))) {
            printf("Apple reuse fence timed out before consumer completion\n"); fflush(0); return 10;
        }
        printf("Apple IOSurface reuse fence released after consumer copy\n"); fflush(0);
    }
    objc_autoreleasePoolPop(framePool);
    }
    if (getenv("XSIM_SFB_CLEANUP")) {
        CFRelease(surface);
        CFRelease(sc);
        printf("Apple SFB swapchain finalizer completed\n"); fflush(0);
        CFRelease(array);
        CFRelease(connection);
        objc_autoreleasePoolPop(pool);
        printf("Apple SFB client cleanup completed\n"); fflush(0);
        return 0;
    }
    /* Older wire-only checks intentionally keep objects until process exit.
     * --cleanup in the verification tool exercises normal CF teardown. */
    _exit(0);
}
