"""Offline tests for native/kqueue_linux_platform.c and native/kqueue_linux_vnode.c."""
from __future__ import annotations

from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]

STUB_PRIVATE_H = r'''
#pragma once
#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <limits.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/epoll.h>
#include <sys/eventfd.h>
#include <sys/inotify.h>
#include <sys/socket.h>
#include <sys/stat.h>
#include <sys/types.h>
#include <unistd.h>

#define UNUSED __attribute__((unused))
#define fastpath(x) __builtin_expect((x), 1)
#define slowpath(x) __builtin_expect((x), 0)
#define dbg_puts(s) ((void)(s))
#define dbg_printf(fmt, ...) ((void)(fmt))
#define dbg_perror(s) ((void)(s))

#define MAX_KEVENT 512
#define EVFILT_SYSCOUNT 17
#define EVFILT_VNODE (-4)
#define EVFILT_FS (-9)
#define EVFILT_DROP 0
#define EVFILT_DROP_POSTPROCESS (EVFILT_SYSCOUNT + 1)

#define VQ_MOUNT 0x0001u

#define EV_ADD 0x0001
#define EV_DELETE 0x0002
#define EV_ENABLE 0x0004
#define EV_DISABLE 0x0008
#define EV_ONESHOT 0x0010
#define EV_DISPATCH 0x0080
#define EV_DISPATCH2 0x0180
#define EV_VANISHED 0x0200

#define NOTE_DELETE 0x00000001u
#define NOTE_WRITE 0x00000002u
#define NOTE_EXTEND 0x00000004u
#define NOTE_ATTRIB 0x00000008u
#define NOTE_LINK 0x00000010u
#define NOTE_RENAME 0x00000020u

#define KNFL_PASSIVE_SOCKET 0x01
#define KNFL_REGULAR_FILE 0x02
#define KNFL_DEFER_DELETE 0x04

struct kevent64_s {
    uint64_t ident;
    int16_t filter;
    uint16_t flags;
    uint32_t fflags;
    int64_t data;
    uint64_t udata;
    uint64_t ext[2];
};

struct kevent_internal_s {
    uint64_t ident;
    int16_t filter;
    uint16_t flags;
    uint32_t fflags;
    int64_t data;
    uint64_t udata;
};

struct kqueue;
struct knote;

struct filter {
    short kf_id;
    int (*kf_init)(struct filter *);
    void (*kf_destroy)(struct filter *);
    int (*kf_copyout)(struct kevent64_s *, struct knote *, void *);
    int (*kn_create)(struct filter *, struct knote *);
    int (*kn_modify)(struct filter *, struct knote *, const struct kevent64_s *);
    int (*kn_delete)(struct filter *, struct knote *);
    int (*kn_enable)(struct filter *, struct knote *);
    int (*kn_disable)(struct filter *, struct knote *);
    struct kqueue *kf_kqueue;
};

struct knote {
    struct kevent_internal_s kev;
    int kn_flags;
    union {
        struct {
            nlink_t nlink;
            off_t size;
        } vnode;
        uint32_t events;
    } data;
    struct kqueue *kn_kq;
    int kn_epollfd;
    union {
        int kn_inotifyfd;
        int kn_dupfd;
    } kdata;
};

struct kqueue {
    int kq_id;
    struct filter kq_filt[EVFILT_SYSCOUNT];
};

struct eventfd {
    int ef_id;
};

struct kqueue_vtable {
    int (*kqueue_init)(struct kqueue *);
    void (*kqueue_free)(struct kqueue *);
    int (*kevent_wait)(struct kqueue *, int, const struct timespec *);
    int (*kevent_copyout)(struct kqueue *, int, struct kevent64_s *, int);
    int (*filter_init)(struct kqueue *, struct filter *);
    void (*filter_free)(struct kqueue *, struct filter *);
    int (*eventfd_init)(struct eventfd *);
    void (*eventfd_close)(struct eventfd *);
    int (*eventfd_raise)(struct eventfd *);
    int (*eventfd_lower)(struct eventfd *);
    int (*eventfd_descriptor)(struct eventfd *);
};

#define kqueue_epfd(kq) ((kq)->kq_id)
#define filter_epfd(filt) ((filt)->kf_kqueue->kq_id)

int __close_for_kqueue(int fd);
int __linux_syscall(int nr, ...);
int filter_register_all(struct kqueue *kq);
int knote_disable(struct filter *filt, struct knote *kn);
int knote_delete(struct filter *filt, struct knote *kn);
void kevent_int_to_64(const struct kevent_internal_s *eint, struct kevent64_s *e64);
int linux_kqueue_init(struct kqueue *kq);
void linux_kqueue_free(struct kqueue *kq);
int linux_kevent_wait(struct kqueue *kq, int nevents, const struct timespec *ts);
int linux_kevent_copyout(struct kqueue *kq, int nready, struct kevent64_s *eventlist, int nevents);
int linux_eventfd_init(struct eventfd *e);
void linux_eventfd_close(struct eventfd *e);
int linux_eventfd_raise(struct eventfd *e);
int linux_eventfd_lower(struct eventfd *e);
int linux_eventfd_descriptor(struct eventfd *e);
int linux_fd_to_path(char *buf, size_t bufsz, int fd);
int linux_get_descriptor_type(struct knote *kn);
int epoll_update(int op, struct filter *filt, struct knote *kn, struct epoll_event *ev);
char *epoll_event_dump(struct epoll_event *evt);
int get_one_event(struct inotify_event *dst, int inofd);
int evfilt_vnode_copyout(struct kevent64_s *dst, struct knote *src, void *ptr);
int evfilt_vnode_knote_create(struct filter *filt, struct knote *kn);
int evfilt_vnode_knote_modify(struct filter *filt, struct knote *kn, const struct kevent64_s *kev);
int evfilt_vnode_knote_delete(struct filter *filt, struct knote *kn);
int evfilt_vnode_knote_enable(struct filter *filt, struct knote *kn);
int evfilt_vnode_knote_disable(struct filter *filt, struct knote *kn);
'''

