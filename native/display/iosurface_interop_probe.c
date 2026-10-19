/* Exchange real surface ports between separately loaded allocator versions. */
#include "bootstrap_legacy.h"
#include <stdint.h>
extern const void *kIOSurfaceWidth, *kIOSurfaceHeight, *kIOSurfaceBytesPerRow,
                  *kIOSurfaceBytesPerElement, *kIOSurfacePixelFormat, *kIOSurfaceAllocSize;
extern const unsigned char kCFTypeDictionaryKeyCallBacks, kCFTypeDictionaryValueCallBacks;
extern const void *CFNumberCreate(const void *, int, const void *);
extern const void *CFDictionaryCreate(const void *, const void **, const void **, long, const void *, const void *);
extern void CFRelease(const void *);
extern const void *IOSurfaceCreate(const void *), *IOSurfaceLookupFromMachPort(uint32_t);
extern uint32_t IOSurfaceCreateMachPort(const void *), IOSurfaceGetSeed(const void *), mach_task_self_;
extern unsigned long IOSurfaceGetAllocSize(const void *), IOSurfaceGetWidth(const void *), IOSurfaceGetHeight(const void *);
extern void *IOSurfaceGetBaseAddress(const void *);
extern int IOSurfaceLock(const void *, uint32_t, uint32_t *), IOSurfaceUnlock(const void *, uint32_t, uint32_t *);
extern int task_get_special_port(uint32_t, int, uint32_t *), mach_port_deallocate(uint32_t, uint32_t);
extern int bootstrap_register(uint32_t, const char *, uint32_t);
extern int strcmp(const char *, const char *), printf(const char *, ...), fflush(void *), usleep(unsigned);
struct ImageInfo { const char *path; void *base; const char *symbol; void *address; };
extern int dladdr(const void *, struct ImageInfo *);

static const void *create(int padded)
{
    const void *keys[] = {kIOSurfaceWidth, kIOSurfaceHeight, kIOSurfaceBytesPerRow,
                          kIOSurfaceBytesPerElement, kIOSurfacePixelFormat, kIOSurfaceAllocSize};
    int64_t numbers[] = {3, 5, 64, 4, 0x42475241, padded ? 4096 : 0};
    const void *values[6];
    for (unsigned i = 0; i < 6; ++i) values[i] = CFNumberCreate(0, 4, &numbers[i]);
    const void *properties = CFDictionaryCreate(0, keys, values, 6,
        &kCFTypeDictionaryKeyCallBacks, &kCFTypeDictionaryValueCallBacks);
    const void *surface = IOSurfaceCreate(properties);
    CFRelease(properties);
    for (unsigned i = 0; i < 6; ++i) CFRelease(values[i]);
    return surface;
}

int main(int argc, char **argv)
{
    if (argc != 5) return 1;
    struct ImageInfo image = {0};
    if (!dladdr((const void *)IOSurfaceCreate, &image) || !image.path) return 14;
    printf("iosurface_interop allocator_image=%s\n", image.path); fflush(0);
    int owner = !strcmp(argv[1], "owner"), padded = !strcmp(argv[3], "padded");
    unsigned long expected = !strcmp(argv[4], "padded") ? 4096 : 320;
    uint32_t bootstrap = 0, context = 0, port = 0, seed = 0;
    if (task_get_special_port(mach_task_self_, 4, &bootstrap) ||
        xsim_bootstrap_host_context(bootstrap, &context)) return 2;
    const void *surface;
    if (owner) {
        surface = create(padded);
        if (!surface || IOSurfaceGetAllocSize(surface) != expected ||
            IOSurfaceLock(surface, 0, &seed)) return 3;
        unsigned char *pixels = IOSurfaceGetBaseAddress(surface);
        if (!pixels || pixels[0] || pixels[319] || (padded && pixels[4095])) return 4;
        pixels[0] = 0x13; pixels[319] = 0x37;
        if (padded) pixels[4095] = 0xa5;
        if (IOSurfaceUnlock(surface, 0, &seed)) return 5;
        port = IOSurfaceCreateMachPort(surface);
        if (!port || bootstrap_register(context, argv[2], port)) return 6;
        printf("iosurface_interop ready=1 owner_allocation=%lu padded=%d\n", expected, padded); fflush(0);
        for (unsigned i = 0; IOSurfaceGetSeed(surface) < 2 && i < 1000; ++i) usleep(10000);
        if (IOSurfaceGetSeed(surface) != 2 || IOSurfaceLock(surface, 1, &seed)) return 7;
        int valid = pixels[0] == 0x77 && pixels[319] == 0x99 && (!padded || pixels[4095] == 0xa5);
        if (IOSurfaceUnlock(surface, 1, &seed) || !valid) return 8;
        /* Preserve the real unregister result separately from header compatibility.
         * Process exit drops the exporter and its receive right in either case. */
        printf("iosurface_interop unregister_result=%d\n", bootstrap_register(context, argv[2], 0));
    } else {
        if (xsim_bootstrap_legacy_lookup(context, argv[2], &port)) return 10;
        surface = IOSurfaceLookupFromMachPort(port);
        if (!surface || IOSurfaceGetWidth(surface) != 3 || IOSurfaceGetHeight(surface) != 5 ||
            IOSurfaceGetAllocSize(surface) != expected || IOSurfaceLock(surface, 0, &seed)) return 11;
        unsigned char *pixels = IOSurfaceGetBaseAddress(surface);
        if (!pixels || pixels[0] != 0x13 || pixels[319] != 0x37 ||
            (expected == 4096 && pixels[4095] != 0xa5)) return 12;
        pixels[0] = 0x77; pixels[319] = 0x99;
        if (IOSurfaceUnlock(surface, 0, &seed) || seed != 2) return 13;
    }
    CFRelease(surface);
    mach_port_deallocate(mach_task_self_, port);
    mach_port_deallocate(mach_task_self_, context);
    mach_port_deallocate(mach_task_self_, bootstrap);
    printf("iosurface_interop role=%s expected_allocation=%lu shared_write=1 seed=2 passed=1\n", argv[1], expected);
    fflush(0);
    return 0;
}
