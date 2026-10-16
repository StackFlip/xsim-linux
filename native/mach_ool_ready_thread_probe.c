#include <stdint.h>
#include <stddef.h>

struct event64 {
    uint64_t ident;
    int16_t filter;
    uint16_t flags;
    uint32_t fflags;
    int64_t data;
    uint64_t udata, ext[2];
};
struct readiness { uint64_t tid; uint32_t mach_port; int32_t error; };
struct helper_fds { int ready; int release; };
extern uint32_t mach_task_self_;
extern uint32_t mach_thread_self(void);
extern int mach_port_allocate(uint32_t, int, uint32_t *);
extern int mach_port_insert_right(uint32_t, uint32_t, uint32_t, int);
extern int mach_port_destroy(uint32_t, uint32_t);
extern int mach_port_deallocate(uint32_t, uint32_t);
extern int mach_vm_allocate(uint32_t, uint64_t *, uint64_t, int);
extern int mach_vm_deallocate(uint32_t, uint64_t, uint64_t);
extern int mach_msg(void *, uint32_t, uint32_t, uint32_t, uint32_t, uint32_t, uint32_t);
extern int kqueue(void);
extern int kevent64(int, const struct event64 *, int, struct event64 *, int, unsigned int, const void *);
extern int pipe(int *), close(int), getpid(void), printf(const char *, ...), fflush(void *);
extern long read(int, void *, unsigned long), write(int, const void *, unsigned long);
extern int *__error(void);
extern int pthread_create(void **, const void *, void *(*)(void *), void *);
extern int pthread_join(void *, void **);
extern int pthread_threadid_np(void *, uint64_t *);

static int transfer(int fd, void *buffer, unsigned long length, int sending) {
    unsigned long offset = 0;
    while (offset < length) {
        long n = sending ? write(fd, (char *)buffer + offset, length - offset)
                         : read(fd, (char *)buffer + offset, length - offset);
        if (n < 0 && *__error() == 4) continue;
        if (n <= 0) return 1;
        offset += (unsigned long)n;
    }
    return 0;
}

static void *ready_helper(void *argument) {
    struct helper_fds *fds = argument;
    struct readiness ready = {0};
    ready.error = pthread_threadid_np(0, &ready.tid);
    ready.mach_port = mach_thread_self();
    if (!ready.mach_port) ready.error = ready.error ? ready.error : 1;
    if (ready.mach_port) {
        int error = mach_port_deallocate(mach_task_self_, ready.mach_port);
        if (error) ready.error = error;
    }
    if (transfer(fds->ready, &ready, sizeof(ready), 1)) return (void *)(uintptr_t)1;
    // Keep this registered, distinct client alive in an ordinary interruptible
    // read until the receive attempt completes. The selector remains unchanged.
    char release = 0;
    if (transfer(fds->release, &release, 1, 0) || release != 'Q') return (void *)(uintptr_t)2;
    return 0;
}

