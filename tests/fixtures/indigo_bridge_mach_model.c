/* Runs native/display/indigo_input_bridge.c (compiled with
 * -Dmain=xsim_indigo_bridge_main) on Linux against a small model of the XNU
 * IPC operations it uses, then drives registrations, client deaths and Qt
 * packets. Model rules, from the read-only xnu-12377.1.9 clone:
 *  - the default queue limit is 5 and a full queue makes a plain send wait
 *    (osfmk/mach/port.h:362-367, osfmk/ipc/ipc_mqueue.c:441-475); this model
 *    gives up after 2 s and reports the wait instead of hanging the test;
 *  - kernel notifications are not held to the limit (ipc_mqueue.c:449-452);
 *  - a reply right whose port died arrives as MACH_PORT_DEAD (ipc_kmsg.c:3353-3367);
 *  - a send right to a port the space already names merges into that name
 *    (ipc_kmsg.c:3393-3401);
 *  - a dead-name request on a dead name fails (ipc_right.c:587-622);
 *  - converting a requested send right to a dead name adds one user reference
 *    (ipc_right.c:715-726);
 *  - releasing the last send reference cancels the request and posts a
 *    port-deleted notification (ipc_right.c:1092-1124). */
#define _GNU_SOURCE
#include <errno.h>
#include <pthread.h>
#include <signal.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/socket.h>
#include <time.h>
#include <unistd.h>

int xsim_indigo_bridge_main(int, char **);

enum { PORTS = 128, NAMES = 128, QUEUE = 32, BRIDGE_PID = 1000 };
enum { T_SEND = 0x10000, T_RECEIVE = 0x20000, T_SET = 0x80000, T_DEAD = 0x100000, T_DNREQUEST = (int)0x80000000 };
struct message { unsigned char bytes[512]; uint32_t size, bits, audit_pid; int carried; uint64_t order; };
struct port { int used, alive, receiver, is_set, set; uint32_t qlimit, count, seqno, max_count; struct message queue[QUEUE]; };
struct entry { int used, port; uint32_t type, urefs; int notify; };
static struct port ports[PORTS];
static struct entry names[NAMES];
static pthread_mutex_t lock = PTHREAD_MUTEX_INITIALIZER;
static pthread_cond_t changed;
static uint64_t orders, ticks;
static unsigned long client_posts; /* Bridge sends that reached a client's port. */
static int kill_on_type_check = -1, race_fired; /* Kills a port right after a live type check. */
static int listener_port = -1, qt_bridge_fd = -1, bridge_waiting;
static int pause_next_copyout, paused_copyout = -1, copyout_pause_timeouts;
uint32_t mach_task_self_ = 0x103, bootstrap_port = 0x203;

static uint32_t name_of(int index) { return ((uint32_t)index << 8) | 3; }
static struct entry *entry_for(uint32_t name)
{
    uint32_t index = name >> 8;
    if ((name & 0xff) != 3 || !index || index >= NAMES || !names[index].used) return 0;
    return &names[index];
}
static uint32_t new_entry(int port, uint32_t type, uint32_t urefs)
{
    for (int i = 1; i < NAMES; ++i) if (!names[i].used) {
        names[i] = (struct entry){1, port, type, urefs, -1};
        return name_of(i);
    }
    abort();
}
static int new_port(int receiver)
{
    for (int i = 0; i < PORTS; ++i) if (!ports[i].used) {
        memset(&ports[i], 0, sizeof ports[i]);
        ports[i].used = ports[i].alive = 1; ports[i].receiver = receiver; ports[i].set = -1; ports[i].qlimit = 5;
        return i;
    }
    abort();
}
static void post(int port, const unsigned char *bytes, uint32_t size, uint32_t bits, int carried, uint32_t pid)
{
    struct port *p = &ports[port];
    if (p->count == QUEUE) abort();
    struct message *m = &p->queue[p->count++];
    memset(m, 0, sizeof *m);
    memcpy(m->bytes, bytes, size);
    m->size = size; m->bits = bits; m->carried = carried; m->audit_pid = pid; m->order = ++orders;
    if (p->count > p->max_count) p->max_count = p->count;
    pthread_cond_broadcast(&changed);
}
static void notify(int port, uint32_t id, uint32_t name)
{
    unsigned char bytes[36] = {0};
    uint32_t words[9] = {0x1200, 36, 0, 0, 0, id, 0, 0, name};
    memcpy(bytes, words, sizeof words);
    if (port >= 0 && ports[port].alive) post(port, bytes, 36, 0x1200, -1, 0);
}
/* XNU converts a send right to a dead name when the space next touches it. */
static void convert(struct entry *e)
{
    if (!(e->type & T_SEND) || ports[e->port].alive) return;
    e->type = T_DEAD;
    if (e->notify >= 0) ++e->urefs;
    e->notify = -1;
}
static void release_send(uint32_t name, struct entry *e)
{
    if (--e->urefs) return;
    int requested = e->notify;
    e->used = 0;
    if (requested >= 0) notify(requested, 65, name);
}
static void kill_port(int port)
{
    struct port *p = &ports[port];
    p->alive = 0; p->count = 0;
    for (int i = 1; i < NAMES; ++i)
        if (names[i].used && names[i].port == port && (names[i].type & T_SEND) && names[i].notify >= 0)
            notify(names[i].notify, 72, name_of(i));
    pthread_cond_broadcast(&changed);
}

