/* Live fileport contract probe (XNU bsd/kern/kern_descrip.c:5860-6049).
 *
 * Usage: fileport_probe <work-directory> [checkpoints] [xpc]
 * With "checkpoints" the probe prints "CHECKPOINT <name>" and waits for one
 * line on stdin, so an outside observer can inspect darlingserver's own
 * descriptor table at that instant. "xpc" adds the original libxpc fd-object
 * path (xpc_fd_create/xpc_fd_dup, xpc_array_set_fd/xpc_array_dup_fd). Built
 * with XSIM_FILEPORT_XPC_PIPE, the cross-task sender also wraps its bound
 * logger socket in an XPC array and sends it over an XPC pipe, as
 * launchd_sim answers launch_activate_socket; the receiver dups it.
 * Only public Darwin and Mach interfaces are used.
 */
#include <stddef.h>
#include <stdint.h>

extern int printf(const char *, ...), fflush(void *), snprintf(char *, size_t, const char *, ...);
extern int *__error(void);
extern int open(const char *, int, ...), close(int), fcntl(int, int, ...), unlink(const char *);
extern long read(int, void *, size_t), write(int, const void *, size_t), lseek(int, long, int);
extern int socket(int, int, int), bind(int, const void *, unsigned), getsockname(int, void *, unsigned *);
extern long sendto(int, const void *, size_t, int, const void *, unsigned), recv(int, void *, size_t, int);
extern int setsockopt(int, int, int, const void *, unsigned), getsockopt(int, int, int, void *, unsigned *);
extern int poll(void *, unsigned, int), kqueue(void), kevent(int, const void *, int, void *, int, const void *);
extern int getrlimit(int, void *), setrlimit(int, const void *);
extern int fork(void), getpid(void), kill(int, int), waitpid(int, int *, int);
extern void _exit(int);
extern int fileport_makeport(int, uint32_t *), fileport_makefd(uint32_t);
extern uint32_t mach_task_self_;
extern int mach_port_allocate(uint32_t, int, uint32_t *), mach_port_insert_right(uint32_t, uint32_t, uint32_t, int);
extern int mach_port_deallocate(uint32_t, uint32_t), mach_port_destroy(uint32_t, uint32_t);
extern int mach_port_mod_refs(uint32_t, uint32_t, int, int), mach_port_get_refs(uint32_t, uint32_t, int, uint32_t *);
extern int mach_port_type(uint32_t, uint32_t, uint32_t *);
extern int mach_port_names(uint32_t, uint32_t **, uint32_t *, uint32_t **, uint32_t *);
extern int task_get_special_port(uint32_t, int, uint32_t *), task_set_special_port(uint32_t, int, uint32_t);
extern int vm_deallocate(uint32_t, uintptr_t, uintptr_t);
extern int mach_msg(void *, int, uint32_t, uint32_t, uint32_t, uint32_t, uint32_t);
extern void *xpc_fd_create(int), *xpc_array_create(void *, size_t);
extern int xpc_fd_dup(void *), xpc_array_dup_fd(void *, size_t);
extern void xpc_array_set_fd(void *, size_t, int), xpc_release(void *);
#ifdef XSIM_FILEPORT_XPC_PIPE
/* libxpc pipe SPI used by launchd_sim and launch_activate_socket. */
extern void *xpc_pipe_create_from_port(uint32_t, uint64_t), *xpc_dictionary_create(const char *const *, void *const *, size_t);
extern void xpc_dictionary_set_value(void *, const char *, void *);
extern void *xpc_dictionary_get_value(void *, const char *);
extern int xpc_pipe_simpleroutine(void *, void *), xpc_pipe_receive(uint32_t, void **);
#endif

#define O_RDONLY 0
#define O_RDWR 2
#define O_NONBLOCK 4
#define O_APPEND 8
#define O_CREAT 0x200
#define O_TRUNC 0x400
#define F_GETFD 1
#define F_SETFD 2
#define F_GETFL 3
#define F_SETFL 4
#define EBADF 9
#define EFAULT 14
#define EINVAL 22
#define EMFILE 24
#define EAGAIN 35
#define SEND_RIGHT 0
#define RECEIVE_RIGHT 1
#define TYPE_SEND 0x10000u
#define TYPE_RECEIVE 0x20000u
#define KERN_INVALID_NAME 15
#define MOVE_SEND 17
#define COPY_SEND 19
#define MAKE_SEND 20

