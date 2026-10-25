/* Darwin open-file-description locks backed by Linux OFD locks.
 * XNU xnu-12377.1.9 kern_descrip.c:3093,3142,3239 and kern_lockf.c:1162.
 * Keep OFD ownership on the open description, including dup/last-close rules.
 */
#include <stdint.h>
#include <stddef.h>

struct darwin_lock { int64_t start, length; int32_t pid; int16_t type, whence; };
struct linux_lock { int16_t type, whence; int32_t pad; int64_t start, length; int32_t pid, pad2; };
struct io_vector { void *base; size_t length; };
_Static_assert(sizeof(struct darwin_lock) == 24, "Darwin flock ABI");
_Static_assert(sizeof(struct linux_lock) == 32, "Linux flock ABI");

static long linux_call(long number, long a, long b, long c, long d, long e, long f)
{
    register long fourth __asm__("r10") = d;
    register long fifth __asm__("r8") = e;
    register long sixth __asm__("r9") = f;
    long result;
    __asm__ volatile("syscall" : "=a"(result) : "a"(number), "D"(a), "S"(b),
                     "d"(c), "r"(fourth), "r"(fifth), "r"(sixth) : "rcx", "r11", "memory");
    return result;
}

static long darwin_error(long result)
{
#ifdef XSIM_OFD_HOST_TEST
    extern long xsim_test_darwin_error(long);
    return xsim_test_darwin_error(result);
#else
    extern long xsim_fcntl_ofd(int, int, long);
    uintptr_t slide = (uintptr_t)&xsim_fcntl_ofd - XSIM_ENTRY_ADDRESS;
    int (*convert)(int) = (void *)(slide + XSIM_ERRNO_ADDRESS);
    return convert((int)result);
#endif
}

/* Copy through Linux's checked self-memory interface rather than dereferencing
 * a Darwin caller's possibly invalid flock pointer inside the adapter. */
static long transfer(void *local, long remote, int write_back)
{
    struct io_vector ours = { local, sizeof(struct darwin_lock) };
    struct io_vector theirs = { (void *)remote, sizeof(struct darwin_lock) };
    long pid = linux_call(39, 0, 0, 0, 0, 0, 0);
    long result = linux_call(write_back ? 311 : 310, pid, (long)&ours, 1,
                             (long)&theirs, 1, 0);
    return result == sizeof(struct darwin_lock) ? 0 : result < 0 ? darwin_error(result) : -14;
}

__attribute__((section(".text.xsim.entry"), visibility("hidden")))
long xsim_fcntl_ofd(int fd, int cmd, long argument)
{
    if (cmd < 90 || cmd > 92) {
#ifdef XSIM_OFD_HOST_TEST
        extern long xsim_test_original(int, int, long);
        return xsim_test_original(fd, cmd, argument);
#else
        uintptr_t slide = (uintptr_t)&xsim_fcntl_ofd - XSIM_ENTRY_ADDRESS;
        long (*original)(int, int, long) = (void *)(slide + XSIM_PREVIOUS_ADDRESS);
        return original(fd, cmd, argument);
#endif
    }
    long result = linux_call(72, fd, 1, 0, 0, 0, 0); /* Validate descriptor first. */
    if (result < 0) return darwin_error(result);
    struct darwin_lock input;
    result = transfer(&input, argument, 0);
    if (result) return result;
    if (input.type < 1 || input.type > 3 || input.whence < 0 || input.whence > 2) return -22;
    struct linux_lock lock = { 0 };
    lock.type = input.type == 1 ? 0 : input.type == 2 ? 2 : 1;
    lock.whence = input.whence;
    lock.start = input.start;
    lock.length = input.length;
    /* Darwin SETLK ignores the input PID. Linux OFD requires it to be zero. */
    int linux_cmd = cmd == 90 ? 37 : cmd == 91 ? 38 : 36;
    result = linux_call(72, fd, linux_cmd, (long)&lock, 0, 0, 0);
    if (result < 0) return darwin_error(result);
    if (cmd == 92) {
        input.type = lock.type == 0 ? 1 : lock.type == 2 ? 2 : 3;
        input.whence = lock.whence;
        input.start = lock.start;
        input.length = lock.length;
        input.pid = lock.pid;
        result = transfer(&input, argument, 1);
    }
    return result;
}
