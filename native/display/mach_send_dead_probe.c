/* Isolate the original Simulator libdispatch send-dead fence contract.
 * Raw mode observes an actual kernel notification without libdispatch.
 * Dispatch modes preserve actual source registration, delivery and cleanup. */
#include "apple_image.h"

extern uint32_t mach_task_self_;
extern int mach_port_allocate(uint32_t, int, uint32_t *);
extern int mach_port_insert_right(uint32_t, uint32_t, uint32_t, int);
extern int mach_port_mod_refs(uint32_t, uint32_t, int, int);
extern int mach_port_type(uint32_t, uint32_t, uint32_t *);
extern int mach_port_request_notification(uint32_t, uint32_t, int, uint32_t,
                                          uint32_t, int, uint32_t *);
extern int mach_port_deallocate(uint32_t, uint32_t);
extern int mach_port_destroy(uint32_t, uint32_t);
extern int mach_msg(void *, uint32_t, uint32_t, uint32_t, uint32_t, uint32_t, uint32_t);
extern void mach_msg_destroy(void *);
extern const unsigned char _dispatch_source_type_mach_send;
extern void *dispatch_source_create(const void *, uintptr_t, unsigned long, void *);
extern void *dispatch_queue_create(const char *, void *);
extern void dispatch_source_set_registration_handler(void *, void (^)(void));
extern void dispatch_source_set_event_handler(void *, void (^)(void));
extern void dispatch_source_set_cancel_handler(void *, void (^)(void));
extern void dispatch_source_cancel(void *), dispatch_activate(void *);
extern unsigned long dispatch_source_get_data(void *);
extern void *dispatch_semaphore_create(long);
extern long dispatch_semaphore_signal(void *), dispatch_semaphore_wait(void *, uint64_t);
extern uint64_t dispatch_time(uint64_t, int64_t);
extern void dispatch_release(void *);
extern int strcmp(const char *, const char *), printf(const char *, ...), fflush(void *);
extern const char *getenv(const char *);
extern long strtol(const char *, char **, int);

struct header { uint32_t bits, size, remote, local, voucher; int32_t id; };
struct descriptor { uint32_t name, pad; uint16_t pad2; uint8_t disposition, type; };
struct transfer { struct header header; uint32_t count; struct descriptor port; };
_Static_assert(sizeof(struct transfer) == 40, "Mach MOVE_RECEIVE descriptor ABI");

static int drop_receive(uint32_t port, int transferred)
{
    if (!transferred) return mach_port_mod_refs(mach_task_self_, port, 1, -1);
    uint32_t inbox = 0, type = 0;
    if (mach_port_allocate(mach_task_self_, 1, &inbox) ||
        mach_port_insert_right(mach_task_self_, inbox, inbox, 20)) return 1;
    struct transfer send = { .header = {0x80000000U | 19, sizeof(send), inbox, 0, 0, 4242},
                             .count = 1, .port = {.name = port, .disposition = 16} };
    int result = mach_msg(&send, 1, sizeof(send), 0, 0, 0, 0);
    if (result || mach_port_type(mach_task_self_, port, &type) || type != 0x10000) return 2;
    unsigned char bytes[512] __attribute__((aligned(8))) = {0};
    result = mach_msg(bytes, 2 | 0x100, 0, sizeof(bytes), inbox, 2000, 0);
    struct transfer *received = (void *)bytes;
    if (result || received->header.id != 4242 || received->count != 1 ||
        received->port.disposition != 16 ||
        mach_port_type(mach_task_self_, received->port.name, &type) || !(type & 0x20000)) return 3;
    printf("Actual MOVE_RECEIVE copied out: sender=%u received=%u type=0x%x\n",
           port, received->port.name, type); fflush(0);
    mach_msg_destroy(bytes);
    result = mach_port_type(mach_task_self_, port, &type);
    printf("Actual transferred receive destroyed: result=%d type=0x%x\n", result, type); fflush(0);
    if (result || type != 0x100000) return 4;
    return mach_port_destroy(mach_task_self_, inbox);
}