static int checkpoints;
static char work[512];
static int failures;

#define CHECK(condition, ...) do { if (!(condition)) { printf("FAIL line=%d: ", __LINE__); \
    printf(__VA_ARGS__); printf(" errno=%d\n", *__error()); fflush(0); failures++; } } while (0)

static void checkpoint(const char *name)
{
    printf("CHECKPOINT %s pid=%d\n", name, getpid());
    fflush(0);
    if (!checkpoints) return;
    char c;
    while (read(0, &c, 1) == 1 && c != '\n') {}
}

static int count_fds(void)
{
    int count = 0;
    for (int fd = 0; fd < 4096; fd++) if (fcntl(fd, F_GETFD) != -1) count++;
    return count;
}

static int lowest_free_fd(void)
{
    for (int fd = 0; fd < 4096; fd++) if (fcntl(fd, F_GETFD) == -1) return fd;
    return -1;
}

static uint32_t name_count(void)
{
    uint32_t *names = 0, *types = 0, count = 0, type_count = 0;
    if (mach_port_names(mach_task_self_, &names, &count, &types, &type_count)) return 0xffffffffu;
    vm_deallocate(mach_task_self_, (uintptr_t)names, count * 4);
    vm_deallocate(mach_task_self_, (uintptr_t)types, type_count * 4);
    return count;
}

static uint32_t refs(uint32_t name, int right)
{
    uint32_t value = 0xffffffffu;
    if (mach_port_get_refs(mach_task_self_, name, right, &value)) return 0xffffffffu;
    return value;
}

static int expect_error(int result, int error, int expected, const char *what)
{
    printf("%s result=%d errno=%d expected=%d\n", what, result, error, expected);
    return result == -1 && error == expected;
}

struct port_descriptor { uint32_t name, pad1; uint16_t pad2; uint8_t disposition, type; };
struct message {
    uint32_t bits, size, remote, local, voucher;
    int32_t id;
    uint32_t count;
    struct port_descriptor ports[3];
    int32_t payload[4];
    uint8_t trailer[128];
};

static int send_ports(uint32_t destination, int id, const uint32_t *names, const int *dispositions,
                      int count, int a, int b)
{
    struct message message;
    for (size_t i = 0; i < sizeof(message); i++) ((char *)&message)[i] = 0;
    message.bits = 0x80000000u | COPY_SEND;
    message.size = (uint32_t)offsetof(struct message, trailer);
    message.remote = destination;
    message.id = id;
    message.count = 3;
    for (int i = 0; i < 3; i++) {
        message.ports[i].name = i < count ? names[i] : 0;
        message.ports[i].disposition = i < count ? (uint8_t)dispositions[i] : COPY_SEND;
        message.ports[i].type = 0;
    }
    message.payload[0] = a;
    message.payload[1] = b;
    return mach_msg(&message, 1 | 0x10, message.size, 0, 0, 10000, 0);
}

static int receive_ports(uint32_t port, struct message *message, int timeout)
{
    for (size_t i = 0; i < sizeof(*message); i++) ((char *)message)[i] = 0;
    return mach_msg(message, 2 | 0x100, 0, sizeof(*message), port, (uint32_t)timeout, 0);
}

/* Rendezvous: a forked child inherits the parent's task special ports
 * (XNU ipc_task_init). The seatbelt port is unused here and settable once;
 * the simulator libSystem re-points a child's bootstrap port after fork. */
#define TASK_SEATBELT_PORT 7

static uint32_t registered_port(void)
{
    uint32_t port = 0;
    if (task_get_special_port(mach_task_self_, TASK_SEATBELT_PORT, &port)) return 0;
    return port;
}

struct sockaddr_un_bsd { uint8_t len, family; char path[104]; };

static unsigned make_address(struct sockaddr_un_bsd *address, const char *path)
{
    for (size_t i = 0; i < sizeof(*address); i++) ((char *)address)[i] = 0;
    size_t length = 0;
    while (path[length] && length < sizeof(address->path) - 1) { address->path[length] = path[length]; length++; }
    address->family = 1;
    address->len = (uint8_t)(2 + length + 1);
    return address->len;
}

