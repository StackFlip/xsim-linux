/* This tests the remote-service component with decoded requests. It does not
 * claim execution of the iOS runtime's IOSurface class or a booted Simulator. */
#include "xpc_abi.h"
#include "iosurface_export.h"
#include "protocol.h"
extern const void *kIOSurfaceWidth, *kIOSurfaceHeight, *kIOSurfaceBytesPerRow;
extern const void *kIOSurfaceBytesPerElement, *kIOSurfacePixelFormat;
extern const unsigned char kCFTypeDictionaryKeyCallBacks, kCFTypeDictionaryValueCallBacks;
extern const void *CFNumberCreate(const void *, int, const void *);
extern const void *CFDictionaryCreate(const void *, const void **, const void **, long, const void *, const void *);
extern const void *IOCFSerialize(const void *, unsigned long);
extern long CFDataGetLength(const void *);
extern const unsigned char *CFDataGetBytePtr(const void *);
extern void CFRelease(const void *);
extern const void *IOSurfaceLookupFromMachPort(uint32_t);
extern int munmap(void *, unsigned long), close(int), printf(const char *, ...), fflush(void *);
extern int strcmp(const char *, const char *);
extern uint32_t mach_task_self_;
extern int mach_port_deallocate(uint32_t, uint32_t);
extern void *objc_autoreleasePoolPush(void);
extern void objc_autoreleasePoolPop(void *);
extern void *dlsym(void *, const char *);

static xpc_object_t request(uint64_t method, uint32_t id, uint32_t options)
{
    xpc_object_t value = xpc_dictionary_create(0, 0, 0);
    xpc_dictionary_set_uint64(value, "Method", method);
    if (id) xpc_dictionary_set_uint64(value, "SurfaceID", id);
    if (method == 4 || method == 5) xpc_dictionary_set_uint64(value, "Options", options);
    return value;
}

static xpc_object_t call(xpc_connection_t connection, xpc_object_t message, uint32_t expected)
{
    xpc_object_t reply = xpc_connection_send_message_with_reply_sync(connection, message);
    xpc_release(message);
    if (!reply || xpc_get_type(reply) != &_xpc_type_dictionary ||
        !xpc_dictionary_get_value(reply, "ErrorCode") ||
        xpc_dictionary_get_uint64(reply, "ErrorCode") != expected) {
        printf("IOSurface.Remote unexpected reply, expected=0x%x\n", expected); fflush(0);
        if (reply) { char *description = xpc_copy_description(reply); printf("%s\n", description); }
        return 0;
    }
    return reply;
}

