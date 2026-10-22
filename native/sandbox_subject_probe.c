/* Diagnostic for the VFS-subject prerequisite of Sandbox call 12.
 * Runs on the unchanged accepted provider. No access decision is implemented.
 * Each invocation owns its synthetic task and makes no Linux credential change.
 */
#include <stdint.h>
#include <stddef.h>
#include <stdatomic.h>

extern int printf(const char *, ...), fflush(void *), *__error(void);
extern int snprintf(char *, size_t, const char *, ...);
extern int getpid(void), getuid(void), geteuid(void), getgid(void), getegid(void);
extern int seteuid(uint32_t), setuid(uint32_t), setgroups(int, const uint32_t *), getgroups(int, uint32_t *);
extern int pthread_create(void **, const void *, void *(*)(void *), void *);
extern int pthread_join(void *, void **);
extern long __linux_syscall(long, long, long, long, long, long, long);
extern void *dlopen(const char *, int), *dlsym(void *, const char *);
struct image_info { const char *path; const void *base; const char *symbol; const void *address; };
extern int dladdr(const void *, struct image_info *);
extern int fileport_makeport(int, uint32_t *), fileport_makefd(uint32_t);
extern uint32_t mach_task_self_;
extern int mach_port_deallocate(uint32_t, uint32_t);

static int (*getugid)(uint32_t *, uint32_t *);
static int (*setugid)(uint32_t, uint32_t);
static int (*check)(int, const char *, int, ...);
static int (*sandbox)(const char *, int, void *);
static int (*server_groups)(const uint32_t *, uint64_t, uint32_t *, uint64_t, uint64_t *);
static int failures;
static _Atomic int phase;
static int worker_set, worker_revert;

#define REQUIRE(x) do { if (!(x)) { \
    printf("MEASUREMENT_FAILURE line=%d expression=%s errno=%d\n", __LINE__, #x, *__error()); \
    failures++; } fflush(0); } while (0)

static int equal(const char *a, const char *b)
{ while (*a && *a == *b) { a++; b++; } return *a == *b; }

static long linux_call(long n, long a, long b, long c, long d)
{ return __linux_syscall(n, a, b, c, d, 0, 0); }

static void pause_millisecond(void)
{
    const struct { long sec, nsec; } delay = {0, 1000000};
    linux_call(35, (uintptr_t)&delay, 0, 0, 0);
}

static int wait_phase(int wanted)
{
    for (unsigned i = 0; i < 10000; i++) {
        if (atomic_load(&phase) >= wanted) return 1;
        pause_millisecond();
    }
    return 0;
}

static void proc_record(const char *label, const char *path)
{
    long fd = linux_call(257, -100, (uintptr_t)path, 0, 0);
    REQUIRE(fd >= 0);
    if (fd >= 0) {
        char bytes[8192];
        long n = linux_call(0, fd, (uintptr_t)bytes, sizeof(bytes) - 1, 0);
        REQUIRE(n > 0);
        if (n > 0) { bytes[n] = 0; printf("proc_record_begin label=%s path=%s\n%s\nproc_record_end\n", label, path, bytes); }
        REQUIRE(linux_call(3, fd, 0, 0, 0) == 0);
    }
}

static void subject(const char *label)
{
    uint32_t uid = 0xaaaaaaaaU, gid = 0xbbbbbbbbU;
    *__error() = 0;
    int result = getugid(&uid, &gid), error = *__error();
    printf("subject label=%s pid=%d linux_pid=%ld linux_tid=%ld "
           "ruid=%d euid=%d rgid=%d egid=%d getugid_result=%d getugid_errno=%d override_uid=%u override_gid=%u\n",
           label, getpid(), linux_call(39, 0, 0, 0, 0), linux_call(186, 0, 0, 0, 0),
           getuid(), geteuid(), getgid(), getegid(), result, error, uid, gid);
    /* Read this actual thread, separately from the virtual Darwin getters. */
    proc_record(label, "/proc/thread-self/status");
    proc_record(label, "/proc/thread-self/stat");
    fflush(0);
}

static void groups(const char *label, int *cached_count, int *actual_count)
{
    uint32_t cached[16] = {0}, actual[16] = {0};
    uint64_t count = UINT64_MAX;
    *__error() = 0;
    *cached_count = getgroups(16, cached);
    int error = *__error();
    int result = server_groups(0, 0, actual, 16, &count);
    REQUIRE(result == 0 && count <= 16 && *cached_count >= 0 && *cached_count <= 16);
    *actual_count = result ? -1 : (int)count;
    printf("groups label=%s public_count=%d public_errno=%d server_result=%d server_count=%llu public=",
           label, *cached_count, error, result, (unsigned long long)count);
    for (int i = 0; i < *cached_count; i++) printf("%s%u", i ? "," : "", cached[i]);
    printf(" server=");
    for (int i = 0; i < *actual_count && i < 16; i++) printf("%s%u", i ? "," : "", actual[i]);
    printf("\n"); fflush(0);
}

