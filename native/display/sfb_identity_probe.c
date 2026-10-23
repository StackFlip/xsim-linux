/* Synthetic pixels through original SFB/IOSurface APIs and real Mach rights.
 * This is a component fixture, never a simulator screen. */
#include "apple_image.h"
#include "bootstrap_legacy.h"
#include "protocol.h"

extern void *dlopen(const char *, int), *dlsym(void *, const char *);
extern int printf(const char *, ...), fflush(void *), usleep(unsigned);
extern uint32_t mach_task_self_;
extern int task_get_special_port(uint32_t, int, uint32_t *);
extern int mach_port_allocate(uint32_t, int, uint32_t *);
extern int mach_port_destroy(uint32_t, uint32_t), mach_port_deallocate(uint32_t, uint32_t);
extern const void *CFNumberCreate(const void *, int, const void *);
extern const void *CFDictionaryCreate(const void *, const void **, const void **,
                                      long, const void *, const void *);
extern void CFRelease(const void *);
extern const unsigned char kCFTypeDictionaryKeyCallBacks, kCFTypeDictionaryValueCallBacks;

struct Rect { uint32_t x, y, width, height; };
struct Present {
    uint64_t sequence, timestamp, flags;
    struct Rect a, b;
    uint32_t connection, display, surface, surface_index, fence_index, reserved;
};
static void *(*create)(int, const void *);
static void (*checkin)(void *, const char *, uint32_t), (*swapchain)(void *, const void *);
static void (*present)(void *, const struct Present *, uint32_t, uint32_t);
static void (*deallocate)(void *, int, int);
static void (*send_reply)(uint32_t, void *, void *, void (*)(int, void *, void *, void *));
static const unsigned char *(*header)(void *);
static uint32_t surface_id;
static const void *source_surface;
static uint32_t (*create_surface_port)(const void *);
static uint32_t probe_callback;
static uint64_t sequence;

struct Reply { int transport, error, seen; uint32_t chain; unsigned char session[16]; };
static void receive_reply(int status, void *request, void *reply, void *context)
{
    (void)request;
    struct Reply *r = context;
    r->transport = status;
    if (status || !reply) return;
    const unsigned char *bytes = header(reply);
    uint32_t size = xsim_read_u32(bytes + 4), count = xsim_read_u32(bytes + 24);
    uint64_t metadata = 28 + (uint64_t)count * 12 + ((count * 12) & 4);
    if (count > 64 || size > 65536 || metadata + 28 > size) return;
    for (unsigned i = 0; i < 16; ++i) r->session[i] = bytes[metadata + 8 + i];
    uint32_t segments = xsim_read_u32(bytes + metadata + 24);
    uint64_t offset = metadata + 28;
    r->error = 0; r->seen = 1;
    for (uint32_t i = 0; i < segments; ++i) {
        if (offset + 16 > size) { r->seen = 0; return; }
        uint32_t type = xsim_read_u32(bytes + offset + 8), length = xsim_read_u32(bytes + offset + 12);
        if (length < 16 || length > size - offset) { r->seen = 0; return; }
        const unsigned char *data = bytes + offset + 16;
        if (type == 17 && length >= 172 && xsim_read_u64(data + 140) == 1001)
            r->error = (int)xsim_read_u64(data + 148);
        if (type == 7 && length >= 48) r->chain = xsim_read_u32(data + 12);
        offset += length;
    }
}

static struct Reply rpc(uint32_t port, int id, const unsigned char *session,
                         uint32_t callback, uint32_t chain, const struct Rect *a,
                         const struct Rect *b, uint64_t flags, const char *label)
{
    struct Reply r = {.transport = -1, .error = -1};
    void *message = create(id, session);
    if (id == 1) {
        checkin(message, "xsim-owned-identity-probe", callback == 0xffffffffu ? probe_callback : callback);
        /* The original serializer requires a valid receive name. Only this
         * owned fixture's descriptor is changed to the Mach dead-name sentinel. */
        if (callback == 0xffffffffu) xsim_write_u32((unsigned char *)header(message) + 28, callback);
    }
    if (id == 9 || id == 13) {
        unsigned char data[32] = {0};
        xsim_write_u64(data, 1); xsim_write_u32(data + 8, 1);
        xsim_write_u32(data + 12, chain); swapchain(message, data);
    }
    if (id == 11) {
        uint32_t surface_port = create_surface_port(source_surface);
        if (!surface_port) { deallocate(message,0,1); return r; }
        struct Present p = {++sequence, 0, flags, *a, *b,
                            1, 1, surface_id, 0xffffffffu, 0xffffffffu, 0};
        present(message, &p, surface_port, 0);
    }
    send_reply(port, message, &r, receive_reply);
    deallocate(message, 0, 1);
    printf("identity_probe label=%s message=%d sequence=%llu transport=%d reply=%d error=%d swapchain=%u\n",
           label, id, (unsigned long long)sequence, r.transport, r.seen, r.error, r.chain);
    fflush(0);
    return r;
}

