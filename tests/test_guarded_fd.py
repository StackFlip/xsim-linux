"""Offline unit & host C behavior tests for Darling guarded-FD syscalls (441..444, 484..487)."""
from __future__ import annotations

from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

from tools import build_v1_o2_clients as o2

REPO_ROOT = Path(__file__).resolve().parent.parent
PATCH_PATH = REPO_ROOT / "native/patches/darling-libsystem-kernel-guarded-fd.patch"
DARLING_XNU = Path("/mnt/DATA/xsim-linux-cache/rb1/darling/src/external/xnu")


def _extract_marked_block(patch_path: Path, begin_marker: str, end_marker: str) -> str:
    lines: list[str] = []
    capture = False
    for raw in patch_path.read_text(encoding="utf-8").splitlines():
        if raw.startswith(f"+/* {begin_marker} */"):
            capture = True
        if capture:
            if raw.startswith(("+", " ")):
                lines.append(raw[1:])
            if raw.startswith(f"+/* {end_marker} */"):
                break
    text = "\n".join(lines) + "\n"
    if not lines or begin_marker not in text or end_marker not in text:
        raise AssertionError(f"Failed to extract {begin_marker}..{end_marker} from {patch_path}")
    return text


_HOST_HARNESS = r"""
#define _GNU_SOURCE
#include <assert.h>
#include <errno.h>
#include <fcntl.h>
#include <stdint.h>
#include <stddef.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/syscall.h>
#include <sys/uio.h>
#include <sys/wait.h>
#include <unistd.h>

/* Provide BSD errno values matching Darling's sys/errno.h. */
#undef EPERM
#undef EBADF
#undef ENOMEM
#undef EFAULT
#undef EINVAL
#undef ENOTSUP
#define EPERM   1
#define EBADF   9
#define ENOMEM  12
#define EFAULT  14
#define EINVAL  22
#define ENOTSUP 45

#define BSD_O_RDONLY  0x0000
#define BSD_O_WRONLY  0x0001
#define BSD_O_RDWR    0x0002
#define BSD_O_CREAT   0x0200
#define BSD_O_TRUNC   0x0400
#define BSD_O_CLOEXEC 0x1000000

#define LINUX_F_GETFD 1
#define LINUX_F_SETFD 2
#define LINUX_F_DUPFD_CLOEXEC 1030
#define LINUX_AT_FDCWD AT_FDCWD

#define XSIM_GUARD_CLOSE      (1u << 0)
#define XSIM_GUARD_DUP        (1u << 1)
#define XSIM_GUARD_SOCKET_IPC (1u << 2)
#define XSIM_GUARD_FILEPORT   (1u << 3)
#define XSIM_GUARD_WRITE      (1u << 4)
#define XSIM_GUARD_REQUIRED   (XSIM_GUARD_DUP)
#define XSIM_GUARD_ALL        (XSIM_GUARD_CLOSE | XSIM_GUARD_DUP | \
                               XSIM_GUARD_SOCKET_IPC | XSIM_GUARD_FILEPORT | \
                               XSIM_GUARD_WRITE)
#define XSIM_FD_CLOFORK       2
#define XSIM_O_DP_GETRAWENCRYPTED   0x0001
#define XSIM_O_DP_GETRAWUNENCRYPTED 0x0002

/* Note: match Darling's x86_64 header __NR_fcntl (no __NR_fcntl64). */
#ifdef __NR_fcntl64
#undef __NR_fcntl64
#endif

#define LL_ARG(x) (x)

static long host_linux_syscall(long nr, long a1, long a2, long a3, long a4, long a5, long a6) {
    long r = syscall(nr, a1, a2, a3, a4, a5, a6);
    return (r < 0) ? -errno : r;
}

#define LINUX_SYSCALL0(nr) host_linux_syscall((nr), 0, 0, 0, 0, 0, 0)
#define LINUX_SYSCALL1(nr, a1) host_linux_syscall((nr), (long)(a1), 0, 0, 0, 0, 0)
#define LINUX_SYSCALL2(nr, a1, a2) host_linux_syscall((nr), (long)(a1), (long)(a2), 0, 0, 0, 0)
#define LINUX_SYSCALL3(nr, a1, a2, a3) host_linux_syscall((nr), (long)(a1), (long)(a2), (long)(a3), 0, 0, 0)
#define LINUX_SYSCALL4(nr, a1, a2, a3, a4) host_linux_syscall((nr), (long)(a1), (long)(a2), (long)(a3), (long)(a4), 0, 0)
#define __SYSCALL_NARGS_X(a,b,c,d,e,f,g,h,n,...) n
#define __SYSCALL_NARGS(...) __SYSCALL_NARGS_X(__VA_ARGS__,7,6,5,4,3,2,1,0)
#define __SYSCALL_CONCAT_X(a,b) a##b
#define __SYSCALL_CONCAT(a,b) __SYSCALL_CONCAT_X(a,b)
#define LINUX_SYSCALL(...) __SYSCALL_CONCAT(LINUX_SYSCALL,__SYSCALL_NARGS(__VA_ARGS__))(__VA_ARGS__)

static int errno_linux_to_bsd(int err) {
    if (err >= 0) return err;
    int e = -err;
    switch (e) {
        case 1: return -EPERM;      /* Linux EPERM */
        case 9: return -EBADF;      /* Linux EBADF */
        case 12: return -ENOMEM;    /* Linux ENOMEM */
        case 14: return -EFAULT;    /* Linux EFAULT */
        case 22: return -EINVAL;    /* Linux EINVAL */
        case 95: return -ENOTSUP;   /* Linux EOPNOTSUPP */
        default: return err;
    }
}

enum { guard_flag_prevent_close = 1U << 0 };
static int g_mock_internal_fd = -1;
static int guard_table_check(int fd, unsigned int flags) {
    (void)flags;
    return (g_mock_internal_fd >= 0 && fd == g_mock_internal_fd) ? 1 : 0;
}

static long sys_open(const char* filename, int flags, unsigned int mode) {
    int lflags = (flags & BSD_O_RDWR) ? O_RDWR : ((flags & BSD_O_WRONLY) ? O_WRONLY : O_RDONLY);
    if (flags & BSD_O_CREAT) lflags |= O_CREAT;
    if (flags & BSD_O_TRUNC) lflags |= O_TRUNC;
    if (flags & BSD_O_CLOEXEC) lflags |= O_CLOEXEC;
    int r = open(filename, lflags, (mode_t)mode);
    return (r < 0) ? errno_linux_to_bsd(-errno) : r;
}

static long close_internal(int fd) {
    int r = close(fd);
    return (r < 0) ? errno_linux_to_bsd(-errno) : r;
}

static long xsim_close_fd_bypass_user_guard(int fd) {
    if (guard_table_check(fd, guard_flag_prevent_close))
        return 0;
    return close_internal(fd);
}

int xsim_fdguard_has_attr(int fd, unsigned int attr);
int xsim_fdguard_is_guarded(int fd);
long xsim_fdguard_install(int fd, uint64_t guard, unsigned int attrs, int clofork);
long xsim_fdguard_remove_guarded(int fd, uint64_t guard);
void xsim_fdguard_remove_on_close(int fd);
void xsim_fdguard_postfork_child(void);
long xsim_fd_is_open(int fd);

static int g_perthread_wd = LINUX_AT_FDCWD;
static int get_perthread_wd(void) { return g_perthread_wd; }
static void set_perthread_wd(int fd) { g_perthread_wd = fd; }

__FDGUARD_IMPL__
__FDGUARD_CLOSE_IMPL__
__PTHREAD_FCHDIR_IMPL__

/* Simulate Darling's enforcement hooks (close, dup, dup2, fcntl, write, pwrite, writev). */
static long bsd_close_hook(int fd) {
    if (guard_table_check(fd, guard_flag_prevent_close))
        return 0;
    if (xsim_fdguard_has_attr(fd, XSIM_GUARD_CLOSE))
        return -EPERM;
    xsim_fdguard_remove_on_close(fd);
    return xsim_close_fd_bypass_user_guard(fd);
}

static long bsd_dup_hook(int fd) {
    if (xsim_fdguard_has_attr(fd, XSIM_GUARD_DUP))
        return -EPERM;
    int r = dup(fd);
    return (r < 0) ? errno_linux_to_bsd(-errno) : r;
}

static long bsd_dup2_hook(int fd_from, int fd_to) {
    if (xsim_fdguard_has_attr(fd_from, XSIM_GUARD_DUP))
        return -EPERM;
    if (fd_to != fd_from && xsim_fdguard_has_attr(fd_to, XSIM_GUARD_CLOSE))
        return -EPERM;
    int r = dup2(fd_from, fd_to);
    if (r < 0)
        return errno_linux_to_bsd(-errno);
    if (fd_to != fd_from)
        xsim_fdguard_remove_on_close(fd_to);
    return r;
}

static long bsd_fcntl_dup_hook(int fd, int cloexec) {
    if (xsim_fdguard_has_attr(fd, XSIM_GUARD_DUP))
        return -EPERM;
    int r = fcntl(fd, cloexec ? F_DUPFD_CLOEXEC : F_DUPFD, 0);
    return (r < 0) ? errno_linux_to_bsd(-errno) : r;
}

static long bsd_fcntl_setfd_hook(int fd, long arg) {
    if ((arg & FD_CLOEXEC) == 0 && xsim_fdguard_is_guarded(fd))
        return -EPERM;
    int r = fcntl(fd, F_SETFD, (int)arg);
    return (r < 0) ? errno_linux_to_bsd(-errno) : r;
}

static long bsd_write_hook(int fd, const void* buf, size_t n) {
    if (xsim_fdguard_has_attr(fd, XSIM_GUARD_WRITE))
        return -EPERM;
    ssize_t r = write(fd, buf, n);
    return (r < 0) ? errno_linux_to_bsd(-errno) : r;
}

static long bsd_pwrite_hook(int fd, const void* buf, size_t n, off_t off) {
    if (xsim_fdguard_has_attr(fd, XSIM_GUARD_WRITE))
        return -EPERM;
    ssize_t r = pwrite(fd, buf, n, off);
    return (r < 0) ? errno_linux_to_bsd(-errno) : r;
}

static long bsd_writev_hook(int fd, const struct iovec* iov, int cnt) {
    if (xsim_fdguard_has_attr(fd, XSIM_GUARD_WRITE))
        return -EPERM;
    ssize_t r = writev(fd, iov, cnt);
    return (r < 0) ? errno_linux_to_bsd(-errno) : r;
}

int main(int argc, char** argv) {
    assert(argc == 2);
    const char* dir = argv[1];
    char p1[512], p2[512], p3[512];
    snprintf(p1, sizeof(p1), "%s/spotlight.bin", dir);
    snprintf(p2, sizeof(p2), "%s/gopen.bin", dir);
    snprintf(p3, sizeof(p3), "%s/fork.bin", dir);

    /* 1. Exact SpotlightIndex flow: open -> dup -> change_fdguard_np(newfd, NULL, 0, &g, 3, NULL) -> guarded_pwrite_np -> guarded_close_np */
    int raw = open(p1, O_RDWR | O_CREAT | O_TRUNC, 0644);
    assert(raw >= 0);
    int gfd = dup(raw);
    assert(gfd >= 0);
    assert(close(raw) == 0);

    const uint64_t spot_guard = 0x1122334455667788ULL;
    assert(sys_change_fdguard_np(gfd, NULL, 0, &spot_guard, XSIM_GUARD_CLOSE | XSIM_GUARD_DUP, NULL) == 0);
    assert(spot_guard == 0x1122334455667788ULL);
    assert((fcntl(gfd, F_GETFD) & FD_CLOEXEC) == FD_CLOEXEC);

    /* Guard enforcement checks on Spotlight FD */
    assert(bsd_close_hook(gfd) == -EPERM);
    assert(bsd_dup_hook(gfd) == -EPERM);
    int target_fd = dup(0);
    assert(target_fd >= 0);
    assert(bsd_dup2_hook(gfd, target_fd) == -EPERM);
    assert(bsd_dup2_hook(target_fd, gfd) == -EPERM);
    assert(bsd_dup2_hook(gfd, gfd) == -EPERM);
    close(target_fd);
    assert(bsd_fcntl_dup_hook(gfd, 0) == -EPERM);
    assert(bsd_fcntl_dup_hook(gfd, 1) == -EPERM);
    assert(bsd_fcntl_setfd_hook(gfd, 0) == -EPERM);
    assert(bsd_fcntl_setfd_hook(gfd, FD_CLOEXEC) == 0);

    /* Normal write allowed because XSIM_GUARD_WRITE is NOT set; guarded writes succeed even without XSIM_GUARD_WRITE */
    assert(sys_guarded_pwrite_np(gfd, &spot_guard, "HDR!", 4, 0) == 4);
    assert(sys_guarded_pwrite_np(gfd, &spot_guard, "IDXSTATE", 8, 16) == 8);
    uint64_t wrong_g = 0x9999ULL;
    assert(sys_guarded_pwrite_np(gfd, &wrong_g, "BAD", 3, 0) == -EPERM);
    assert(sys_guarded_pwrite_np(gfd, NULL, "BAD", 3, 0) == -EFAULT);
    assert(bsd_pwrite_hook(gfd, "NORM", 4, 4) == 4);

    assert(sys_guarded_close_np(gfd, &wrong_g) == -EPERM);
    assert(sys_guarded_close_np(gfd, NULL) == -EFAULT);
    assert(sys_guarded_close_np(gfd, &spot_guard) == 0);
    assert(fcntl(gfd, F_GETFD) == -1 && errno == EBADF);

    char readback[32] = {0};
    int rfd = open(p1, O_RDONLY);
    assert(rfd >= 0);
    assert(pread(rfd, readback, 24, 0) == 24);
    assert(memcmp(readback, "HDR!NORM\0\0\0\0\0\0\0\0IDXSTATE", 24) == 0);
    close(rfd);

    /* 2. guarded_open_np validation & guard non-mutation */
    const uint64_t g2 = 0xCAFEBABE12345678ULL;
    const uint64_t zero_g = 0;
    assert(sys_guarded_open_np(p2, NULL, XSIM_GUARD_DUP, BSD_O_RDWR | BSD_O_CREAT | BSD_O_CLOEXEC, 0644) == -EFAULT);
    assert(sys_guarded_open_np(p2, &g2, XSIM_GUARD_DUP, BSD_O_RDWR | BSD_O_CREAT, 0644) == -EINVAL);
    assert(sys_guarded_open_np(p2, &g2, XSIM_GUARD_CLOSE, BSD_O_RDWR | BSD_O_CREAT | BSD_O_CLOEXEC, 0644) == -EINVAL);
    assert(sys_guarded_open_np(p2, &g2, 0x80u, BSD_O_RDWR | BSD_O_CREAT | BSD_O_CLOEXEC, 0644) == -EINVAL);
    assert(sys_guarded_open_np(p2, &zero_g, XSIM_GUARD_DUP, BSD_O_RDWR | BSD_O_CREAT | BSD_O_CLOEXEC, 0644) == -EINVAL);

    long fd2 = sys_guarded_open_np(p2, &g2, XSIM_GUARD_DUP | XSIM_GUARD_WRITE, BSD_O_RDWR | BSD_O_CREAT | BSD_O_TRUNC | BSD_O_CLOEXEC, 0644);
    assert(fd2 >= 0);
    assert(g2 == 0xCAFEBABE12345678ULL);
    assert((fcntl((int)fd2, F_GETFD) & FD_CLOEXEC) == FD_CLOEXEC);

    /* GUARD_WRITE forbids unguarded write/pwrite/writev, allows guarded_write_np / guarded_writev_np */
    struct iovec iov[2] = { { "AB", 2 }, { "CDE", 3 } };
    assert(bsd_write_hook((int)fd2, "x", 1) == -EPERM);
    assert(bsd_pwrite_hook((int)fd2, "x", 1, 0) == -EPERM);
    assert(bsd_writev_hook((int)fd2, iov, 2) == -EPERM);
    assert(sys_guarded_write_np((int)fd2, &g2, "Z", 1) == 1);
    assert(sys_guarded_writev_np((int)fd2, &g2, iov, 2) == 5);
    assert(sys_guarded_write_np((int)fd2, &wrong_g, "?", 1) == -EPERM);

    /* 3. change_fdguard_np replace & remove + *fdflagsp populated prior to guard check */
    int out_flags = 0;
    assert(sys_change_fdguard_np((int)fd2, NULL, 0, NULL, 0, &out_flags) == -EINVAL);
    assert(out_flags == (FD_CLOEXEC | XSIM_FD_CLOFORK));

    const uint64_t g3 = 0xDEADBEEF00000001ULL;
    int rep_flags = 0;
    assert(sys_change_fdguard_np((int)fd2, &wrong_g, XSIM_GUARD_DUP | XSIM_GUARD_WRITE, &g3, XSIM_GUARD_DUP, &rep_flags) == -EPERM);
    rep_flags = 0;
    assert(sys_change_fdguard_np((int)fd2, &g2, XSIM_GUARD_DUP | XSIM_GUARD_WRITE, &g3, XSIM_GUARD_DUP, &rep_flags) == 0);
    assert(rep_flags == (FD_CLOEXEC | XSIM_FD_CLOFORK));

    /* Without GUARD_CLOSE, bsd_close_hook succeeds and removes the guard. Test removal via change_fdguard_np first! */
    int rm_flags = 0; /* Request clearing FD_CLOEXEC upon removal */
    assert(sys_change_fdguard_np((int)fd2, &g3, XSIM_GUARD_DUP, NULL, XSIM_GUARD_DUP, NULL) == -EINVAL);
    assert(sys_change_fdguard_np((int)fd2, &g2, XSIM_GUARD_DUP, NULL, 0, NULL) == -EPERM);
    assert(sys_change_fdguard_np((int)fd2, &g3, XSIM_GUARD_DUP, NULL, 0, &rm_flags) == 0);
    assert((fcntl((int)fd2, F_GETFD) & FD_CLOEXEC) == 0);
    /* Unguarded now -> guarded_write_np returns -EINVAL */
    assert(sys_guarded_write_np((int)fd2, &g3, "no", 2) == -EINVAL);
    assert(sys_guarded_close_np((int)fd2, &g3) == -EINVAL);
    assert(bsd_close_hook((int)fd2) == 0);

    /* dup2(a, b) removes b's non-GUARD_CLOSE guard on overwrite */
    long fd_over = sys_guarded_open_np(p2, &g2, XSIM_GUARD_DUP, BSD_O_RDWR | BSD_O_CLOEXEC, 0644);
    assert(fd_over >= 0);
    int src_plain = open("/dev/null", O_RDONLY);
    assert(src_plain >= 0);
    assert(bsd_dup2_hook(src_plain, (int)fd_over) == (int)fd_over);
    assert(!xsim_fdguard_is_guarded((int)fd_over));
    assert(bsd_close_hook(src_plain) == 0);
    assert(bsd_close_hook((int)fd_over) == 0);

    /* 4. guarded_open_dprotected_np */
    long dpf = sys_guarded_open_dprotected_np(p2, &g2, XSIM_GUARD_CLOSE | XSIM_GUARD_DUP, BSD_O_RDONLY | BSD_O_CLOEXEC, 4, 0, 0644);
    assert(dpf >= 0);
    assert(sys_guarded_close_np((int)dpf, &g2) == 0);
    assert(sys_guarded_open_dprotected_np(p2, &g2, XSIM_GUARD_DUP, BSD_O_RDWR | BSD_O_CLOEXEC, 4, XSIM_O_DP_GETRAWENCRYPTED, 0) == -EINVAL);
    assert(sys_guarded_open_dprotected_np(p2, &g2, XSIM_GUARD_DUP, BSD_O_RDONLY | BSD_O_CLOEXEC, 4, XSIM_O_DP_GETRAWENCRYPTED, 0) == -ENOTSUP);
    assert(sys_guarded_open_dprotected_np(p2, &g2, XSIM_GUARD_DUP, BSD_O_RDONLY | BSD_O_CLOEXEC, 4, XSIM_O_DP_GETRAWUNENCRYPTED, 0) == -ENOTSUP);

    /* 5. Darling-internal FD protection: rejected as -EBADF without exposing or corrupting it */
    int internal_fd = dup(0);
    assert(internal_fd >= 0);
    g_mock_internal_fd = internal_fd;
    assert(xsim_fd_is_open(internal_fd) == -EBADF);
    assert(sys_change_fdguard_np(internal_fd, NULL, 0, &g2, XSIM_GUARD_DUP, NULL) == -EBADF);
    assert(sys_guarded_close_np(internal_fd, &g2) == -EBADF);
    assert(sys_guarded_write_np(internal_fd, &g2, "x", 1) == -EBADF);
    assert(bsd_close_hook(internal_fd) == 0); /* mock guard_table_check returns 0 without closing */
    assert(fcntl(internal_fd, F_GETFD) >= 0); /* still open in OS! */
    g_mock_internal_fd = -1;
    assert(close(internal_fd) == 0);

    /* 6. postfork_child: closes clofork=1 entries, preserves clofork=0 entries */
    long f_clofork = sys_guarded_open_np(p3, &g2, XSIM_GUARD_CLOSE | XSIM_GUARD_DUP, BSD_O_RDWR | BSD_O_CREAT | BSD_O_TRUNC | BSD_O_CLOEXEC, 0644);
    assert(f_clofork >= 0);
    int f_keep = open(p2, O_RDONLY);
    assert(f_keep >= 0);
    assert(sys_change_fdguard_np(f_keep, NULL, 0, &g3, XSIM_GUARD_DUP, NULL) == 0); /* clofork = 0 */

    pid_t pid = fork();
    assert(pid >= 0);
    if (pid == 0) {
        xsim_fdguard_postfork_child();
        assert(fcntl((int)f_clofork, F_GETFD) == -1 && errno == EBADF);
        assert(!xsim_fdguard_is_guarded((int)f_clofork));
        assert(fcntl(f_keep, F_GETFD) >= 0);
        assert(xsim_fdguard_is_guarded(f_keep));
        assert(bsd_dup_hook(f_keep) == -EPERM);
        assert(sys_guarded_close_np(f_keep, &g3) == 0);
        _exit(0);
    }
    int st = 0;
    assert(waitpid(pid, &st, 0) == pid);
    assert(WIFEXITED(st) && WEXITSTATUS(st) == 0);
    assert(sys_guarded_close_np((int)f_clofork, &g2) == 0);
    assert(sys_guarded_close_np(f_keep, &g3) == 0);

    /* 7. sys_pthread_fchdir on guarded directory FD (SpotlightIndex _guarded_dup -> _pthread_fchdir_np) */
    int dir_fd = open(dir, O_RDONLY | O_DIRECTORY | O_CLOEXEC);
    assert(dir_fd >= 0);
    assert(sys_change_fdguard_np(dir_fd, NULL, 0, &spot_guard, XSIM_GUARD_CLOSE | XSIM_GUARD_DUP, NULL) == 0);
    assert(bsd_dup_hook(dir_fd) == -EPERM);
    assert(get_perthread_wd() == LINUX_AT_FDCWD);
    assert(sys_pthread_fchdir(dir_fd) == 0);
    int wd1 = get_perthread_wd();
    assert(wd1 >= 0 && wd1 != dir_fd);
    assert((fcntl(wd1, F_GETFD) & FD_CLOEXEC) == FD_CLOEXEC);

    /* Internal FD and negative invalid FD (-2) rejected with -EBADF and preserve existing wd1 */
    int priv_dir_fd = dup(dir_fd < 0 ? 0 : 0);
    assert(priv_dir_fd >= 0);
    g_mock_internal_fd = priv_dir_fd;
    assert(sys_pthread_fchdir(priv_dir_fd) == -EBADF);
    assert(get_perthread_wd() == wd1);
    assert(fcntl(wd1, F_GETFD) >= 0);
    g_mock_internal_fd = -1;
    assert(close(priv_dir_fd) == 0);

    assert(sys_pthread_fchdir(-2) == -EBADF);
    assert(get_perthread_wd() == wd1);
    assert(fcntl(wd1, F_GETFD) >= 0);

    /* Resetting per-thread wd with -1 closes cloned wd1 cleanly without closing guarded dir_fd */
    assert(sys_pthread_fchdir(-1) == 0);
    assert(get_perthread_wd() == LINUX_AT_FDCWD);
    assert(fcntl(wd1, F_GETFD) == -1 && errno == EBADF);
    assert(fcntl(dir_fd, F_GETFD) >= 0);
    assert(sys_guarded_close_np(dir_fd, &spot_guard) == 0);

    printf("GUARDED_FD_OK\n");
    return 0;
}
"""


