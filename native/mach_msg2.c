/* Translate the modern packed Mach message ABI to Darling's real Mach trap.
 * Scalar messages and one-vector messages preserve send/receive dispositions,
 * separate buffers, descriptor counts, timeout, priority and retry behavior.
 * Auxiliary vectors are explicitly unsupported by the current XNU transport.
 */
#include "mach_msg2.h"

extern int mach_msg_overwrite_trap(void *,uint32_t,uint32_t,uint32_t,
                                  uint32_t,uint32_t,uint32_t,void *,uint32_t);

enum {
    SEND=1, RECEIVE=2, SEND_INTERRUPT=0x40, RECEIVE_INTERRUPT=0x400,
    SYNC_WAIT=0x4000, COMPLEX=0x80000000u,
    INVALID_SEND_DATA=0x10000002, TOO_SMALL=0x10000008,
    INVALID_SEND_OPTIONS=0x10000013, INVALID_RECEIVE_ARGS=0x10004013,
    SEND_INTERRUPTED=0x10000007, RECEIVE_INTERRUPTED=0x10004005,
};

#define VECTOR (1ULL<<32)
#define ROUTING_HINTS (14ULL<<32) /* KOBJECT_CALL, MQ_CALL and SEND_ANY */

int mach_msg2_internal(void *data, uint64_t options, uint64_t bits_and_send_size,
                       uint64_t remote_and_local, uint64_t voucher_and_id,
                       uint64_t descriptors_and_receive_port,
                       uint64_t receive_size_and_priority, uint64_t timeout) {
    if (options&~(0xffffffffULL|VECTOR|ROUTING_HINTS)) {
        return options&SEND ? INVALID_SEND_OPTIONS : INVALID_RECEIVE_ARGS;
    }
    if (!(options&(SEND|RECEIVE))) return 0;
    if (!data) return options&SEND ? INVALID_SEND_DATA : INVALID_RECEIVE_ARGS;
    struct xsim_mach_header *message=data;
    void *receive_message=data;
    uint32_t send_size=(uint32_t)(bits_and_send_size>>32);
    uint32_t receive_size=(uint32_t)receive_size_and_priority;
    if (options&VECTOR) {
        const struct xsim_mach_vector *vectors=data;
        if ((options&SEND) && send_size!=1) return INVALID_SEND_OPTIONS;
        if ((options&RECEIVE) && receive_size!=1) return INVALID_RECEIVE_ARGS;
        message=(void *)(uintptr_t)vectors[0].data;
        receive_message=(void *)(uintptr_t)(vectors[0].receive_address ?
                                             vectors[0].receive_address : vectors[0].data);
        send_size=vectors[0].send_size;
        receive_size=vectors[0].receive_size;
    }
    if (options&SEND) {
        if (!message) return INVALID_SEND_DATA;
        if (send_size<sizeof(*message)) return TOO_SMALL;
        uint32_t bits=(uint32_t)bits_and_send_size;
        if ((bits&COMPLEX) && send_size<sizeof(*message)+sizeof(uint32_t)) {
            return TOO_SMALL;
        }
        *message=(struct xsim_mach_header){bits,send_size,(uint32_t)remote_and_local,
                   (uint32_t)(remote_and_local>>32),(uint32_t)voucher_and_id,
                   (int32_t)(voucher_and_id>>32)};
        if (bits&COMPLEX) {
            *(uint32_t *)(message+1)=(uint32_t)descriptors_and_receive_port;
        }
    }
    if ((options&RECEIVE) && !receive_message) return INVALID_RECEIVE_ARGS;
    uint32_t flags=(uint32_t)options&~(SEND_INTERRUPT|RECEIVE_INTERRUPT);
    uint32_t receive_port=(uint32_t)(descriptors_and_receive_port>>32);
    uint32_t priority=(uint32_t)(receive_size_and_priority>>32);
    int result=mach_msg_overwrite_trap(message,flags,send_size,receive_size,
                 receive_port,(uint32_t)timeout,priority,receive_message,0);
    while (result==SEND_INTERRUPTED && !(options&SEND_INTERRUPT)) {
        result=mach_msg_overwrite_trap(message,flags,send_size,receive_size,
                 receive_port,(uint32_t)timeout,priority,receive_message,0);
    }
    if (result==RECEIVE_INTERRUPTED && !(options&RECEIVE_INTERRUPT)) {
        if ((flags&(SEND|RECEIVE))==(SEND|RECEIVE)) flags&=~SYNC_WAIT;
        flags&=~SEND;
        do {
            result=mach_msg_overwrite_trap(message,flags,0,receive_size,
                     receive_port,(uint32_t)timeout,priority,receive_message,0);
        } while (result==RECEIVE_INTERRUPTED);
    }
    return result;
}
