/* Host fixture for the named-workloop thread lifecycle in native/workloop.c.
 * Mach semaphores, the kqueue engine and Darwin pthread SPI are small host
 * stand-ins. Threads, nice values, signal masks, fork and clocks are real
 * Linux. Each scenario prints one line; any failed check exits nonzero. */
#define _GNU_SOURCE
#include <dirent.h>
#include <sys/epoll.h>
#include <sys/eventfd.h>
#include <errno.h>
#include <pthread.h>
#include <signal.h>
#include <stdarg.h>
#include <stdatomic.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/resource.h>
#include <sys/syscall.h>
#include <sys/wait.h>
#include <time.h>
#include <unistd.h>
#include "workloop.h"

/* ---- stand-ins for the Darwin and Darling interfaces workloop.c uses ---- */
int *__error(void) { return &errno; }
uint32_t mach_task_self_ = 1;
int __linux_syscall(int n, long a, long b, long c, long d, long e, long f)
{
    long r = syscall(n, a, b, c, d, e, f);
    return r == -1 ? -errno : (int)r;
}
enum { SEMS = 4096 };
static struct { int used; unsigned count; pthread_mutex_t m; pthread_cond_t c; } sems[SEMS];
static pthread_mutex_t sem_table = PTHREAD_MUTEX_INITIALIZER;
static atomic_int sem_live;
int semaphore_create(uint32_t task, uint32_t *out, int policy, int value)
{
    (void)task; (void)policy;
    pthread_mutex_lock(&sem_table);
    for (int i = 1; i < SEMS; i++) if (!sems[i].used) {
        pthread_condattr_t attr; pthread_condattr_init(&attr);
        pthread_condattr_setclock(&attr, CLOCK_MONOTONIC);
        pthread_mutex_init(&sems[i].m, 0); pthread_cond_init(&sems[i].c, &attr);
        sems[i].used = 1; sems[i].count = (unsigned)value; *out = (uint32_t)i;
        atomic_fetch_add(&sem_live, 1);
        pthread_mutex_unlock(&sem_table); return 0;
    }
    pthread_mutex_unlock(&sem_table); return 6;
}
int semaphore_destroy(uint32_t task, uint32_t s)
{
    (void)task;
    if (!s || s >= SEMS || !sems[s].used) return 15;
    pthread_mutex_lock(&sem_table);
    sems[s].used = 0; pthread_mutex_destroy(&sems[s].m); pthread_cond_destroy(&sems[s].c);
    atomic_fetch_sub(&sem_live, 1);
    pthread_mutex_unlock(&sem_table); return 0;
}
int semaphore_signal(uint32_t s)
{
    if (!s || s >= SEMS || !sems[s].used) return 15;
    pthread_mutex_lock(&sems[s].m); sems[s].count++; pthread_cond_signal(&sems[s].c);
    pthread_mutex_unlock(&sems[s].m); return 0;
}
int semaphore_wait(uint32_t s)
{
    if (!s || s >= SEMS || !sems[s].used) return 15;
    pthread_mutex_lock(&sems[s].m);
    while (!sems[s].count) pthread_cond_wait(&sems[s].c, &sems[s].m);
    sems[s].count--; pthread_mutex_unlock(&sems[s].m); return 0;
}
int semaphore_timedwait(uint32_t s, uint64_t wait)
{
    if (!s || s >= SEMS || !sems[s].used) return 15;
    struct timespec deadline; clock_gettime(CLOCK_MONOTONIC, &deadline);
    deadline.tv_sec += (uint32_t)wait; deadline.tv_nsec += (long)(wait >> 32);
    while (deadline.tv_nsec >= 1000000000L) { deadline.tv_sec++; deadline.tv_nsec -= 1000000000L; }
    pthread_mutex_lock(&sems[s].m);
    while (!sems[s].count)
        if (pthread_cond_timedwait(&sems[s].c, &sems[s].m, &deadline) == ETIMEDOUT && !sems[s].count) {
            pthread_mutex_unlock(&sems[s].m); return 49;
        }
    sems[s].count--; pthread_mutex_unlock(&sems[s].m); return 0;
}
/* workloop.c asks this only about pthread_self(). */
uint32_t pthread_mach_thread_np(pthread_t thread) { (void)thread; return (uint32_t)syscall(SYS_gettid); }
static __thread const void *tsd[16];
void _pthread_setspecific_static(unsigned long key, const void *value) { if (key < 16) tsd[key] = value; }
unsigned int _pthread_qos_class_decode(unsigned long p, int *relative, unsigned long *flags)
{
    if (relative) *relative = (signed char)(p & 0xff);
    if (flags) *flags = p & ~0xffffUL;
    return (unsigned int)((p >> 8) & 0xff);
}
unsigned long _pthread_qos_class_encode(unsigned int qos, int relative, unsigned long flags)
{ return flags | ((unsigned long)qos << 8) | (unsigned long)(unsigned char)relative; }
int thread_info(uint32_t t, int f, int *info, unsigned int *count) { (void)t; (void)f; (void)info; (void)count; return 0; }
void _simple_dprintf(int fd, const char *format, ...)
{ va_list ap; va_start(ap, format); vdprintf(fd, format, ap); va_end(ap); }
/* The adapter's own threads are created through the credential module. */
static atomic_int internal_creations;
int xsim_workqueue_pthread_create(void *thread, void *(*start)(void *), void *argument)
{ atomic_fetch_add(&internal_creations, 1); return pthread_create(thread, 0, start, argument); }
void xsim_kqueue_spawn_prepare(void) {}
void xsim_kqueue_spawn_parent(void) {}
void xsim_kqueue_spawn_child(void) {}
int xsim_workloop_sync_ipc_rpc(uint32_t name, int *error, uint64_t *state) { (void)name; *error = 45; *state = 0; return 0; }
int xsim_workloop_sync_ipc_backend_rpc(uint32_t op, uint64_t id, uint32_t name, uint32_t servicer, uint64_t out)
{ (void)op; (void)id; (void)name; (void)servicer; (void)out; return 0; }
static __thread int outside_state;
static int xsim_fixture_disable_outside_qos;
static int outside_qos(int enabled) { int previous = outside_state; outside_state = enabled; return previous; }
void *dlsym(void *handle, const char *name)
{
    (void)handle;
    if (xsim_fixture_disable_outside_qos) return 0;
    return strcmp(name, "xsim_pthread_workloop_outside_qos") ? 0 : (void *)outside_qos;
}

