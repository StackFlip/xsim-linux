#include "iosurface_export.h"
#include "protocol.h"

extern uint32_t bootstrap_port;
extern int bootstrap_look_up(uint32_t, const char *, uint32_t *);
extern xsim_iosurface_ref IOSurfaceLookupFromMachPort(uint32_t);
extern int IOSurfaceLock(xsim_iosurface_ref, uint32_t, uint32_t *);
extern int IOSurfaceUnlock(xsim_iosurface_ref, uint32_t, uint32_t *);
extern void *IOSurfaceGetBaseAddress(xsim_iosurface_ref);
extern unsigned long IOSurfaceGetWidth(xsim_iosurface_ref);
extern unsigned long IOSurfaceGetHeight(xsim_iosurface_ref);
extern unsigned long IOSurfaceGetBytesPerRow(xsim_iosurface_ref);
extern void CFRelease(const void *);
extern int printf(const char *, ...);
extern int close(int);

int main(int argc, char **argv)
{
    if (argc != 3) {
        printf("Usage: iosurface-client-probe <Mach-service-name> <viewer-socket>\n");
        return 2;
    }
    uint32_t port = 0;
    if (bootstrap_look_up(bootstrap_port, argv[1], &port)) return 3;
    xsim_iosurface_ref surface = IOSurfaceLookupFromMachPort(port);
    if (!surface) { printf("Mach-port IOSurface lookup failed\n"); return 4; }
    uint32_t seed;
    if (IOSurfaceGetWidth(surface) != 16 || IOSurfaceGetHeight(surface) != 16 ||
        IOSurfaceLock(surface, 0, &seed)) return 5;
    unsigned char *pixels = IOSurfaceGetBaseAddress(surface);
    unsigned long stride = IOSurfaceGetBytesPerRow(surface);
    unsigned mismatches = 0;
    for (unsigned y = 0; y < 16; ++y) for (unsigned x = 0; x < 16; ++x) {
        const unsigned char *p = pixels + y * stride + x * 4;
        if (p[0] != x * 16 || p[1] != y * 16 || p[2] != 128 || p[3] != 255)
            ++mismatches;
    }
    if (mismatches) {
        printf("Cross-process IOSurface has %u mismatched pixels\n", mismatches);
        IOSurfaceUnlock(surface, 0, &seed);
        return 6;
    }
    pixels[0] = 77; pixels[1] = 88; pixels[2] = 99;
    if (IOSurfaceUnlock(surface, 0, &seed)) return 7;
    int fd = xsim_display_connect(argv[2]);
    if (fd < 0) return 8;
    int result = xsim_display_send_surface(fd, surface, 2, XSIM_FRAME_DIAGNOSTIC);
    close(fd);
    CFRelease(surface);
    printf("Cross-process IOSurface pixels: 256 checked, zero mismatches; export=%d\n", result);
    return result ? 9 : 0;
}
