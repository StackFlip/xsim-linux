/* Synthetic pixels through original SFB/IOSurface APIs and real Mach rights.
 * This is a component fixture, never a simulator screen. */
#include "../native/display/bootstrap_legacy.h"
#include "../native/display/protocol.h"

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
    for (unsigned y = 0; y < 16; ++y) {
        for (unsigned x = 0; x < 16; ++x) {
            unsigned char *p = pixels + y * 64 + x * 4;
            p[0] = b; p[1] = g; p[2] = r; p[3] = 255;
        }
        for (unsigned x = 16 * 4; x < 64; ++x) pixels[y * 64 + x] = padding;
    }
    return api->unlock(surface, 0, &seed);
}

int main(int argc, char **argv)
{
    if (argc != 3) return 2;
    void *sfb = dlopen(argv[1], 2), *ios = dlopen(argv[2], 2);
    if (!sfb || !ios) return 3;
    create=dlsym(sfb,"simFramebufferMessageCreate");
    checkin=dlsym(sfb,"simFramebufferMessageAddCheckin");
    swapchain=dlsym(sfb,"simFramebufferMessageAddSwapchain");
    present=dlsym(sfb,"simFramebufferMessageAddSwapchainPresent");
    send_reply=dlsym(sfb,"simFramebufferMessageSendWithReply");
    deallocate=dlsym(sfb,"simFramebufferMessageDealloc");
    header=dlsym(sfb,"simFramebufferMessageGetMachHeader");
    extern uint32_t bootstrap_port;
    extern int xsim_bootstrap_host_context(uint32_t, uint32_t *);
    uint32_t context=0, port=0;
    if (xsim_bootstrap_host_context(bootstrap_port,&context) ||
        xsim_bootstrap_legacy_lookup(context,"com.apple.CoreSimulator.SimFramebufferServer",&port) ||
        mach_port_allocate(mach_task_self_,1,&probe_callback)) return 4;
    mach_port_deallocate(mach_task_self_,context);
    struct SurfaceAPI api = {dlsym(ios,"IOSurfaceCreate"), dlsym(ios,"IOSurfaceLock"),
        dlsym(ios,"IOSurfaceUnlock"), dlsym(ios,"IOSurfaceGetBaseAddress"),
        dlsym(ios,"IOSurfaceGetWidth"), dlsym(ios,"IOSurfaceGetHeight"),
        dlsym(ios,"IOSurfaceGetBytesPerRow"), dlsym(ios,"IOSurfaceGetPixelFormat"),
        dlsym(ios,"IOSurfaceCreateMachPort"), dlsym(ios,"IOSurfaceGetID")};
    const char *names[]={"kIOSurfaceWidth","kIOSurfaceHeight","kIOSurfaceBytesPerRow","kIOSurfaceBytesPerElement","kIOSurfacePixelFormat"};
    int32_t numbers[]={16,16,64,4,XSIM_FRAME_BGRA};
    const void *keys[5], *values[5];
    for(unsigned i=0;i<5;i++){ keys[i]=*(const void **)dlsym(ios,names[i]); values[i]=CFNumberCreate(0,3,&numbers[i]); }
    const void *props=CFDictionaryCreate(0,keys,values,5,&kCFTypeDictionaryKeyCallBacks,&kCFTypeDictionaryValueCallBacks);
    source_surface=api.create(props); CFRelease(props);
    for(unsigned i=0;i<5;i++) CFRelease(values[i]);
    if(!source_surface || fill(&api,source_surface,17,31,53,0)) return 5;
    surface_id=api.id(source_surface);create_surface_port=api.port;
    struct Reply connection=rpc(port,1,0,probe_callback,0,0,0,24,"checkin");
    if(!expected(connection,0)) return 6;
    struct Reply chain=rpc(port,9,connection.session,0,0,0,0,24,"create");
    if(!expected(chain,0)) return 6;
    struct Rect full={0,0,16,16};
    for(unsigned i=0;i<6500;i++) {
        if(!expected(rpc(port,11,connection.session,0,chain.chain,&full,&full,24,"repeat"),0)) return 7;
        if(!(sequence%500)) usleep(250000);
    }
    if(!expected(rpc(port,13,connection.session,0,chain.chain,0,0,24,"destroy"),0)) return 8;
    mach_port_destroy(mach_task_self_,probe_callback);
    mach_port_deallocate(mach_task_self_,port);CFRelease(source_surface);
    return 0;
}