static void call12(const char *label, uint64_t fd, uint64_t mode, void *override)
{
    struct { uint64_t fd, mode; } request = {fd, mode};
    *__error() = 0;
    int result = sandbox("Sandbox", 12, override ? override : &request), error = *__error();
    printf("call12 label=%s fd=%llu mode=0x%llx result=%d errno=%d\n",
           label, (unsigned long long)fd, (unsigned long long)mode, result, error);
    REQUIRE(result == -1 && error == 78);
}

static void *override_worker(void *unused)
{
    (void)unused;
    subject("worker_before_override");
    *__error() = 0;
    worker_set = setugid(1001, 1002);
    printf("setugid worker_result=%d errno=%d\n", worker_set, *__error()); fflush(0);
    subject("worker_after_override");
    atomic_store(&phase, 1);
    if (!wait_phase(2)) return (void *)1;
    *__error() = 0;
    worker_revert = setugid(UINT32_MAX, UINT32_MAX);
    printf("revertugid worker_result=%d errno=%d\n", worker_revert, *__error()); fflush(0);
    subject("worker_after_revert");
    atomic_store(&phase, 3);
    return 0;
}

/* Linux statx is diagnostic metadata, not a Darwin vnode/parent lookup. */
struct timestamp { int64_t sec; uint32_t nsec; int32_t reserved; };
struct linux_statx {
    uint32_t mask, blksize; uint64_t attributes;
    uint32_t nlink, uid, gid; uint16_t mode, spare0;
    uint64_t ino, size, blocks, attributes_mask;
    struct timestamp atime, btime, ctime, mtime;
    uint32_t rdev_major, rdev_minor, dev_major, dev_minor;
    uint64_t mount_id; uint32_t dio_mem_align, dio_offset_align; uint64_t spare[12];
};
_Static_assert(sizeof(struct linux_statx) == 256, "Linux statx ABI");

static struct linux_statx metadata(int fd, const char *name, int flags)
{
    struct linux_statx s = {0};
    long result = __linux_syscall(332, fd, (uintptr_t)name, flags, 0x17ff, (uintptr_t)&s, 0);
    REQUIRE(result == 0 && (s.mask & 0x703) == 0x703);
    printf("object fd=%d name=%s result=%ld inode=%llu device=%u:%u mount=%llu links=%u mode=%o size=%llu\n",
           fd, name, result, (unsigned long long)s.ino, s.dev_major, s.dev_minor,
           (unsigned long long)s.mount_id, s.nlink, s.mode, (unsigned long long)s.size);
    return s;
}

static int same_object(struct linux_statx a, struct linux_statx b)
{
    return a.ino == b.ino && a.dev_major == b.dev_major && a.dev_minor == b.dev_minor && a.mount_id == b.mount_id;
}

