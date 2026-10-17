/* Public port-set readiness must report the member without consuming its message. */
#include <stdint.h>
#include <stddef.h>

extern uint32_t mach_task_self_;
extern int mach_port_allocate(uint32_t, int, uint32_t *);
extern int mach_port_insert_right(uint32_t, uint32_t, uint32_t, int);
extern int mach_port_move_member(uint32_t, uint32_t, uint32_t);
extern int mach_port_get_attributes(uint32_t, uint32_t, int, void *, uint32_t *);
extern int mach_port_destroy(uint32_t, uint32_t);
extern int mach_msg(void *, uint32_t, uint32_t, uint32_t, uint32_t, uint32_t, uint32_t);
extern int kqueue(void), close(int), printf(const char *, ...), fflush(void *);
extern int pthread_create(void **, const void *, void *(*)(void *), void *);
extern int pthread_join(void *, void **);
struct timespec { long sec, nsec; };
extern int nanosleep(const struct timespec *, struct timespec *);
struct event64 {
    uint64_t ident;
    int16_t filter;
    uint16_t flags;
    uint32_t fflags;
    int64_t data;
    uint64_t udata, ext[2];
};
extern int kevent64(int, const struct event64 *, int, struct event64 *, int,
                    unsigned int, const struct timespec *);
struct receive_status {
    uint32_t sets, sequence, make_send_count, queue_limit, queued_messages;
    uint32_t send_once, send_rights, deleted_request, no_senders_request, flags;
};
struct message {
    uint32_t bits, size, remote, local, voucher, id;
    uint64_t payload;
    unsigned char trailer[64];
};
_Static_assert(offsetof(struct message, trailer) == 32, "public Mach message ABI");
static int send_result;

static int send_message(uint32_t port) {
    struct message message = {
        .bits = 19, .size = 32, .remote = port,
        .id = 0x5337, .payload = UINT64_C(0x1020304050607080)
    };
    return mach_msg(&message, 1 | 0x10, 32, 0, 0, 1000, 0);
}

static void *delayed_sender(void *argument) {
    struct timespec delay = {0, 100000000};
    if (nanosleep(&delay, 0)) return (void *)(uintptr_t)1;
    send_result = send_message((uint32_t)(uintptr_t)argument);
    return 0;
}

static int status(uint32_t port, uint32_t sets, uint32_t queued) {
    struct receive_status actual = {0};
    uint32_t count = sizeof(actual) / sizeof(uint32_t);
    int result = mach_port_get_attributes(mach_task_self_, port, 2, &actual, &count);
    printf("receive_status result=%d count=%u sets=%u queued=%u expected_sets=%u expected_queued=%u\n",
           result, count, actual.sets, actual.queued_messages, sets, queued);
    fflush(0);
    return result || count != 10 || actual.sets != sets || actual.queued_messages != queued;
}

static int one_case(int delayed) {
    uint32_t port = 0, set = 0;
    int result = mach_port_allocate(mach_task_self_, 1, &port);
    if (result || mach_port_insert_right(mach_task_self_, port, port, 20) ||
        mach_port_allocate(mach_task_self_, 3, &set) ||
        mach_port_move_member(mach_task_self_, port, set)) return 1;
    int queue = kqueue();
    if (queue < 0) return 2;
    struct event64 change = {.ident = set, .filter = -8, .flags = 1 | 0x20, .udata = 0x5751};
    struct event64 actual = {0};
    struct timespec timeout = {3, 0}, immediate = {0, 0};
    void *thread = 0, *thread_result = 0;
    send_result = 0;
    if (!delayed && send_message(port)) return 3;
    result = kevent64(queue, &change, 1, 0, 0, 0, 0);
    printf("registered delayed=%d result=%d set=%u member=%u flags=0x%x fflags=0\n",
           delayed, result, set, port, change.flags);
    fflush(0);
    if (result || status(port, 1, delayed ? 0 : 1)) return 4;
    if (delayed && pthread_create(&thread, 0, delayed_sender, (void *)(uintptr_t)port)) return 5;
    result = kevent64(queue, 0, 0, &actual, 1, 0, &timeout);
    if (delayed && (pthread_join(thread, &thread_result) || thread_result || send_result)) return 6;
    int exact = result == 1 && actual.ident == set && actual.filter == -8 &&
                actual.fflags == 0 && actual.data == port && actual.udata == change.udata;
    printf("readiness delayed=%d result=%d ident=%llu member=%lld filter=%d flags=0x%x fflags=0x%x exact=%d\n",
           delayed, result, (unsigned long long)actual.ident, (long long)actual.data,
           actual.filter, actual.flags, actual.fflags, exact);
    fflush(0);
    if (!exact || status(port, 1, 1)) return 7;
    if (mach_port_move_member(mach_task_self_, port, 0) || status(port, 0, 1)) return 8;
    result = kevent64(queue, 0, 0, &actual, 1, 0, &immediate);
    printf("empty_set_poll delayed=%d result=%d\n", delayed, result);
    fflush(0);
    if (result != 0) return 9;
    struct message received = {0};
    result = mach_msg(&received, 2 | 0x100, 0, sizeof(received), port, 1000, 0);
    exact = result == 0 && received.size == 32 && received.id == 0x5337 &&
            received.payload == UINT64_C(0x1020304050607080);
    printf("actual_receive delayed=%d result=%d exact=%d\n", delayed, result, exact);
    fflush(0);
    if (!exact || status(port, 0, 0)) return 10;
    change.flags = 2;
    if (kevent64(queue, &change, 1, 0, 0, 0, 0) || close(queue) ||
        mach_port_destroy(mach_task_self_, port) || mach_port_destroy(mach_task_self_, set)) return 11;
    printf("cleanup delayed=%d complete=1\n", delayed);
    fflush(0);
    return 0;
}

int main(void) {
    for (int delayed = 0; delayed != 2; ++delayed) {
        int result = one_case(delayed);
        if (result) return result;
    }
    return 0;
}
