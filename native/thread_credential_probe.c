/* Qualification probe for per-thread Darwin credentials (xnu-12377.1.9
 * kern_prot.c gettid/settid/setgroups, kern_fork.c uthread_init/forkproc,
 * kern_exec.c). Public calls go through the simulator's original libraries.
 * Each mode is its own synthetic task; Linux credentials are never changed.
 * Every expectation is XNU behavior, so the accepted provider fails them. */
#include <stdint.h>
#include <stddef.h>
#include <stdatomic.h>
#include "xsim-credentials.h"

extern int printf(const char *, ...), fflush(void *), *__error(void);
extern int getpid(void);
extern uint32_t getuid(void), geteuid(void), getgid(void), getegid(void);
extern int setuid(uint32_t), seteuid(uint32_t), setegid(uint32_t);
extern int setgid(uint32_t),setreuid(uint32_t,uint32_t),setregid(uint32_t,uint32_t);
extern int getgroups(int, uint32_t *), setgroups(int, const uint32_t *), __initgroups(uint32_t, const uint32_t *, int);
extern int pthread_getugid_np(uint32_t *, uint32_t *), pthread_setugid_np(uint32_t, uint32_t);
extern int pthread_create(void **, const void *, void *(*)(void *), void *), pthread_join(void *, void **);
extern void *dispatch_get_global_queue(long, unsigned long);
extern void dispatch_async_f(void *, void *, void (*)(void *));
extern int fork(void), setsid(void), waitpid(int, int *, int), execve(const char *, char *const *, char *const *);
extern void _exit(int);
extern char ***_NSGetEnviron(void);
extern int proc_pidinfo(int, int, uint64_t, void *, int);
extern void *dlsym(void *, const char *);
struct image_info { const char *path; const void *base; const char *symbol; const void *address; };
extern int dladdr(const void *, struct image_info *);
extern long __linux_syscall(long, long, long, long, long, long, long);
extern uint32_t mach_task_self_, mig_get_reply_port(void);
extern void mig_dealloc_reply_port(uint32_t), mig_put_reply_port(uint32_t), mach_msg_destroy(void *);
extern int mach_msg(void *, uint32_t, uint32_t, uint32_t, uint32_t, uint32_t, uint32_t);

static int checks, failures;
static void check(const char *name, int pass, const char *detail, long a, long b)
{
    checks++; failures += !pass;
    printf("check name=%s pass=%d %s a=%ld b=%ld\n", name, pass, detail, a, b); fflush(0);
}
static int eq(const char *a, const char *b) { while (*a && *a == *b) { a++; b++; } return *a == *b; }
static long number(const char *s) { long v = 0; while (*s >= '0' && *s <= '9') v = v * 10 + *s++ - '0'; return v; }
static void pause_ms(long ms)
{ const struct { long sec, nsec; } d = {ms / 1000, (ms % 1000) * 1000000}; __linux_syscall(35, (uintptr_t)&d, 0, 0, 0, 0, 0); }
static long tid(void) { return __linux_syscall(186, 0, 0, 0, 0, 0, 0); }

/* gettid as the public function reports it: -1 with errno, or 0 and IDs. */
struct ugid { int result, error; uint32_t uid, gid; };
static struct ugid getugid(void)
{
    struct ugid v = {0, 0, 0xaaaaaaaaU, 0xbbbbbbbbU};
    *__error() = 0; v.result = pthread_getugid_np(&v.uid, &v.gid); v.error = *__error();
    return v;
}
static int setugid(uint32_t uid, uint32_t gid, int *error)
{ *__error() = 0; int r = pthread_setugid_np(uid, gid); *error = *__error(); return r; }
static int groups(uint32_t *list, int capacity, int *error)
{ *__error() = 0; int r = getgroups(capacity, list); *error = *__error(); return r; }