static int equal(const char *a, const char *b, size_t length)
{
    for (size_t i = 0; i < length; i++) if (a[i] != b[i]) return 0;
    return 1;
}

static size_t length_of(const char *s) { size_t n = 0; while (s[n]) n++; return n; }

/* 1. API contract in one task. */
static void single_task(void)
{
    char path[600], buffer[32];
    uint32_t port = 0;
    int error;
    snprintf(path, sizeof(path), "%s/regular-%d", work, getpid());
    unlink(path);
    int baseline_fds = count_fds();
    uint32_t baseline_names = name_count();

    *__error() = 0; port = 0x55;
    int result = fileport_makeport(-1, &port); error = *__error();
    CHECK(expect_error(result, error, EBADF, "makeport_negative_fd") && port == 0x55, "negative fd");
    result = fileport_makeport(lowest_free_fd() + 100, &port); error = *__error();
    CHECK(expect_error(result, error, EBADF, "makeport_closed_fd"), "closed fd");
    int kq = kqueue();
    CHECK(kq >= 0, "kqueue");
    result = fileport_makeport(kq, &port); error = *__error();
    CHECK(expect_error(result, error, EINVAL, "makeport_kqueue_unsendable"), "kqueue fd");
    close(kq);

    int fd = open(path, O_RDWR | O_CREAT | O_TRUNC, 0600);
    CHECK(fd >= 0, "open regular");
    CHECK(write(fd, "0123456789", 10) == 10, "write regular");
    uint32_t names_before = name_count();
    result = fileport_makeport(fd, (uint32_t *)(uintptr_t)8); error = *__error();
    CHECK(expect_error(result, error, EFAULT, "makeport_bad_portnamep"), "EFAULT");
    printf("makeport_efault_names_before=%u after=%u\n", names_before, name_count());
    CHECK(name_count() == names_before, "EFAULT leaked a name");

    *__error() = 0;
    result = fileport_makefd(0); error = *__error();
    CHECK(expect_error(result, error, EINVAL, "makefd_null"), "null");
    uint32_t receive = 0, type_before = 0, type_after = 0;
    CHECK(!mach_port_allocate(mach_task_self_, RECEIVE_RIGHT, &receive) &&
          !mach_port_insert_right(mach_task_self_, receive, receive, MAKE_SEND), "plain port");
    mach_port_type(mach_task_self_, receive, &type_before);
    result = fileport_makefd(receive); error = *__error();
    CHECK(expect_error(result, error, EINVAL, "makefd_plain_send_right"), "plain right");
    mach_port_type(mach_task_self_, receive, &type_after);
    CHECK(type_before == type_after && refs(receive, SEND_RIGHT) == 1, "plain right changed");
    mach_port_destroy(mach_task_self_, receive);

    port = 0;
    result = fileport_makeport(fd, &port);
    uint32_t type = 0;
    mach_port_type(mach_task_self_, port, &type);
    printf("makeport_regular result=%d port=0x%x type=0x%x send_refs=%u\n", result, port, type, refs(port, SEND_RIGHT));
    CHECK(result == 0 && port && type == TYPE_SEND && refs(port, SEND_RIGHT) == 1, "regular makeport");

    int expected_fd = lowest_free_fd();
    int copy = fileport_makefd(port);
    int copy_flags = fcntl(copy, F_GETFD), original_flags = fcntl(fd, F_GETFD);
    printf("makefd_regular fd=%d expected_lowest=%d cloexec=%d original_cloexec=%d send_refs_after=%u\n",
           copy, expected_fd, copy_flags, original_flags, refs(port, SEND_RIGHT));
    CHECK(copy == expected_fd && copy != fd && copy_flags == 1 && original_flags == 0, "makefd fd/cloexec");
    CHECK(refs(port, SEND_RIGHT) == 1, "makefd consumed the right");

    /* XNU: the new fileproc shares the fileglob, so offset and status flags
     * are shared; a separate open() is independent. */
    lseek(fd, 3, 0);
    CHECK(read(copy, buffer, 2) == 2 && equal(buffer, "34", 2), "shared offset read");
    long shared_offset = lseek(fd, 0, 1);
    int independent = open(path, O_RDONLY);
    long independent_offset = lseek(independent, 0, 1);
    printf("shared_offset_after_copy_read=%ld independent_open_offset=%ld\n", shared_offset, independent_offset);
    CHECK(shared_offset == 5 && independent_offset == 0, "offset sharing");
    close(independent);
    CHECK(fcntl(fd, F_SETFL, O_NONBLOCK | O_APPEND) == 0, "setfl");
    int copy_status = fcntl(copy, F_GETFL);
    printf("status_flags_seen_through_copy=0x%x\n", copy_status);
    CHECK((copy_status & (O_NONBLOCK | O_APPEND)) == (O_NONBLOCK | O_APPEND), "status flags shared");
    CHECK(fcntl(fd, F_SETFL, 0) == 0 && (fcntl(copy, F_GETFL) & (O_NONBLOCK | O_APPEND)) == 0, "status clear");

    /* The descriptor and the port have independent lifetimes. */
    close(fd);
    lseek(copy, 0, 0);
    int third = fileport_makefd(port);
    CHECK(third >= 0 && read(third, buffer, 10) == 10 && equal(buffer, "0123456789", 10), "makefd after original close");
    CHECK(!mach_port_mod_refs(mach_task_self_, port, SEND_RIGHT, 1) && refs(port, SEND_RIGHT) == 2, "mod_refs +1");
    CHECK(!mach_port_deallocate(mach_task_self_, port) && refs(port, SEND_RIGHT) == 1, "deallocate 2->1");
    CHECK(!mach_port_deallocate(mach_task_self_, port), "deallocate last");
    int type_result = mach_port_type(mach_task_self_, port, &type);
    result = fileport_makefd(port); error = *__error();
    printf("after_last_release type_result=%d\n", type_result);
    CHECK(type_result == KERN_INVALID_NAME, "name still present");
    CHECK(expect_error(result, error, EINVAL, "makefd_released_name"), "released name");
    lseek(copy, 0, 0);
    CHECK(read(copy, buffer, 4) == 4 && equal(buffer, "0123", 4), "descriptor outlives last right");
    close(copy);
    close(third);
    unlink(path);
    printf("single_task_fds baseline=%d now=%d names baseline=%u now=%u\n",
           baseline_fds, count_fds(), baseline_names, name_count());
    CHECK(count_fds() == baseline_fds && name_count() == baseline_names, "single task leak");
}