static int expected(struct Reply r, int error)
{ return !r.transport && r.seen && r.error == error; }

struct SurfaceAPI {
    const void *(*create)(const void *);
    int (*lock)(const void *, uint32_t, uint32_t *), (*unlock)(const void *, uint32_t, uint32_t *);
    void *(*pixels)(const void *);
    unsigned long (*width)(const void *), (*height)(const void *), (*stride)(const void *);
    uint32_t (*format)(const void *), (*port)(const void *), (*id)(const void *);
};
static int fill(struct SurfaceAPI *api, const void *surface, unsigned char b,
                unsigned char g, unsigned char r, unsigned char padding)
{
    uint32_t seed;
    if (api->lock(surface, 0, &seed)) return -1;
    unsigned char *pixels = api->pixels(surface);
    if (!pixels) { api->unlock(surface, 0, &seed); return -1; }
    for (unsigned y = 0; y < 2532; ++y) {
        for (unsigned x = 0; x < 1170; ++x) {
            unsigned char *p = pixels + y * 4864 + x * 4;
            p[0] = b; p[1] = g; p[2] = r; p[3] = 255;
        }
        for (unsigned x = 1170 * 4; x < 4864; ++x) pixels[y * 4864 + x] = padding;
    }
    return api->unlock(surface, 0, &seed);
}