static void descriptor_control(const char *directory)
{
    long root = linux_call(257, -100, (uintptr_t)directory, 0200000 | 02000000, 0);
    REQUIRE(root >= 0);
    if (root < 0) return;
    REQUIRE(linux_call(258, root, (uintptr_t)"a", 0700, 0) == 0);
    REQUIRE(linux_call(258, root, (uintptr_t)"b", 0700, 0) == 0);
    long a = linux_call(257, root, (uintptr_t)"a", 010000000 | 0200000 | 02000000, 0);
    long b = linux_call(257, root, (uintptr_t)"b", 010000000 | 0200000 | 02000000, 0);
    long file = linux_call(257, a, (uintptr_t)"file", 0100 | 0200 | 02000000, 0600);
    REQUIRE(a >= 0 && b >= 0 && file >= 0);
    if (a < 0 || b < 0 || file < 0) return;
    struct linux_statx original = metadata((int)file, "", 0x1000);
    REQUIRE((linux_call(72, file, 3, 0, 0) & 3) == 0);
    uint32_t port = 0;
    REQUIRE(fileport_makeport((int)file, &port) == 0 && port != 0);
    int retained = fileport_makefd(port);
    REQUIRE(retained >= 0 && same_object(original, metadata(retained, "", 0x1000)));
    call12("retained_readonly_file", (uint64_t)retained, 0x102, 0);
    REQUIRE(linux_call(3, file, 0, 0, 0) == 0);
    long reused = linux_call(257, -100, (uintptr_t)"/dev/null", 02000000, 0);
    REQUIRE(reused >= 0);
    if (reused != file && reused >= 0) {
        REQUIRE(linux_call(292, reused, file, 02000000, 0) == file);
        REQUIRE(linux_call(3, reused, 0, 0, 0) == 0);
    }
    int copy = fileport_makefd(port);
    REQUIRE(copy >= 0 && same_object(original, metadata(copy, "", 0x1000)));
    REQUIRE(!same_object(original, metadata((int)file, "", 0x1000)));
    REQUIRE(linux_call(8, retained, 7, 0, 0) == 7 && linux_call(8, copy, 0, 1, 0) == 7);
    REQUIRE(linux_call(8, retained, 0, 0, 0) == 0);
    printf("observation scm_rights_retained_original_after_fd_reuse=1 shared_open_file_description=1\n");
    REQUIRE(__linux_syscall(264, a, (uintptr_t)"file", b, (uintptr_t)"moved", 0, 0) == 0);
    long replacement = linux_call(257, a, (uintptr_t)"file", 0100 | 0200 | 02000000, 0600);
    REQUIRE(replacement >= 0 && !same_object(original, metadata((int)replacement, "", 0x1000)));
    REQUIRE(same_object(original, metadata((int)b, "moved", 0x100)));
    REQUIRE(__linux_syscall(265, b, (uintptr_t)"moved", a, (uintptr_t)"alias", 0, 0) == 0);
    REQUIRE(metadata(retained, "", 0x1000).nlink == 2);
    REQUIRE(linux_call(263, b, (uintptr_t)"moved", 0, 0) == 0);
    struct linux_statx after_unlink = metadata(retained, "", 0x1000);
    struct linux_statx other_link = metadata((int)a, "alias", 0x100);
    REQUIRE(after_unlink.nlink == 1 && same_object(after_unlink, other_link));
    char locator[80], target[1024];
    snprintf(locator, sizeof(locator), "/proc/thread-self/fd/%d", retained);
    long n = linux_call(267, -100, (uintptr_t)locator, (uintptr_t)target, sizeof(target) - 1);
    REQUIRE(n > 0);
    if (n > 0) { target[n] = 0; printf("retained_descriptor_link=%s\n", target); }
    long parent_attempt = linux_call(257, retained, (uintptr_t)"..", 010000000 | 0200000, 0);
    printf("observation linux_openat_file_dotdot=%ld same_inode_other_link=1 links_after_unlink=%u parent_authority_qualified=0\n",
           parent_attempt, after_unlink.nlink);
    REQUIRE(parent_attempt == -20);
    call12("unlinked_selected_dentry_other_hardlink_exists", (uint64_t)retained, 0x102, 0);
    REQUIRE(after_unlink.size == 0 && metadata((int)replacement, "", 0x1000).size == 0);
    REQUIRE(mach_port_deallocate(mach_task_self_, port) == 0);
    REQUIRE(linux_call(3, retained, 0, 0, 0) == 0 && linux_call(3, copy, 0, 0, 0) == 0);
    REQUIRE(linux_call(3, file, 0, 0, 0) == 0 && linux_call(3, replacement, 0, 0, 0) == 0);
    REQUIRE(linux_call(263, a, (uintptr_t)"alias", 0, 0) == 0 && linux_call(263, a, (uintptr_t)"file", 0, 0) == 0);
    REQUIRE(linux_call(3, a, 0, 0, 0) == 0 && linux_call(3, b, 0, 0, 0) == 0);
    REQUIRE(linux_call(263, root, (uintptr_t)"a", 0x200, 0) == 0 && linux_call(263, root, (uintptr_t)"b", 0x200, 0) == 0);
    REQUIRE(linux_call(3, root, 0, 0, 0) == 0);
    printf("descriptor_control_closed_all_refs=1 fixture_data_writes=0\n");
}