/* Diagnostic subject snapshot from the candidate's private routine. */
#pragma pack(push, 4)
struct header { uint32_t bits, size, remote, local, voucher; int32_t id; };
struct subject_request { struct header h; unsigned char ndr[8]; uint32_t operation, first, second; uint64_t address, extra; };
struct subject_reply { struct header h; unsigned char ndr[8]; int32_t code, result; uint32_t value; };
#pragma pack(pop)
static int subject(struct xsim_credential_subject *out)
{
    union { struct subject_request q; struct subject_reply r; unsigned char bytes[128]; } m = {0};
    uint32_t port = mig_get_reply_port();
    m.q.h = (struct header){19 | (21 << 8), 60, mach_task_self_, port, 0, 716210};
    m.q.ndr[4] = 1; m.q.operation = XSIM_CREDENTIAL_SUBJECT;
    m.q.address = (uintptr_t)out; m.q.extra = sizeof(*out);
    int result = mach_msg(&m, 1 | 2, 60, sizeof(m), port, 0, 0);
    if (result) { mig_dealloc_reply_port(port); return -1000; }
    if (m.r.h.id != 716310 || m.r.code) { mach_msg_destroy(&m); return m.r.code ? m.r.code : -1001; }
    return m.r.result;
}
static int credential_operation(uint32_t operation,uint32_t first,uint64_t address)
{
    union {struct subject_request q;struct subject_reply r;unsigned char bytes[128];} m={0};
    uint32_t port=mig_get_reply_port();
    m.q.h=(struct header){19|(21<<8),60,mach_task_self_,port,0,716210};
    m.q.ndr[4]=1;m.q.operation=operation;m.q.first=first;m.q.address=address;
    int r=mach_msg(&m,1|2|0x10|0x100,60,sizeof(m),port,1000,0);
    if(r){mig_dealloc_reply_port(port);return -1000;}
    if(m.r.h.id!=716310||m.r.code){mach_msg_destroy(&m);return -1001;}
    return m.r.result;
}
static void report_subject(const char *label)
{
    struct xsim_credential_subject s = {0};
    int r = subject(&s);
    printf("subject label=%s tid=%ld result=%d selected=%u version=%llu thread=%llu pid=%u generation=%u "
           "uid=%u,%u,%u gid=%u,%u,%u ngroups=%u group0=%u origin=%u flags=0x%x gmuid=%u "
           "process_uid=%u,%u,%u process_gid=%u,%u,%u process_ngroups=%u process_origin=%u process_flags=0x%x\n",
           label, tid(), r, s.selected, (unsigned long long)s.version, (unsigned long long)s.thread_id, s.pid,
           s.generation, s.subject.uid[0], s.subject.uid[1], s.subject.uid[2], s.subject.gid[0], s.subject.gid[1],
           s.subject.gid[2], s.subject.ngroups, s.subject.groups[0], s.subject.group_origin, s.subject.flags,
           s.subject.gmuid, s.process.uid[0], s.process.uid[1], s.process.uid[2], s.process.gid[0], s.process.gid[1],
           s.process.gid[2], s.process.ngroups, s.process.group_origin, s.process.flags);
    fflush(0);
}

/* The calling thread's identity matches an override or the process. */
static int identity_is(uint32_t uid, uint32_t gid)
{ return getuid() == uid && geteuid() == uid && getgid() == gid && getegid() == gid; }
static int override_is(uint32_t uid, uint32_t gid)
{
    struct ugid v = getugid(); uint32_t list[16] = {0}; int error = 0;
    return v.result == 0 && v.uid == uid && v.gid == gid && identity_is(uid, gid) &&
           groups(list, 16, &error) == 1 && list[0] == gid;
}
static int no_override(void) { struct ugid v = getugid(); return v.result == -1 && v.error == 3; }

/* A forked child reports through its exit status; a signal is a failure. */
static int child_status(int pid)
{
    int status = -1, waited;
    do waited = waitpid(pid, &status, 0); while (waited < 0 && *__error() == 4);
    if (waited != pid) return -2;
    return (status & 0x7f) ? 1000 + (status & 0x7f) : (status >> 8) & 0xff;
}

static int (*sandbox_call)(const char *, int, void *);
static void call12(const char *label)
{
    struct { uint64_t fd, mode; } request = {UINT64_MAX, 0x102};
    *__error() = 0; int r = sandbox_call("Sandbox", 12, &request), e = *__error();
    check(label, r == -1 && e == 22, "sandbox_call12_v79_invalid_descriptor_contract", r, e);
}

/* ---- threads: concurrent overrides, conventions, inheritance, workqueue ---- */
static _Atomic int stage, peer_ready, leader_checked, dispatched;
static struct ugid dispatched_ugid; static uint32_t dispatched_uid;
static void *inherit_child(void *unused)
{
    (void)unused;
    report_subject("created_by_overridden_thread");
    return (void *)(intptr_t)(override_is(1001, 1002) ? 1 : 2);
}
static void *fresh_child(void *unused) { (void)unused; return (void *)(intptr_t)(no_override() && identity_is(0, 0) ? 1 : 2); }
static void dispatched_block(void *unused)
{ (void)unused; dispatched_ugid = getugid(); dispatched_uid = getuid(); atomic_store(&dispatched, 1); }
static int wait_flag(_Atomic int *flag, int value)
{ for (int i = 0; i < 10000; i++) { if (atomic_load(flag) >= value) return 1; pause_ms(1); } return 0; }

