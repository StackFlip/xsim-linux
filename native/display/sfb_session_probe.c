/* Original SFB serializer over real Mach rights. Concurrent queries must not
 * replace the rendering session. A second swapchain is truthfully busy. */
#include "apple_image.h"
#include "bootstrap_legacy.h"
#include "protocol.h"

extern void *dlopen(const char *, int), *dlsym(void *, const char *);
extern int printf(const char *, ...), fflush(void *), usleep(unsigned);
extern uint32_t mach_task_self_;
extern int task_get_special_port(uint32_t, int, uint32_t *);
extern int mach_port_allocate(uint32_t, int, uint32_t *);
extern int mach_port_destroy(uint32_t, uint32_t), mach_port_deallocate(uint32_t, uint32_t);

static void *(*create)(int, const void *);
static void (*checkin)(void *, const char *, uint32_t), (*swapchain)(void *, const void *);
static void (*deallocate)(void *, int, int);
static void (*send_reply)(uint32_t, void *, void *, void (*)(int, void *, void *, void *));
static const unsigned char *(*header)(void *);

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
                         uint32_t callback, uint32_t chain)
{
    struct Reply r = {.transport = -1, .error = -1};
    void *message = create(id, session);
    if (id == 1) checkin(message, "xsim-owned-session-probe", callback);
    if (id == 9 || id == 13) {
        unsigned char data[32] = {0};
        xsim_write_u64(data, 1); xsim_write_u32(data + 8, 1);
        xsim_write_u32(data + 12, chain);
        swapchain(message, data);
    }
    send_reply(port, message, &r, receive_reply);
    deallocate(message, 0, 1);
    printf("sfb_session message=%d transport=%d reply=%d error=%d swapchain=%u\n",
           id, r.transport, r.seen, r.error, r.chain); fflush(0);
    return r;
}

static int expected(struct Reply r, int error)
{
    return !r.transport && r.seen && r.error == error;
}

int main(int argc, char **argv)
{
    if (argc != 2) return 2;
    void *sfb = dlopen(argv[1], 2);
    if (!sfb || !xsim_apple_image_uuid(dlsym(sfb, "SFBConnectionCreate"), "2558e10ed0373bedabcdf81a7285e6c9")) return 3;
    create = dlsym(sfb, "simFramebufferMessageCreate");
    checkin = dlsym(sfb, "simFramebufferMessageAddCheckin");
    swapchain = dlsym(sfb, "simFramebufferMessageAddSwapchain");
    send_reply = dlsym(sfb, "simFramebufferMessageSendWithReply");
    deallocate = dlsym(sfb, "simFramebufferMessageDealloc");
    header = dlsym(sfb, "simFramebufferMessageGetMachHeader");
    if (!create || !checkin || !swapchain || !send_reply || !deallocate || !header) return 3;
    uint32_t bootstrap = 0, port = 0, a = 0, b = 0;
    if (task_get_special_port(mach_task_self_, 4, &bootstrap)) return 4;
    int result = xsim_bootstrap_legacy_lookup(bootstrap, "com.apple.CoreSimulator.SimFramebufferServer", &port);
    mach_port_deallocate(mach_task_self_, bootstrap);
    if (result || !port) return 4;
    if (mach_port_allocate(mach_task_self_, 1, &a) || mach_port_allocate(mach_task_self_, 1, &b)) return 4;
    struct Reply first = rpc(port, 1, 0, a, 0);
    struct Reply second = rpc(port, 1, 0, b, 0);
    int same = 1;
    for (unsigned i = 0; i < 16; ++i) if (first.session[i] != second.session[i]) same = 0;
    if (!expected(first, 0) || !expected(second, 0) || same) return 5;
    if (!expected(rpc(port, 1, 0, b, 0), 16)) return 5; /* Duplicate callback. */
    if (!expected(rpc(port, 2, first.session, 0, 0), 0)) return 5;
    if (!expected(rpc(port, 2, second.session, 0, 0), 0)) return 5;
    struct Reply old = rpc(port, 9, first.session, 0, 0);
    if (!expected(old, 0) || !old.chain) return 5;
    if (!expected(rpc(port, 9, second.session, 0, 0), 16) ||
        !expected(rpc(port, 13, second.session, 0, old.chain), 22) ||
        !expected(rpc(port, 4, second.session, 0, 0), 45)) return 5;
    if (!expected(rpc(port, 2, first.session, 0, 0), 0)) return 5;
    if (mach_port_destroy(mach_task_self_, a)) return 6;
    usleep(100000);
    if (!expected(rpc(port, 2, first.session, 0, 0), 22)) return 6;
    if (!expected(rpc(port, 2, second.session, 0, 0), 0)) return 7;
    if (!expected(rpc(port, 2, first.session, 0, 0), 22)) return 7;
    struct Reply current = rpc(port, 9, second.session, 0, 0);
    if (!expected(current, 0) || !current.chain || current.chain == old.chain) return 8;
    if (!expected(rpc(port, 13, second.session, 0, old.chain), 22)) return 8;
    if (!expected(rpc(port, 2, second.session, 0, 0), 0) ||
        !expected(rpc(port, 13, second.session, 0, current.chain), 0)) return 9;
    if (mach_port_destroy(mach_task_self_, b)) return 9;
    mach_port_deallocate(mach_task_self_, port);
    printf("sfb_session concurrent_queries=1 duplicate_callback_refused=1 busy_swapchain_refused=1 unsupported_refused=1 stale_session_refused=1 sessions_distinct=1 stale_swapchain_refused=1 surviving_connection_usable=1\n");
    fflush(0);
    return 0;
}
