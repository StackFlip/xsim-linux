/* Exercise the host CPU allocator's real requested extent and shared import. */
#include <stdint.h>
extern const void *kIOSurfaceWidth, *kIOSurfaceHeight, *kIOSurfaceBytesPerRow,
                  *kIOSurfaceBytesPerElement, *kIOSurfacePixelFormat, *kIOSurfaceAllocSize;
extern const unsigned char kCFTypeDictionaryKeyCallBacks, kCFTypeDictionaryValueCallBacks;
extern const void *CFNumberCreate(const void *, int, const void *);
extern const void *CFDictionaryCreate(const void *, const void **, const void **, long, const void *, const void *);
extern void CFRelease(const void *);
extern const void *IOSurfaceCreate(const void *), *IOSurfaceLookupFromMachPort(uint32_t);
extern uint32_t IOSurfaceCreateMachPort(const void *), mach_task_self_;
extern int mach_port_deallocate(uint32_t, uint32_t);
extern unsigned long IOSurfaceGetAllocSize(const void *), IOSurfaceGetWidth(const void *), IOSurfaceGetHeight(const void *);
extern void *IOSurfaceGetBaseAddress(const void *);
extern int printf(const char *, ...), fflush(void *);

static const void *create(uint64_t width, uint64_t height, uint64_t stride, uint64_t allocation)
{
    const void *keys[] = {kIOSurfaceWidth, kIOSurfaceHeight, kIOSurfaceBytesPerRow,
                          kIOSurfaceBytesPerElement, kIOSurfacePixelFormat, kIOSurfaceAllocSize};
    int64_t numbers[] = {(int64_t)width, (int64_t)height, (int64_t)stride, 4, 0x42475241, (int64_t)allocation};
    const void *values[6];
    for (unsigned i = 0; i < 6; ++i) values[i] = CFNumberCreate(0, 4, &numbers[i]);
    const void *properties = CFDictionaryCreate(0, keys, values, 6,
        &kCFTypeDictionaryKeyCallBacks, &kCFTypeDictionaryValueCallBacks);
    const void *surface = IOSurfaceCreate(properties);
    CFRelease(properties);
    for (unsigned i = 0; i < 6; ++i) CFRelease(values[i]);
    return surface;
}

int main(void)
{
    const void *small = create(3, 5, 64, 0);
    if (!small || IOSurfaceGetAllocSize(small) != 320) return 1;
    CFRelease(small);
    const void *surface = create(3, 5, 64, 4096);
    if (!surface || IOSurfaceGetAllocSize(surface) != 4096) return 2;
    unsigned char *bytes = IOSurfaceGetBaseAddress(surface);
    if (!bytes || bytes[0] || bytes[319] || bytes[4095]) return 3;
    bytes[0] = 0x13; bytes[319] = 0x37; bytes[4095] = 0xa5;
    uint32_t port = IOSurfaceCreateMachPort(surface);
    const void *imported = port ? IOSurfaceLookupFromMachPort(port) : 0;
    if (!imported || IOSurfaceGetWidth(imported) != 3 || IOSurfaceGetHeight(imported) != 5 ||
        IOSurfaceGetAllocSize(imported) != 4096) return 4;
    unsigned char *shared = IOSurfaceGetBaseAddress(imported);
    if (shared[0] != 0x13 || shared[319] != 0x37 || shared[4095] != 0xa5) return 5;
    shared[4095] = 0x5a;
    if (bytes[4095] != 0x5a) return 6;
    CFRelease(imported); mach_port_deallocate(mach_task_self_, port); CFRelease(surface);
    if (create(3, 5, 64, 319) || create(3, 5, 64, 0x100000000ULL) ||
        create(3, 5, 11, 320) || create(0xffffffff, 0xffffffff, 0xffffffff, 0)) return 7;
    printf("iosurface_allocation_control default_bytes=320 padded_bytes=4096 zero_fill=1 shared_last_byte=1 undersized_rejected=1 overflow_rejected=1 invalid_stride_rejected=1\n");
    fflush(0);
    return 0;
}
