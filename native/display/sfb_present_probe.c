#include "iosurface_export.h"
#include "protocol.h"
#include <stdint.h>

extern void *dlopen(const char *, int);
extern void *dlsym(void *, const char *);
extern const char *dlerror(void);
extern const void *kIOSurfaceWidth, *kIOSurfaceHeight, *kIOSurfaceBytesPerRow;
extern const void *kIOSurfaceBytesPerElement, *kIOSurfacePixelFormat;
extern const unsigned char kCFTypeDictionaryKeyCallBacks, kCFTypeDictionaryValueCallBacks;
extern const void *CFNumberCreate(const void *, int, const void *);
extern const void *CFDictionaryCreate(const void *, const void **,
                                    const void **, long, const void *, const void *);
extern xsim_iosurface_ref IOSurfaceCreate(const void *);
extern int IOSurfaceLock(xsim_iosurface_ref, uint32_t, uint32_t *);
extern int IOSurfaceUnlock(xsim_iosurface_ref, uint32_t, uint32_t *);
extern void *IOSurfaceGetBaseAddress(xsim_iosurface_ref);
extern uint32_t IOSurfaceCreateMachPort(xsim_iosurface_ref);
extern uint32_t bootstrap_port;
extern int bootstrap_look_up(uint32_t, const char *, uint32_t *);
extern int printf(const char *, ...);
extern unsigned sleep(unsigned);
extern void CFRelease(const void *);

struct Rect { uint32_t x, y, width, height; };
struct Present {
    uint64_t operation, sequence, timestamp;
    struct Rect source, destination;
    uint32_t connection, display, swapchain, surface_index, fence_index, flags;
};

int main(int argc, char **argv)
{
    if (argc != 3) { printf("Usage: sfb-present-probe <Apple-SFB-library> <Mach-service>\n"); return 2; }
    void *library = dlopen(argv[1], 2);
    if (!library) { printf("Apple SimFramebuffer load failed: %s\n", dlerror()); return 3; }
    void *(*create)(int, const void *) = dlsym(library, "simFramebufferMessageCreate");
    void (*addPresent)(void *, struct Present *, uint32_t, uint32_t) =
        dlsym(library, "simFramebufferMessageAddSwapchainPresent");
    int (*send)(uint32_t, void *) = dlsym(library, "simFramebufferMessageSendOneShot");
    if (!create || !addPresent || !send) return 4;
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
    if (!surface || IOSurfaceLock(surface, 0, &seed)) return 5;
    unsigned char *pixels = IOSurfaceGetBaseAddress(surface);
    for (unsigned y = 0; y < 16; ++y) for (unsigned x = 0; x < 16; ++x) {
        unsigned char *p = pixels + y * 64 + x * 4;
        p[0] = x * 16; p[1] = y * 16; p[2] = 128; p[3] = 255;
    }
    if (IOSurfaceUnlock(surface, 0, &seed)) return 5;
    uint32_t destination;
    if (bootstrap_look_up(bootstrap_port, argv[2], &destination)) return 6;
    uint32_t surfacePort = IOSurfaceCreateMachPort(surface);
    if (!surfacePort) return 7;
    struct Present present = {1, 1, 0, {0, 0, 16, 16}, {0, 0, 16, 16},
                               1, 1, 1, 0xffffffff, 0xffffffff, 0};
    void *message = create(11, 0);
    addPresent(message, &present, surfacePort, 0);
    int status = send(destination, message);
    printf("Apple SimFramebuffer presentation sent: %d\n", status);
    sleep(2); /* Keep the allocation alive until the consumer maps it. */
    return status ? 8 : 0;
}