int main(int argc, char **argv)
{
    if (argc != 2) return 2;
    void *sfb = dlopen(argv[1], 2);
    if (!sfb || !xsim_apple_image_uuid(dlsym(sfb, "SFBConnectionCreate"), "2558e10ed0373bedabcdf81a7285e6c9")) return 3;
    create = dlsym(sfb, "simFramebufferMessageCreate");
    checkin = dlsym(sfb, "simFramebufferMessageAddCheckin");
    swapchain = dlsym(sfb, "simFramebufferMessageAddSwapchain");
    present = dlsym(sfb, "simFramebufferMessageAddSwapchainPresent");
    send_reply = dlsym(sfb, "simFramebufferMessageSendWithReply");
    deallocate = dlsym(sfb, "simFramebufferMessageDealloc");
    header = dlsym(sfb, "simFramebufferMessageGetMachHeader");
    if (!create || !checkin || !swapchain || !present || !send_reply || !deallocate || !header) return 3;
    int (*use_xpc)(const char *) = dlsym((void *)(intptr_t)-2, "xsim_xpc_shmem_use_provider");
    int (*use_parent)(uint32_t) = dlsym((void *)(intptr_t)-2, "xsim_iosurface_host_use_parent_port");
    uint32_t bootstrap = 0, port = 0, callback = 0;
    if (!use_xpc || !use_parent || use_xpc("/usr/lib/system/libxpc.dylib") ||
        task_get_special_port(mach_task_self_,4,&bootstrap) || !bootstrap || use_parent(bootstrap)) return 4;
    int result = xsim_bootstrap_legacy_lookup(bootstrap,"com.apple.CoreSimulator.SimFramebufferServer",&port);
    mach_port_deallocate(mach_task_self_,bootstrap);
    if (result || !port || mach_port_allocate(mach_task_self_,1,&callback)) return 4;
    probe_callback = callback;
    void *ios = dlopen("/System/Library/Frameworks/IOSurface.framework/IOSurface", 2);
    if (!ios) return 4;
    struct SurfaceAPI api = {dlsym(ios, "IOSurfaceCreate"), dlsym(ios, "IOSurfaceLock"),
        dlsym(ios, "IOSurfaceUnlock"), dlsym(ios, "IOSurfaceGetBaseAddress"),
        dlsym(ios, "IOSurfaceGetWidth"), dlsym(ios, "IOSurfaceGetHeight"),
        dlsym(ios, "IOSurfaceGetBytesPerRow"), dlsym(ios, "IOSurfaceGetPixelFormat"),
        dlsym(ios, "IOSurfaceCreateMachPort"), dlsym(ios, "IOSurfaceGetID")};
    if (!api.create || !api.lock || !api.unlock || !api.pixels || !api.width || !api.height ||
        !api.stride || !api.format || !api.port || !api.id) return 4;
    const char *names[] = {"kIOSurfaceWidth", "kIOSurfaceHeight", "kIOSurfaceBytesPerRow",
                           "kIOSurfaceBytesPerElement", "kIOSurfacePixelFormat"};
    int32_t integers[] = {1170, 2532, 4864, 4, XSIM_FRAME_BGRA};
    const void *keys[5], *values[5];
    for (unsigned i = 0; i < 5; ++i) {
        const void **key = dlsym(ios, names[i]);
        if (!key) return 4;
        keys[i] = *key; values[i] = CFNumberCreate(0, 3, &integers[i]);
    }
    const void *properties = CFDictionaryCreate(0, keys, values, 5,
        &kCFTypeDictionaryKeyCallBacks, &kCFTypeDictionaryValueCallBacks);
    const void *surface = api.create(properties);
    CFRelease(properties);
    for (unsigned i = 0; i < 5; ++i) CFRelease(values[i]);
    if (!surface) return 5;
    printf("identity_probe surface width=%lu height=%lu stride=%lu format=0x%x id=%u\n",
           api.width(surface), api.height(surface), api.stride(surface), api.format(surface), api.id(surface)); fflush(0);
    if (api.width(surface) != 1170 || api.height(surface) != 2532 || api.stride(surface) != 4864 ||
        api.format(surface) != XSIM_FRAME_BGRA || fill(&api, surface, 17, 31, 53, 123)) return 5;
    source_surface = surface; create_surface_port = api.port; surface_id = api.id(surface);
#define RPC(id,session,cb,chain,label) rpc(port,id,session,cb,chain,0,0,24,label)
    if (!expected(RPC(1,0,0xffffffffu,0,"dead-callback"),22)) return 7;
    struct Reply connection = RPC(1,0,callback,0,"checkin");
    if (!expected(connection,0)) return 7;
    struct Reply chain = RPC(9,connection.session,0,0,"create");
    if (!expected(chain,0) || !chain.chain) return 7;
    const struct Rect full = {0,0,1170,2532}, patch = {226,1230,718,12};
    const struct Rect origin = {0,0,16,16}, different = {227,1230,718,12};
    const struct Rect outside = {1169,2531,2,2};
#define PRESENT(a,b,flags,label) rpc(port,11,connection.session,0,chain.chain,&a,&b,flags,label)
    if (!expected(PRESENT(patch,patch,24,"before-seed"),45)) return 8;
    if (!expected(PRESENT(full,full,24,"full"),0)) return 8;
    usleep(1000000);
    if (fill(&api,surface,101,113,127,166)) return 8;
    if (!expected(PRESENT(patch,different,24,"different-rectangles"),45)) return 8;
    if (!expected(PRESENT(patch,patch,24,"captured-rectangle"),0)) return 8;
    usleep(1000000);
    if (fill(&api,surface,151,163,179,220)) return 8;
    if (!expected(PRESENT(outside,outside,24,"out-of-bounds"),45)) return 8;
    if (!expected(PRESENT(origin,origin,8,"unknown-flags"),45)) return 8;
    if (!expected(PRESENT(origin,origin,24,"origin-after-refusal"),0)) return 8;
    usleep(1000000);
    if (!expected(RPC(13,connection.session,0,chain.chain,"destroy"),0)) return 9;
    if (mach_port_destroy(mach_task_self_,callback)) return 9;
    mach_port_deallocate(mach_task_self_,port);
    CFRelease(surface);
    printf("identity_probe exact_rectangle=1 origin_patch=1 refusals=4 dead_callback_refused=1 same_connection_survived=1\n");
    fflush(0);
    return 0;
}