int mach_port_allocate(uint32_t task, int right, uint32_t *name)
{
    (void)task;
    pthread_mutex_lock(&lock);
    int port = new_port(1);
    if (right == 3) { ports[port].is_set = 1; *name = new_entry(port, T_SET, 0); }
    else *name = new_entry(port, T_RECEIVE, 0);
    pthread_mutex_unlock(&lock);
    return right == 1 || right == 3 ? 0 : 4;
}
int mach_port_insert_right(uint32_t task, uint32_t name, uint32_t same, int disposition)
{
    (void)task;
    pthread_mutex_lock(&lock);
    struct entry *e = entry_for(name);
    int result = e && name == same && disposition == 20 && (e->type & T_RECEIVE) ? 0 : 4;
    if (!result) { e->type |= T_SEND; ++e->urefs; }
    pthread_mutex_unlock(&lock);
    return result;
}
int mach_port_move_member(uint32_t task, uint32_t member, uint32_t set)
{
    (void)task;
    pthread_mutex_lock(&lock);
    struct entry *m = entry_for(member), *s = entry_for(set);
    int result = m && s && (m->type & T_RECEIVE) && (s->type & T_SET) ? 0 : 4;
    if (!result) ports[m->port].set = s->port;
    pthread_mutex_unlock(&lock);
    return result;
}
int mach_port_type(uint32_t task, uint32_t name, uint32_t *type)
{
    (void)task;
    pthread_mutex_lock(&lock);
    struct entry *e = entry_for(name);
    if (e) {
        convert(e); *type = e->type | (e->notify >= 0 ? (uint32_t)T_DNREQUEST : 0);
        /* The client dies after the bridge saw a live right and before it releases it. */
        if (e->port == kill_on_type_check && (e->type & T_SEND)) { kill_on_type_check = -1; race_fired = 1; kill_port(e->port); }
    }
    pthread_mutex_unlock(&lock);
    return e ? 0 : 15;
}
int mach_port_get_refs(uint32_t task, uint32_t name, int right, uint32_t *refs)
{
    (void)task;
    pthread_mutex_lock(&lock);
    struct entry *e = entry_for(name);
    if (e) { convert(e); *refs = (right == 4 && (e->type & T_DEAD)) || (right == 0 && (e->type & T_SEND)) ? e->urefs : 0; }
    pthread_mutex_unlock(&lock);
    return e ? 0 : 15;
}
int mach_port_mod_refs(uint32_t task, uint32_t name, int right, int delta)
{
    (void)task;
    pthread_mutex_lock(&lock);
    struct entry *e = entry_for(name);
    int result = 15;
    if (e) {
        convert(e);
        uint32_t want = right == 4 ? T_DEAD : right == 0 ? T_SEND : 0;
        if (!want || !(e->type & want)) result = 17;
        else if ((int64_t)e->urefs + delta < 0) result = 18;
        else {
            result = 0;
            e->urefs += delta;
            if (!e->urefs && !(e->type & T_RECEIVE)) {
                int requested = e->notify;
                e->used = 0;
                if (requested >= 0) notify(requested, 65, name);
            }
        }
    }
    pthread_mutex_unlock(&lock);
    return result;
}
int mach_port_deallocate(uint32_t task, uint32_t name)
{
    (void)task;
    pthread_mutex_lock(&lock);
    struct entry *e = entry_for(name);
    int result = 15;
    if (e) {
        convert(e);
        if (e->type & T_DEAD) { result = 0; if (!--e->urefs) e->used = 0; }
        else if ((e->type & T_SEND) && !(e->type & T_RECEIVE)) { result = 0; release_send(name, e); }
        else result = 17;
    }
    pthread_mutex_unlock(&lock);
    return result;
}
int mach_port_destroy(uint32_t task, uint32_t name)
{
    (void)task;
    pthread_mutex_lock(&lock);
    struct entry *e = entry_for(name);
    if (e) {
        if (e->type & (T_RECEIVE | T_SET)) {
            for (int i = 0; i < PORTS; ++i) if (ports[i].used && ports[i].set == e->port) ports[i].set = -1;
            kill_port(e->port);
        }
        e->used = 0;
    }
    pthread_mutex_unlock(&lock);
    return e ? 0 : 15;
}
int mach_port_request_notification(uint32_t task, uint32_t name, int id, uint32_t sync, uint32_t notify_name,
                                   int disposition, uint32_t *previous)
{
    (void)task;
    pthread_mutex_lock(&lock);
    struct entry *e = entry_for(name), *n = entry_for(notify_name);
    int result = 4;
    *previous = 0;
    if (e && n && id == 72 && !sync && disposition == 21) {
        convert(e);
        if (e->type & T_SEND) { e->notify = n->port; result = 0; }
    } else if (!e) result = 15;
    pthread_mutex_unlock(&lock);
    return result;
}
int mach_port_get_attributes(uint32_t task, uint32_t name, int flavor, void *info, uint32_t *count)
{
    (void)task;
    pthread_mutex_lock(&lock);
    struct entry *e = entry_for(name);
    int result = e && (e->type & T_RECEIVE) && flavor == 2 && *count >= 10 ? 0 : 4;
    if (!result) {
        uint32_t status[10] = {0};
        status[1] = ports[e->port].seqno; status[3] = ports[e->port].qlimit; status[4] = ports[e->port].count;
        memcpy(info, status, sizeof status); *count = 10;
    }
    pthread_mutex_unlock(&lock);
    return result;
}
int xsim_bootstrap_host_context(uint32_t bootstrap, uint32_t *context) { (void)bootstrap; *context = 0; return 0; }
int bootstrap_register(uint32_t context, const char *name, uint32_t port)
{
    (void)context;
    pthread_mutex_lock(&lock);
    struct entry *e = entry_for(port);
    if (e && !strcmp(name, "IndigoHIDRegistrationPort")) listener_port = e->port;
    pthread_cond_broadcast(&changed);
    pthread_mutex_unlock(&lock);
    return e ? 0 : 4;
}
int xsim_display_connect(const char *path) { (void)path; return qt_bridge_fd; }
uint64_t mach_absolute_time(void) { return __atomic_add_fetch(&ticks, 1, __ATOMIC_RELAXED); }
int *__error(void) { return &errno; }

