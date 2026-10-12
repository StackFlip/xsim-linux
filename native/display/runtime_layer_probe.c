/* Original Apple CALayer/CoreGraphics bitmap rendering without requiring an
 * unverified remote IOSurface. This is a component check, not SpringBoard or
 * the original render server's SWContext. Pixel content comes from CALayer. */
#include "apple_image.h"
#include "iosurface_export.h"
#include "protocol.h"
extern void *dlopen(const char *, int), *dlsym(void *, const char *);
extern const char *dlerror(void);
extern int printf(const char *, ...), fflush(void *), close(int);
extern void *objc_autoreleasePoolPush(void), *sel_registerName(const char *), *objc_msgSend(void *, void *, ...);
extern void objc_autoreleasePoolPop(void *);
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
    if (argc != 4) {
        printf("Usage: runtime-layer-probe <original-QuartzCore> <original-CoreGraphics> <Qt-Unix-socket>\n");
        return 2;
    }
    printf("Original CALayer bitmap component entered main; SpringBoard verification=false\n"); fflush(0);
    void *pool = objc_autoreleasePoolPush();
    void *ca = image(argv[1], "OBJC_CLASS_$_CALayer", "cfc8fddc7c8a337e85119c201e360279");
    void *cg = image(argv[2], "CGBitmapContextCreate", "da0e11a09ab03e0c9f9ae6170ff121fc");
    if (!ca || !cg) return 3;
    void *(*colorSpace)(const void *) = dlsym(cg, "CGColorSpaceCreateWithName");
    const void **spaceName = dlsym(cg, "kCGColorSpaceSRGB");
    void *(*createColor)(const void *, const double *) = dlsym(cg, "CGColorCreate");
    void *(*bitmap)(void *, size_t, size_t, size_t, size_t, const void *, uint32_t) = dlsym(cg, "CGBitmapContextCreate");
    void (*releaseColor)(void *) = dlsym(cg, "CGColorRelease");
    void (*releaseSpace)(void *) = dlsym(cg, "CGColorSpaceRelease");
    void (*releaseContext)(void *) = dlsym(cg, "CGContextRelease");
    if (!colorSpace || !spaceName || !*spaceName || !createColor || !bitmap || !releaseColor || !releaseSpace || !releaseContext) return 4;
    unsigned char pixels[1024] = {0};
    void *space = colorSpace(*spaceName);
    printf("Original named sRGB color-space creation returned=%d\n", space != 0); fflush(0);
    void *context = space ? bitmap(pixels, 16, 16, 8, 64, space, 0x2002) : 0;
    double redValues[] = {1, 0, 0, 1}, blueValues[] = {0, 0, 1, 1};
    void *red = space ? createColor(space, redValues) : 0;
    void *blue = space ? createColor(space, blueValues) : 0;
    if (!space || !context || !red || !blue) return 5;
    printf("Original CGBitmapContext created over caller-owned 16x16 BGRA storage\n"); fflush(0);
    void *layerClass = dlsym(ca, "OBJC_CLASS_$_CALayer");
    void *root = objc_msgSend(layerClass, sel_registerName("layer"));
    void *child = objc_msgSend(layerClass, sel_registerName("layer"));
    void (*setRect)(void *, void *, struct Rect) = (void *)objc_msgSend;
    setRect(root, sel_registerName("setFrame:"), (struct Rect){0, 0, 16, 16});
    setRect(child, sel_registerName("setFrame:"), (struct Rect){4, 4, 8, 8});
    objc_msgSend(root, sel_registerName("setBackgroundColor:"), red);
    objc_msgSend(child, sel_registerName("setBackgroundColor:"), blue);
    objc_msgSend(root, sel_registerName("addSublayer:"), child);
    printf("Original CALayer tree created; invoking original renderInContext\n"); fflush(0);
    objc_msgSend(root, sel_registerName("renderInContext:"), context);
    releaseContext(context); releaseColor(red); releaseColor(blue); releaseSpace(space);
    unsigned mismatches = 0;
    for (unsigned y = 0; y < 16; ++y) for (unsigned x = 0; x < 16; ++x) {
        const unsigned char *pixel = pixels + y * 64 + x * 4;
        int center = x >= 4 && x < 12 && y >= 4 && y < 12;
        if (pixel[0] != (center ? 255 : 0) || pixel[1] || pixel[2] != (center ? 0 : 255) || pixel[3] != 255) ++mismatches;
    }
    printf("Original CALayer bitmap pixel comparison: mismatches=%u\n", mismatches); fflush(0);
    int result = mismatches ? 6 : 0;
    if (!result) {
        int fd = xsim_display_connect(argv[3]);
        result = fd < 0 ? 7 : xsim_display_send_pixels(fd, pixels, 16, 16, 64,
            XSIM_FRAME_BGRA, 1, XSIM_FRAME_DIAGNOSTIC) ? 7 : 0;
        if (fd >= 0) close(fd);
    }
    objc_autoreleasePoolPop(pool);
    printf("Original CALayer bitmap normal cleanup completed; result=%d\n", result); fflush(0);
    return result;
}