/* A minimal engine: EVFILT_USER notes per queue, fired by the test. */
struct kev { uint64_t ident; int16_t filter; uint16_t flags; uint32_t fflags; int64_t data; uint64_t udata, ext[2]; };
enum { KQS = 256, KNOTES = 160 };
static struct { int used, fd, wake; struct { int used, pending; struct kev ev; } notes[KNOTES]; } kqs[KQS];
static pthread_mutex_t kq_lock = PTHREAD_MUTEX_INITIALIZER;
int xsim_kqueue_impl(void)
{
    pthread_mutex_lock(&kq_lock);
    for (int i = 0; i < KQS; i++) if (!kqs[i].used) {
        memset(&kqs[i], 0, sizeof(kqs[i])); kqs[i].used = 1;
        kqs[i].fd=epoll_create1(EPOLL_CLOEXEC); kqs[i].wake=eventfd(0,EFD_NONBLOCK|EFD_CLOEXEC);
        struct epoll_event ev={.events=EPOLLIN};
        if(kqs[i].fd<0 || kqs[i].wake<0 || epoll_ctl(kqs[i].fd,EPOLL_CTL_ADD,kqs[i].wake,&ev))abort();
        pthread_mutex_unlock(&kq_lock); return kqs[i].fd;
    }
    pthread_mutex_unlock(&kq_lock); errno = EMFILE; return -1;
}
static int queue_index(int fd) {for(int i=0;i<KQS;i++)if(kqs[i].used && kqs[i].fd==fd)return i;abort();}
int xsim_kqueue_close(int fd) { pthread_mutex_lock(&kq_lock); int i=queue_index(fd);close(kqs[i].wake);close(fd);kqs[i].used = 0; pthread_mutex_unlock(&kq_lock); return 0; }
void xsim_kqueue_closed_fd(int fd) { (void)fd; }
int xsim_kevent64_impl(int fd, const struct kev *changes, int nchanges, struct kev *events, int nevents,
                       unsigned int flags, const void *timeout)
{
    (void)flags; (void)timeout;
    pthread_mutex_lock(&kq_lock);
    __typeof__(&kqs[0]) kq = &kqs[queue_index(fd)];
    for (int i = 0; i < nchanges; i++) {
        int slot = -1;
        for (int j = 0; j < KNOTES; j++)
            if (kq->notes[j].used && kq->notes[j].ev.ident == changes[i].ident && kq->notes[j].ev.filter == changes[i].filter) slot = j;
        if (changes[i].flags & 2) { if (slot >= 0) kq->notes[slot].used = 0; continue; }
        if (slot < 0) for (int j = 0; j < KNOTES && slot < 0; j++) if (!kq->notes[j].used) slot = j;
        kq->notes[slot].used = 1; kq->notes[slot].ev = changes[i];
    }
    int count = 0;
    if (!nchanges && nevents)
        for (int j = 0; j < KNOTES && !count; j++)
            if (kq->notes[j].used && kq->notes[j].pending) {
                kq->notes[j].pending = 0; uint64_t credit; (void)read(kq->wake,&credit,8); events[0] = kq->notes[j].ev; events[0].flags = 0x25; count = 1;
            }
    pthread_mutex_unlock(&kq_lock);
    return count;
}
static void fire(uint64_t id, uint64_t ident)
{
    struct xsim_workloop_snapshot snapshot;
    if (xsim_workloop_inspect(id, &snapshot)) { printf("fire: no loop %llx\n", (unsigned long long)id); exit(90); }
    pthread_mutex_lock(&kq_lock);
    for (int j = 0; j < KNOTES; j++)
        if (kqs[queue_index(snapshot.descriptor)].notes[j].used && kqs[queue_index(snapshot.descriptor)].notes[j].ev.ident == ident)
            kqs[queue_index(snapshot.descriptor)].notes[j].pending = 1;
    uint64_t credit=1; if(write(kqs[queue_index(snapshot.descriptor)].wake,&credit,8)!=8)abort();
    pthread_mutex_unlock(&kq_lock);
}

