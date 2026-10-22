/* Original IOKit system-power registration through a whole sleep cycle.
 *
 * Calls original IOKit as original SystemWake does (SystemWake 10d3b401, VM
 * 0x505f-0x507b): IORegisterForSystemPower, then IONotificationPortSetDispatchQueue
 * on a serial queue, so original IOKit's own dispatcher (VM 0x7752) parses each
 * notification and calls back. On kIOMessageSystemWillSleep it answers with
 * IOAllowPowerChange or IOCancelPowerChange, or not at all, as asked. Teardown
 * is SystemWake's: IODeregisterForSystemPower, IONotificationPortDestroy,
 * IOServiceClose. A test driver outside the container supplies the events.
 *
 * Usage: iokit_power_lifecycle_probe_sim MODE [SECONDS]
 *   cycle-allow, cycle-cancel, cycle-none  wait for WillSleep, answer, then wait
 *                                          for WillPowerOn and HasPoweredOn
 *   deregistered                           deregister at once, keep the
 *                                          connection, expect no callback
 *   exit-registered                        exit right after registering, with
 *                                          no teardown (task death)
 *   require-null                           IORegisterForSystemPower must
 *                                          return no connection
 *   steps                                  the calls IORegisterForSystemPower
 *                                          makes (IOKit VM 0xb025), one at a
 *                                          time with each result printed
 *   dispatch-control                       only the libdispatch warm-up below,
 *                                          no IOKit: the port names libdispatch
 *                                          itself leaves
 *   raw-open, raw-open-small               the request original
 *                                          io_service_open_extended builds
 *                                          (IOKit VM 0x7126c), sent with the
 *                                          classic mach_msg trap and a 256- or
 *                                          60-byte reply buffer; prints the
 *                                          reply bytes
 * Exit codes: 0 the mode's expectation held, 1 it did not, 2 the loaded IOKit
 * is not the expected image, 64 usage.
 */
#include <stddef.h>
#include <stdint.h>

typedef struct { const char *dli_fname; void *dli_fbase; const char *dli_sname; void *dli_saddr; } Dl_info;
typedef struct IONotificationPort *IONotificationPortRef;
typedef void (*IOServiceInterestCallback)(void *, uint32_t, uint32_t, void *);
typedef void *dispatch_queue_t;
typedef void *dispatch_semaphore_t;

extern uint32_t mach_task_self_;
extern uint32_t mach_host_self(void);
extern int host_get_io_master(uint32_t, uint32_t *);
extern int mach_port_type(uint32_t, uint32_t, uint32_t *);
extern int mach_port_deallocate(uint32_t, uint32_t);
extern int mach_port_names(uint32_t, uint32_t **, uint32_t *, uint32_t **, uint32_t *);
extern int vm_deallocate(uint32_t, uintptr_t, uintptr_t);
extern int task_threads(uint32_t, uint32_t **, uint32_t *);
extern int mach_port_kobject(uint32_t, uint32_t, uint32_t *, uint64_t *);
extern int dladdr(const void *, Dl_info *);
extern int memcmp(const void *, const void *, size_t);
extern int strcmp(const char *, const char *);
extern int atoi(const char *);
extern int getpid(void);
extern int usleep(unsigned int);
extern void _exit(int);
extern int printf(const char *, ...), fflush(void *);

extern dispatch_queue_t dispatch_queue_create(const char *, void *);
extern dispatch_semaphore_t dispatch_semaphore_create(long);
extern long dispatch_semaphore_signal(dispatch_semaphore_t);
extern long dispatch_semaphore_wait(dispatch_semaphore_t, uint64_t);
extern uint64_t dispatch_time(uint64_t, int64_t);
extern void dispatch_sync_f(dispatch_queue_t, void *, void (*)(void *));
extern const struct dispatch_source_type_s _dispatch_source_type_mach_recv;
extern void *dispatch_source_create(const struct dispatch_source_type_s *, uintptr_t, uintptr_t, dispatch_queue_t);
extern void dispatch_source_set_event_handler_f(void *, void (*)(void *));
extern void dispatch_source_set_cancel_handler_f(void *, void (*)(void *));
extern void dispatch_set_context(void *, void *);
extern void dispatch_activate(void *);
extern void dispatch_source_cancel(void *);
extern void dispatch_release(void *);
extern int mach_port_allocate(uint32_t, uint32_t, uint32_t *);
extern int mach_port_mod_refs(uint32_t, uint32_t, uint32_t, int32_t);