class GuardedFdTests(unittest.TestCase):
    def test_patch_listed_in_default_kernel_patches(self) -> None:
        self.assertTrue(PATCH_PATH.is_file(), f"Missing {PATCH_PATH}")
        self.assertIn(PATCH_PATH, o2.DEFAULT_KERNEL_PATCHES)
        self.assertEqual(o2.DEFAULT_KERNEL_PATCHES[-1], PATCH_PATH)

    def test_host_behavior_from_patch_source(self) -> None:
        cc = shutil.which("clang-19") or shutil.which("clang") or shutil.which("gcc")
        self.assertIsNotNone(cc)
        impl = _extract_marked_block(PATCH_PATH, "XSIM_FDGUARD_BEGIN", "XSIM_FDGUARD_END")
        close_impl = _extract_marked_block(PATCH_PATH, "XSIM_FDGUARD_CLOSE_BEGIN", "XSIM_FDGUARD_CLOSE_END")
        fchdir_impl = _extract_marked_block(PATCH_PATH, "XSIM_PTHREAD_FCHDIR_BEGIN", "XSIM_PTHREAD_FCHDIR_END")
        src = (
            _HOST_HARNESS
            .replace("__FDGUARD_IMPL__", impl)
            .replace("__FDGUARD_CLOSE_IMPL__", close_impl)
            .replace("__PTHREAD_FCHDIR_IMPL__", fchdir_impl)
        )
        with tempfile.TemporaryDirectory() as tmp:
            td = Path(tmp)
            c_path = td / "test_guarded_fd.c"
            bin_path = td / "test_guarded_fd"
            c_path.write_text(src, encoding="utf-8")
            subprocess.run(
                [cc, "-O2", "-std=gnu99", "-Wall", "-Wextra", "-Werror", str(c_path), "-o", str(bin_path)],
                check=True,
                capture_output=True,
                text=True,
            )
            res = subprocess.run([str(bin_path), str(td)], check=True, capture_output=True, text=True)
            self.assertIn("GUARDED_FD_OK", res.stdout)

    def test_default_kernel_patches_apply_cleanly_to_darling_xnu(self) -> None:
        if not DARLING_XNU.is_dir():
            self.skipTest(f"Missing {DARLING_XNU}")
        with tempfile.TemporaryDirectory() as tmp:
            stage = Path(tmp) / "xnu"
            meta = o2.prepare_patched_xnu_source(o2.DEFAULT_DARLING_SRC, stage)
            table = (
                stage / "darling/src/libsystem_kernel/emulation/src/xnu_syscall/bsd/bsd_syscall_table.c"
            ).read_text(encoding="utf-8")
            for expected in (
                "[444] = sys_change_fdguard_np,",
                "[484] = sys_guarded_open_dprotected_np,",
                "[485] = sys_guarded_write_np,",
                "[486] = sys_guarded_pwrite_np,",
                "[487] = sys_guarded_writev_np,",
            ):
                self.assertIn(expected, table)
            self.assertTrue(
                any(p["patch"].endswith("darling-libsystem-kernel-guarded-fd.patch") for p in meta["patches"])
            )
            guarded_dir = stage / "darling/src/libsystem_kernel/emulation/src/xnu_syscall/bsd/impl/guarded"
            for name in ("guarded_open_np.c", "guarded_close_np.c", "guarded_kqueue_np.c"):
                self.assertNotIn("*guardid = 0;", (guarded_dir / name).read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