int main(int argc, char **argv)
{
    if (argc < 2 || argc > 3) return 2;
    void *global = (void *)(intptr_t)-2;
    void *library = dlopen("/usr/lib/system/libsystem_sandbox.dylib", 2);
    getugid = dlsym(global, "pthread_getugid_np");
    setugid = dlsym(global, "pthread_setugid_np");
    check = library ? dlsym(library, "sandbox_check") : 0;
    sandbox = dlsym(global, "__sandbox_ms");
    struct image_info kernel = {0}, getter = {0}, setter = {0}, original = {0};
    REQUIRE(getugid && setugid && check && sandbox);
    if (failures) return 3;
    REQUIRE(dladdr((void *)sandbox, &kernel) && dladdr((void *)getugid, &getter) &&
            dladdr((void *)setugid, &setter) && dladdr((void *)check, &original));
    if (failures) return 4;
    printf("images kernel=%s getugid=%s setugid=%s sandbox=%s\n", kernel.path, getter.path, setter.path, original.path);
    server_groups = (void *)((uintptr_t)kernel.base + XSIM_GROUPS_RPC_VM);
    subject("leader_initial");
    REQUIRE(geteuid() == 0);
    *__error() = 0;
    int state = check(getpid(), 0, 0), state_error = *__error();
    printf("sandbox_state_self result=%d errno=%d\n", state, state_error);
    REQUIRE(state == 0 && state_error == 0);

    if (equal(argv[1], "descriptor") && argc == 3) {
        descriptor_control(argv[2]);
    } else if (equal(argv[1], "override")) {
        int uid = geteuid(), gid = getegid();
        void *thread = 0, *value = (void *)1;
        REQUIRE(pthread_create(&thread, 0, override_worker, 0) == 0);
        if (!thread) return 5;
        REQUIRE(wait_phase(1));
        subject("leader_while_worker_override");
        int uid_during = geteuid(), gid_during = getegid();
        call12("worker_override_active", UINT64_MAX, UINT64_MAX, (void *)1);
        atomic_store(&phase, 2);
        REQUIRE(wait_phase(3));
        REQUIRE(pthread_join(thread, &value) == 0 && value == 0);
        subject("leader_after_worker_revert_and_exit");
        printf("observation override_changed_other_thread=%d revert_restored_process=%d "
               "worker_set=%d worker_revert=%d before_uid=%d before_gid=%d during_uid=%d during_gid=%d after_uid=%d after_gid=%d\n",
               uid_during != uid || gid_during != gid, geteuid() == uid && getegid() == gid,
               worker_set, worker_revert, uid, gid, uid_during, gid_during, geteuid(), getegid());
        REQUIRE(worker_set == 0 && worker_revert == 0 && uid_during == 1001 && gid_during == 1002 &&
                geteuid() == 1001 && getegid() == 1002);
    } else if (equal(argv[1], "groups")) {
        int cached = -1, actual = -1;
        groups("initial", &cached, &actual);
        REQUIRE(setuid(1001) == 0 && getuid() == 1001 && geteuid() == 1001);
        subject("leader_unprivileged_virtual_euid");
        const uint32_t wanted[] = {1002, 4242};
        *__error() = 0;
        int changed = setgroups(2, wanted), error = *__error();
        printf("observation unprivileged_setgroups_result=%d errno=%d euid=%d\n", changed, error, geteuid());
        groups("after_unprivileged_setgroups", &cached, &actual);
        REQUIRE(changed == 0 && cached == 2 && actual == 2);
        *__error() = 0;
        int cleared = setgroups(0, 0), clear_error = *__error();
        printf("observation clear_groups_result=%d errno=%d\n", cleared, clear_error);
        groups("after_clear_groups", &cached, &actual);
        printf("observation clear_success_keeps_old_groups=%d client_server_group_disagreement=%d\n",
               cleared == 0 && cached == 2 && actual == 2, cached != actual);
        REQUIRE(cleared == 0 && cached == 2 && actual == 2);
        call12("unprivileged_group_subject", 25, 0x102, 0);
    } else if (equal(argv[1], "getter")) {
        uint32_t before_uid = UINT32_MAX, before_gid = UINT32_MAX;
        REQUIRE(getugid(&before_uid, &before_gid) == 0);
        REQUIRE(seteuid(1001) == 0 && geteuid() == 1001 && getuid() == 0);
        subject("leader_changed_effective_uid");
        uint32_t after_uid = UINT32_MAX, after_gid = UINT32_MAX;
        int result = getugid(&after_uid, &after_gid);
        printf("observation getter_result=%d getter_uid=%u getter_gid=%u typed_effective_uid=%d "
               "getter_disagrees_with_effective_uid=%d\n", result, after_uid, after_gid,
               geteuid(), after_uid != (uint32_t)geteuid());
        REQUIRE(result == 0 && after_uid == before_uid && after_gid == before_gid && after_uid == 0);
        call12("unreadable_payload_invalid_scalars", UINT64_MAX, UINT64_MAX, (void *)1);
        call12("closed_fd_invalid_mode", 0x7fffffff, 0x108, 0);
        call12("negative_fd", UINT64_MAX, 0x102, 0);
        call12("valid_range_closed_fd", 0x7fffffff, 0x102, 0);
    } else return 6;
    printf("measurement_complete=%d measurements_match_accepted_provider=%d vfs_subject_qualified=0 "
           "call12_backend_qualified=0 failures=%d\n", !failures, !failures, failures);
    return failures ? 1 : 0;
}