int main(int argc, char **argv)
{
    int raw_possible = argc == 2 && !strcmp(argv[1], "--raw-send-possible");
    int raw = raw_possible || (argc == 2 && !strcmp(argv[1], "--raw"));
    int serial = argc == 2 && !strcmp(argv[1], "--dispatch-serial");
    int immediate = argc == 2 && !strcmp(argv[1], "--dispatch-immediate");
    int transferred = argc == 2 && !strcmp(argv[1], "--dispatch-transfer");
    if (!raw && !transferred && !serial && !immediate && !(argc == 2 && !strcmp(argv[1], "--dispatch"))) return 2;
    int64_t timeout_ns = 2000000000;
    const char *timeout_text = getenv("XSIM_SEND_DEAD_TIMEOUT_MS");
    if (timeout_text) {
        char *end = 0;
        long milliseconds = strtol(timeout_text, &end, 10);
        if (end == timeout_text || *end || milliseconds < 1 || milliseconds > 60000) return 2;
        timeout_ns = milliseconds * 1000000;
    }
    printf("Original Simulator send-dead component entered main: mode=%s\n", argv[1]); fflush(0);
    printf("Diagnostic original dispatch callback deadline: milliseconds=%lld\n", (long long)(timeout_ns / 1000000)); fflush(0);
    if (!xsim_apple_image_uuid(dispatch_source_create, "8948e8b2e9bf3980a7bff8ce51b8768d")) return 13;
    printf("Original libdispatch image verified: UUID=8948e8b2e9bf3980a7bff8ce51b8768d\n"); fflush(0);
    uint32_t port = 0;
    if (mach_port_allocate(mach_task_self_, 1, &port) ||
        mach_port_insert_right(mach_task_self_, port, port, 20)) return 3;
    if (raw) {
        uint32_t notify = 0, previous = 0;
        if (mach_port_allocate(mach_task_self_, 1, &notify)) return 4;
        int kind = raw_possible ? 66 : 72;
        int result = mach_port_request_notification(mach_task_self_, port, kind, 0, notify, 21, &previous);
        printf("Actual dead-name request: kind=%d result=%d previous=%u port=%u notify=%u\n",
               kind, result, previous, port, notify); fflush(0);
        if (result || previous || drop_receive(port, 0)) return 5;
        uint32_t message[128] = {0};
        result = mach_msg(message, 2 | 0x100 | 0x03000000, 0, sizeof(message), notify, 2000, 0);
        printf("Actual dead-name receive: result=0x%x id=%u size=%u name=%u\n",
               result, message[5], message[1], message[8]); fflush(0);
        if (result || message[5] != 72 || message[1] != 36 || message[8] != port) return 6;
        printf("Actual kernel notification trailer: type=%u size=%u audit=%u,%u,%u,%u,%u,%u,%u,%u\n",
               message[9], message[10], message[14], message[15], message[16], message[17],
               message[18], message[19], message[20], message[21]); fflush(0);
        if (message[9] || message[10] < 52) return 14;
        for (unsigned i = 14; i < 22; ++i) if (message[i]) return 14;
        if (mach_port_deallocate(mach_task_self_, port) ||
            mach_port_deallocate(mach_task_self_, port) || mach_port_destroy(mach_task_self_, notify)) return 7;
        return 0;
    }
    void *registered = dispatch_semaphore_create(0), *dead = dispatch_semaphore_create(0);
    void *canceled = dispatch_semaphore_create(0);
    void *queue = serial ? dispatch_queue_create("org.xsim.display.send-dead", 0) : 0;
    void *source = dispatch_source_create(&_dispatch_source_type_mach_send, port, 1, queue);
    if (!source) return 8;
    dispatch_source_set_registration_handler(source, ^{
        printf("Actual original dispatch source registered: port=%u\n", port); fflush(0);
        dispatch_semaphore_signal(registered);
    });
    dispatch_source_set_event_handler(source, ^{
        printf("Actual original dispatch send-dead callback: port=%u data=%lu\n",
               port, dispatch_source_get_data(source)); fflush(0);
        dispatch_semaphore_signal(dead);
        dispatch_source_cancel(source);
    });
    dispatch_source_set_cancel_handler(source, ^{
        printf("Actual original dispatch cancellation callback: port=%u\n", port); fflush(0);
        dispatch_semaphore_signal(canceled);
    });
    dispatch_activate(source);
    printf("Actual original dispatch source activated: port=%u\n", port); fflush(0);
    long waited = immediate ? 0 : dispatch_semaphore_wait(registered, dispatch_time(0, timeout_ns));
    printf("Actual original dispatch registration wait=%ld\n", waited); fflush(0);
    if (waited || drop_receive(port, transferred)) return 9;
    waited = dispatch_semaphore_wait(dead, dispatch_time(0, timeout_ns));
    printf("Actual original dispatch send-dead wait=%ld\n", waited); fflush(0);
    if (waited) return 10;
    waited = dispatch_semaphore_wait(canceled, dispatch_time(0, timeout_ns));
    printf("Actual original dispatch cancellation wait=%ld\n", waited); fflush(0);
    if (waited) return 11;
    if (mach_port_deallocate(mach_task_self_, port)) return 12;
    dispatch_release(source); dispatch_release(registered);
    dispatch_release(dead); dispatch_release(canceled);
    if (queue) dispatch_release(queue);
    return 0;
}