STUB_LISTENREGISTRY_H = r'''
#pragma once
static inline int __darling_kqueue_get_listen_status(int fd) {
    (void)fd;
    return 0;
}
'''


COMMON_HARNESS_STUBS = r'''
#include "private.h"
#include <assert.h>
#include <stdarg.h>

extern const struct filter evfilt_fs;
extern const struct filter evfilt_vnode;

static int closed_zero_count = 0;
static int closed_watch_count = 0;
int __close_for_kqueue(int fd) {
    if (fd == 0) closed_zero_count++;
    closed_watch_count++;
    return close(fd);
}
int filter_register_all(struct kqueue *kq) { (void)kq; return 0; }
int knote_disable(struct filter *filt, struct knote *kn) { (void)filt; (void)kn; return 0; }
int knote_delete(struct filter *filt, struct knote *kn) { (void)filt; (void)kn; return 0; }
void kevent_int_to_64(const struct kevent_internal_s *eint, struct kevent64_s *e64) {
    memset(e64, 0, sizeof(*e64));
    e64->ident = eint->ident;
    e64->filter = eint->filter;
    e64->flags = eint->flags;
    e64->fflags = eint->fflags;
}
#ifdef DARLING
static int syscall_readlink_count UNUSED = 0;
static int syscall_inotify_watch_count UNUSED = 0;
static int syscall_openat_count UNUSED = 0;
int __linux_syscall(int nr, ...) {
    va_list ap;
    va_start(ap, nr);
    if (nr == 89) {
        syscall_readlink_count++;
        const char *path = (const char *)(uintptr_t)va_arg(ap, long);
        char *buf = (char *)(uintptr_t)va_arg(ap, long);
        size_t bufsz = (size_t)va_arg(ap, long);
        va_end(ap);
        assert(strncmp(path, "/proc/self/fd/", 14) == 0);
        ssize_t n = readlink(path, buf, bufsz);
        if (n < 0) return -errno;
        return (int)n;
    }
    if (nr == 254) {
        syscall_inotify_watch_count++;
        int ifd = (int)va_arg(ap, long);
        const char *pathname = (const char *)(uintptr_t)va_arg(ap, long);
        uint32_t mask = (uint32_t)va_arg(ap, long);
        va_end(ap);
        int wd = inotify_add_watch(ifd, pathname, mask);
        if (wd < 0) return -errno;
        return wd;
    }
    if (nr == 257) {
        syscall_openat_count++;
        int dfd = (int)va_arg(ap, long);
        const char *pathname = (const char *)(uintptr_t)va_arg(ap, long);
        int flags = (int)va_arg(ap, long);
        va_end(ap);
        assert(dfd == -100);
        int fd = openat(AT_FDCWD, pathname, flags);
        if (fd < 0) return -errno;
        return fd;
    }
    va_end(ap);
    assert(0 && "unexpected __linux_syscall nr");
    return -ENOSYS;
}
#endif
'''