int main(int argc, char **argv)
{
    if (argc != 3) { printf("Usage: iosurface-remote-probe service --handshake|viewer-socket\n"); return 2; }
    void *pool = objc_autoreleasePoolPush();
    xpc_connection_t connection = xpc_connection_create_mach_service(argv[1], 0, 0);
    xpc_connection_set_event_handler(connection, ^(xpc_object_t event) { (void)event; });
    xpc_connection_activate(connection);
    xpc_object_t reply = call(connection, request(0, 0, 0), 0);
    if (!reply) return 3;
    size_t length = 0;
    const uint32_t *limits = xpc_dictionary_get_data(reply, "Limits", &length);
    if (!limits || length != 40 || limits[1] != 4095 || limits[2] != 63 || limits[8]) return 4;
    xpc_release(reply);
    reply = call(connection, request(0x7fff, 0, 0), 0xe00002c7u);
    if (!reply) return 4;
    xpc_release(reply);
    printf("IOSurface.Remote real XPC handshake and unsupported control verified\n"); fflush(0);
    if (!strcmp(argv[2], "--handshake")) {
        xpc_connection_cancel(connection); xpc_release(connection); objc_autoreleasePoolPop(pool); return 0;
    }
    int (*use_provider)(const char *) = dlsym((void *)(intptr_t)-2, "xsim_xpc_shmem_use_provider");
    if (!use_provider || use_provider("/usr/lib/system/libxpc.dylib")) {
        printf("Explicit active XPC shared-memory provider is unavailable\n"); return 7;
    }
    const void *keys[] = {kIOSurfaceWidth, kIOSurfaceHeight, kIOSurfaceBytesPerRow,
                         kIOSurfaceBytesPerElement, kIOSurfacePixelFormat};
    int32_t values[] = {16, 16, 64, 4, XSIM_FRAME_BGRA};
    const void *numbers[5];
    for (unsigned i = 0; i < 5; ++i) numbers[i] = CFNumberCreate(0, 3, &values[i]);
    const void *properties = CFDictionaryCreate(0, keys, numbers, 5,
        &kCFTypeDictionaryKeyCallBacks, &kCFTypeDictionaryValueCallBacks);
    const void *serialized = IOCFSerialize(properties, 1);
    CFRelease(properties); for (unsigned i = 0; i < 5; ++i) CFRelease(numbers[i]);
    if (!serialized || CFDataGetLength(serialized) <= 0) return 5;
    xpc_object_t message = request(2, 0, 0);
    xpc_dictionary_set_data(message, "PropertiesDictionary", CFDataGetBytePtr(serialized),
                            (size_t)CFDataGetLength(serialized));
    CFRelease(serialized);
    reply = call(connection, message, 0);
    if (!reply) return 5;
    const uint32_t *state = xpc_dictionary_get_data(reply, "SurfaceState", &length);
    if (!state || length != 72 || state[2] != 1024 || state[3] != 16 || state[4] != 16 ||
        state[5] != 64 || state[6] != 4096 || state[7] != XSIM_FRAME_BGRA || state[9] != 0 ||
        state[10] != 4 || state[11] != 1 || state[12] != 1) return 6;
    uint32_t id = state[1], offset = state[6];
    void *mapping = 0;
    size_t mapped_bytes = xpc_shmem_map(xpc_dictionary_get_value(reply, "MemoryObject"), &mapping);
    xpc_release(reply);
    if (!mapping || mapped_bytes != 8192) { printf("Remote MemoryObject mapping failed\n"); return 7; }
    reply = call(connection, request(4, id, 0), 0);
    if (!reply) return 8;
    xpc_release(reply);
    unsigned char *pixels = (unsigned char *)mapping + offset;
    for (unsigned y = 0; y < 16; ++y) for (unsigned x = 0; x < 16; ++x) {
        unsigned char *p = pixels + y * 64 + x * 4;
        p[0] = (unsigned char)(16 * x); p[1] = (unsigned char)(16 * y); p[2] = 128; p[3] = 255;
    }
    reply = call(connection, request(5, id, 0), 0);
    if (!reply) return 8;
    state = xpc_dictionary_get_data(reply, "SurfaceState", &length);
    if (!state || length != 72 || state[13] != 1) return 8;
    xpc_release(reply);
    reply = call(connection, request(14, id, 0), 0);
    if (!reply) return 9;
    uint32_t port = xpc_dictionary_copy_mach_send(reply, "MachPort");
    xpc_release(reply);
    const void *surface = IOSurfaceLookupFromMachPort(port);
    if (port) mach_port_deallocate(mach_task_self_, port);
    if (!surface) return 9;
    int fd = xsim_display_connect(argv[2]);
    if (fd < 0 || xsim_display_send_surface(fd, surface, 1, XSIM_FRAME_DIAGNOSTIC)) return 10;
    close(fd); CFRelease(surface);
    message = request(2, 0, 0); xpc_dictionary_set_uint64(message, "LookupID", id);
    reply = call(connection, message, 0);
    if (!reply) return 11;
    void *second_mapping = 0;
    size_t second_bytes = xpc_shmem_map(xpc_dictionary_get_value(reply, "MemoryObject"), &second_mapping);
    xpc_release(reply);
    if (!second_mapping || second_bytes != mapped_bytes) return 11;
    unsigned char *second = (unsigned char *)second_mapping + offset;
    unsigned checked = 0;
    for (unsigned y = 0; y < 16; ++y) for (unsigned x = 0; x < 16; ++x) {
        const unsigned char *p = second + y * 64 + x * 4;
        if (p[0] != x * 16 || p[1] != y * 16 || p[2] != 128 || p[3] != 255) return 12;
        ++checked;
    }
    second[0] = 77;
    if (pixels[0] != 77) return 12;
    munmap(second_mapping, second_bytes); munmap(mapping, mapped_bytes);
    for (unsigned i = 0; i < 2; ++i) {
        reply = call(connection, request(3, id, 0), 0);
        if (!reply) return 13;
        xpc_release(reply);
    }
    reply = call(connection, request(4, id, 0), 0xe00002c0u);
    if (!reply) return 13;
    xpc_release(reply);
    message = request(0, 0, 0); xpc_dictionary_set_uint64(message, "XsimFinish", 1);
    reply = call(connection, message, 0);
    if (!reply) return 13;
    xpc_release(reply);
    printf("IOSurface.Remote allocation, seed, Mach port, lookup, %u pixels, shared write and release verified\n", checked);
    fflush(0);
    xpc_connection_cancel(connection); xpc_release(connection); objc_autoreleasePoolPop(pool);
    return 0;
}
