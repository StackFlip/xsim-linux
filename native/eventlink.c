/* Missing MIG clients for Darling's existing XNU event-link kernel objects.
 * Wire layouts and dispositions follow mach_eventlink.defs and MIG output.
 * All results come from mach_msg; no event-link operation is simulated here.
 */
#include "eventlink.h"

struct header {
    uint32_t bits, size, remote, local, voucher;
    int32_t id;
};

struct port_descriptor {
    uint32_t name, padding;
    uint16_t padding2;
    uint8_t disposition, type;
};

#pragma pack(push, 4)
struct option_request {
    struct header header;
    uint8_t ndr[8];
    uint32_t options;
};

struct associate_request {
    struct header header;
    uint32_t descriptors;
    struct port_descriptor thread;
    uint8_t ndr[8];
    uint64_t wait_address, wait_mask, signal_address, signal_mask;
    uint32_t options;
};

struct error_reply {
    struct header header;
    uint8_t ndr[8];
    int32_t result;
};

struct create_reply {
    struct header header;
    uint32_t descriptors;
    struct port_descriptor pair[2];
};

struct trap_request {
    struct header header;
    uint8_t ndr[8];
    uint32_t port, operation;
    uint64_t wait_count, signal_count;
    uint32_t options, clock_id;
    uint64_t deadline;
};

struct trap_reply {
    struct error_reply reply;
    uint64_t value;
};
#pragma pack(pop)

union message {
    struct header header;
    struct option_request options;
    struct associate_request associate;
    struct error_reply error;
    struct create_reply create;
    struct trap_request trap;
    struct trap_reply trap_reply;
    uint8_t bytes[128]; /* largest request plus a Mach receive trailer */
};

_Static_assert(sizeof(struct header)==24, "Mach header ABI");
_Static_assert(sizeof(struct port_descriptor)==12, "Mach port descriptor ABI");
_Static_assert(sizeof(struct option_request)==36, "eventlink option request ABI");
_Static_assert(sizeof(struct associate_request)==84, "eventlink associate request ABI");
_Static_assert(sizeof(struct create_reply)==52, "eventlink create reply ABI");
_Static_assert(sizeof(struct error_reply)==36, "MIG error reply ABI");
_Static_assert(sizeof(struct trap_request)==72, "private trap request ABI");
_Static_assert(sizeof(struct trap_reply)==44, "private trap reply ABI");

extern int mach_msg(void *, uint32_t, uint32_t, uint32_t, uint32_t, uint32_t, uint32_t);
extern void mach_msg_destroy(void *);
extern uint32_t mig_get_reply_port(void);
extern void mig_put_reply_port(uint32_t);
extern void mig_dealloc_reply_port(uint32_t);
extern uint32_t mach_task_self_;

enum {
    COPY_SEND=19, MOVE_SEND=17, MAKE_SEND_ONCE=21,
    COMPLEX=0x80000000u, MIG_TYPE_ERROR=-300, MIG_REPLY_MISMATCH=-301,
    MIG_SERVER_DIED=-308, NOTIFY_SEND_ONCE=71,
    SEND_INVALID_DATA=0x10000002, SEND_INVALID_DEST=0x10000003,
    SEND_INVALID_HEADER=0x10000010,
};

static struct header request_header(uint32_t remote, int32_t id,
                                     uint32_t size, uint32_t disposition) {
    return (struct header){.bits=disposition|(MAKE_SEND_ONCE<<8),
        .size=size, .remote=remote, .local=mig_get_reply_port(), .id=id};
}

static void set_ndr(uint8_t ndr[8]) {
    ndr[4]=1; /* NDR_INT_LITTLE_ENDIAN */
}

static int exchange(union message *message) {
    uint32_t reply_port=message->header.local;
    int32_t expected_id=message->header.id+100;
    int result=mach_msg(message, 1|2, message->header.size, sizeof(*message),
                        reply_port, 0, 0);
    if (result) {
        if (result==SEND_INVALID_DATA || result==SEND_INVALID_DEST ||
                result==SEND_INVALID_HEADER) {
            mig_put_reply_port(reply_port);
        } else {
            mig_dealloc_reply_port(reply_port);
        }
        return result;
    }
    if (message->header.id!=expected_id) {
        result=message->header.id==NOTIFY_SEND_ONCE ? MIG_SERVER_DIED : MIG_REPLY_MISMATCH;
    } else if (message->header.remote!=0 || message->header.size<sizeof(struct header) ||
               message->header.size>sizeof(*message)) {
        result=MIG_TYPE_ERROR;
    }
    if (result) {
        mach_msg_destroy(message);
    }
    return result;
}