/* 2. fdalloc EMFILE: the reply's descriptor cannot be installed. */
static void descriptor_exhaustion(void)
{
    char path[600];
    uint64_t saved[2], limited[2];
    snprintf(path, sizeof(path), "%s/emfile-%d", work, getpid());
    int fd = open(path, O_RDWR | O_CREAT | O_TRUNC, 0600);
    uint32_t port = 0;
    CHECK(fd >= 0 && fileport_makeport(fd, &port) == 0, "emfile setup");
    close(fd);
    unlink(path);
    if (getrlimit(8, saved)) { printf("emfile_skipped getrlimit errno=%d\n", *__error()); return; }
    limited[0] = (uint64_t)count_fds() + 8;
    limited[1] = saved[1];
    if (setrlimit(8, limited)) { printf("emfile_skipped setrlimit errno=%d\n", *__error()); mach_port_deallocate(mach_task_self_, port); return; }
    int filler[64], filled = 0;
    while (filled < 64) { int next = fcntl(0, 0, 0); if (next < 0) break; filler[filled++] = next; }
    int open_error = *__error();
    *__error() = 0;
    int result = fileport_makefd(port), error = *__error();
    printf("emfile filled=%d fill_errno=%d\n", filled, open_error);
    CHECK(expect_error(result, error, EMFILE, "makefd_table_full"), "EMFILE");
    for (int i = 0; i < filled; i++) close(filler[i]);
    setrlimit(8, saved);
    int again = fileport_makefd(port);
    CHECK(again >= 0 && refs(port, SEND_RIGHT) == 1, "makefd after EMFILE");
    close(again);
    mach_port_deallocate(mach_task_self_, port);
}

/* 3. Original libxpc fd objects (launchd_sim's _xpc_fd_create and
 * _xpc_array_set_fd; logd's dup side). */