static void *worker_a(void *unused)
{
    (void)unused; int error = 0;
    check("a_no_override_before_set", no_override(), "gettid_esrch_before_settid", getugid().result, getugid().error);
    check("a_settid", setugid(1001, 1002, &error) == 0, "settid_root_process", error, 0);
    check("a_override_visible", override_is(1001, 1002), "gettid_getters_getgroups_follow_override", getuid(), getgid());
    report_subject("a_overridden");
    /* The first workqueue use of this process happens on the overridden
     * thread: its new workqueue threads must take the process credential. */
    dispatch_async_f(dispatch_get_global_queue(0, 0), 0, dispatched_block);
    int done = wait_flag(&dispatched, 1);
    check("workqueue_thread_no_override", done && dispatched_ugid.result == -1 && dispatched_ugid.error == 3 &&
          dispatched_uid == 0, "dispatch_async_from_overridden_thread", dispatched_ugid.result, dispatched_uid);
    void *thread = 0, *value = 0;
    check("pthread_inherits_override", pthread_create(&thread, 0, inherit_child, 0) == 0 &&
          pthread_join(thread, &value) == 0 && value == (void *)1, "uthread_init_same_task", (long)(intptr_t)value, 0);
    /* Negative control: an ordinary pthread whose start routine lies in the
     * adapter's own text still inherits; only adapter-created threads don't. */
    void *(*adapter_getuid)(void *) = dlsym((void *)(intptr_t)-2, "xsim_sys_getuid");
    struct image_info image = {0};
    int in_adapter = adapter_getuid && dladdr((void *)adapter_getuid, &image) && image.path;
    const char *p = in_adapter ? image.path : "";
    while (*p) p++;
    in_adapter = in_adapter && p - image.path >= 20 && eq(p - 20, "libxsim_kernel.dylib");
    thread = 0; value = 0;
    int created = in_adapter && pthread_create(&thread, 0, adapter_getuid, 0) == 0 && pthread_join(thread, &value) == 0;
    printf("negative_control adapter_start=%p image=%s\n", (void *)adapter_getuid, in_adapter ? image.path : "missing");
    check("adapter_text_start_routine_still_inherits", created && (uintptr_t)value == 1001,
          "ordinary_pthread_start_in_adapter_text", in_adapter, (long)(uintptr_t)value);
    atomic_store(&stage, 1);
    if (!wait_flag(&peer_ready, 1)) return (void *)1;
    check("a_keeps_own_override_beside_b", override_is(1001, 1002), "distinct_concurrent_overrides", getuid(), getgid());
    if (!wait_flag(&leader_checked, 1)) return (void *)1;
    call12("call12_with_override");
    check("a_double_set_eperm", setugid(1003, 1004, &error) == -1 && error == 1, "settid_with_override", error, 0);
    check("a_revert", setugid(0xffffff9bu, 0xffffff9bu, &error) == 0 && no_override() && identity_is(0, 0),
          "revert_restores_process_credential", error, getuid());
    report_subject("a_reverted");
    check("a_second_revert_eperm", setugid(0xffffff9bu, 0xffffff9bu, &error) == -1 && error == 1,
          "revert_without_override", error, 0);
    atomic_store(&stage, 2);
    return 0;
}
static void *worker_b(void *unused)
{
    (void)unused; int error = 0;
    if (!wait_flag(&stage, 1)) return (void *)1;
    check("b_settid", setugid(2001, 2002, &error) == 0, "second_thread_settid", error, 0);
    check("b_override_visible", override_is(2001, 2002), "second_override", getuid(), getgid());
    atomic_store(&peer_ready, 1);
    if (!wait_flag(&stage, 2)) return (void *)1;
    check("b_unchanged_by_a_revert", override_is(2001, 2002), "per_thread_isolation", getuid(), getgid());
    return 0; /* exits while overridden */
}
static void threads_mode(void)
{
    check("leader_no_override", no_override(), "gettid_esrch", getugid().result, getugid().error);
    check("leader_process_identity", identity_is(0, 0), "root_entry", getuid(), getgid());
    report_subject("leader_initial");
    void *a = 0, *b = 0, *va = (void *)7, *vb = (void *)7;
    pthread_create(&a, 0, worker_a, 0); pthread_create(&b, 0, worker_b, 0);
    if (wait_flag(&peer_ready, 1))
        check("leader_unchanged_while_two_overrides", no_override() && identity_is(0, 0), "process_not_changed", getuid(), getgid());
    atomic_store(&leader_checked, 1);
    check("threads_joined", a && b && pthread_join(a, &va) == 0 && pthread_join(b, &vb) == 0 && !va && !vb,
          "workers_completed", (long)(intptr_t)va, (long)(intptr_t)vb);
    check("leader_after_override_thread_exit", no_override() && identity_is(0, 0), "exit_leaves_process", getuid(), getgid());
    void *c = 0, *vc = 0;
    check("fresh_thread_after_exit", pthread_create(&c, 0, fresh_child, 0) == 0 && pthread_join(c, &vc) == 0 && vc == (void *)1,
          "no_stale_inheritance", (long)(intptr_t)vc, 0);
    report_subject("leader_final");
}