static int simple_result(union message *message) {
    if (message->header.bits&COMPLEX || message->header.size!=sizeof(struct error_reply) ||
            message->error.ndr[4]!=1) {
        mach_msg_destroy(message);
        return MIG_TYPE_ERROR;
    }
    return message->error.result;
}

int mach_eventlink_create(uint32_t task, uint32_t options, uint32_t pair[2]) {
    union message message={0};
    message.options.header=request_header(task, 716200, sizeof(message.options), COPY_SEND);
    set_ndr(message.options.ndr);
    message.options.options=options;
    int result=exchange(&message);
    if (result) return result;
    if (!(message.header.bits&COMPLEX)) {
        result=simple_result(&message);
        return result ? result : MIG_TYPE_ERROR;
    }
    if (message.header.size!=sizeof(struct create_reply) || message.create.descriptors!=2 ||
            message.create.pair[0].type!=0 || message.create.pair[0].disposition!=MOVE_SEND ||
            message.create.pair[1].type!=0 || message.create.pair[1].disposition!=MOVE_SEND) {
        mach_msg_destroy(&message);
        return MIG_TYPE_ERROR;
    }
    pair[0]=message.create.pair[0].name;
    pair[1]=message.create.pair[1].name;
    return 0;
}

int mach_eventlink_destroy(uint32_t eventlink) {
    union message message={0};
    message.header=request_header(eventlink, 716201, sizeof(message.header), MOVE_SEND);
    int result=exchange(&message);
    return result ? result : simple_result(&message);
}

int mach_eventlink_associate(uint32_t eventlink, uint32_t thread,
                             uint64_t wait_address, uint64_t wait_mask,
                             uint64_t signal_address, uint64_t signal_mask,
                             uint32_t options) {
    union message message={0};
    message.associate.header=request_header(eventlink, 716202, sizeof(message.associate), COPY_SEND);
    message.associate.header.bits|=COMPLEX;
    message.associate.descriptors=1;
    message.associate.thread=(struct port_descriptor){.name=thread, .disposition=COPY_SEND};
    set_ndr(message.associate.ndr);
    message.associate.wait_address=wait_address;
    message.associate.wait_mask=wait_mask;
    message.associate.signal_address=signal_address;
    message.associate.signal_mask=signal_mask;
    message.associate.options=options;
    int result=exchange(&message);
    return result ? result : simple_result(&message);
}

int mach_eventlink_disassociate(uint32_t eventlink, uint32_t options) {
    union message message={0};
    message.options.header=request_header(eventlink, 716203, sizeof(message.options), COPY_SEND);
    set_ndr(message.options.ndr);
    message.options.options=options;
    int result=exchange(&message);
    return result ? result : simple_result(&message);
}

static int eventlink_trap(uint32_t port, uint32_t operation, uint64_t *wait_count,
                          uint64_t signal_count, uint32_t options, uint32_t clock_id,
                          uint64_t deadline) {
    union message message={0};
    message.trap.header=request_header(mach_task_self_,716204,sizeof(message.trap),COPY_SEND);
    set_ndr(message.trap.ndr);
    message.trap.port=port;
    message.trap.operation=operation;
    message.trap.wait_count=*wait_count;
    message.trap.signal_count=signal_count;
    message.trap.options=options;
    message.trap.clock_id=clock_id;
    message.trap.deadline=deadline;
    int result=exchange(&message);
    if (result) return result;
    if (message.header.size==sizeof(struct error_reply)) {
        result=simple_result(&message);
        return result ? result : MIG_TYPE_ERROR;
    }
    if (message.header.bits&COMPLEX || message.header.size!=sizeof(struct trap_reply) ||
            message.error.ndr[4]!=1) {
        mach_msg_destroy(&message);
        return MIG_TYPE_ERROR;
    }
    if (message.error.result) return message.error.result;
    uint64_t value=message.trap_reply.value;
    *wait_count=value&0x00ffffffffffffffULL;
    return (int)(value>>56);
}

int mach_eventlink_signal(uint32_t eventlink, uint64_t signal_count) {
    uint64_t count=0;
    return eventlink_trap(eventlink,0,&count,signal_count,0,0,0);
}

int mach_eventlink_wait_until(uint32_t eventlink, uint64_t *wait_count,
                              uint32_t options, uint32_t clock_id, uint64_t deadline) {
    return eventlink_trap(eventlink,1,wait_count,0,options,clock_id,deadline);
}

int mach_eventlink_signal_wait_until(uint32_t eventlink, uint64_t *wait_count,
                                     uint64_t signal_count, uint32_t options,
                                     uint32_t clock_id, uint64_t deadline) {
    return eventlink_trap(eventlink,2,wait_count,signal_count,options,clock_id,deadline);
}