static int receivable(int port, int target)
{
    struct port *p = &ports[port];
    return p->used && p->alive && p->count && (port == target || p->set == target);
}
static struct timespec deadline_after(int milliseconds)
{
    struct timespec until;
    clock_gettime(CLOCK_MONOTONIC, &until);
    until.tv_sec += milliseconds / 1000; until.tv_nsec += (long)(milliseconds % 1000) * 1000000;
    if (until.tv_nsec >= 1000000000) { ++until.tv_sec; until.tv_nsec -= 1000000000; }
    return until;
}
static int wait_space(int port, uint64_t milliseconds)
{
    struct timespec until = deadline_after((int)milliseconds);
    while (ports[port].alive && ports[port].count >= ports[port].qlimit)
        if (pthread_cond_timedwait(&changed, &lock, &until) == ETIMEDOUT) return 0;
    return ports[port].alive;
}
int mach_msg(void *buffer, uint32_t option, uint32_t send_size, uint32_t receive_size, uint32_t receive_name,
             uint32_t timeout, uint32_t notify_name)
{
    (void)notify_name;
    unsigned char *bytes = buffer;
    uint32_t header[6];
    pthread_mutex_lock(&lock);
    if (option & 1) {
        memcpy(header, bytes, sizeof header);
        struct entry *e = entry_for(header[2]);
        if (e) convert(e);
        if (!e || !(e->type & T_SEND) || (header[0] & 0x1f) != 19) { pthread_mutex_unlock(&lock); return 0x10000003; }
        int port = e->port;
        if (!wait_space(port, option & 0x10 ? timeout : 2000)) {
            int dead = !ports[port].alive;
            pthread_mutex_unlock(&lock);
            return dead ? 0x10000003 : (option & 0x10) ? 0x10000004 : 0x10000099; /* 0x10000099: would wait */
        }
        if (!ports[port].receiver) ++client_posts;
        post(port, bytes, send_size, 0x1100, -1, BRIDGE_PID);
    }
    if (option & 2) {
        struct entry *r = entry_for(receive_name);
        if (!r) { pthread_mutex_unlock(&lock); return 0x10004002; }
        int target = r->port;
        for (;;) {
            int best = -1;
            for (int i = 0; i < PORTS; ++i)
                if (receivable(i, target) && (best < 0 || ports[i].queue[0].order < ports[best].queue[0].order)) best = i;
            if (best >= 0) {
                struct port *p = &ports[best];
                struct message m = p->queue[0];
                memmove(p->queue, p->queue + 1, (p->count - 1) * sizeof *p->queue);
                --p->count; ++p->seqno;
                pthread_cond_broadcast(&changed);
                uint32_t remote = 0, bits = m.bits;
                if (m.carried >= 0) {
                    if (!ports[m.carried].alive) remote = 0xffffffffu;
                    else {
                        for (int i = 1; i < NAMES && !remote; ++i)
                            if (names[i].used && names[i].port == m.carried && (names[i].type & T_SEND)) { ++names[i].urefs; remote = name_of(i); }
                        if (!remote) remote = new_entry(m.carried, T_SEND, 1);
                    }
                }
                uint32_t local = 0;
                for (int i = 1; i < NAMES && !local; ++i)
                    if (names[i].used && names[i].port == best && (names[i].type & T_RECEIVE)) local = name_of(i);
                uint32_t offset = (m.size + 3) & ~3u;
                if (offset + 52 > receive_size) { pthread_mutex_unlock(&lock); return 0x10004004; }
                memset(bytes, 0, offset + 52);
                memcpy(bytes, m.bytes, m.size);
                uint32_t out[3] = {bits, m.size, remote};
                memcpy(bytes, out, sizeof out);
                memcpy(bytes + 12, &local, 4);
                uint32_t trailer[13] = {0, 52, p->seqno, 0, 0, 0xffffffffu, 0, 0, 0, 0, m.audit_pid, 0, m.audit_pid + 7};
                memcpy(bytes + offset, trailer, sizeof trailer);
                /* Yield after copyout, before production validates the right or
                 * requests death notification. The driver releases this barrier. */
                if (m.carried >= 0 && pause_next_copyout) {
                    pause_next_copyout = 0; paused_copyout = m.carried;
                    pthread_cond_broadcast(&changed);
                    struct timespec until = deadline_after(2000);
                    while (paused_copyout == m.carried) {
                        if (pthread_cond_timedwait(&changed, &lock, &until) == ETIMEDOUT) {
                            ++copyout_pause_timeouts; paused_copyout = -1; break;
                        }
                    }
                }
                pthread_mutex_unlock(&lock);
                return 0;
            }
            if (!ports[target].alive) { pthread_mutex_unlock(&lock); return 0x10004005; }
            bridge_waiting = 1;
            pthread_cond_broadcast(&changed);
            pthread_cond_wait(&changed, &lock);
            bridge_waiting = 0;
        }
    }
    pthread_mutex_unlock(&lock);
    return 0;
}
void mach_msg_destroy(void *buffer)
{
    uint32_t header[3];
    memcpy(header, buffer, sizeof header);
    if ((header[0] & 0x1f) == 17 && header[2] && header[2] != 0xffffffffu) mach_port_deallocate(mach_task_self_, header[2]);
}