extern uint32_t IORegisterForSystemPower(void *, IONotificationPortRef *, IOServiceInterestCallback, uint32_t *);
extern int IODeregisterForSystemPower(uint32_t *);
extern void IONotificationPortSetDispatchQueue(IONotificationPortRef, dispatch_queue_t);
extern void IONotificationPortDestroy(IONotificationPortRef);
extern uint32_t IONotificationPortGetMachPort(IONotificationPortRef);
extern int IOServiceClose(uint32_t);
extern int IOAllowPowerChange(uint32_t, intptr_t);
extern uint32_t IORegistryEntryFromPath(uint32_t, const char *);
extern IONotificationPortRef IONotificationPortCreate(uint32_t);
extern int IOServiceOpen(uint32_t, uint32_t, uint32_t, uint32_t *);
extern int IOServiceAddInterestNotification(IONotificationPortRef, uint32_t, const char *, IOServiceInterestCallback, void *, uint32_t *);
extern int IOObjectRelease(uint32_t);
extern int mach_msg(void *, int, uint32_t, uint32_t, uint32_t, uint32_t, uint32_t);
extern uint32_t mig_get_reply_port(void);
extern void mig_dealloc_reply_port(uint32_t);
extern int IOCancelPowerChange(uint32_t, intptr_t);

enum { LC_UUID = 0x1b, PORT_TYPE_RECEIVE = 0x20000 };
enum { ANSWER_ALLOW, ANSWER_CANCEL, ANSWER_NONE };
static const uint32_t WILL_SLEEP = 0xe0000280u, WILL_POWER_ON = 0xe0000320u, HAS_POWERED_ON = 0xe0000300u;
static const unsigned char IOKIT_UUID[16] = {0x1b,0xf4,0x81,0xcd,0xb4,0xff,0x35,0x9b,0xbe,0xee,0xe9,0xec,0x17,0xc6,0xef,0x3c};
static const uintptr_t REGISTER_VM = 0xb025;
static const int64_t NSEC_PER_SEC = 1000000000;

static uint32_t connection;
static int answer, callbacks, will_sleep, will_power_on, has_powered_on, other_messages;
static dispatch_semaphore_t slept, woke;

static void power_callback(void *refcon, uint32_t service, uint32_t type, void *argument)
{
    ++callbacks;
    printf("callback refcon=%p service=%u type=%#x argument=%#lx\n", refcon, service, type, (unsigned long)argument);
    if (type == WILL_SLEEP) {
        ++will_sleep;
        if (answer == ANSWER_NONE) {
            printf("answer none token=%#lx\n", (unsigned long)argument);
        } else {
            int result = answer == ANSWER_ALLOW ? IOAllowPowerChange(connection, (intptr_t)argument)
                                                : IOCancelPowerChange(connection, (intptr_t)argument);
            printf("answer %s token=%#lx kr=%#x\n", answer == ANSWER_ALLOW ? "IOAllowPowerChange" : "IOCancelPowerChange",
                   (unsigned long)argument, result);
        }
        dispatch_semaphore_signal(slept);
    } else if (type == WILL_POWER_ON) {
        ++will_power_on;
    } else if (type == HAS_POWERED_ON) {
        ++has_powered_on;
        dispatch_semaphore_signal(woke);
    } else {
        ++other_messages;
    }
    fflush(0);
}

static const unsigned char *image_uuid(const void *base)
{
    const uint32_t *header = base;
    if (header[0] != 0xfeedfacfu || header[1] != 0x01000007u) return 0;
    const unsigned char *command = (const unsigned char *)base + 32;
    for (uint32_t i = 0; i < header[4]; ++i) {
        const uint32_t *fields = (const uint32_t *)command;
        if (fields[0] == LC_UUID && fields[1] == 24) return command + 8;
        command += fields[1];
    }
    return 0;
}

enum { SNAPSHOT_MAX = 512 };
static uint32_t snapshot_names[SNAPSHOT_MAX], snapshot_types[SNAPSHOT_MAX], snapshot_count;

