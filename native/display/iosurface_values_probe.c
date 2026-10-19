/* Exercise the original simulator IOSurface client's value and bulk-attachment
 * requests (IOSurface.Remote methods 9, 10, 11, 12, 20 and 21). */
#include <stdint.h>
extern const void *kIOSurfaceWidth, *kIOSurfaceHeight, *kIOSurfaceBytesPerRow,
                  *kIOSurfaceBytesPerElement, *kIOSurfacePixelFormat;
extern const unsigned char kCFTypeDictionaryKeyCallBacks, kCFTypeDictionaryValueCallBacks;
extern const void *CFNumberCreate(const void *, int, const void *);
extern unsigned char CFNumberGetValue(const void *, int, void *);
extern const void *CFDictionaryCreate(const void *, const void **, const void **, long, const void *, const void *);
extern const void *CFDictionaryGetValue(const void *, const void *);
extern long CFDictionaryGetCount(const void *);
extern const void *CFStringCreateWithCString(const void *, const char *, uint32_t);
extern unsigned char CFEqual(const void *, const void *);
extern void CFRelease(const void *);
extern const void *IOSurfaceCreate(const void *);
extern void IOSurfaceSetValue(const void *, const void *, const void *);
extern void IOSurfaceSetValues(const void *, const void *);
extern const void *IOSurfaceCopyValue(const void *, const void *);
extern const void *IOSurfaceCopyAllValues(const void *);
extern void IOSurfaceRemoveValue(const void *, const void *);
extern void IOSurfaceRemoveAllValues(const void *);
extern int IOSurfaceSetBulkAttachments2(const void *, const void *, unsigned long, uint64_t);
extern int IOSurfaceGetBulkAttachments(const void *, void *, unsigned long *);
extern int printf(const char *, ...), fflush(void *);
extern void *dlsym(void *, const char *);
extern int task_get_special_port(uint32_t, int, uint32_t *), mach_port_deallocate(uint32_t, uint32_t);
extern uint32_t mach_task_self_;

#define UTF8 0x08000100u
#define BULK_BYTES 0x84
#define CLEAN_APERTURE 0x1u
#define GAMMA_LEVEL 0x4u

static const void *number(int64_t value) { return CFNumberCreate(0, 4, &value); }

static const void *create(void)
{
    const void *keys[] = {kIOSurfaceWidth, kIOSurfaceHeight, kIOSurfaceBytesPerRow,
                          kIOSurfaceBytesPerElement, kIOSurfacePixelFormat};
    int64_t numbers[] = {64, 64, 256, 4, 0x42475241};
    const void *values[5];
    for (unsigned i = 0; i < 5; ++i) values[i] = number(numbers[i]);
    const void *properties = CFDictionaryCreate(0, keys, values, 5,
        &kCFTypeDictionaryKeyCallBacks, &kCFTypeDictionaryValueCallBacks);
    const void *surface = IOSurfaceCreate(properties);
    CFRelease(properties);
    for (unsigned i = 0; i < 5; ++i) CFRelease(values[i]);
    return surface;
}

static int64_t read_number(const void *value)
{
    int64_t result = -1;
    if (!value || !CFNumberGetValue(value, 4, &result)) return -1;
    return result;
}