/* ---- privilege: process privilege governs set, revert and groups ---- */
static _Atomic int pstage;
static void *privileged_worker(void *unused)
{
    (void)unused; int error = 0;
    check("w_settid", setugid(1001, 1002, &error) == 0, "settid_root_process", error, 0);
    atomic_store(&pstage, 1);
    if (!wait_flag(&pstage, 2)) return (void *)1;
    check("w_revert_refused_unprivileged", setugid(0xffffff9bu, 0xffffff9bu, &error) == -1 && error == 1,
          "proc_suser_precedes_revert", error, 0);
    check("w_override_survives_process_seteuid", override_is(1001, 1002), "override_independent_of_process", getuid(), geteuid());
    const uint32_t list[] = {7};
    *__error() = 0; int r = setgroups(1, list); error = *__error();
    check("w_setgroups_refused_unprivileged", r == -1 && error == 1, "process_privilege_for_override_groups", r, error);
    atomic_store(&pstage, 3);
    if (!wait_flag(&pstage, 4)) return (void *)1;
    check("w_revert_after_privilege_returns", setugid(0xffffff9bu, 0xffffff9bu, &error) == 0 && no_override(),
          "revert_with_privilege", error, 0);
    return 0;
}
static void privilege_mode(void)
{
    void *w = 0, *v = (void *)7; int error = 0;
    pthread_create(&w, 0, privileged_worker, 0);
    wait_flag(&pstage, 1);
    check("leader_seteuid_5", seteuid(5) == 0 && geteuid() == 5 && getuid() == 0, "process_effective_uid_drop", geteuid(), 0);
    atomic_store(&pstage, 2);
    wait_flag(&pstage, 3);
    check("leader_seteuid_0", seteuid(0) == 0 && geteuid() == 0, "real_uid_allows_regain", geteuid(), 0);
    atomic_store(&pstage, 4);
    check("privilege_worker_joined", w && pthread_join(w, &v) == 0 && !v, "worker_completed", (long)(intptr_t)v, 0);
    check("permanent_setuid_1001", setuid(1001) == 0 && identity_is(1001, 0), "virtual_uid_drop", getuid(), geteuid());
    check("settid_refused", setugid(1, 1, &error) == -1 && error == 1 && no_override(), "unprivileged_settid", error, 0);
    const uint32_t wanted[] = {1002, 4242};
    *__error() = 0; int r = setgroups(2, wanted); error = *__error();
    check("setgroups_refused", r == -1 && error == 1, "unprivileged_setgroups", r, error);
    *__error() = 0; r = __initgroups(2, wanted, 1001); error = *__error();
    check("initgroups_refused", r == -1 && error == 1, "unprivileged_initgroups", r, error);
    uint32_t list[16] = {0};
    r = groups(list, 16, &error);
    check("groups_still_unknown", r == -1 && error == 45, "refusal_left_unknown_list", r, error);
    check("root_regain_refused", setuid(0) == -1 && seteuid(0) == -1 && identity_is(1001, 0), "permanent_drop", geteuid(), 0);
    report_subject("unprivileged_final");
}

