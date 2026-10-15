/* Fixture-only public-import trace. Never install as a production provider.
 * These are the public Mach C ABIs, not the packed mach_msg2 trap ABI.
 * Hooks forward once, preserve errno, and never inspect message buffers. */
#include "apple_image.h"
#include <stdatomic.h>
extern int printf(const char *, ...), fflush(void *), *__error(void);
extern void *pthread_self(void);
extern uint32_t pthread_mach_thread_np(void *);
extern int pthread_main_np(void);
extern void *dlsym(void *, const char *);
static int (*linux_bridge)(int, long, long, long, long, long, long);
extern int mach_msg(void *, uint32_t, uint32_t, uint32_t, uint32_t, uint32_t, uint32_t);
extern int mk_timer_arm(uint32_t, uint64_t);
extern int mach_port_insert_member(uint32_t, uint32_t, uint32_t);
static int trace_message(void *, uint32_t, uint32_t, uint32_t, uint32_t, uint32_t, uint32_t);
static int trace_timer(uint32_t, uint64_t);
static int trace_member(uint32_t, uint32_t, uint32_t);
#define INTERPOSE(name, replacement, original) \
    __attribute__((used, section("__DATA,__interpose"))) \
    static struct { const void *hook; __typeof__(&(original)) forward; } name = {replacement, original}
INTERPOSE(message_entry, trace_message, mach_msg);
INTERPOSE(timer_entry, trace_timer, mk_timer_arm);
INTERPOSE(member_entry, trace_member, mach_port_insert_member);
#define ORIGINAL(entry) (((volatile __typeof__(entry) *)&(entry))->forward)
static _Atomic unsigned enabled;
static _Atomic uint64_t counts[3][2];
static int main_tid;
static const char *names[] = {"mach_msg", "mk_timer_arm", "mach_port_insert_member"};

/* The pinned Linux bridge issues raw syscalls without Darwin errno translation.
 * Only gettid, monotonic clock_gettime, and write are used. No Mach or allocation
 * call occurs in this logging path. One write emits each bounded record. */