static void xpc_objects(void)
{
    char path[600], buffer[8];
    snprintf(path, sizeof(path), "%s/xpc-%d", work, getpid());
    int fd = open(path, O_RDWR | O_CREAT | O_TRUNC, 0600);
    CHECK(fd >= 0 && write(fd, "xpcdata", 7) == 7, "xpc file");
    int baseline = count_fds();
    void *object = xpc_fd_create(fd);
    int dup = object ? xpc_fd_dup(object) : -1;
    lseek(fd, 3, 0);
    printf("xpc_fd_create=%d xpc_fd_dup=%d cloexec=%d\n", object != 0, dup, dup >= 0 ? fcntl(dup, F_GETFD) : -1);
    CHECK(object && dup >= 0 && read(dup, buffer, 4) == 4 && equal(buffer, "data", 4), "xpc fd shared offset");
    void *array = xpc_array_create(0, 0);
    xpc_array_set_fd(array, (size_t)-1, fd);
    int from_array = xpc_array_dup_fd(array, 0);
    printf("xpc_array_dup_fd=%d\n", from_array);
    CHECK(from_array >= 0, "xpc array fd");
    close(dup);
    close(from_array);
    xpc_release(array);
    xpc_release(object);
    close(fd);
    unlink(path);
    printf("xpc_fds baseline=%d now=%d\n", baseline - 1, count_fds());
    CHECK(count_fds() == baseline - 1, "xpc leak");
}

static void sender_child(uint32_t rendezvous_unused, const char *socket_path, const char *file_path)
{
    (void)rendezvous_unused;
    uint32_t rendezvous = registered_port();
    if (!rendezvous) _exit(10);
    struct sockaddr_un_bsd address;
    unsigned length = make_address(&address, socket_path);
    unlink(socket_path);
    int logger = socket(1, 2, 0);
    if (logger < 0 || bind(logger, &address, length)) _exit(11);
    int file = open(file_path, O_RDWR | O_CREAT | O_TRUNC, 0600);
    if (file < 0 || write(file, "sender-file-bytes", 17) != 17) _exit(12);
    uint32_t logger_port = 0, file_port = 0;
    if (fileport_makeport(logger, &logger_port) || fileport_makeport(file, &file_port)) _exit(13);
    uint32_t names[2] = {logger_port, file_port};
    int dispositions[2] = {COPY_SEND, MOVE_SEND};
    if (send_ports(rendezvous, 0x46500001, names, dispositions, 2, getpid(), 0)) _exit(14);
#ifdef XSIM_FILEPORT_XPC_PIPE
    void *pipe = xpc_pipe_create_from_port(rendezvous, 0);
    void *reply = xpc_dictionary_create(0, 0, 0), *array = xpc_array_create(0, 0);
    if (!pipe || !reply || !array) _exit(15);
    xpc_array_set_fd(array, (size_t)-1, logger);
    xpc_dictionary_set_value(reply, "fds", array);
    if (xpc_pipe_simpleroutine(pipe, reply)) _exit(16);
    xpc_release(array);
    xpc_release(reply);
    xpc_release(pipe);
#endif
    /* COPY_SEND left this task's own logger right; drop it and both
     * descriptors, then exit: only darlingserver and the receiver remain. */
    mach_port_deallocate(mach_task_self_, logger_port);
    close(logger);
    close(file);
    _exit(0);
}

/* Control without any fileport: Darling's kqueue keeps a duplicate of a
 * socket registered for EVFILT_READ when the kqueue is closed without
 * EV_DELETE. Reported, not counted as a fileport failure. */
static void kqueue_close_control(void)
{
    int plain = socket(1, 2, 0), before = count_fds(), kq = kqueue();
    struct { uintptr_t ident; int16_t filter; uint16_t flags; uint32_t fflags; intptr_t data; void *udata; } change;
    change.ident = (uintptr_t)plain; change.filter = -1; change.flags = 1; change.fflags = 0; change.data = 0; change.udata = 0;
    int added = kevent(kq, &change, 1, 0, 0, 0);
    close(kq);
    printf("control_kqueue_close_without_delete added=%d fds_before=%d after_close=%d\n", added, before, count_fds());
    close(plain);
}

/* 4. Cross-task transfer, sender exit, logger datagram contract, recipient
 * death, abandoned and in-flight rights, last-right release. */