int main(void)
{
    /* Same host-bridge selection as the accepted original-CA probes. */
    int (*use_xpc)(const char *) = dlsym((void *)(intptr_t)-2, "xsim_xpc_shmem_use_provider");
    int (*use_parent)(uint32_t) = dlsym((void *)(intptr_t)-2, "xsim_iosurface_host_use_parent_port");
    uint32_t bootstrap = 0;
    if (!use_xpc || !use_parent || use_xpc("/usr/lib/system/libxpc.dylib") ||
        task_get_special_port(mach_task_self_, 4, &bootstrap) || !bootstrap || use_parent(bootstrap)) return 9;
    mach_port_deallocate(mach_task_self_, bootstrap);
    const void *surface = create();
    printf("values probe surface=%p\n", surface); fflush(0);
    if (!surface) return 2;
    const void *name = CFStringCreateWithCString(0, "org.xsim.values.name", UTF8);
    const void *count = CFStringCreateWithCString(0, "org.xsim.values.count", UTF8);
    const void *alpha = CFStringCreateWithCString(0, "alpha", UTF8);
    const void *seven = number(7);

    IOSurfaceSetValue(surface, name, alpha);
    const void *copied = IOSurfaceCopyValue(surface, name);
    int single = copied && CFEqual(copied, alpha);
    printf("values probe set_value copy_equal=%d\n", single); fflush(0);
    if (copied) CFRelease(copied);
    if (!single) return 3;

    const void *keys[] = {count}, *values[] = {seven};
    const void *update = CFDictionaryCreate(0, keys, values, 1,
        &kCFTypeDictionaryKeyCallBacks, &kCFTypeDictionaryValueCallBacks);
    IOSurfaceSetValues(surface, update);
    CFRelease(update);
    const void *all = IOSurfaceCopyAllValues(surface);
    long entries = all ? CFDictionaryGetCount(all) : -1;
    int64_t stored = all ? read_number(CFDictionaryGetValue(all, count)) : -1;
    printf("values probe set_values entries=%ld count=%lld\n", entries, (long long)stored); fflush(0);
    if (all) CFRelease(all);
    if (entries != 2 || stored != 7) return 4;

    IOSurfaceRemoveValue(surface, name);
    const void *removed = IOSurfaceCopyValue(surface, name);
    const void *kept = IOSurfaceCopyValue(surface, count);
    int64_t kept_value = read_number(kept);
    printf("values probe remove_value removed_present=%d kept=%lld\n", removed != 0,
           (long long)kept_value); fflush(0);
    if (removed) CFRelease(removed);
    if (kept) CFRelease(kept);
    if (removed || kept_value != 7) return 5;

    IOSurfaceRemoveAllValues(surface);
    all = IOSurfaceCopyAllValues(surface);
    entries = all ? CFDictionaryGetCount(all) : 0;
    printf("values probe remove_all entries=%ld\n", entries); fflush(0);
    if (all) CFRelease(all);
    if (entries) return 6;

    unsigned char bulk[BULK_BYTES] = {0}, read[BULK_BYTES];
    for (unsigned i = 0; i < 0x20; ++i) bulk[i] = (unsigned char)(0x40 + i);
    double gamma = 2.2;
    __builtin_memcpy(bulk + 0x30, &gamma, sizeof(gamma));
    unsigned long size = BULK_BYTES;
    for (unsigned i = 0; i < BULK_BYTES; ++i) read[i] = 0xa5;
    int empty = IOSurfaceGetBulkAttachments(surface, read, &size);
    printf("values probe get_bulk_before_set result=0x%x\n", empty); fflush(0);
    if (empty) return 7;
    int set = IOSurfaceSetBulkAttachments2(surface, bulk, BULK_BYTES, CLEAN_APERTURE | GAMMA_LEVEL);
    for (unsigned i = 0; i < BULK_BYTES; ++i) read[i] = 0;
    size = BULK_BYTES;
    int get = IOSurfaceGetBulkAttachments(surface, read, &size);
    int aperture = 1, gamma_equal;
    for (unsigned i = 0; i < 0x20; ++i) aperture &= read[i] == bulk[i];
    gamma_equal = !__builtin_memcmp(read + 0x30, bulk + 0x30, sizeof(gamma));
    printf("values probe bulk set=0x%x get=0x%x clean_aperture_equal=%d gamma_equal=%d\n",
           set, get, aperture, gamma_equal); fflush(0);
    if (set || get || !aperture || !gamma_equal) return 8;

    CFRelease(seven); CFRelease(alpha); CFRelease(count); CFRelease(name); CFRelease(surface);
    printf("values probe complete\n"); fflush(0);
    return 0;
}