static long raw(int number, long a, long b, long c)
{
    return linux_bridge(number, a, b, c, 0, 0, 0);
}
struct line { char bytes[768]; unsigned used; };
static void word(struct line *line, const char *value)
{
    while (*value && line->used < sizeof(line->bytes)-1) line->bytes[line->used++] = *value++;
}
static void number(struct line *line, uint64_t value)
{
    char reverse[20]; unsigned n = 0;
    do { reverse[n++] = '0' + value % 10; value /= 10; } while (value);
    while (n && line->used < sizeof(line->bytes)-1) line->bytes[line->used++] = reverse[--n];
}
static void field(struct line *line, const char *key, uint64_t value)
{
    word(line, " "); word(line, key); word(line, "="); number(line, value);
}
struct call { uint64_t index; int tid; unsigned group, log; };
static struct call begin(unsigned api)
{
    struct call call = {0};
    if (!atomic_load_explicit(&enabled, memory_order_acquire)) return call;
    call.tid = (int)raw(186, 0, 0, 0);
    call.group = call.tid == main_tid ? 0 : 1;
    call.index = atomic_fetch_add_explicit(&counts[api][call.group], 1, memory_order_relaxed)+1;
    call.log = call.index <= (call.group ? 16 : 64);
    return call;
}
static void record(unsigned api, struct call call, unsigned returning,
                   const uint64_t *arguments, unsigned n, int result, int error)
{
    if (!call.log) return;
    struct { long seconds, nanoseconds; } now = {0};
    long clock_result = raw(228, 1, (long)&now, 0);
    struct line line; line.used = 0;
    word(&line, "mach_trace api="); word(&line, names[api]);
    word(&line, returning ? " phase=return" : " phase=entry");
    field(&line, "id", call.index); field(&line, "linux_tid", (unsigned)call.tid);
    field(&line, "main", !call.group);
    field(&line, "clock_ok", clock_result == 0);
    field(&line, "monotonic_ns", (uint64_t)now.seconds*1000000000+(uint64_t)now.nanoseconds);
    static const char *keys[3][6] = {
        {"options", "send_size", "receive_size", "receive_name", "timeout", "notify"},
        {"name", "absolute_expiration"}, {"task", "member", "port_set"}
    };
    for (unsigned i = 0; i < n; ++i) field(&line, keys[api][i], arguments[i]);
    if (returning) field(&line, "result_bits", (uint32_t)result);
    field(&line, "errno_bits", (uint32_t)error);
    word(&line, "\n");
    (void)raw(1, 2, (long)line.bytes, line.used);
}
static int trace_message(void *msg, uint32_t options, uint32_t send_size,
                         uint32_t receive_size, uint32_t receive_name,
                         uint32_t timeout, uint32_t notify)
{
    if (!atomic_load_explicit(&enabled, memory_order_acquire))
        return ORIGINAL(message_entry)(msg, options, send_size, receive_size, receive_name, timeout, notify);
    int saved = *__error(); struct call call = begin(0);
    uint64_t args[] = {options, send_size, receive_size, receive_name, timeout, notify};
    record(0, call, 0, args, 6, 0, saved); *__error() = saved;
    int result = ORIGINAL(message_entry)(msg, options, send_size, receive_size, receive_name, timeout, notify);
    saved = *__error(); record(0, call, 1, args, 6, result, saved); *__error() = saved;
    return result;
}
static int trace_timer(uint32_t name, uint64_t expiration)
{
    if (!atomic_load_explicit(&enabled, memory_order_acquire)) return ORIGINAL(timer_entry)(name, expiration);
    int saved = *__error(); struct call call = begin(1); uint64_t args[] = {name, expiration};
    record(1, call, 0, args, 2, 0, saved); *__error() = saved;
    int result = ORIGINAL(timer_entry)(name, expiration);
    saved = *__error(); record(1, call, 1, args, 2, result, saved); *__error() = saved;
    return result;
}
static int trace_member(uint32_t task, uint32_t member, uint32_t set)
{
    if (!atomic_load_explicit(&enabled, memory_order_acquire)) return ORIGINAL(member_entry)(task, member, set);
    int saved = *__error(); struct call call = begin(2); uint64_t args[] = {task, member, set};
    record(2, call, 0, args, 3, 0, saved); *__error() = saved;
    int result = ORIGINAL(member_entry)(task, member, set);
    saved = *__error(); record(2, call, 1, args, 3, result, saved); *__error() = saved;
    return result;
}
static int identity(const char *name, const void *address, unsigned bridge)
{
    struct xsim_dl_info image = {0};
    const char *uuids[] = {"ada05cf3acfd380b8c1a3444bab7b1a4", "4c4c447155553144a1d67e38dd16fa36",
                           "de5bc717ca5d39e193900d5d1d9b61fd"};
    if (!dladdr(address, &image)) return 0;
    for (unsigned i = 0; i < (bridge ? 1u : 3u); ++i) {
        if (!xsim_apple_image_uuid(address, uuids[i])) continue;
        printf("mach_trace target=%s path=%s uuid=%s verified=1\n", name, image.path, uuids[i]); fflush(0);
        return 1;
    }
    printf("mach_trace target=%s path=%s verified=0\n", name, image.path); fflush(0);
    return 0;
}
int xsim_mach_trace_enable(void)
{
    if (atomic_load_explicit(&enabled, memory_order_acquire)) return 0;
    linux_bridge = dlsym((void *)(intptr_t)-2, "__linux_syscall");
    if (!linux_bridge) return 1;
    if (!identity("mach_msg", ORIGINAL(message_entry), 0) ||
        !identity("mk_timer_arm", ORIGINAL(timer_entry), 0) ||
        !identity("mach_port_insert_member", ORIGINAL(member_entry), 0) ||
        !identity("__linux_syscall", linux_bridge, 1)) return 1;
    main_tid = (int)raw(186, 0, 0, 0);
    unsigned port = pthread_mach_thread_np(pthread_self());
    int is_main = pthread_main_np();
    if (main_tid <= 0 || !port || !is_main) return 2;
    printf("mach_trace enabled main_linux_tid=%d main_darwin_port=%u main=%d per_api_main_limit=64 per_api_other_limit=16\n", main_tid, port, is_main); fflush(0);
    atomic_store_explicit(&enabled, 1, memory_order_release);
    return 0;
}
void xsim_mach_trace_summary(void)
{
    atomic_store_explicit(&enabled, 0, memory_order_release);
    for (unsigned api = 0; api < 3; ++api)
        printf("mach_trace summary api=%s main_calls=%llu other_calls=%llu\n", names[api],
               (unsigned long long)atomic_load_explicit(&counts[api][0], memory_order_relaxed),
               (unsigned long long)atomic_load_explicit(&counts[api][1], memory_order_relaxed));
    fflush(0);
}
