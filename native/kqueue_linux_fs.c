/*
 * Copyright (c) 2017 Lubos Dolezel
 *
 * Permission to use, copy, modify, and distribute this software for any
 * purpose with or without fee is hereby granted, provided that the above
 * copyright notice and this permission notice appear in all copies.
 *
 * THE SOFTWARE IS PROVIDED "AS IS" AND THE AUTHOR DISCLAIMS ALL WARRANTIES
 * WITH REGARD TO THIS SOFTWARE INCLUDING ALL IMPLIED WARRANTIES OF
 * MERCHANTABILITY AND FITNESS. IN NO EVENT SHALL THE AUTHOR BE LIABLE FOR
 * ANY SPECIAL, DIRECT, INDIRECT, OR CONSEQUENTIAL DAMAGES OR ANY DAMAGES
 * WHATSOEVER RESULTING FROM LOSS OF USE, DATA OR PROFITS, WHETHER IN AN
 * ACTION OF CONTRACT, NEGLIGENCE OR OTHER TORTIOUS ACTION, ARISING OUT OF
 * OR IN CONNECTION WITH THE USE OR PERFORMANCE OF THIS SOFTWARE.
 */

#include "private.h"
#ifdef __APPLE__
#include <sys/mount.h>
#endif
#ifndef VQ_MOUNT
#define VQ_MOUNT 0x0001
#endif

int evfilt_fs_copyout(struct kevent64_s *dst, struct knote *src, void *ptr);
int evfilt_fs_knote_create(struct filter *filt, struct knote *kn);
int evfilt_fs_knote_modify(struct filter *filt, struct knote *kn,
        const struct kevent64_s *kev);
int evfilt_fs_knote_delete(struct filter *filt, struct knote *kn);
int evfilt_fs_knote_enable(struct filter *filt, struct knote *kn);
int evfilt_fs_knote_disable(struct filter *filt, struct knote *kn);

int
evfilt_fs_copyout(struct kevent64_s *dst, struct knote *src, void *ptr)
{
    (void)ptr;
    kevent_int_to_64(&src->kev, dst);
    dst->fflags = VQ_MOUNT;
    return (0);
}

int
evfilt_fs_knote_create(struct filter *filt, struct knote *kn)
{
    struct epoll_event ev;

    /* knote_new() zero-initializes kdata (fd 0 is stdin); mark unset before open/epoll. */
    kn->kdata.kn_dupfd = -1;
    kn->data.events = EPOLLERR;
    kn->kn_epollfd = filter_epfd(filt);

    memset(&ev, 0, sizeof(ev));
    ev.events = kn->data.events;
    ev.data.ptr = kn;

#ifdef DARLING
    /* Bypass Darling vchroot_expand: /proc/mounts lives on the host Linux procfs. */
    int fd = __linux_syscall(257 /* __NR_openat */, -100L /* AT_FDCWD */,
            (long)"/proc/mounts", 0x80000L /* O_RDONLY | O_CLOEXEC */, 0L, 0L, 0L);
    if (fd < 0) {
        errno = -fd;
        dbg_printf("openat /proc/mounts: %s", strerror(errno));
        return (-1);
    }
    kn->kdata.kn_dupfd = fd;
#else
    kn->kdata.kn_dupfd = open("/proc/mounts", O_RDONLY | O_CLOEXEC);
    if (kn->kdata.kn_dupfd == -1) {
        dbg_printf("open /proc/mounts: %s", strerror(errno));
        return (-1);
    }
#endif

    if (epoll_ctl(kn->kn_epollfd, EPOLL_CTL_ADD, kn->kdata.kn_dupfd, &ev) < 0) {
        if (errno != EEXIST) {
            dbg_printf("epoll_ctl(2): %s", strerror(errno));
            (void) __close_for_kqueue(kn->kdata.kn_dupfd);
            kn->kdata.kn_dupfd = -1;
            return (-1);
        }
    }
    return (0);
}

int
evfilt_fs_knote_enable(struct filter *filt, struct knote *kn)
{
    struct epoll_event ev;
    (void)filt;

    if (kn->kdata.kn_dupfd < 0) {
        errno = EBADF;
        return (-1);
    }

    memset(&ev, 0, sizeof(ev));
    ev.events = kn->data.events;
    ev.data.ptr = kn;

    if (epoll_ctl(kn->kn_epollfd, EPOLL_CTL_ADD, kn->kdata.kn_dupfd, &ev) < 0) {
        if (errno != EEXIST) {
            dbg_perror("epoll_ctl(2)");
            return (-1);
        }
    }
    return (0);
}

int
evfilt_fs_knote_disable(struct filter *filt, struct knote *kn)
{
    (void)filt;

    if (kn->kdata.kn_dupfd < 0)
        return (0);

    if (epoll_ctl(kn->kn_epollfd, EPOLL_CTL_DEL, kn->kdata.kn_dupfd, NULL) < 0) {
        if (errno != ENOENT && errno != EBADF) {
            dbg_perror("epoll_ctl(2)");
            return (-1);
        }
    }
    return (0);
}

int
evfilt_fs_knote_delete(struct filter *filt, struct knote *kn)
{
    int rv = 0;
    (void)filt;

    if (kn->kdata.kn_dupfd < 0)
        return (0);

    if (epoll_ctl(kn->kn_epollfd, EPOLL_CTL_DEL, kn->kdata.kn_dupfd, NULL) < 0) {
        if (errno != ENOENT && errno != EBADF) {
            dbg_perror("epoll_ctl(2)");
            rv = -1;
        }
    }

    (void) __close_for_kqueue(kn->kdata.kn_dupfd);
    kn->kdata.kn_dupfd = -1;
    return (rv);
}

int
evfilt_fs_knote_modify(struct filter *filt, struct knote *kn,
        const struct kevent64_s *kev)
{
    kn->kev.fflags = kev->fflags;
    kn->kev.flags = kev->flags;
#ifdef EV_VANISHED
    kn->kev.flags &= ~EV_VANISHED;
#endif
    if (kev->flags & EV_DISABLE)
        return evfilt_fs_knote_disable(filt, kn);
    return evfilt_fs_knote_enable(filt, kn);
}

const struct filter evfilt_fs = {
    EVFILT_FS,
    NULL,
    NULL,
    evfilt_fs_copyout,
    evfilt_fs_knote_create,
    evfilt_fs_knote_modify,
    evfilt_fs_knote_delete,
    evfilt_fs_knote_enable,
    evfilt_fs_knote_disable,
};
