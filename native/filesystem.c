/* Descriptor-relative FIFO creation using Darling's actual path translator
 * and Linux mknodat. Private helper offsets are validated against the pinned
 * host image by the build, preserving its namespace and errno conventions.
 */
#include <stddef.h>
#include <stdint.h>

extern int __linux_syscall(int, long, long, long, long, long, long);
extern int *__error(void);
extern int fcntl(int, int, ...);

#ifndef XSIM_VCHROOT_POINTER_DELTA
#error The build must validate filesystem helper offsets
#endif

struct xsim_vchroot_args {
    char path[4096];
    unsigned int flags;
    int directory;
};

static int failure(int error)
{
    *__error() = error;
    return -1;
}

static int create_node(int directory, const char *path, unsigned short mode, uint64_t device)
{
    if (!path) return failure(14);
    /* Relative lookup requires a valid descriptor. The pinned path translator
     * otherwise converts an invalid descriptor into an ENOENT path failure.
     * Absolute paths ignore directory as required by the at-style API.
     */
    if (path[0] != '/' && directory != -2 && fcntl(directory, 1) == -1) return -1;
    struct xsim_vchroot_args arguments;
    size_t index;
    for (index = 0; index < sizeof(arguments.path); index++) {
        arguments.path[index] = path[index];
        if (!path[index]) break;
    }
    if (index == sizeof(arguments.path)) return failure(63);
    int (*atfd)(int) = (int (*)(int))((uintptr_t)&__linux_syscall + XSIM_ATFD_POINTER_DELTA);
    int (*expand)(struct xsim_vchroot_args *) =
        (int (*)(struct xsim_vchroot_args *))((uintptr_t)&__linux_syscall + XSIM_VCHROOT_POINTER_DELTA);
    int (*translate_errno)(int) =
        (int (*)(int))((uintptr_t)&__linux_syscall + XSIM_ERRNO_POINTER_DELTA);
    arguments.flags = 0;
    arguments.directory = atfd(directory);
    int result = expand(&arguments);
    if (result < 0) return failure(-translate_errno(result));
    result = __linux_syscall(259, arguments.directory, (long)arguments.path,
                            mode, device, 0, 0);
    return result < 0 ? failure(-translate_errno(result)) : result;
}

int mkfifoat(int directory, const char *path, unsigned short mode)
{
    return create_node(directory, path, (mode & 07777) | 0010000, 0);
}

int mknodat(int directory, const char *path, unsigned short mode, int device)
{
    uint64_t major = (uint32_t)device >> 24;
    uint64_t minor = (uint32_t)device & 0xffffff;
    uint64_t translated = ((major & 0xfff) << 8) | (minor & 0xff) |
                          ((major & ~0xfffULL) << 32) | ((minor & ~0xffULL) << 12);
    return create_node(directory, path, mode, translated);
}

int openat_authenticated_np(int directory, const char *path, int flags, int authentication)
{
    (void)directory;
    /* Published XNU wrapper validation. O_DP_AUTHENTICATE requires an actual
     * data-protection backend even when AUTH_OPEN_NOAUTHFD is supplied; a
     * normal openat would falsely claim an authenticated file descriptor.
     */
    if (flags & 0x200) return failure(22);
    if (authentication < -1) return failure(9);
    if (!path) return failure(14);
    return failure(45);
}