/* ---- groups: unknown entry, errors, set, rotate, clear, init, override ---- */
static _Atomic int gstage;
static void *groups_worker(void *unused)
{
    (void)unused; int error = 0; uint32_t list[16] = {0};
    check("gw_settid", setugid(1001, 1002, &error) == 0, "settid", error, 0);
    check("gw_override_groups", groups(list, 16, &error) == 1 && list[0] == 1002, "settid_single_group", list[0], 0);
    const uint32_t own[] = {5005};
    check("gw_setgroups_on_override", setgroups(1, own) == 0 && groups(list, 16, &error) == 1 && list[0] == 5005 &&
          getegid() == 5005 && getgid() == 1002, "setgroups_targets_thread_override", list[0], getegid());
    report_subject("gw_override_groups");
    atomic_store(&gstage, 1);
    if (!wait_flag(&gstage, 2)) return (void *)1;
    check("gw_revert_restores_process_groups", setugid(0xffffff9bu, 0xffffff9bu, &error) == 0 &&
          groups(list, 16, &error) == 2 && list[0] == 3003 && list[1] == 4004, "revert", list[0], list[1]);
    return 0;
}
static void groups_mode(void)
{
    uint32_t list[16] = {0}; int error = 0, r;
    r = groups(0, 0, &error);
    check("entry_count_unknown", r == -1 && error == 45, "linux_entry_list_not_represented", r, error);
    r = groups(list, 16, &error);
    check("entry_list_unknown", r == -1 && error == 45, "no_manufactured_groups", r, error);
    report_subject("groups_entry");
    const uint32_t many[17] = {1};
    *__error() = 0; r = setgroups(17, many); error = *__error();
    check("setgroups_17_einval", r == -1 && error == 22, "count_checked_first", r, error);
    int child = fork();
    /* Its own process group: the accepted legacy path aborts the group. */
    if (!child) { setsid(); *__error() = 0; int c = setgroups(2, (const uint32_t *)8); _exit(c == -1 && *__error() == 14 ? 0 : 3); }
    check("setgroups_bad_list_efault", child > 0 && child_status(child) == 0, "copyin_fault", child, 0);
    const uint32_t wanted[] = {1002, 4242};
    check("setgroups_two", setgroups(2, wanted) == 0, "root_setgroups", 0, 0);
    check("count_query", groups(0, 0, &error) == 2, "size_zero_returns_count", 0, 0);
    r = groups(list, 1, &error);
    check("small_buffer_einval", r == -1 && error == 22, "buffer_smaller_than_count", r, error);
    r = groups(list, 16, &error);
    check("groups_and_egid", r == 2 && list[0] == 1002 && list[1] == 4242 && getegid() == 1002 && getgid() == 0,
          "effective_gid_is_groups0", list[0], getegid());
    child = fork();
    if (!child) { setsid(); int e = 0; int c = groups((uint32_t *)8, 16, &e); _exit(c == -1 && e == 14 ? 0 : 3); }
    check("getgroups_bad_buffer_efault", child > 0 && child_status(child) == 0, "copyout_fault", child, 0);
    report_subject("groups_set");
    check("setegid_rotation", setegid(4242) == 0 && groups(list, 16, &error) == 2 && list[0] == 4242 && list[1] == 1002,
          "kauth_cred_change_egid_swap", list[0], list[1]);
    check("clear_installs_zero", setgroups(0, 0) == 0 && groups(list, 16, &error) == 1 && list[0] == 0 && getegid() == 0,
          "empty_list_is_group_0", list[0], getegid());
    const uint32_t init[] = {3003, 4004};
    *__error() = 0; r = __initgroups(2, init, 501); error = *__error();
    check("initgroups", r == 0 && groups(list, 16, &error) == 2 && list[0] == 3003 && list[1] == 4004, "initgroups_gmuid", r, error);
    report_subject("groups_init");
    void *w = 0, *v = (void *)7;
    pthread_create(&w, 0, groups_worker, 0);
    wait_flag(&gstage, 1);
    check("process_groups_unchanged_by_override", groups(list, 16, &error) == 2 && list[0] == 3003, "per_thread_groups", list[0], 0);
    atomic_store(&gstage, 2);
    check("groups_worker_joined", w && pthread_join(w, &v) == 0 && !v, "worker_completed", (long)(intptr_t)v, 0);
    int status = 0; struct { uint32_t pid, ppid, pgid, status; char comm[16]; uint32_t flags, uid, gid, ruid, rgid, svuid, svgid, reserved; } info;
    status = proc_pidinfo(getpid(), 13, 0, &info, sizeof(info));
    check("short_bsd_process_ids", status == 64 && info.gid == 3003 && info.rgid == 0 && (info.flags & 0x100),
          "process_egid_and_sugid", info.gid, info.flags);
}

/* ---- fork and exec: the calling thread's credential becomes the process ---- */
static _Atomic int fstage;
static int fork_result_override, fork_result_plain;
static void *forking_worker(void *unused)
{
    (void)unused; int error = 0;
    setugid(1001, 1002, &error);
    int child = fork();
    if (!child) {
        struct { uint32_t pid, ppid, pgid, status; char comm[16]; uint32_t flags, uid, gid, ruid, rgid, svuid, svgid, reserved; } info;
        int bytes = proc_pidinfo(getpid(), 13, 0, &info, sizeof(info));
        uint32_t list[16] = {0}; int e = 0;
        int ok = no_override() && identity_is(1001, 1002) && groups(list, 16, &e) == 1 && list[0] == 1002 &&
                 bytes == 64 && info.svuid == 1001 && info.svgid == 1002;
        _exit(ok ? 0 : 3);
    }
    fork_result_override = child > 0 ? child_status(child) : -1;
    atomic_store(&fstage, 1);
    if (!wait_flag(&fstage, 2)) return (void *)1;
    setugid(0xffffff9bu, 0xffffff9bu, &error);
    return 0;
}
static void fork_mode(void)
{
    void *w = 0, *v = (void *)7;
    pthread_create(&w, 0, forking_worker, 0);
    wait_flag(&fstage, 1);
    check("fork_from_overridden_thread", fork_result_override == 0, "child_process_credential_is_override", fork_result_override, 0);
    int child = fork();
    if (!child) _exit(no_override() && identity_is(0, 0) ? 0 : 3);
    fork_result_plain = child > 0 ? child_status(child) : -1;
    check("fork_from_plain_thread_beside_override", fork_result_plain == 0, "child_process_credential_is_process", fork_result_plain, 0);
    atomic_store(&fstage, 2);
    check("fork_worker_joined", w && pthread_join(w, &v) == 0 && !v, "worker_completed", (long)(intptr_t)v, 0);
}
static const char *self_path;
static void *execing_worker(void *unused)
{
    (void)unused; int error = 0;
    if (setugid(1001, 1002, &error)) return (void *)1;
    char *arguments[] = {(char *)self_path, "exec-image", "1001", "1002", 0};
    execve(self_path, arguments, *_NSGetEnviron());
    printf("exec_failed errno=%d\n", *__error()); fflush(0);
    return (void *)2;
}
static void exec_image_mode(uint32_t uid, uint32_t gid)
{
    struct { uint32_t pid, ppid, pgid, status; char comm[16]; uint32_t flags, uid, gid, ruid, rgid, svuid, svgid, reserved; } info;
    int bytes = proc_pidinfo(getpid(), 13, 0, &info, sizeof(info));
    uint32_t list[16] = {0}; int error = 0;
    check("exec_image_no_override", no_override(), "new_main_thread_without_override", getugid().result, getugid().error);
    check("exec_image_process_identity", identity_is(uid, gid), "exec_takes_calling_thread_credential", getuid(), getgid());
    check("exec_image_saved_ids", bytes == 64 && info.svuid == uid && info.svgid == gid && info.ruid == uid,
          "saved_ids_become_effective", info.svuid, info.svgid);
    check("exec_image_groups", groups(list, 16, &error) == 1 && list[0] == gid, "override_group_list", list[0], 0);
    report_subject("exec_image");
}