/* Counts this task's port names. With remember, keeps them; otherwise lists
 * each name that appeared or disappeared since the remembered set. An added
 * name is marked thread=1 when task_threads returns it (a live thread's
 * port), with its kernel object type when the kernel answers
 * mach_port_kobject (IOKit objects are types 29 and 30). */
static void port_names_report(const char *when, int remember)
{
    uint32_t *names = 0, *types = 0, count = 0, type_count = 0, receive = 0;
    int result = mach_port_names(mach_task_self_, &names, &count, &types, &type_count);
    for (uint32_t i = 0; !result && i < type_count; ++i) receive += (types[i] & PORT_TYPE_RECEIVE) != 0;
    printf("port_names when=%s kr=%#x names=%u receive_rights=%u\n", when, result, count, receive);
    if (!result && remember) {
        snapshot_count = count < SNAPSHOT_MAX ? count : SNAPSHOT_MAX;
        for (uint32_t i = 0; i < snapshot_count; ++i) {
            snapshot_names[i] = names[i];
            snapshot_types[i] = types[i];
        }
    } else if (!result) {
        uint32_t *threads = 0, thread_count = 0;
        int threads_result = task_threads(mach_task_self_, &threads, &thread_count);
        printf("threads when=%s kr=%#x count=%u\n", when, threads_result, thread_count);
        for (uint32_t i = 0; i < count; ++i) {
            uint32_t j = 0;
            while (j < snapshot_count && snapshot_names[j] != names[i]) ++j;
            if (j == snapshot_count) {
                int thread = 0;
                for (uint32_t k = 0; !threads_result && k < thread_count; ++k) thread |= threads[k] == names[i];
                uint32_t kotype = 0;
                uint64_t address = 0;
                int kobject_result = mach_port_kobject(mach_task_self_, names[i], &kotype, &address);
                printf("port_name_added when=%s name=%u type=%#x thread=%d kobject_kr=%#x kotype=%u\n", when, names[i],
                       types[i], thread, kobject_result, kotype);
            }
            else if (snapshot_types[j] != types[i])
                printf("port_name_changed when=%s name=%u type=%#x was=%#x\n", when, names[i], types[i], snapshot_types[j]);
        }
        for (uint32_t j = 0; j < snapshot_count; ++j) {
            uint32_t i = 0;
            while (i < count && names[i] != snapshot_names[j]) ++i;
            if (i == count) printf("port_name_removed when=%s name=%u type=%#x\n", when, snapshot_names[j], snapshot_types[j]);
        }
        for (uint32_t k = 0; !threads_result && k < thread_count; ++k) mach_port_deallocate(mach_task_self_, threads[k]);
        if (threads) vm_deallocate(mach_task_self_, (uintptr_t)threads, thread_count * sizeof(*threads));
    }
    fflush(0);
    if (names) vm_deallocate(mach_task_self_, (uintptr_t)names, count * sizeof(*names));
    if (types) vm_deallocate(mach_task_self_, (uintptr_t)types, type_count * sizeof(*types));
}

static void port_counts(const char *when)
{
    port_names_report(when, !strcmp(when, "before-register"));
}

static void nothing(void *context) { (void)context; }

static int wait_for(dispatch_semaphore_t semaphore, int seconds)
{
    return dispatch_semaphore_wait(semaphore, dispatch_time(0, seconds * NSEC_PER_SEC)) == 0;
}

static void release_receive(void *context)
{
    mach_port_mod_refs(mach_task_self_, (uint32_t)(uintptr_t)context, 1, -1);
}

/* The libdispatch machinery a registration uses, without IOKit: a mach-recv
 * source on the serial queue (as IONotificationPortSetDispatchQueue creates)
 * and timed waits on both semaphores. Names it leaves are part of the
 * before-register snapshot, so the registration's own delta stands alone. */