/* ---- the registered callback and its records ---- */
enum { RECORDS = 512, DELETE_REQUEST = 1, BLOCK_USR1 = 2, FORK = 4, SLOW = 8 };
struct record { uint64_t id; int tid, nice, usr1_blocked, manager_tid, worker_start_nice; unsigned long qos;
                uint64_t begin, end; int16_t filter; uint64_t ident; };
static struct record records[RECORDS];
static atomic_int nrecords, ncompleted; /* entered and returned callbacks */
static atomic_int actions;
static pthread_mutex_t done_lock = PTHREAD_MUTEX_INITIALIZER;
static pthread_cond_t done_cond = PTHREAD_COND_INITIALIZER;
static int forked_child = -1;
static uint64_t now_ns(void) { struct timespec t; clock_gettime(CLOCK_MONOTONIC, &t); return (uint64_t)t.tv_sec * 1000000000ULL + (uint64_t)t.tv_nsec; }
static __thread struct xsim_kevent_qos thread_reply[1];
static void callback(uint64_t *id, void **events, int *count)
{
    struct xsim_kevent_qos *event = *events;
    int index = atomic_fetch_add(&nrecords, 1);
    struct record *r = &records[index];
    sigset_t mask; pthread_sigmask(SIG_BLOCK, 0, &mask);
    struct xsim_workloop_lineage lineage = {0};
    xsim_workloop_lineage(*id, &lineage);
    *r = (struct record){ .id = *id, .tid = (int)syscall(SYS_gettid), .nice = getpriority(PRIO_PROCESS, 0),
        .usr1_blocked = sigismember(&mask, SIGUSR1), .manager_tid = lineage.manager_tid,
        .worker_start_nice = lineage.worker_start_nice, .qos = (unsigned long)tsd[4], .begin = now_ns(),
        .filter = event->filter, .ident = event->ident };
    int act = atomic_load(&actions);
    if (act & SLOW) usleep(150000);
    if (act & BLOCK_USR1) { sigset_t usr1; sigemptyset(&usr1); sigaddset(&usr1, SIGUSR1); pthread_sigmask(SIG_BLOCK, &usr1, 0); }
    if ((act & FORK) && event->filter == -10) {
        int child = fork();
        if (!child) return; /* the child returns into the adapter, which ends this thread */
        forked_child = child;
    }
    r->end = now_ns();
    if ((act & DELETE_REQUEST) && event->filter == -17) {
        thread_reply[0] = (struct xsim_kevent_qos){ .ident = *id, .filter = -17, .flags = 2, .fflags = 1 };
        *events = thread_reply; *count = 1;
    } else *count = 0;
    atomic_fetch_add(&ncompleted, 1);
    pthread_mutex_lock(&done_lock); pthread_cond_broadcast(&done_cond); pthread_mutex_unlock(&done_lock);
}
static int wait_records(int n, int seconds)
{
    uint64_t deadline = now_ns() + (uint64_t)seconds * 1000000000ULL;
    while (atomic_load(&ncompleted) < n) {
        if (now_ns() > deadline) return 0;
        pthread_mutex_lock(&done_lock);
        struct timespec ts; clock_gettime(CLOCK_REALTIME, &ts); ts.tv_nsec += 5000000;
        if (ts.tv_nsec >= 1000000000L) { ts.tv_sec++; ts.tv_nsec -= 1000000000L; }
        pthread_cond_timedwait(&done_cond, &done_lock, &ts);
        pthread_mutex_unlock(&done_lock);
    }
    return 1;
}
static int threads(void)
{
    DIR *d = opendir("/proc/self/task"); int n = 0; struct dirent *e;
    while ((e = readdir(d))) n += e->d_name[0] != '.';
    closedir(d); return n;
}
static int distinct(int from, int to, int field)
{
    int seen[RECORDS], n = 0;
    for (int i = from; i < to; i++) {
        int v = field ? records[i].manager_tid : records[i].tid, found = 0;
        for (int j = 0; j < n; j++) found |= seen[j] == v;
        if (!found) seen[n++] = v;
    }
    return n;
}
static long change(uint64_t id, struct xsim_kevent_qos *e)
{
    struct xsim_kevent_qos out[1];
    long r = xsim_sys_kevent_id(id, e, 1, out, 1, 0, 0, 0x400 | 1 | 2);
    if (r) { printf("change id=%llx result=%ld data=%lld\n", (unsigned long long)id, r, r > 0 ? (long long)out[0].data : 0LL); exit(91); }
    return r;
}
static void request(uint64_t id, unsigned int qos)
{
    struct xsim_kevent_qos e = { .ident = id, .filter = -17, .flags = 1 | 4, .fflags = 1, .qos = (int)_pthread_qos_class_encode(qos, 0, 0) };
    change(id, &e);
}
static void user_note(uint64_t id, uint64_t ident, unsigned int qos)
{
    struct xsim_kevent_qos e = { .ident = ident, .filter = -10, .flags = 1 | 4 | 0x20, .qos = (int)_pthread_qos_class_encode(qos, 0, 0) };
    change(id, &e);
}
static void remove_note(uint64_t id, uint64_t ident)
{
    struct xsim_kevent_qos e = { .ident = ident, .filter = -10, .flags = 2 };
    change(id, &e);
}
#define CHECK(c, code) do { if (!(c)) { printf("check failed line %d: %s\n", __LINE__, #c); return code; } } while (0)