int main(void) {
    unsigned char buffer[32768] = {0};
    uint32_t port = 0;
    int result = mach_port_allocate(mach_task_self_, 1, &port);
    if (result || mach_port_insert_right(mach_task_self_, port, port, 20)) return 1;
    int queue = kqueue();
    if (queue < 0) return 2;
    struct event64 change = {
        .ident = port, .filter = -8, .flags = 1 | 0x20,
        .fflags = 0x0700080e, .udata = 0x331122,
        .ext = {(uintptr_t)buffer, sizeof(buffer)}
    }, actual = {0};
    result = kevent64(queue, &change, 1, 0, 0, 0, 0);
    printf("registered pid=%d port=%u queue=%d result=%d buffer=explicit size=32768\n", getpid(), port, queue, result);
    fflush(0);
    if (result) return 3;

    struct __attribute__((packed, aligned(4))) {
        uint32_t bits, size, remote, local, voucher, id, count;
        uint64_t address;
        uint8_t dealloc, copy, pad, type;
        uint32_t length;
        uint32_t name, pad1;
        uint16_t pad2;
        uint8_t disposition, porttype;
    } request = {0};
    uint64_t address = 0;
    if (mach_vm_allocate(mach_task_self_, &address, 24576, 1)) return 4;
    for (int i = 0; i < 24576; ++i) ((unsigned char *)(uintptr_t)address)[i] = (unsigned char)(i * 17 + 5);
    request.bits = 0x80000013;
    request.size = sizeof(request);
    request.remote = port;
    request.id = 0x3302;
    request.count = 2;
    request.address = address;
    request.dealloc = 1;
    request.copy = 1;
    request.type = 1;
    request.length = 24576;
    request.name = port;
    request.disposition = 19;
    result = mach_msg(&request, 1 | 0x10, sizeof(request), 0, 0, 1000, 0);
    printf("sent result=%d complex=1 OOL_id=0x3302\n", result);
    fflush(0);
    if (result) return 5;

    int ready_pipe[2], release_pipe[2];
    if (pipe(ready_pipe) || pipe(release_pipe)) return 6;
    struct helper_fds fds = {ready_pipe[1], release_pipe[0]};
    void *helper = 0;
    result = pthread_create(&helper, 0, ready_helper, &fds);
    if (result) return 7;
    struct readiness ready = {0};
    uint64_t main_tid = 0;
    int main_tid_error = pthread_threadid_np(0, &main_tid);
    int ready_error = transfer(ready_pipe[0], &ready, sizeof(ready), 0);
    int alternate_ready = !ready_error && !ready.error && ready.mach_port &&
                          !main_tid_error && ready.tid && main_tid && ready.tid != main_tid;
    printf("alternate_ready=%d helper_error=%d main_tid=%llu helper_tid=%llu helper_mach_registration=%d\n",
           alternate_ready, ready.error, (unsigned long long)main_tid,
           (unsigned long long)ready.tid, ready.mach_port != 0);
    fflush(0);

    int exact = 0;
    if (alternate_ready) {
        struct { long sec, nsec; } timeout = {2, 0};
        result = kevent64(queue, 0, 0, &actual, 1, 0, &timeout);
        uint32_t *answer = (void *)(uintptr_t)actual.ext[0];
        uint32_t count = 0, length = 0;
        uint64_t received_address = 0;
        if (result == 1 && actual.ident == port && actual.filter == -8 && !actual.fflags &&
            answer && answer[5] == 0x3302) {
            unsigned char *raw = (void *)answer;
            __builtin_memcpy(&count, raw + 24, 4);
            __builtin_memcpy(&received_address, raw + 28, 8);
            __builtin_memcpy(&length, raw + 40, 4);
            exact = count == 2 && length == 24576 && received_address;
            if (exact) for (int i = 0; i < 24576; ++i)
                if (((unsigned char *)(uintptr_t)received_address)[i] != (unsigned char)(i * 17 + 5)) exact = 0;
            if (received_address && length && mach_vm_deallocate(mach_task_self_, received_address, length)) exact = 0;
        }
        printf("received count=%d ident=%llu filter=%d fflags=%#x bytes=%llu complex_ool_exact=%d descriptors=%u ool_bytes=%u\n",
               result, (unsigned long long)actual.ident, actual.filter, actual.fflags,
               (unsigned long long)actual.ext[1], exact, count, length);
        fflush(0);
    }
    char release = 'Q';
    int release_error = transfer(release_pipe[1], &release, 1, 1);
    void *helper_result = 0;
    int join_error = pthread_join(helper, &helper_result);
    change.flags = 2;
    int delete_error = kevent64(queue, &change, 1, 0, 0, 0, 0);
    int close_error = close(queue) | close(ready_pipe[0]) | close(ready_pipe[1]) |
                      close(release_pipe[0]) | close(release_pipe[1]);
    int destroy_error = mach_port_destroy(mach_task_self_, port);
    int cleanup = !release_error && !join_error && !helper_result && !delete_error && !close_error && !destroy_error;
    printf("helper_join=%d helper_result=%llu cleanup=%d selection_identity_unobserved=1\n",
           join_error, (unsigned long long)(uintptr_t)helper_result, cleanup);
    fflush(0);
    return alternate_ready && exact && cleanup ? 0 : 8;
}