/* ---- errors (revision 3): every result and errno is copied into
 * temporaries by the statement after its call, then printed with labels. ---- */
static void boundary(const char *name, const char *call, long result, int error, long want_result, int want_error)
{
    int pass = result == want_result && error == want_error;
    checks++; failures += !pass;
    printf("boundary name=%s pass=%d call=%s result=%ld errno=%d expected_result=%ld expected_errno=%d\n",
           name, pass, call, result, error, want_result, want_error);
    fflush(0);
}
/* A child in its own process group runs one faulting call and reports its
 * own captured values; the parent counts its exit status once. */
static void child_boundary(const char *name, int which)
{
    int child = fork();
    if (!child) {
        setsid();
        long r = 0; int e = 0, ok = 0; uint32_t uid = 0xaaaaaaaaU, gid = 0xbbbbbbbbU;
        switch (which) {
        case 1: case 5:
            *__error() = 0; r = setgroups(2, (const uint32_t *)8); e = *__error(); ok = r == -1 && e == 14; break;
        case 2:
            *__error() = 0; r = getgroups(16, (uint32_t *)8); e = *__error(); ok = r == -1 && e == 14; break;
        case 3:
            if (pthread_setugid_np(1001, 1002)) _exit(4);
            *__error() = 0; r = pthread_getugid_np(&uid, (uint32_t *)8); e = *__error();
            ok = r == -1 && e == 14 && uid == 1001; break;
        case 4:
            if (pthread_setugid_np(1001, 1002)) _exit(4);
            *__error() = 0; r = pthread_getugid_np((uint32_t *)8, &gid); e = *__error();
            ok = r == -1 && e == 14 && gid == 0xbbbbbbbbU; break;
        }
        printf("child_boundary name=%s pid=%d pass=%d result=%ld errno=%d uid=0x%x gid=0x%x\n", name, getpid(), ok, r, e, uid, gid);
        fflush(0);
        _exit(ok ? 0 : 3);
    }
    int status = child > 0 ? child_status(child) : -1;
    checks++; failures += status != 0;
    printf("boundary name=%s pass=%d call=fork_child child_pid=%d child_exit=%d expected_child_exit=0\n",
           name, status == 0, child, status);
    fflush(0);
}
static void errors_mode(void)
{
    uint32_t uid = 0xaaaaaaaaU, gid = 0xbbbbbbbbU, list[16] = {0};
    const uint32_t many[17] = {1}, wanted[] = {1002, 4242};
    long r; int e;
    *__error() = 0; r = pthread_getugid_np(&uid, &gid); e = *__error();
    boundary("gettid_without_override", "pthread_getugid_np", r, e, -1, 3);
    *__error() = 0; r = getgroups(0, 0); e = *__error();
    boundary("getgroups_count_unknown", "getgroups(0,NULL)", r, e, -1, 45);
    *__error() = 0; r = getgroups(16, list); e = *__error();
    boundary("getgroups_list_unknown", "getgroups(16,list)", r, e, -1, 45);
    *__error() = 0; r = setgroups(17, many); e = *__error();
    boundary("setgroups_count_17", "setgroups(17,list)", r, e, -1, 22);
    child_boundary("setgroups_bad_list", 1);
    *__error() = 0; r = setgroups(2, wanted); e = *__error();
    boundary("setgroups_root", "setgroups(2,[1002,4242])", r, e, 0, 0);
    *__error() = 0; r = getgroups(1, list); e = *__error();
    boundary("getgroups_buffer_too_small", "getgroups(1,list)", r, e, -1, 22);
    *__error() = 0; r = getgroups(0, 0); e = *__error();
    boundary("getgroups_count_known", "getgroups(0,NULL)", r, e, 2, 0);
    child_boundary("getgroups_bad_buffer", 2);
    child_boundary("gettid_uid_stored_before_gid_fault", 3);
    child_boundary("gettid_bad_uid_pointer", 4);
    *__error() = 0; r = pthread_setugid_np(1001, 1002); e = *__error();
    boundary("settid_root", "pthread_setugid_np(1001,1002)", r, e, 0, 0);
    *__error() = 0; r = pthread_setugid_np(1003, 1004); e = *__error();
    boundary("settid_while_overridden", "pthread_setugid_np(1003,1004)", r, e, -1, 1);
    uid = 0xaaaaaaaaU; gid = 0xbbbbbbbbU;
    *__error() = 0; r = pthread_getugid_np(&uid, &gid); e = *__error();
    boundary("gettid_with_override", "pthread_getugid_np", r, e, 0, 0);
    boundary("gettid_override_values", "uid_gid_out", uid == 1001 && gid == 1002 ? 0 : 1, 0, 0, 0);
    printf("values gettid_uid=%u gettid_gid=%u\n", uid, gid); fflush(0);
    *__error() = 0; r = pthread_setugid_np(0xffffff9bu, 0xffffff9bu); e = *__error();
    boundary("settid_revert", "pthread_setugid_np(NONE,NONE)", r, e, 0, 0);
    *__error() = 0; r = pthread_setugid_np(0xffffff9bu, 0xffffff9bu); e = *__error();
    boundary("settid_revert_without_override", "pthread_setugid_np(NONE,NONE)", r, e, -1, 1);
    *__error() = 0; r = setuid(1001); e = *__error();
    boundary("setuid_permanent_drop", "setuid(1001)", r, e, 0, 0);
    *__error() = 0; r = pthread_setugid_np(1001, 1002); e = *__error();
    boundary("settid_unprivileged", "pthread_setugid_np(1001,1002)", r, e, -1, 1);
    *__error() = 0; r = setgroups(2, wanted); e = *__error();
    boundary("setgroups_unprivileged", "setgroups(2,list)", r, e, -1, 1);
    *__error() = 0; r = __initgroups(2, wanted, 1001); e = *__error();
    boundary("initgroups_unprivileged", "__initgroups(2,list,1001)", r, e, -1, 1);
    *__error() = 0; r = setgroups(17, many); e = *__error();
    boundary("setgroups_count_precedes_privilege", "setgroups(17,list)", r, e, -1, 22);
    child_boundary("setgroups_fault_precedes_privilege", 5);
    list[0] = list[1] = 0;
    *__error() = 0; r = getgroups(16, list); e = *__error();
    boundary("getgroups_after_refusals", "getgroups(16,list)", r, e, 2, 0);
    boundary("groups_unchanged_by_refusals", "list_values", list[0] == 1002 && list[1] == 4242 ? 0 : 1, 0, 0, 0);
    printf("values groups=%u,%u\n", list[0], list[1]); fflush(0);
}

