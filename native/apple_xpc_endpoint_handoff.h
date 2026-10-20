#ifndef XSIM_APPLE_XPC_ENDPOINT_HANDOFF_H
#define XSIM_APPLE_XPC_ENDPOINT_HANDOFF_H
#include <stdint.h>
/* Public Mach ABI only. COPY_SEND becomes PORT_SEND on receipt. */
struct endpoint_header {uint32_t bits,size,remote,local,voucher;int32_t id;};
struct endpoint_descriptor {uint32_t name,pad1;uint16_t pad2;uint8_t disposition,type;};
struct endpoint_handoff {
    struct endpoint_header header;
    uint32_t descriptor_count;
    struct endpoint_descriptor port;
    uint32_t pid,magic;
    uint64_t nonce;
};
struct endpoint_trailer {uint32_t type,size,sequence,security[2],audit[8];};
_Static_assert(sizeof(struct endpoint_header)==24,"Mach header ABI");
_Static_assert(sizeof(struct endpoint_descriptor)==12,"Mach port descriptor ABI");
_Static_assert(sizeof(struct endpoint_handoff)==56,"Endpoint handoff ABI");
_Static_assert(sizeof(struct endpoint_trailer)==52,"Mach audit trailer ABI");
#endif