class KqueueVnodeLinuxTests(unittest.TestCase):
    def test_kqueue_linux_platform_uses_proc_self_syscall_without_getpid(self) -> None:
        src = (ROOT / "native/kqueue_linux_platform.c").read_text(encoding="utf-8")
        idx = src.index("linux_fd_to_path(")
        fn_body = src[idx:]
        self.assertIn('"/proc/self/fd/%d"', fn_body)
        self.assertIn("__linux_syscall(89", fn_body)
        self.assertNotIn("getpid(", fn_body)

    def test_kqueue_linux_vnode_uses_direct_syscall_without_in_close(self) -> None:
        src = (ROOT / "native/kqueue_linux_vnode.c").read_text(encoding="utf-8")
        idx = src.index("add_watch(")
        add_body = src[idx : src.index("delete_watch(struct filter", idx)]
        copyout_body = src[src.index("evfilt_vnode_copyout(") : src.index("evfilt_vnode_knote_create(")]
        self.assertIn("#ifdef DARLING", add_body)
        self.assertIn("__linux_syscall(254", add_body)
        self.assertIn("mask = 0;", add_body)
        self.assertNotIn("mask = IN_CLOSE;", add_body)
        self.assertNotIn("IN_CLOSE_WRITE", copyout_body)
        self.assertNotIn("IN_CLOSE_NOWRITE", copyout_body)

    def test_kqueue_linux_fs_uses_evfilt_fs_and_raw_openat(self) -> None:
        src = (ROOT / "native/kqueue_linux_fs.c").read_text(encoding="utf-8")
        self.assertIn("EVFILT_FS,", src)
        self.assertNotIn("EVFILT_MACHPORT", src)
        self.assertIn("__linux_syscall(257", src)
        self.assertIn("kn->kdata.kn_dupfd = -1;", src)

    def _run_c_harness(self, main_src: str, *, extra_cflags: list[str] | None = None) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            (tmp / "private.h").write_text(STUB_PRIVATE_H, encoding="utf-8")
            (tmp / "darling").mkdir()
            (tmp / "darling/listenregistry.h").write_text(STUB_LISTENREGISTRY_H, encoding="utf-8")
            harness = tmp / "harness.c"
            exe = tmp / "harness"
            harness.write_text(main_src, encoding="utf-8")
            cmd = [
                "cc",
                "-std=c99",
                "-Wall",
                "-Wextra",
                "-Werror",
                "-Wno-missing-field-initializers",
                "-Wno-unused-function",
                "-iquote",
                str(tmp),
                *(extra_cflags or []),
                str(harness),
                str(ROOT / "native/kqueue_linux_fs.c"),
                str(ROOT / "native/kqueue_linux_platform.c"),
                str(ROOT / "native/kqueue_linux_vnode.c"),
                "-pthread",
                "-o",
                str(exe),
            ]
            try:
                subprocess.run(cmd, check=True, capture_output=True, text=True)
                subprocess.run([str(exe), str(tmp)], check=True, capture_output=True, text=True)
            except subprocess.CalledProcessError as exc:
                self.fail(
                    f"Command {exc.cmd!r} failed ({exc.returncode}):\n"
                    f"stdout:\n{exc.stdout}\nstderr:\n{exc.stderr}"
                )

    def test_linux_fd_to_path_native_and_darling_syscall(self) -> None:
        common_harness = COMMON_HARNESS_STUBS + r'''
int main(int argc, char **argv) {
    assert(argc == 2);
    (void)closed_watch_count;
    char target[PATH_MAX];
    snprintf(target, sizeof(target), "%s/probe.txt", argv[1]);
    int fd = open(target, O_CREAT | O_RDWR, 0644);
    assert(fd > 0);
    assert(write(fd, "hello", 5) == 5);

    char resolved[PATH_MAX];
    int len = linux_fd_to_path(resolved, sizeof(resolved), fd);
    assert(len > 0);
    assert(resolved[len] == '\0');
    assert(strcmp(resolved, target) == 0);

    errno = 0;
    assert(linux_fd_to_path(NULL, sizeof(resolved), fd) == -1 && errno == EINVAL);
    assert(linux_fd_to_path(resolved, 1, fd) == -1 && errno == EINVAL);
    assert(linux_fd_to_path(resolved, sizeof(resolved), -1) == -1 && errno == EINVAL);
    assert(linux_fd_to_path(resolved, sizeof(resolved), 99999) == -1 && errno != 0);

#ifdef DARLING
    assert(syscall_readlink_count >= 2);
    (void)syscall_inotify_watch_count;
#endif
    assert(closed_zero_count == 0);
    close(fd);
    return 0;
}
'''
        self._run_c_harness(common_harness)
        self._run_c_harness(common_harness, extra_cflags=["-DDARLING=1"])

    def test_vnode_create_zero_init_modify_disable_enable_and_delete(self) -> None:
        vnode_harness = COMMON_HARNESS_STUBS + r'''
int main(int argc, char **argv) {
    assert(argc == 2);
    char target[PATH_MAX];
    snprintf(target, sizeof(target), "%s/vnode.txt", argv[1]);
    int fd = open(target, O_CREAT | O_RDWR, 0644);
    assert(fd > 0);

    struct kqueue kq = {0};
    kq.kq_id = epoll_create1(0);
    assert(kq.kq_id >= 0);

    struct filter filt = evfilt_vnode;
    filt.kf_kqueue = &kq;

    /* Zero-initialized knote has kn_inotifyfd == 0 (stdin); must NOT close fd 0! */
    struct knote *kn = calloc(1, sizeof(*kn));
    assert(kn->kdata.kn_inotifyfd == 0);
    kn->kev.ident = (uint64_t)fd;
    kn->kev.filter = EVFILT_VNODE;
    kn->kev.flags = EV_ADD | EV_ENABLE;
    kn->kev.fflags = NOTE_WRITE | NOTE_DELETE;

    assert(filt.kn_create(&filt, kn) == 0);
    assert(closed_zero_count == 0);
    int first_ifd = kn->kdata.kn_inotifyfd;
    assert(first_ifd > 0);

    /* Opening and closing an unrelated second fd must NOT trigger EV_ONESHOT or kill the watch. */
    int fd2 = open(target, O_RDONLY);
    assert(fd2 >= 0);
    close(fd2);
    assert((kn->kn_flags & EV_ONESHOT) == 0);
    assert(kn->kdata.kn_inotifyfd == first_ifd);

    /* Trigger NOTE_WRITE after unrelated close and verify copyout surfaces it. */
    assert(write(fd, "abc", 3) == 3);
    struct epoll_event ev;
    int nready = epoll_wait(kq.kq_id, &ev, 1, 2000);
    assert(nready == 1);
    struct kevent64_s out;
    assert(filt.kf_copyout(&out, kn, &ev) == 0);
    assert(out.filter == EVFILT_VNODE);
    assert((out.fflags & NOTE_WRITE) != 0);
    assert((kn->kn_flags & EV_ONESHOT) == 0);

    /* Repeated enable closes prior inotify watch instead of leaking. */
    int before_closes = closed_watch_count;
    assert(filt.kn_enable(&filt, kn) == 0);
    assert(closed_watch_count == before_closes + 1);
    assert(kn->kdata.kn_inotifyfd > 0);

    /* Modify switches watched fflags, strips EV_VANISHED, and replaces watch cleanly. */
    struct kevent64_s mod = {0};
    mod.ident = (uint64_t)fd;
    mod.filter = EVFILT_VNODE;
    mod.flags = EV_ADD | EV_VANISHED;
    mod.fflags = NOTE_ATTRIB;
    assert(filt.kn_modify(&filt, kn, &mod) == 0);
    assert(kn->kev.fflags == NOTE_ATTRIB);
    assert((kn->kev.flags & EV_VANISHED) == 0);
    assert(kn->kdata.kn_inotifyfd > 0);

    /* Modify with EV_DISABLE stops watch without error. */
    struct kevent64_s mod_dis = mod;
    mod_dis.flags = EV_ADD | EV_DISABLE;
    assert(filt.kn_modify(&filt, kn, &mod_dis) == 0);
    assert(kn->kdata.kn_inotifyfd == -1);

    /* Re-enable, trigger NOTE_ATTRIB via chmod, then delete cleanly. */
    assert(filt.kn_enable(&filt, kn) == 0);
    assert(kn->kdata.kn_inotifyfd > 0);
    assert(chmod(target, 0600) == 0);
    nready = epoll_wait(kq.kq_id, &ev, 1, 2000);
    assert(nready == 1);
    assert(filt.kf_copyout(&out, kn, &ev) == 0);
    assert((out.fflags & NOTE_ATTRIB) != 0);

    assert(filt.kn_delete(&filt, kn) == 0);
    assert(kn->kdata.kn_inotifyfd == -1);
    free(kn);

    /* Directory watch with NOTE_WRITE delivers exact NOTE_WRITE on child creation. */
    char dir_path[PATH_MAX];
    snprintf(dir_path, sizeof(dir_path), "%s/watchdir", argv[1]);
    assert(mkdir(dir_path, 0755) == 0);
    int dir_fd = open(dir_path, O_RDONLY | O_DIRECTORY);
    assert(dir_fd >= 0);

    struct knote *kn_dir = calloc(1, sizeof(*kn_dir));
    kn_dir->kev.ident = (uint64_t)dir_fd;
    kn_dir->kev.filter = EVFILT_VNODE;
    kn_dir->kev.flags = EV_ADD | EV_ENABLE;
    kn_dir->kev.fflags = NOTE_WRITE;
    assert(filt.kn_create(&filt, kn_dir) == 0);
    assert(kn_dir->kdata.kn_inotifyfd > 0);

    char child_path[PATH_MAX];
    snprintf(child_path, sizeof(child_path), "%s/watchdir/child.txt", argv[1]);
    int cfd = open(child_path, O_CREAT | O_RDWR, 0644);
    assert(cfd >= 0);
    close(cfd);

    nready = epoll_wait(kq.kq_id, &ev, 1, 2000);
    assert(nready == 1);
    struct kevent64_s dir_out;
    assert(filt.kf_copyout(&dir_out, kn_dir, &ev) == 0);
    assert(dir_out.filter == EVFILT_VNODE);
    assert(dir_out.fflags == NOTE_WRITE);

    assert(filt.kn_delete(&filt, kn_dir) == 0);
    free(kn_dir);
    close(dir_fd);

#ifdef DARLING
    assert(syscall_readlink_count > 0);
    assert(syscall_inotify_watch_count > 0);
#endif
    assert(closed_zero_count == 0);
    close(fd);
    close(kq.kq_id);
    return 0;
}
'''
        self._run_c_harness(vnode_harness)
        self._run_c_harness(vnode_harness, extra_cflags=["-DDARLING=1"])

    def test_fs_create_zero_init_enable_disable_and_delete(self) -> None:
        fs_harness = COMMON_HARNESS_STUBS + r'''
int main(int argc, char **argv) {
    assert(argc == 2);
    (void)argv;
    struct kqueue kq = {0};
    kq.kq_id = epoll_create1(0);
    assert(kq.kq_id >= 0);

    struct filter filt = evfilt_fs;
    filt.kf_kqueue = &kq;
    assert(filt.kf_id == EVFILT_FS);

    /* Zero-initialized knote has kn_dupfd == 0 (stdin); must NOT close fd 0! */
    struct knote *kn = calloc(1, sizeof(*kn));
    assert(kn->kdata.kn_dupfd == 0);
    kn->kev.ident = 0;
    kn->kev.filter = EVFILT_FS;
    kn->kev.flags = EV_ADD | EV_ENABLE;

    assert(filt.kn_create(&filt, kn) == 0);
    assert(closed_zero_count == 0);
    assert(kn->kdata.kn_dupfd > 0);

    /* Enable on already-armed fd tolerates EEXIST; disable twice tolerates ENOENT. */
    assert(filt.kn_enable(&filt, kn) == 0);
    assert(filt.kn_disable(&filt, kn) == 0);
    assert(filt.kn_disable(&filt, kn) == 0);

    /* Modify strips EV_VANISHED, honors EV_DISABLE, and re-enables cleanly. */
    struct kevent64_s mod = {0};
    mod.filter = EVFILT_FS;
    mod.flags = EV_ADD | EV_VANISHED | EV_DISABLE;
    assert(filt.kn_modify(&filt, kn, &mod) == 0);
    assert((kn->kev.flags & EV_VANISHED) == 0);

    mod.flags = EV_ADD | EV_ENABLE;
    assert(filt.kn_modify(&filt, kn, &mod) == 0);

    struct epoll_event ev = {0};
    struct kevent64_s out = {0};
    assert(filt.kf_copyout(&out, kn, &ev) == 0);
    assert(out.fflags == VQ_MOUNT);

    int before_closes = closed_watch_count;
    assert(filt.kn_delete(&filt, kn) == 0);
    assert(closed_watch_count == before_closes + 1);
    assert(kn->kdata.kn_dupfd == -1);
    assert(filt.kn_delete(&filt, kn) == 0);
    assert(closed_zero_count == 0);

#ifdef DARLING
    assert(syscall_openat_count == 1);
#endif
    free(kn);
    close(kq.kq_id);
    return 0;
}
'''
        self._run_c_harness(fs_harness)
        self._run_c_harness(fs_harness, extra_cflags=["-DDARLING=1"])


if __name__ == "__main__":
    unittest.main()
