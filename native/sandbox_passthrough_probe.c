/* Measure original Sandbox call 12 on an unchanged provider. This probe
 * expects the existing unsupported error; it defines no access policy. */
#include <stdint.h>

extern int printf(const char *, ...), fflush(void *), *__error(void);
extern int getpid(void), fork(void), waitpid(int, int *, int);
extern void _exit(int);
extern void *dlopen(const char *, int), *dlsym(void *, const char *);
extern long __linux_syscall(long, long, long, long, long, long, long);
struct image_info { const char *path; const void *base; const char *symbol; const void *address; };
extern int dladdr(const void *, struct image_info *);

static int (*check)(int, const char *, int, ...);
static int (*passthrough)(int, uint64_t);
static int (*backend)(const char *, int, void *);
static long (*raw_fork)(void);
static void (*fork_parent)(void);
static int failures;

#define VERIFY(x) do { if (!(x)) { \
    printf("FAIL line=%d expression=%s errno=%d\n", __LINE__, #x, *__error()); \
    failures++; } fflush(0); } while (0)

static long linux_call(long number, long a, long b, long c, long d)
{
    return __linux_syscall(number, a, b, c, d, 0, 0);
}

static void state(const char *label, int expected_errno)
{
    int pid = (int)linux_call(39, 0, 0, 0, 0);
    *__error() = 0;
    int result = check(pid, 0, 0), error = *__error();
    printf("state label=%s actual_linux_pid=%d public_pid=%d result=%d errno=%d\n",
           label, pid, getpid(), result, error);
    VERIFY(result == (expected_errno ? -1 : 0) && error == expected_errno);
}

static void access_call(const char *label, int fd, uint64_t flags)
{
    *__error() = 0;
    int result = passthrough(fd, flags), error = *__error();
    printf("passthrough label=%s fd=%d flags=0x%llx result=%d errno=%d\n",
           label, fd, (unsigned long long)flags, result, error);
    VERIFY(result == -1 && error == 78);
}

static void direct(const char *label, const char *policy, int request, void *argument, int wanted)
{
    *__error() = 0;
    int result = backend(policy, request, argument), error = *__error();
    printf("direct label=%s request=%d result=%d errno=%d\n", label, request, result, error);
    VERIFY(result == -1 && error == wanted);
}

int main(int argc, char **argv)
{
    if (argc != 2) return 2;
    void *library = dlopen("/usr/lib/system/libsystem_sandbox.dylib", 2);
    if (!library) return 3;
    check = dlsym(library, "sandbox_check");
    passthrough = dlsym(library, "sandbox_passthrough_access");
    backend = dlsym((void *)(intptr_t)-2, "__sandbox_ms");
    fork_parent = dlsym((void *)(intptr_t)-2, "_mach_fork_parent");
    struct image_info original = {0}, adapter = {0}, kernel = {0};
    VERIFY(check && passthrough && backend && fork_parent);
    if (failures) return 4;
    VERIFY(dladdr((const void *)passthrough, &original));
    VERIFY(dladdr(dlsym((void *)(intptr_t)-2, "xsim_sandbox_rpc"), &adapter));
    VERIFY(dladdr((const void *)backend, &kernel));
    printf("providers original=%s kernel=%s adapter=%s raw_fork_vm=0x%llx\n",
           original.path, kernel.path, adapter.path, (unsigned long long)XSIM_RAW_FORK_VM);
    raw_fork = (void *)((uintptr_t)adapter.base + XSIM_RAW_FORK_VM);
    state("initial", 0);

    /* Linux descriptors are the same descriptors marshalled by the original
     * wrapper. O_EXCL keeps the measurement from reusing another run's file. */
    long fd = linux_call(257, -100, (uintptr_t)argv[1], 2 | 0100 | 0200, 0600);
    VERIFY(fd >= 0);
    if (fd < 0) return 5;
    long readonly = linux_call(257, -100, (uintptr_t)argv[1], 0, 0);
    VERIFY(readonly >= 0);
    access_call("real_writable_descriptor", (int)fd, 0x102);
    access_call("real_readonly_descriptor", (int)readonly, 0x102);
    access_call("negative_descriptor", -1, 0x102);
    VERIFY(linux_call(3, readonly, 0, 0, 0) == 0);
    access_call("closed_descriptor", (int)readonly, 0x102);
    const uint64_t flags[] = {0, 1, 2, 4, 0x100, UINT64_MAX};
    for (unsigned i = 0; i < sizeof(flags) / sizeof(flags[0]); i++)
        access_call("unsupported_flags_control", (int)fd, flags[i]);

    struct { int64_t fd; uint64_t flags; } wire = {fd, 0x102};
    direct("null_call12_payload", "Sandbox", 12, 0, 78);
    direct("inaccessible_call12_payload", "Sandbox", 12, (void *)1, 78);
    direct("other_policy", "xsim-absent-policy", 12, &wire, 78);
    direct("unsupported_request", "Sandbox", 1234, &wire, 78);
    direct("inaccessible_policy", (const char *)1, 12, &wire, 14);
    state("after_refusals", 0);

    int child = fork(), status = -1;
    VERIFY(child >= 0);
    if (child == 0) {
        state("public_fork_child", 0);
        access_call("none_child", (int)fd, 0x102);
        _exit(failures ? 1 : 0);
    }
    if (child > 0) VERIFY(waitpid(child, &status, 0) == child && status == 0);

    long raw = raw_fork();
    VERIFY(raw >= 0);
    if (raw == 0) {
        state("raw_fork_child", 45);
        access_call("unknown_child", (int)fd, 0x102);
        _exit(failures ? 1 : 0);
    }
    if (raw > 0) {
        fork_parent();
        VERIFY(waitpid((int)raw, &status, 0) == raw && status == 0);
    }

    char contents[16] = {0};
    long length = linux_call(0, fd, (uintptr_t)contents, sizeof(contents), 0);
    printf("after_call12_file_length=%ld\n", length);
    VERIFY(length == 0);
    VERIFY(linux_call(3, fd, 0, 0, 0) == 0);
    printf("sandbox_passthrough_measurement_pass=%d failures=%d\n", !failures, failures);
    return failures ? 1 : 0;
}
