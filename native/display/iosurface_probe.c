#include "iosurface_export.h"
#include "protocol.h"

extern const void *kIOSurfaceWidth, *kIOSurfaceHeight, *kIOSurfaceBytesPerRow;
extern const void *kIOSurfaceBytesPerElement, *kIOSurfacePixelFormat;
extern const unsigned char kCFTypeDictionaryKeyCallBacks;
extern const unsigned char kCFTypeDictionaryValueCallBacks;
extern const void *CFNumberCreate(const void *, int, const void *);
extern const void *CFDictionaryCreate(const void *, const void **,
                                    const void **, long, const void *, const void *);
extern void CFRelease(const void *);
extern xsim_iosurface_ref IOSurfaceCreate(const void *);
extern int IOSurfaceLock(xsim_iosurface_ref, uint32_t, uint32_t *);
extern int IOSurfaceUnlock(xsim_iosurface_ref, uint32_t, uint32_t *);
extern void *IOSurfaceGetBaseAddress(xsim_iosurface_ref);
extern unsigned long IOSurfaceGetBytesPerRow(xsim_iosurface_ref);
extern int close(int);
extern int printf(const char *, ...);
extern int fflush(void *);
extern unsigned sleep(unsigned);
extern int usleep(unsigned);
extern uint32_t bootstrap_port;
extern int bootstrap_register(uint32_t, const char *, uint32_t);
extern uint32_t IOSurfaceCreateMachPort(xsim_iosurface_ref);
extern uint32_t IOSurfaceGetSeed(xsim_iosurface_ref);

int main(int argc, char **argv)
{
    printf("IOSurface diagnostic started\n");
    fflush(0);
    if (argc < 2 || argc > 3) {
        printf("Usage: iosurface-probe <Darling-path-to-Linux-viewer-socket>\n");
        return 2;
    }
    const void *keys[] = {kIOSurfaceWidth, kIOSurfaceHeight, kIOSurfaceBytesPerRow,
                         kIOSurfaceBytesPerElement, kIOSurfacePixelFormat};
    int32_t values[] = {16, 16, 64, 4, XSIM_FRAME_BGRA};
    const void *numbers[5];
    for (unsigned i = 0; i < 5; ++i)
        numbers[i] = CFNumberCreate(0, 3, &values[i]); /* kCFNumberSInt32Type */
    const void *properties = CFDictionaryCreate(0, keys, numbers, 5,
        &kCFTypeDictionaryKeyCallBacks, &kCFTypeDictionaryValueCallBacks);
    printf("IOSurface properties created\n");
    fflush(0);
    if (argc == 3 && argv[2][0] == '-' && argv[2][2] == 'd') sleep(10);
    xsim_iosurface_ref surface = IOSurfaceCreate(properties);
    for (unsigned i = 0; i < 5; ++i) CFRelease(numbers[i]);
    CFRelease(properties);
    if (!surface) {
        printf("IOSurfaceCreate failed; no frame produced\n");
        return 3;
    }
    uint32_t seed;
    if (IOSurfaceLock(surface, 0, &seed)) return 4;
    unsigned char *pixels = IOSurfaceGetBaseAddress(surface);
    unsigned long stride = IOSurfaceGetBytesPerRow(surface);
    if (!pixels || stride < 64) return 4;
    for (unsigned y = 0; y < 16; ++y) {
        for (unsigned x = 0; x < 16; ++x) {
            unsigned char *p = pixels + y * stride + x * 4;
            p[0] = (unsigned char)(x * 16);
            p[1] = (unsigned char)(y * 16);
            p[2] = 128;
            p[3] = 255;
        }
    }
    if (IOSurfaceUnlock(surface, 0, &seed)) return 4;
    if (argc == 3 && argv[2][0] != '-') {
        uint32_t port = IOSurfaceCreateMachPort(surface);
        if (!port || bootstrap_register(bootstrap_port, argv[2], port)) {
            printf("Surface Mach-port registration failed\n"); return 7;
        }
        printf("Surface Mach port ready as %s\n", argv[2]); fflush(0);
        for (unsigned i = 0; i != 1000; ++i) {
            if (IOSurfaceGetSeed(surface) >= 2) {
                if (IOSurfaceLock(surface, 1, &seed)) return 8;
                int changed = pixels[0] == 77 && pixels[1] == 88 && pixels[2] == 99;
                IOSurfaceUnlock(surface, 1, &seed);
                printf("Cross-process IOSurface writeback: %s\n", changed ? "verified" : "mismatch");
                return changed ? 0 : 8;
            }
            usleep(10000);
        }
        printf("No cross-process writeback arrived\n"); return 9;
    }
    int fd = xsim_display_connect(argv[1]);
    if (fd < 0) {
        printf("Viewer connection failed\n");
        CFRelease(surface);
        return 5;
    }
    int result = xsim_display_send_surface(fd, surface, 1, XSIM_FRAME_DIAGNOSTIC);
    close(fd);
    CFRelease(surface);
    printf("IOSurface transport diagnostic result: %d\n", result);
    return result ? 6 : 0;
}