int main(void)
{
    int base = getpriority(PRIO_PROCESS, 0);
    setvbuf(stdout, 0, _IOLBF, 0);
    CHECK(!xsim_workloop_setup(callback, base), 10);
    int t0 = threads();
    /* 1. One loop with a persistent note: deliveries reuse one parked worker. */
    const uint64_t A = 0xa11ce;
    user_note(A, 1, 0x15);
    int start = atomic_load(&nrecords);
    for (int i = 0; i < 20; i++) { fire(A, 1); CHECK(wait_records(start + i + 1, 5), 12); }
    int reuse = distinct(start, start + 20, 0), managers = distinct(start, start + 20, 1);
    printf("persistent_note deliveries=20 worker_threads=%d managers=%d added_threads=%d\n", reuse, managers, threads() - t0);
    CHECK(reuse == 1 && managers == 1 && threads() - t0 == 2, 13);
    /* 2. The signal mask a callback leaves is not seen by the next one. */
    atomic_store(&actions, BLOCK_USR1); fire(A, 1); CHECK(wait_records(start + 21, 5), 14);
    atomic_store(&actions, 0); fire(A, 1); CHECK(wait_records(start + 22, 5), 15);
    printf("signal_mask same_worker=%d next_usr1_blocked=%d\n", records[start + 20].tid == records[start + 21].tid, records[start + 21].usr1_blocked);
    CHECK(records[start + 20].tid == records[start + 21].tid && !records[start + 21].usr1_blocked, 16);
    /* 3. A background job raises the worker's nice. A second background job
     *    reuses it; a default job starts on a new worker at the base nice. */
    user_note(A, 2, 0x09);
    fire(A, 2); CHECK(wait_records(start + 23, 5), 17);
    fire(A, 2); CHECK(wait_records(start + 24, 5), 18);
    fire(A, 1); CHECK(wait_records(start + 25, 5), 19);
    struct record *bg1 = &records[start + 22], *bg2 = &records[start + 23], *def = &records[start + 24];
    printf("nice base=%d background=%d/%d same_worker=%d default=%d new_worker=%d start_nice=%d qos=0x%lx/0x%lx\n", base,
        bg1->nice, bg2->nice, bg1->tid == bg2->tid, def->nice, def->tid != bg2->tid, def->worker_start_nice, bg1->qos, def->qos);
    CHECK(bg1->nice == base + 4 && bg2->nice == base + 4 && bg1->tid == bg2->tid, 20);
    CHECK(def->nice == base && def->tid != bg2->tid && def->worker_start_nice == base, 21);
    CHECK(bg1->qos == _pthread_qos_class_encode(0x09, 0, 0) && def->qos == _pthread_qos_class_encode(0x15, 0, 0), 38);
    /* 4. A worker idle past the 5 s window exits; the next delivery gets a new one. */
    int before_idle = threads();
    usleep(5600000);
    int after_idle = threads();
    fire(A, 1); CHECK(wait_records(start + 26, 5), 22);
    printf("idle_window threads_before=%d after=%d new_worker=%d same_manager=%d\n", before_idle, after_idle,
        records[start + 25].tid != def->tid, records[start + 25].manager_tid == def->manager_tid);
    CHECK(after_idle == before_idle - 1 && records[start + 25].tid != def->tid && records[start + 25].manager_tid == def->manager_tid, 23);
    /* 5. Transient loops: each request loop is retired idle after its callback
     *    deletes the request; the next new loop reuses the parked manager. */
    remove_note(A, 1); remove_note(A, 2);
    usleep(100000);
    const uint64_t B = 0xb0b;
    atomic_store(&actions, DELETE_REQUEST);
    int tstart = atomic_load(&nrecords), recreated = 0;
    for (int i = 0; i < 20; i++) {
        struct xsim_workloop_snapshot s;
        if (i) { for (int k = 0; k < 200 && !xsim_workloop_inspect(B, &s); k++) usleep(2000);
                 recreated += !!xsim_workloop_inspect(B, &s); }
        request(B, 0x15); CHECK(wait_records(tstart + i + 1, 5), 24);
        usleep(50000);
    }
    printf("transient_loops cycles=20 recreated=%d managers=%d workers=%d\n", recreated,
        distinct(tstart, tstart + 20, 1), distinct(tstart, tstart + 20, 0));
    CHECK(recreated == 19 && distinct(tstart, tstart + 20, 1) == 1 && distinct(tstart, tstart + 20, 0) == 1, 25);
    /* 6. A parked manager exits with its worker after the window. */
    int parked = threads();
    usleep(5600000);
    int expired = threads();
    request(B, 0x15); CHECK(wait_records(tstart + 21, 5), 26);
    printf("parked_manager threads_before=%d after=%d new_manager=%d\n", parked, expired,
        records[tstart + 20].manager_tid != records[tstart + 19].manager_tid);
    CHECK(expired == parked - 2 && records[tstart + 20].manager_tid != records[tstart + 19].manager_tid, 27);
    usleep(100000);
    /* 7. Two loops run concurrently on different workers; one loop never overlaps itself. */
    const uint64_t C = 0xc0c, D = 0xd0d;
    user_note(C, 1, 0x15); user_note(D, 1, 0x15);
    int cstart = atomic_load(&nrecords);
    atomic_store(&actions, SLOW);
    fire(C, 1); fire(D, 1); usleep(30000); fire(C, 1);
    CHECK(wait_records(cstart + 3, 5), 29);
    struct record *c1 = 0, *c2 = 0, *d1 = 0;
    for (int i = cstart; i < cstart + 3; i++) {
        if (records[i].id == C) { if (!c1) c1 = &records[i]; else c2 = &records[i]; }
        if (records[i].id == D) d1 = &records[i];
    }
    CHECK(c1 && c2 && d1, 30);
    int overlap = c1->begin < d1->end && d1->begin < c1->end, serial = c2->begin >= c1->end;
    printf("concurrency cross_loop_overlap=%d distinct_workers=%d same_loop_serial=%d\n", overlap, c1->tid != d1->tid, serial);
    CHECK(overlap && c1->tid != d1->tid && serial, 31);
    /* 8. A callback that forks: the child ends that thread and exits 0; the
     *    parent's worker serves the next delivery. */
    atomic_store(&actions, FORK);
    int fstart = atomic_load(&nrecords);
    fire(C, 1); CHECK(wait_records(fstart + 1, 5), 32);
    atomic_store(&actions, 0);
    int status = -1;
    CHECK(forked_child > 0 && waitpid(forked_child, &status, 0) == forked_child, 33);
    fire(C, 1); CHECK(wait_records(fstart + 2, 5), 34);
    printf("fork_in_callback child_status=0x%x parent_next_same_worker=%d\n", status, records[fstart].tid == records[fstart + 1].tid);
    CHECK(WIFEXITED(status) && !WEXITSTATUS(status) && records[fstart].tid == records[fstart + 1].tid, 35);
    /* 9. At most four retired managers park, each with its worker. */
    remove_note(C, 1); remove_note(D, 1);
    usleep(5600000);
    int quiet = threads();
    atomic_store(&actions, DELETE_REQUEST | SLOW);
    int pstart = atomic_load(&nrecords);
    for (uint64_t i = 0; i < 6; i++) request(0x600 + i, 0x15);
    CHECK(wait_records(pstart + 6, 10), 36);
    usleep(400000);
    int settled = threads();
    printf("park_limit quiet=%d after_six_loops=%d parked_threads=%d\n", quiet, settled, settled - quiet);
    CHECK(quiet == t0 && settled - quiet == 8, 37);
    printf("internal_creations=%d\n", atomic_load(&internal_creations));
    CHECK(atomic_load(&internal_creations) > 0, 38);
    printf("lifecycle_fixture_passed=1\n");
    return 0;
}