/* Original contract literals, not implementation constants. The call order
 * is host notifyd _path_stat's independently recorded order; only this
 * synthetic program executes, through the original system libraries. */
static void contract_mode(void)
{
    int e=0;long r;uint32_t list[16]={0};struct xsim_credential_subject s={0};
    r=setugid(0xffffff9bu,0xffffff9bu,&e);
    boundary("literal_none_without_override","settid(0xffffff9b)",r,e,-1,1);
    r=setugid(1001,20,&e);boundary("literal_override_setup","settid(1001,20)",r,e,0,0);
    r=setugid(0xffffffffu,0xffffffffu,&e);
    boundary("minus_one_does_not_revert","settid(0xffffffff)",r,e,-1,1);
    r=setugid(0xffffff9bu,0xffffff9bu,&e);
    boundary("literal_none_reverts","settid(0xffffff9b)",r,e,0,0);
    check("literal_override_absent",no_override(),"gettid_esrch",getuid(),getegid());
    /* Recover the baseline control's stuck thread only with its own old
     * sentinel, so the two-client sequence starts from the same state. */
    if(!no_override())setugid(0xffffffffu,0xffffffffu,&e);
    const uint32_t saved[]={0,1,2};
    for(unsigned client=0;client<2;client++) {
        uint32_t uid=client?501:1000,gid=client?30:20,wanted[]={gid,4242};
        *__error()=0;r=__initgroups(2,wanted,(int)uid);e=*__error();
        boundary("path_stat_initgroups","initgroups(client)",r,e,0,0);
        r=setugid(uid,gid,&e);boundary("path_stat_settid","settid(client)",r,e,0,0);
        check("path_stat_distinct_client",identity_is(uid,gid),"selected_client",getuid(),getegid());
        r=setugid(0xffffff9bu,0xffffff9bu,&e);boundary("path_stat_revert","settid(0xffffff9b)",r,e,0,0);
        *__error()=0;r=__initgroups(3,saved,0);e=*__error();boundary("path_stat_restore","initgroups(saved)",r,e,0,0);
        int n=groups(list,16,&e);
        check("path_stat_groups_restored",no_override()&&n==3&&list[0]==0&&list[1]==1&&list[2]==2&&getegid()==0,
              "process_and_thread_group_restore",n,getegid());
        report_subject(client?"notifyd_second_client_restored":"notifyd_first_client_restored");
    }
    if(!no_override())setugid(0xffffffffu,0xffffffffu,&e);
    r=__initgroups(3,saved,(int)0xffffff9bu);
    int sr=subject(&s);
    check("gmuid_literal_none",r==0&&sr==0&&s.subject.gmuid==0xffffff9bu&&(s.subject.flags&1u),"nomemberd",s.subject.gmuid,s.subject.flags);
    r=__initgroups(3,saved,(int)0xffffffffu);sr=subject(&s);
    check("gmuid_minus_one_is_not_none",r==0&&sr==0&&s.subject.gmuid==0xffffffffu&&!(s.subject.flags&1u),"memberd_uid",s.subject.gmuid,s.subject.flags);
    r=setugid(0xffffffffu,0xffffff9bu,&e);sr=subject(&s);
    check("minus_one_without_override_is_id",r==0&&sr==0&&s.subject.uid[1]==0xffffffffu&&s.subject.gid[1]==0xffffff9bu,"settid_identity_bits",s.subject.uid[1],s.subject.gid[1]);
    setugid(0xffffff9bu,0xffffff9bu,&e);
    if(!no_override())setugid(0xffffffffu,0xffffffffu,&e);
    call12("contract_call12_unchanged");
}