static void cross_task(void)
{
    char socket_path[600], file_path[600], buffer[64];
    snprintf(socket_path, sizeof(socket_path), "%s/logger-%d.sock", work, getpid());
    snprintf(file_path, sizeof(file_path), "%s/sender-%d", work, getpid());
    uint32_t rendezvous = 0;
    CHECK(!mach_port_allocate(mach_task_self_, RECEIVE_RIGHT, &rendezvous) &&
          !mach_port_insert_right(mach_task_self_, rendezvous, rendezvous, MAKE_SEND) &&
          !task_set_special_port(mach_task_self_, TASK_SEATBELT_PORT, rendezvous), "rendezvous");
    int baseline_fds = count_fds();
    printf("logger_path=%s\n", socket_path);
    checkpoint("baseline");

    int sender = fork();
    if (sender == 0) sender_child(rendezvous, socket_path, file_path);
    struct message message;
    int received = receive_ports(rendezvous, &message, 20000);
    uint32_t logger_port = message.ports[0].name, file_port = message.ports[1].name;
    uint32_t logger_type = 0, file_type = 0;
    mach_port_type(mach_task_self_, logger_port, &logger_type);
    mach_port_type(mach_task_self_, file_port, &file_type);
    printf("received result=0x%x id=0x%x sender=%d logger_port=0x%x type=0x%x refs=%u file_port=0x%x type=0x%x refs=%u\n",
           received, message.id, message.payload[0], logger_port, logger_type, refs(logger_port, SEND_RIGHT),
           file_port, file_type, refs(file_port, SEND_RIGHT));
    CHECK(received == 0 && message.id == 0x46500001 && logger_type == TYPE_SEND && file_type == TYPE_SEND &&
          refs(logger_port, SEND_RIGHT) == 1 && refs(file_port, SEND_RIGHT) == 1, "received rights");
    int status = -1;
    CHECK(waitpid(sender, &status, 0) == sender, "wait sender");
    printf("sender_exit status=0x%x\n", status);
    CHECK(status == 0, "sender exit");
#ifdef XSIM_FILEPORT_XPC_PIPE
    /* The XPC reply carries its own fileport for the same socket. */
    void *xpc_message = 0;
    int xpc_received = xpc_pipe_receive(rendezvous, &xpc_message);
    void *xpc_fds = xpc_message ? xpc_dictionary_get_value(xpc_message, "fds") : 0;
    int xpc_logger = xpc_fds ? xpc_array_dup_fd(xpc_fds, 0) : -1;
    struct sockaddr_un_bsd xpc_name;
    unsigned xpc_name_length = sizeof(xpc_name);
    int xpc_named = xpc_logger >= 0 ? getsockname(xpc_logger, &xpc_name, &xpc_name_length) : -1;
    printf("xpc_pipe_receive=%d xpc_array_dup_fd=%d cloexec=%d sockname=%s\n", xpc_received, xpc_logger,
           xpc_logger >= 0 ? fcntl(xpc_logger, F_GETFD) : -1, xpc_named ? "" : xpc_name.path);
    CHECK(xpc_received == 0 && xpc_logger >= 0 && !xpc_named &&
          equal(xpc_name.path, socket_path, length_of(socket_path) + 1), "XPC pipe logger socket");
    close(xpc_logger);
    if (xpc_message) xpc_release(xpc_message);
#endif
    CHECK(count_fds() == baseline_fds, "receiver gained descriptors before makefd");
    checkpoint("after-sender-exit");

    /* Receiver: makefd after the sender closed its descriptors and exited. */
    int logger = fileport_makefd(logger_port);
    int file = fileport_makefd(file_port);
    CHECK(logger >= 0 && file >= 0, "receiver makefd");
    /* The sender's write left the shared offset at the end of the file. */
    long inherited_offset = lseek(file, 0, 1);
    printf("received_file_offset=%ld\n", inherited_offset);
    CHECK(inherited_offset == 17, "offset shared with the exited sender");
    lseek(file, 0, 0);
    CHECK(read(file, buffer, 17) == 17 && equal(buffer, "sender-file-bytes", 17), "sender file bytes");
    struct sockaddr_un_bsd name;
    unsigned name_length = sizeof(name);
    CHECK(!getsockname(logger, &name, &name_length), "getsockname");
    printf("received_logger_sockname_length=%u path=%s\n", name_length, name.path);
    CHECK(name_length == 2 + length_of(socket_path) + 1 && equal(name.path, socket_path, length_of(socket_path) + 1),
          "bound name identity");
    /* logd's activation: non-blocking, receive buffer, readiness, reads. */
    CHECK(fcntl(logger, F_SETFL, fcntl(logger, F_GETFL) | O_NONBLOCK) == 0, "nonblock");
    int size = 65536, size_read = 0;
    unsigned size_length = sizeof(size_read);
    CHECK(!setsockopt(logger, 0xffff, 0x1002, &size, sizeof(size)) &&
          !getsockopt(logger, 0xffff, 0x1002, &size_read, &size_length) && size_read >= size, "SO_RCVBUF");
    printf("so_rcvbuf_set=%d read=%d\n", size, size_read);
    struct { int fd; short events, revents; } pollfd = {logger, 1, 0};
    CHECK(poll(&pollfd, 1, 0) == 0, "idle poll");
    checkpoint("receiver-holds-logger");

    int client = socket(1, 2, 0);
    struct sockaddr_un_bsd address;
    unsigned address_length = make_address(&address, socket_path);
    static const char *payloads[3] = {"xsim-logger-datagram-1", "second datagram", "<13>Oct 18 log line 3"};
    for (int i = 0; i < 3; i++)
        CHECK(sendto(client, payloads[i], length_of(payloads[i]), 0, &address, address_length) == (long)length_of(payloads[i]),
              "sendto %d", i);
    pollfd.revents = 0;
    int ready = poll(&pollfd, 1, 2000);
    printf("poll_ready=%d revents=0x%x\n", ready, pollfd.revents);
    CHECK(ready == 1 && (pollfd.revents & 1), "poll readiness");
    int kq = kqueue();
    struct { uintptr_t ident; int16_t filter; uint16_t flags; uint32_t fflags; intptr_t data; void *udata; } change, event;
    change.ident = (uintptr_t)logger; change.filter = -1; change.flags = 1; change.fflags = 0; change.data = 0; change.udata = 0;
    struct { long seconds, nanoseconds; } timeout = {2, 0};
    int events = kevent(kq, &change, 1, &event, 1, &timeout);
    printf("kevent_read events=%d ident=%lu filter=%d data=%ld\n", events, (unsigned long)event.ident, event.filter, (long)event.data);
    CHECK(events == 1 && event.ident == (uintptr_t)logger && event.filter == -1 && event.data > 0, "kevent read");
    change.flags = 2; /* EV_DELETE, as a cancelled dispatch read source does */
    CHECK(kevent(kq, &change, 1, 0, 0, &timeout) == 0, "kevent delete");
    close(kq);
    for (int i = 0; i < 3; i++) {
        long got = recv(logger, buffer, sizeof(buffer), 0);
        printf("recv[%d]=%ld\n", i, got);
        CHECK(got == (long)length_of(payloads[i]) && equal(buffer, payloads[i], (size_t)got), "datagram %d", i);
    }
    *__error() = 0;
    long empty = recv(logger, buffer, sizeof(buffer), 0);
    CHECK(empty == -1 && *__error() == EAGAIN, "drained EAGAIN");
    close(client);

    /* Recipient death: a second task receives a copy, makefds, then is killed. */
    int recipient = fork();
    if (recipient == 0) {
        uint32_t parent = registered_port(), own = 0;
        if (!parent || mach_port_allocate(mach_task_self_, RECEIVE_RIGHT, &own)) _exit(20);
        uint32_t names[1] = {own};
        int dispositions[1] = {MAKE_SEND};
        if (send_ports(parent, 0x46500002, names, dispositions, 1, getpid(), 0)) _exit(21);
        struct message incoming;
        if (receive_ports(own, &incoming, 20000)) _exit(22);
        int copy = fileport_makefd(incoming.ports[0].name);
        if (copy < 0) _exit(23);
        int one = 1;
        int still_nonblocking = (fcntl(copy, F_GETFL) & O_NONBLOCK) != 0;
        uint32_t names2[1] = {0};
        send_ports(parent, 0x46500003, names2, &one, 0, copy, still_nonblocking);
        for (;;) poll(0, 0, 1000);
    }
    CHECK(receive_ports(rendezvous, &message, 20000) == 0 && message.id == 0x46500002, "recipient port");
    uint32_t recipient_port = message.ports[0].name;
    uint32_t names[1] = {logger_port};
    int dispositions[1] = {COPY_SEND};
    CHECK(send_ports(recipient_port, 0x46500004, names, dispositions, 1, 0, 0) == 0, "send copy to recipient");
    CHECK(refs(logger_port, SEND_RIGHT) == 1, "COPY_SEND kept own right");
    CHECK(receive_ports(rendezvous, &message, 20000) == 0 && message.id == 0x46500003, "recipient ack");
    printf("recipient_makefd=%d recipient_sees_nonblock=%d\n", message.payload[0], message.payload[1]);
    CHECK(message.payload[0] >= 0 && message.payload[1] == 1, "recipient shares status flags");
    checkpoint("recipient-holds-copy");
    kill(recipient, 9);
    CHECK(waitpid(recipient, &status, 0) == recipient && (status & 0x7f) == 9, "recipient killed");
    mach_port_deallocate(mach_task_self_, recipient_port);
    checkpoint("after-recipient-death");

    /* Abandoned port: a task creates a fileport and exits holding it. */
    int abandoner = fork();
    if (abandoner == 0) {
        char path[600];
        snprintf(path, sizeof(path), "%s/abandoned-%d", work, getpid());
        int fd = open(path, O_RDWR | O_CREAT | O_TRUNC, 0600);
        uint32_t port = 0;
        unlink(path);
        if (fd < 0 || fileport_makeport(fd, &port)) _exit(30);
        close(fd);
        _exit(0);
    }
    CHECK(waitpid(abandoner, &status, 0) == abandoner && status == 0, "abandoner");
    /* In-flight copy destroyed with its queue. */
    uint32_t queue = 0;
    CHECK(!mach_port_allocate(mach_task_self_, RECEIVE_RIGHT, &queue) &&
          !mach_port_insert_right(mach_task_self_, queue, queue, MAKE_SEND), "queue");
    names[0] = file_port;
    CHECK(send_ports(queue, 0x46500005, names, dispositions, 1, 0, 0) == 0, "queue copy");
    mach_port_deallocate(mach_task_self_, queue);
    mach_port_destroy(mach_task_self_, queue);
    CHECK(refs(file_port, SEND_RIGHT) == 1, "in-flight copy did not consume");
    checkpoint("after-abandoned-and-inflight");

    /* Last-right release: the descriptors keep working; the ports go away. */
    close(file);
    CHECK(!mach_port_deallocate(mach_task_self_, file_port), "release file port");
    CHECK(!mach_port_deallocate(mach_task_self_, logger_port), "release logger port");
    client = socket(1, 2, 0);
    CHECK(sendto(client, "after-release", 13, 0, &address, address_length) == 13, "send after release");
    long got = recv(logger, buffer, sizeof(buffer), 0);
    CHECK(got == 13 && equal(buffer, "after-release", 13), "logger descriptor outlives ports");
    close(client);
    checkpoint("after-last-right-descriptor-open");
    close(logger);
    unlink(socket_path);
    unlink(file_path);
    mach_port_destroy(mach_task_self_, rendezvous);
    printf("cross_task_fds baseline=%d now=%d\n", baseline_fds, count_fds());
    CHECK(count_fds() == baseline_fds, "cross task leak");
    checkpoint("final");
}

int main(int argc, char **argv)
{
    if (argc < 2) return 2;
    snprintf(work, sizeof(work), "%s", argv[1]);
    for (int i = 2; i < argc; i++) {
        if (equal(argv[i], "checkpoints", 12)) checkpoints = 1;
    }
    printf("fileport_probe_begin pid=%d\n", getpid());
    single_task();
    descriptor_exhaustion();
    for (int i = 2; i < argc; i++) if (equal(argv[i], "xpc", 4)) xpc_objects();
    cross_task();
    kqueue_close_control();
    printf("fileport_probe_failures=%d\n", failures);
    if (!failures) printf("fileport_probe_passed=1\n");
    fflush(0);
    return failures ? 1 : 0;
}
