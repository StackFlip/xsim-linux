/* Load and use the genuine iOS Simulator IOSurface client, without our class. */
#include "iosurface_export.h"
#include "protocol.h"
#include <stdint.h>

extern void *dlopen(const char *, int);
extern void *dlsym(void *, const char *);
extern const char *dlerror(void);
struct DlInfo { const char *filename; void *base; const char *symbol; void *address; };
extern int dladdr(const void *, struct DlInfo *);
extern const unsigned char kCFTypeDictionaryKeyCallBacks, kCFTypeDictionaryValueCallBacks;
extern const void *CFNumberCreate(const void *, int, const void *);
extern const void *CFDictionaryCreate(const void *, const void **,
                                    const void **, long, const void *, const void *);
extern void CFRelease(const void *);
extern int printf(const char *, ...);
extern int fflush(void *);
extern int close(int);

int main(int argc, char **argv)
{
    if (argc != 3) { printf("Usage: apple-surface-probe <Apple-IOSurface> <viewer-socket>\n"); return 2; }
    void *library = dlopen(argv[1], 2);
    if (!library) { printf("Apple IOSurface load failed: %s\n", dlerror()); return 3; }
    void *emulated = dlsym(library, "IOSurfaceClientCreate_Emulated");
    struct DlInfo info = {0};
    if (!emulated || !dladdr(emulated, &info)) {
        const char *error = dlerror();
        void *fallback = dlsym(library, "IOSurfaceCreate");
        if (fallback && dladdr(fallback, &info)) printf("IOSurface resolution: %s\n", info.filename);
        printf("Loaded library is not the supplied Apple Simulator IOSurface: %s\n", error);
        return 4;
    }
    printf("Actual IOSurface implementation: %s (%s)\n", info.filename, info.symbol); fflush(0);
    xsim_iosurface_ref (*create)(const void *) = dlsym(library, "IOSurfaceCreate");
    struct xsim_iosurface_api api = {
        dlsym(library, "IOSurfaceLock"), dlsym(library, "IOSurfaceUnlock"),
        dlsym(library, "IOSurfaceGetWidth"), dlsym(library, "IOSurfaceGetHeight"),
        dlsym(library, "IOSurfaceGetBytesPerRow"), dlsym(library, "IOSurfaceGetPixelFormat"),
        dlsym(library, "IOSurfaceGetBaseAddress")};
    const char *names[] = {"kIOSurfaceWidth", "kIOSurfaceHeight", "kIOSurfaceBytesPerRow",
                          "kIOSurfaceBytesPerElement", "kIOSurfacePixelFormat", "kIOSurfaceAllocSize"};
    int32_t integers[] = {16, 16, 64, 4, XSIM_FRAME_BGRA, 1024};
    const void *keys[6], *values[6];
    for (unsigned i = 0; i < 6; ++i) {
        const void **symbol = dlsym(library, names[i]);
        if (!symbol) return 5;
        keys[i] = *symbol; values[i] = CFNumberCreate(0, 3, &integers[i]);
    }
    const void *properties = CFDictionaryCreate(0, keys, values, 6,
        &kCFTypeDictionaryKeyCallBacks, &kCFTypeDictionaryValueCallBacks);
    xsim_iosurface_ref surface = create(properties);
    CFRelease(properties);
    for (unsigned i = 0; i < 6; ++i) CFRelease(values[i]);
    uint32_t seed;
    if (!surface || api.lock(surface, 0, &seed)) return 6;
    if (api.width(surface) != 16 || api.height(surface) != 16 || api.stride(surface) != 64) return 6;
    unsigned char *pixels = api.pixels(surface);
    if (!pixels) return 6;
    for (unsigned y = 0; y < 16; ++y) for (unsigned x = 0; x < 16; ++x) {
        unsigned char *p = pixels + y * 64 + x * 4;
        p[0] = x * 16; p[1] = y * 16; p[2] = 128; p[3] = 255;
    }
    if (api.unlock(surface, 0, &seed)) return 6;
    int fd = xsim_display_connect(argv[2]);
    if (fd < 0) return 7;
    int status = xsim_display_send_surface_with_api(fd, surface, 1, XSIM_FRAME_DIAGNOSTIC, &api);
    close(fd); CFRelease(surface);
    printf("Genuine Apple IOSurface export: %d\n", status);
    return status ? 8 : 0;
}