/* Driver side: clients are ports received by another task. */
static int registered_client(int client)
{
    for (int i = 1; i < NAMES; ++i) if (names[i].used && names[i].port == client && (names[i].type & T_SEND)) return 1;
    return 0;
}
static int named(int client)
{
    for (int i = 1; i < NAMES; ++i) if (names[i].used && names[i].port == client) return 1;
    return 0;
}
static int wait_until(int (*predicate)(int), int argument, int milliseconds)
{
    struct timespec until = deadline_after(milliseconds);
    pthread_mutex_lock(&lock);
    int value;
    while (!(value = predicate(argument)) && pthread_cond_timedwait(&changed, &lock, &until) != ETIMEDOUT) {}
    if (!value) value = predicate(argument);
    pthread_mutex_unlock(&lock);
    return value;
}
static int is_registered(int client)
{
    /* Copyout creates the send name before the bridge can accept it. Require
     * its real death watch and the next idle receive, after target replacement
     * and release of the previous client have completed on the Mach thread. */
    if (!bridge_waiting || listener_port < 0 || ports[listener_port].count) return 0;
    for (int i = 1; i < NAMES; ++i)
        if (names[i].used && names[i].port == client && (names[i].type & T_SEND) &&
            names[i].notify == listener_port) return 1;
    return 0;
}
static int copyout_paused(int client) { return paused_copyout == client; }
static int is_unnamed(int client) { return !named(client); }
static int has_messages(int want) { return (int)ports[want >> 8].count >= (want & 0xff); }
static int waiting_idle(int unused) { (void)unused; return bridge_waiting && listener_port >= 0 && !ports[listener_port].count; }
static int listener_known(int unused) { (void)unused; return listener_port >= 0 && bridge_waiting; }
static int input_port(void)
{
    for (int i = 0; i < PORTS; ++i) if (ports[i].used && ports[i].set >= 0 && i != listener_port) return i;
    return -1;
}
static int input_received(int seqno) { int port = input_port(); return port >= 0 && (int)ports[port].seqno >= seqno; }
static int input_seqno(void) { pthread_mutex_lock(&lock); int port = input_port(); int n = port >= 0 ? (int)ports[port].seqno : -1; pthread_mutex_unlock(&lock); return n; }
static unsigned long posts(void) { pthread_mutex_lock(&lock); unsigned long n = client_posts; pthread_mutex_unlock(&lock); return n; }
static int new_client(void) { pthread_mutex_lock(&lock); int p = new_port(0); pthread_mutex_unlock(&lock); return p; }
/* SimHIDSystem's 24-byte registration, sent without MACH_SEND_TIMEOUT. */
static int register_client(int client, uint32_t id, uint32_t size, int kill_before_receive)
{
    unsigned char bytes[64] = {0};
    uint32_t words[6] = {0x1413, size, 0, 0, 0, id};
    memcpy(bytes, words, sizeof words);
    pthread_mutex_lock(&lock);
    if (!wait_space(listener_port, 2000)) { pthread_mutex_unlock(&lock); return 0x10000099; }
    post(listener_port, bytes, size, 0x1111, client, 2000 + (uint32_t)client);
    if (kill_before_receive) kill_port(client);
    pthread_mutex_unlock(&lock);
    return 0;
}
static void kill_client(int client) { pthread_mutex_lock(&lock); kill_port(client); pthread_mutex_unlock(&lock); }
static uint32_t client_count(int client) { pthread_mutex_lock(&lock); uint32_t n = ports[client].count; pthread_mutex_unlock(&lock); return n; }
static uint32_t client_word(int client, uint32_t index, uint32_t offset)
{
    uint32_t value;
    pthread_mutex_lock(&lock); memcpy(&value, ports[client].queue[index].bytes + offset, 4); pthread_mutex_unlock(&lock);
    return value;
}
static void qt_packet(int fd, uint64_t sequence, uint32_t type, double x, double y, uint32_t code, uint32_t state)
{
    unsigned char packet[48] = {0};
    uint32_t head[4] = {0x494d5358u, 1, 48, type};
    memcpy(packet, head, 16); memcpy(packet + 16, &sequence, 8); memcpy(packet + 24, &x, 8); memcpy(packet + 32, &y, 8);
    memcpy(packet + 40, &code, 4); memcpy(packet + 44, &state, 4);
    if (write(fd, packet, sizeof packet) != (ssize_t)sizeof packet) { printf("model qt_write_failed sequence=%llu\n", (unsigned long long)sequence); fflush(stdout); }
}
static void *run_bridge(void *argument)
{
    static char name[] = "indigo-input-bridge", socket_path[] = "qt-input";
    char *argv[] = {name, socket_path, 0};
    *(int *)argument = xsim_indigo_bridge_main(2, argv);
    return 0;
}
static void space_summary(const char *label)
{
    unsigned send = 0, dead = 0, receive = 0, sets = 0;
    pthread_mutex_lock(&lock);
    for (int i = 1; i < NAMES; ++i) if (names[i].used) {
        if (names[i].type & T_DEAD) ++dead;
        if ((names[i].type & T_SEND) && !(names[i].type & T_RECEIVE)) ++send;
        if (names[i].type & T_RECEIVE) ++receive;
        if (names[i].type & T_SET) ++sets;
    }
    uint32_t max = listener_port >= 0 ? ports[listener_port].max_count : 0;
    pthread_mutex_unlock(&lock);
    printf("model space=%s client_send_rights=%u dead_names=%u receive_rights=%u port_sets=%u listener_max_queued=%u\n",
           label, send, dead, receive, sets, max);
    fflush(stdout);
}