static void fork_pressure_mode(void)
{
    int e=0;check("pressure_override",setugid(1001,1002,&e)==0,"settid",e,0);
    uint64_t tokens[16]={0};int prepared=0;
    for(unsigned i=0;i<16;i++)prepared+=credential_operation(23,0,(uintptr_t)&tokens[i])==0&&tokens[i];
    check("prepare_actual_sixteen_slots",prepared==16,"actual_server_capacity",prepared,16);
    *__error()=0;int child=fork();e=*__error();
    if(!child){printf("incorrect_fallback_child uid=%u\n",getuid());fflush(0);_exit(97);}
    boundary("preparation_exhaustion_refused","fork_at_capacity",child,e,-1,35);
    if(child>0)check("baseline_fallback_observed",child_status(child)==97,"before_failure_control",child,0);
    int retired=0;for(unsigned i=0;i<16;i++)retired+=credential_operation(25,0,tokens[i])==0;
    check("all_preparations_released",retired==16,"retire",retired,16);
    long begin=__linux_syscall(228,1,(uintptr_t)(long[2]){0},0,0,0,0);(void)begin;
    int correct=0;
    for(unsigned i=0;i<33;i++) {
        child=fork();
        if(!child)_exit(no_override()&&identity_is(1001,1002)?0:98);
        if(child>0&&child_status(child)==0)correct++;
    }
    check("thirty_three_successes_release_records",correct==33,"over_twice_actual_slots",correct,33);
    uint64_t token=0;int pr=credential_operation(23,0,(uintptr_t)&token);
    int claim=credential_operation(24,0,token);
    check("parent_claim_refused",pr==0&&claim==-1&&getuid()==1001,"no_self_claim",claim,getuid());
    credential_operation(25,0,token);
    check("pressure_parent_unchanged",override_is(1001,1002),"caller_keeps_override",getuid(),getgid());
    call12("pressure_call12_unchanged");
}

int main(int argc, char **argv)
{
    if (argc < 2) return 2;
    self_path = argv[0];
    sandbox_call = dlsym((void *)(intptr_t)-2, "__sandbox_ms");
    printf("probe mode=%s pid=%d linux_pid=%ld\n", argv[1], getpid(), __linux_syscall(39, 0, 0, 0, 0, 0, 0)); fflush(0);
    if (eq(argv[1], "exec-image") && argc == 4) exec_image_mode((uint32_t)number(argv[2]), (uint32_t)number(argv[3]));
    else if (geteuid() != 0) { printf("probe requires a root Darwin entry\n"); return 2; }
    else if (eq(argv[1], "threads")) threads_mode();
    else if (eq(argv[1], "privilege")) privilege_mode();
    else if (eq(argv[1], "groups")) groups_mode();
    else if (eq(argv[1], "fork")) fork_mode();
    else if (eq(argv[1], "errors")) errors_mode();
    else if (eq(argv[1], "contract")) contract_mode();
    else if (eq(argv[1], "fork-pressure")) fork_pressure_mode();
    else if (eq(argv[1], "exec")) {
        void *w = 0, *v = 0;
        pthread_create(&w, 0, execing_worker, 0);
        pthread_join(w, &v);
        check("exec_from_overridden_thread", 0, "execve_returned", (long)(intptr_t)v, 0);
    } else return 2;
    printf("xnu_checks=%d passed=%d failed=%d mode=%s\n", checks, checks - failures, failures, argv[1]);
    fflush(0);
    return failures ? 1 : 0;
}
