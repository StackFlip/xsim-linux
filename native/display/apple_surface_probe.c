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
extern const char *getenv(const char *);
extern void *objc_autoreleasePoolPush(void);
extern void objc_autoreleasePoolPop(void *);
extern uint32_t mach_task_self_;
extern int mach_port_deallocate(uint32_t, uint32_t);
extern int task_get_special_port(uint32_t, int, uint32_t *);

static int image_uuid(const void *base, const char *expected)
{
    unsigned expectedLength = 0;
    if (expected) while (expectedLength < 33 && expected[expectedLength]) ++expectedLength;
    if (expectedLength != 32) return 0;
    const uint32_t *header = base;
    if (!base || !expected || header[0] != 0xfeedfacfu || header[1] != 0x01000007u ||
        header[4] > 256 || header[5] > 1024 * 1024) return 0;
    const unsigned char *command = (const unsigned char *)base + 32;
    const unsigned char *end = command + header[5];
    const unsigned char *uuid = 0;
    for (unsigned i = 0; i < header[4]; ++i) {
        if (command + 8 > end) return 0;
        const uint32_t *value = (const uint32_t *)command;
        if (value[1] < 8 || value[1] > (unsigned long)(end - command)) return 0;
        if (value[0] == 0x1b && value[1] == 24) uuid = command + 8;
        command += value[1];
    }
    if (!uuid) return 0;
    const char *hex = "0123456789abcdef";
    for (unsigned i = 0; i < 16; ++i)
        if (expected[2 * i] != hex[uuid[i] >> 4] || expected[2 * i + 1] != hex[uuid[i] & 15]) return 0;
    return expected[32] == 0;
}

int main(int argc, char **argv)
{
    if (argc != 5) { printf("Usage: apple-surface-probe <Apple-IOSurface> <viewer-socket> <image-uuid> <active-XPC-provider>\n"); return 2; }
    if (getenv("IOSURFACE_REMOTE_EMULATED")) {
        printf("Genuine remote-client check requires the remote service mode\n"); return 2;
    }
    printf("Genuine Apple IOSurface probe entered main\n"); fflush(0);
    int (*use_provider)(const char *) = dlsym((void *)(intptr_t)-2, "xsim_xpc_shmem_use_provider");
    if (!use_provider || use_provider(argv[4])) {
        printf("Active XPC shared-memory provider is unavailable\n"); return 9;
    }
    void *pool = objc_autoreleasePoolPush();
    void *library = dlopen(argv[1], 2);
    if (!library) { printf("Apple IOSurface load failed: %s\n", dlerror()); return 3; }
    void *emulated = dlsym(library, "IOSurfaceClientCreate_Emulated");
    struct DlInfo info = {0};
    if (!emulated || !dladdr(emulated, &info) || !image_uuid(info.base, argv[3])) {
        const char *error = dlerror();
        void *fallback = dlsym(library, "IOSurfaceCreate");
        if (fallback && dladdr(fallback, &info)) printf("IOSurface resolution: %s\n", info.filename);
        printf("Loaded library is not the supplied Apple Simulator IOSurface: %s\n", error);
        return 4;
    }
    printf("Actual IOSurface implementation: %s (%s)\n", info.filename, info.symbol); fflush(0);
    printf("Actual IOSurface image UUID verified: %s\n", argv[3]); fflush(0);
    int (*host_diagnose)(void) = dlsym((void *)(intptr_t)-2, "xsim_iosurface_host_diagnose");
    if (host_diagnose && host_diagnose()) return 12;
    int (*use_parent)(uint32_t) = dlsym((void *)(intptr_t)-2, "xsim_iosurface_host_use_parent_port");
    void (*clear_parent)(void) = dlsym((void *)(intptr_t)-2, "xsim_iosurface_host_clear_parent_port");
    if (use_parent) {
        uint32_t parent = 0;
        int special = task_get_special_port(mach_task_self_, 4, &parent);
        if (special || !parent || use_parent(parent)) return 12;
        mach_port_deallocate(mach_task_self_, parent);
        printf("Standalone parent-host component configured an actual bootstrap send right\n"); fflush(0);
    }
    xsim_iosurface_ref (*create)(const void *) = dlsym(library, "IOSurfaceCreate");
    struct xsim_iosurface_api api = {
        dlsym(library, "IOSurfaceLock"), dlsym(library, "IOSurfaceUnlock"),
        dlsym(library, "IOSurfaceGetWidth"), dlsym(library, "IOSurfaceGetHeight"),
        dlsym(library, "IOSurfaceGetBytesPerRow"), dlsym(library, "IOSurfaceGetPixelFormat"),
        dlsym(library, "IOSurfaceGetBaseAddress")};
    uint32_t (*get_seed)(xsim_iosurface_ref) = dlsym(library, "IOSurfaceGetSeed");
    uint32_t (*get_id)(xsim_iosurface_ref) = dlsym(library, "IOSurfaceGetID");
    uint32_t (*create_port)(xsim_iosurface_ref) = dlsym(library, "IOSurfaceCreateMachPort");
    xsim_iosurface_ref (*lookup_port)(uint32_t) = dlsym(library, "IOSurfaceLookupFromMachPort");
    if (!create || !api.lock || !api.unlock || !api.width || !api.height || !api.stride ||
        !api.format || !api.pixels || !get_seed || !get_id || !create_port || !lookup_port) return 5;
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
    if (api.unlock(surface, 0, &seed) || seed != 1 || get_seed(surface) != 1) return 6;
    uint32_t port = create_port(surface);
    if (!port) { printf("Genuine IOSurface Mach-port creation failed\n"); return 10; }
    xsim_iosurface_ref lookup = lookup_port(port);
    mach_port_deallocate(mach_task_self_, port);
    if (!lookup || get_id(lookup) != get_id(surface) || get_seed(lookup) != 1 ||
        api.width(lookup) != 16 || api.height(lookup) != 16 || api.stride(lookup) != 64) return 10;
    if (api.lock(lookup, 1, &seed)) return 10;
    const unsigned char *shared = api.pixels(lookup);
    unsigned checked = 0;
    for (unsigned y = 0; y < 16; ++y) for (unsigned x = 0; x < 16; ++x) {
        const unsigned char *p = shared + y * 64 + x * 4;
        if (p[0] != x * 16 || p[1] != y * 16 || p[2] != 128 || p[3] != 255) return 10;
        ++checked;
    }
    if (api.unlock(lookup, 1, &seed)) return 10;
    printf("Genuine IOSurface allocation, seed, Mach-port lookup and %u shared pixels verified\n", checked); fflush(0);
    int fd = xsim_display_connect(argv[2]);
    if (fd < 0) return 7;
    int status = xsim_display_send_surface_with_api(fd, lookup, 1, XSIM_FRAME_DIAGNOSTIC, &api);
    close(fd); CFRelease(lookup); CFRelease(surface); objc_autoreleasePoolPop(pool);
    if (clear_parent) clear_parent();
    printf("Genuine Apple IOSurface export: %d\n", status);
    return status ? 8 : 0;
}
