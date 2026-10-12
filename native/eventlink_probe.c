/* Exercise Apple's published mach_eventlink_create MIG message on Darling.
 * This reports the real kernel reply, without fabricating an event-link handle.
 */
#include <stdint.h>

extern uint32_t mach_task_self_;
extern uint32_t mach_reply_port(void);
extern int mach_msg(void *, uint32_t, uint32_t, uint32_t, uint32_t, uint32_t, uint32_t);
extern int printf(const char *, ...);

struct message_header {
    uint32_t bits, size, remote, local, voucher;
    int32_t id;
};

struct create_request {
    struct message_header header;
    uint8_t ndr[8];
    uint32_t options;
};

int main(void) {
    union {
        struct create_request request;
        uint8_t bytes[512];
    } message = {0};
    uint32_t reply_port = mach_reply_port();
    message.request.header = (struct message_header){
        .bits=19 | (21 << 8), .size=sizeof(struct create_request),
        .remote=mach_task_self_, .local=reply_port, .id=716200,
    };
    message.request.ndr[4]=1;
    message.request.options=1; /* MELC_OPTION_NO_COPYIN */
    int result=mach_msg(&message, 1 | 2 | 0x100, sizeof(struct create_request),
                        sizeof(message), reply_port, 1000, 0);
    printf("mach_eventlink_create transport=%d reply_id=%d reply_size=%u bits=%x\n",
           result, message.request.header.id, message.request.header.size,
           message.request.header.bits);
    if (!result && message.request.header.size==36) {
        int32_t code;
        __builtin_memcpy(&code, message.bytes+32, sizeof(code));
        printf("kernel_return=%d\n", code);
        return code ? 1 : 0;
    }
    return result ? 1 : 0;
}