static void warm_dispatch(dispatch_queue_t queue)
{
    uint32_t port = 0;
    if (mach_port_allocate(mach_task_self_, 1, &port)) return;
    void *source = dispatch_source_create(&_dispatch_source_type_mach_recv, port, 0, queue);
    dispatch_set_context(source, (void *)(uintptr_t)port);
    dispatch_source_set_event_handler_f(source, nothing);
    dispatch_source_set_cancel_handler_f(source, release_receive);
    dispatch_activate(source);
    dispatch_semaphore_wait(slept, dispatch_time(0, NSEC_PER_SEC / 4));
    dispatch_semaphore_wait(woke, dispatch_time(0, NSEC_PER_SEC / 4));
    dispatch_source_cancel(source);
    dispatch_release(source);
    dispatch_sync_f(queue, 0, nothing);
    usleep(200000);
}

int main(int argc, char **argv)
{
    if (argc < 2) {
        printf("usage: %s cycle-allow|cycle-cancel|cycle-none|deregistered|exit-registered|require-null|steps|dispatch-control|raw-open|raw-open-small [SECONDS]\n", argv[0]);
        return 64;
    }
    const char *mode = argv[1];
    int seconds = argc > 2 ? atoi(argv[2]) : 30;
    int cycle = !strcmp(mode, "cycle-allow") || !strcmp(mode, "cycle-cancel") || !strcmp(mode, "cycle-none");
    if (!cycle && strcmp(mode, "deregistered") && strcmp(mode, "exit-registered") && strcmp(mode, "require-null") && strcmp(mode, "steps") && strcmp(mode, "raw-open") && strcmp(mode, "raw-open-small") && strcmp(mode, "dispatch-control")) {
        printf("unknown mode %s\n", mode);
        return 64;
    }
    answer = !strcmp(mode, "cycle-cancel") ? ANSWER_CANCEL : !strcmp(mode, "cycle-none") ? ANSWER_NONE : ANSWER_ALLOW;

    Dl_info iokit = {0};
    if (!dladdr((const void *)IORegisterForSystemPower, &iokit) || !iokit.dli_fbase) return 2;
    const unsigned char *uuid = image_uuid(iokit.dli_fbase);
    uintptr_t offset = (uintptr_t)IORegisterForSystemPower - (uintptr_t)iokit.dli_fbase;
    int identity = uuid && !memcmp(uuid, IOKIT_UUID, 16) && offset == REGISTER_VM;
    printf("identity pid=%d iokit=%s uuid_ok=%d register_offset=%#lx mode=%s seconds=%d\n", getpid(), iokit.dli_fname,
           uuid && !memcmp(uuid, IOKIT_UUID, 16), (unsigned long)offset, mode, seconds);
    fflush(0);
    if (!identity) return 2;

    uint32_t host = mach_host_self(), main_port = 0, main_type = 0;
    int main_result = host_get_io_master(host, &main_port);
    if (main_port) mach_port_type(mach_task_self_, main_port, &main_type);
    printf("host_get_io_master kr=%#x port=%u type=%#x\n", main_result, main_port, main_type);
    if (main_port) mach_port_deallocate(mach_task_self_, main_port);
    mach_port_deallocate(mach_task_self_, host);

    dispatch_queue_t queue = dispatch_queue_create("xsim.iokit-power-lifecycle", 0);
    slept = dispatch_semaphore_create(0);
    woke = dispatch_semaphore_create(0);
    if (!strcmp(mode, "dispatch-control")) {
        port_counts("before-register");
        warm_dispatch(queue);
        port_counts("after-teardown");
        printf("done dispatch-control\n");
        fflush(0);
        return 0;
    }
    warm_dispatch(queue);
    port_counts("before-register");

    if (!strcmp(mode, "raw-open") || !strcmp(mode, "raw-open-small")) {
        uint32_t entry = IORegistryEntryFromPath(0, "IOPower:/IOPowerConnection/IOPMrootDomain");
        uint32_t message[64] = {0}, reply_port = mig_get_reply_port();
        message[0] = 0x80001513u; message[1] = 0x50; message[2] = entry; message[3] = reply_port;
        message[5] = 2862; message[6] = 2; message[7] = mach_task_self_; message[9] = 0x00130000u;
        message[12] = 0x01000000u; message[15] = 1; message[18] = 1;
        uint32_t receive_size = !strcmp(mode, "raw-open") ? sizeof(message) : 0x3c;
        int result = mach_msg(message, 3, 0x50, receive_size, reply_port, 0, 0);
        printf("raw-open entry=%u reply_port=%u receive_size=%u kr=%#x bits=%#x size=%u remote=%u local=%u id=%u\n", entry,
               reply_port, receive_size, result, message[0], message[1], message[2], message[3], message[5]);
        printf("raw-open bytes");
        for (uint32_t i = 0; i < 20; ++i) printf(" %08x", message[i]);
        printf("\n");
        if (result) mig_dealloc_reply_port(reply_port);
        if (!result && (message[0] & 0x80000000u) && message[7]) {
            printf("raw-open connection=%u result=%#x\n", message[7], message[12]);
            IOServiceClose(message[7]);
        }
        if (entry) IOObjectRelease(entry);
        fflush(0);
        return result ? 1 : 0;
    }

    if (!strcmp(mode, "steps")) {
        IONotificationPortRef steps = IONotificationPortCreate(0);
        uint32_t entry = IORegistryEntryFromPath(0, "IOPower:/IOPowerConnection/IOPMrootDomain"), opened = 0, interest = 0;
        int open_result = entry ? IOServiceOpen(entry, mach_task_self_, 0, &opened) : -1;
        int interest_result = entry && steps ? IOServiceAddInterestNotification(steps, entry, "IOAppPowerStateInterest",
                                                                                power_callback, 0, &interest) : -1;
        printf("steps entry=%u open_kr=%#x connection=%u interest_kr=%#x notifier=%u\n", entry, open_result, opened,
               interest_result, interest);
        if (interest) IOObjectRelease(interest);
        if (opened) IOServiceClose(opened);
        if (entry) IOObjectRelease(entry);
        if (steps) IONotificationPortDestroy(steps);
        usleep(200000);
        port_counts("after-steps");
        fflush(0);
        return open_result == 0 && opened && interest_result == 0 && interest ? 0 : 1;
    }

    IONotificationPortRef notify = 0;
    uint32_t notifier = 0;
    connection = IORegisterForSystemPower((void *)(uintptr_t)0x7e57, &notify, power_callback, &notifier);
    printf("registered connection=%u notifier=%u notification_port=%u\n", connection, notifier,
           notify ? IONotificationPortGetMachPort(notify) : 0);
    port_counts("after-register");
    fflush(0);
    if (!strcmp(mode, "require-null")) {
        if (!connection) return 0;
        IODeregisterForSystemPower(&notifier);
        IONotificationPortDestroy(notify);
        IOServiceClose(connection);
        return 1;
    }
    if (!connection) return 1;
    IONotificationPortSetDispatchQueue(notify, queue);
    if (!strcmp(mode, "exit-registered")) {
        printf("exiting with the registration held\n");
        fflush(0);
        _exit(0);
    }

    int expected;
    if (cycle) {
        int got_sleep = wait_for(slept, seconds);
        printf("waited sleep=%d\n", got_sleep);
        fflush(0);
        int got_wake = got_sleep && wait_for(woke, seconds);
        dispatch_sync_f(queue, 0, nothing);
        printf("waited wake=%d\n", got_wake);
        expected = got_sleep && got_wake && will_sleep == 1 && will_power_on == 1 && has_powered_on == 1 && !other_messages;
    } else {
        int deregistered = IODeregisterForSystemPower(&notifier);
        printf("deregistered kr=%#x notifier=%u\n", deregistered, notifier);
        fflush(0);
        int got_sleep = wait_for(slept, seconds);
        dispatch_sync_f(queue, 0, nothing);
        printf("waited sleep=%d\n", got_sleep);
        expected = !got_sleep && !callbacks;
    }

    int deregister = IODeregisterForSystemPower(&notifier);
    IONotificationPortDestroy(notify);
    int closed = IOServiceClose(connection);
    dispatch_sync_f(queue, 0, nothing);
    usleep(200000);
    printf("teardown deregister=%#x close=%#x\n", deregister, closed);
    port_counts("after-teardown");
    printf("done callbacks=%d will_sleep=%d will_power_on=%d has_powered_on=%d other=%d expected=%d\n", callbacks,
           will_sleep, will_power_on, has_powered_on, other_messages, expected);
    fflush(0);
    return expected ? 0 : 1;
}
