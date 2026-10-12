/* Compatibility with the actual Darling launchd job.defs look_up2 routine.
 * Wire sizes/dispositions are checked against generated MIG output. */
#include "bootstrap_legacy.h"
#include <stddef.h>

struct Header { uint32_t bits, size, remote, local, voucher; int32_t id; };
struct Port { uint32_t name, pad; uint16_t pad2; uint8_t disposition, type; };
#pragma pack(push, 4)
struct Lookup {
    struct Header header;
    unsigned char ndr[8];
    char name[128];
    int32_t target;
    unsigned char instance[16];
    uint64_t flags;
};
struct Reply { struct Header header; uint32_t count; struct Port port; };
#pragma pack(pop)
_Static_assert(sizeof(struct Lookup) == 188, "MIG404 request ABI");
_Static_assert(sizeof(struct Reply) == 40, "MIG404 success reply ABI");
extern const unsigned char NDR_record[8];
extern uint32_t mach_reply_port(void), mach_task_self_;
extern int mach_port_destroy(uint32_t, uint32_t);
extern int mach_msg(void *, uint32_t, uint32_t, uint32_t, uint32_t, uint32_t, uint32_t);
extern void mach_msg_destroy(void *);

int xsim_bootstrap_legacy_lookup(uint32_t bootstrap, const char *name, uint32_t *port)
{
    if (port) *port = 0;
    if (!bootstrap || bootstrap == UINT32_MAX || !name || !port) return 4;
    size_t length = 0;
    while (length < 128 && name[length]) ++length;
    if (!length || length == 128) return 4;
    union { struct Lookup request; struct Reply reply; unsigned char bytes[512]; } message = {0};
    uint32_t reply_port = mach_reply_port();
    if (!reply_port || reply_port == UINT32_MAX) return 3;
    message.request.header = (struct Header){19u | (21u << 8), 188, bootstrap, reply_port, 0, 404};
    for (size_t i = 0; i < 8; ++i) message.request.ndr[i] = NDR_record[i];
    for (size_t i = 0; i < length; ++i) message.request.name[i] = name[i];
    /* Real timeouts bound absent/dead host services. Unknown replies fail. */
    int result = mach_msg(&message, 1u | 2u | 0x10u | 0x100u,
                          188, sizeof(message), reply_port, 5000, 0);
    mach_port_destroy(mach_task_self_, reply_port);
    if (result) return result;
    struct Header *header = &message.reply.header;
    if (header->id == 504 && !(header->bits & 0x80000000u) && header->size == 36) {
        int error = *(const int32_t *)(message.bytes + 32);
        return error ? error : -300;
    }
    if (header->id != 504 || !(header->bits & 0x80000000u) || header->size != 40 ||
        message.reply.count != 1 || message.reply.port.type != 0 ||
        message.reply.port.disposition != 17 || !message.reply.port.name ||
        message.reply.port.name == UINT32_MAX) {
        mach_msg_destroy(&message);
        return -300; /* MIG_TYPE_ERROR */
    }
    *port = message.reply.port.name;
    return 0;
}