int main(int argc, char **argv)
{
    int qt[2], status = -1;
    int pause_copyout = argc == 2 && !strcmp(argv[1], "--pause-after-copyout");
    if (argc != 1 && !pause_copyout) return 2;
    pthread_condattr_t attributes;
    if (pthread_condattr_init(&attributes) || pthread_condattr_setclock(&attributes, CLOCK_MONOTONIC) ||
        pthread_cond_init(&changed, &attributes)) return 2;
    pthread_condattr_destroy(&attributes);
    pthread_t thread;
    signal(SIGPIPE, SIG_IGN); /* A bridge that exits early closes its end. */
    if (socketpair(AF_UNIX, SOCK_STREAM, 0, qt)) return 2;
    qt_bridge_fd = qt[1];
    if (pthread_create(&thread, 0, run_bridge, &status)) return 2;
    if (!wait_until(listener_known, 0, 2000)) { printf("model bridge_not_waiting=1\n"); return 3; }
    space_summary("ready");
    /* Sequential lifetimes with Qt idle: each client registers, then dies. */
    for (int i = 1; i <= 8; ++i) {
        int client = new_client();
        if (pause_copyout) { pthread_mutex_lock(&lock); pause_next_copyout = 1; pthread_mutex_unlock(&lock); }
        int result = register_client(client, 0, 24, 0);
        if (pause_copyout) {
            int paused = wait_until(copyout_paused, client, 2000);
            pthread_mutex_lock(&lock);
            int copied_out = registered_client(client), completed = is_registered(client);
            paused_copyout = -1;
            pthread_cond_broadcast(&changed);
            pthread_mutex_unlock(&lock);
            printf("model copyout_barrier=%d paused=%d copied_out=%d registration_completed=%d\n", i, paused, copied_out, completed);
        }
        int accepted = !result && wait_until(is_registered, client, 2000);
        kill_client(client);
        int released = accepted && wait_until(is_unnamed, client, 2000);
        printf("model sequential=%d send_result=0x%x accepted=%d released_after_death=%d\n", i, result, accepted, released);
        fflush(stdout);
    }
    space_summary("after-sequential");
    /* Input goes to the current client only; a newer live client replaces it. */
    int a = new_client(), b = new_client();
    int a_ok = !register_client(a, 0, 24, 0) && wait_until(is_registered, a, 2000);
    wait_until(waiting_idle, 0, 2000);
    qt_packet(qt[0], 1, 2, 0, 0, 4, 1); qt_packet(qt[0], 2, 2, 0, 0, 4, 2);
    int a_two = wait_until(has_messages, (a << 8) | 2, 2000);
    printf("model current_client=a accepted=%d events=%u sizes=%u,%u target=%u\n", a_ok, client_count(a),
           a_two ? client_word(a, 0, 4) : 0, a_two ? client_word(a, 1, 4) : 0, a_two ? client_word(a, 0, 56) : 0);
    int b_ok = !register_client(b, 0, 24, 0) && wait_until(is_registered, b, 2000);
    int a_released = wait_until(is_unnamed, a, 2000);
    wait_until(waiting_idle, 0, 2000);
    qt_packet(qt[0], 3, 1, 0.25, 0.75, 0, 1); qt_packet(qt[0], 4, 1, 0.25, 0.75, 0, 2);
    int b_two = wait_until(has_messages, (b << 8) | 2, 2000);
    printf("model replacement=b accepted=%d replaced_right_released=%d b_events=%u b_size=%u a_events=%u\n",
           b_ok, a_released, client_count(b), b_two ? client_word(b, 0, 4) : 0, client_count(a));
    kill_client(a); kill_client(b);
    int b_released = wait_until(is_unnamed, b, 2000);
    printf("model replaced_and_current_dead b_released=%d\n", b_released);
    /* A replaced client that dies between the bridge's type check and its release. */
    int c = new_client(), d = new_client();
    int c_ok = !register_client(c, 0, 24, 0) && wait_until(is_registered, c, 2000);
    pthread_mutex_lock(&lock); kill_on_type_check = c; pthread_mutex_unlock(&lock);
    int d_ok = !register_client(d, 0, 24, 0) && wait_until(is_registered, d, 2000);
    wait_until(waiting_idle, 0, 2000);
    pthread_mutex_lock(&lock);
    int fired = race_fired, c_named = named(c);
    pthread_mutex_unlock(&lock);
    printf("model replacement_race c_accepted=%d d_accepted=%d fired=%d replaced_left_named=%d\n", c_ok, d_ok, fired, c_named);
    kill_client(d);
    printf("model replacement_race_current_dead d_released=%d\n", wait_until(is_unnamed, d, 2000));
    fflush(stdout);
    /* Input with no live client is refused, not sent anywhere. */
    wait_until(waiting_idle, 0, 2000);
    unsigned long before = posts();
    int seqno = input_seqno();
    qt_packet(qt[0], 5, 2, 0, 0, 5, 1); qt_packet(qt[0], 6, 2, 0, 0, 5, 2);
    int processed = wait_until(input_received, seqno + 2, 2000) && wait_until(waiting_idle, 0, 2000);
    printf("model no_client_input processed=%d client_sends=%lu\n", processed, posts() - before);
    /* Refusals: a sender that died while queued, a malformed message, and a repeat. */
    int dead = new_client(), repeat = new_client();
    register_client(dead, 0, 24, 1);
    unsigned char malformed[32] = {0};
    uint32_t words[6] = {0x1413, 32, 0, 0, 0, 7};
    memcpy(malformed, words, sizeof words);
    pthread_mutex_lock(&lock); post(listener_port, malformed, 32, 0x1111, new_port(0), 3000); pthread_mutex_unlock(&lock);
    int repeat_ok = !register_client(repeat, 0, 24, 0) && wait_until(is_registered, repeat, 2000);
    register_client(repeat, 0, 24, 0);
    wait_until(waiting_idle, 0, 2000);
    uint32_t refs = 0;
    pthread_mutex_lock(&lock);
    for (int i = 1; i < NAMES; ++i) if (names[i].used && names[i].port == repeat) refs = names[i].urefs;
    int dead_named = named(dead);
    pthread_mutex_unlock(&lock);
    printf("model refusals dead_sender_named=%d repeat_accepted=%d repeat_send_refs=%u\n", dead_named, repeat_ok, refs);
    fflush(stdout);
    /* Qt end of input: the bridge returns and releases the current client. */
    close(qt[0]);
    pthread_join(thread, 0);
    int repeat_named = wait_until(is_unnamed, repeat, 100);
    printf("model bridge_exit=%d current_released=%d\n", status, repeat_named);
    space_summary("after-exit");
    printf("model observation_timeouts=%d\n", copyout_pause_timeouts);
    return 0;
}
