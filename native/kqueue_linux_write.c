/*
 * Copyright (c) 2009 Mark Heily <mark@heily.com>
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

#include <errno.h>
#include <fcntl.h>
#include <sys/ioctl.h>
#include <pthread.h>
#include <signal.h>
#include <stdint.h>
#include <stdlib.h>
#include <stdio.h>
#include <sys/queue.h>
#include <sys/socket.h>
#include <sys/stat.h>
#include <sys/types.h>
#include <string.h>
#include <unistd.h>

#include <darling/emulation/linux_premigration/ext/for-libkqueue.h>

#include "private.h"

#ifndef EVFILT_SOCK
#define EVFILT_SOCK (-13)
#endif

/* Explicit x86_64 Linux syscall numbers and constants for __linux_syscall. */
#define XSIM_LINUX_NR_IOCTL         16L
#define XSIM_LINUX_NR_GETPEERNAME   52L
#define XSIM_LINUX_NR_GETSOCKOPT    55L
#define XSIM_LINUX_SOL_SOCKET       1L
#define XSIM_LINUX_SO_SNDBUF        7L
#define XSIM_LINUX_IPPROTO_TCP      6L
#define XSIM_LINUX_TCP_INFO         11L
#define XSIM_LINUX_TIOCOUTQ         0x5411L
#define XSIM_LINUX_EPOLLRDHUP       0x2000U

/* Linux TCP states from include/net/tcp_states.h. */
enum {
    XSIM_TCP_ESTABLISHED = 1,
    XSIM_TCP_SYN_SENT    = 2,
    XSIM_TCP_SYN_RECV    = 3,
    XSIM_TCP_FIN_WAIT1   = 4,
    XSIM_TCP_FIN_WAIT2   = 5,
    XSIM_TCP_TIME_WAIT   = 6,
    XSIM_TCP_CLOSE       = 7,
    XSIM_TCP_CLOSE_WAIT  = 8,
    XSIM_TCP_LAST_ACK    = 9,
    XSIM_TCP_LISTEN      = 10,
    XSIM_TCP_CLOSING     = 11,
};

/* XNU EVFILT_SOCK fflags from xnu/bsd/sys/event_private.h:346-372. */
#define XSIM_NOTE_CONNRESET         0x00000001U
#define XSIM_NOTE_READCLOSED        0x00000002U
#define XSIM_NOTE_WRITECLOSED       0x00000004U
#define XSIM_NOTE_TIMEOUT           0x00000008U
#define XSIM_NOTE_NOSRCADDR         0x00000010U
#define XSIM_NOTE_IFDENIED          0x00000020U
#define XSIM_NOTE_SUSPEND           0x00000040U
#define XSIM_NOTE_RESUME            0x00000080U
#define XSIM_NOTE_KEEPALIVE         0x00000100U
#define XSIM_NOTE_ADAPTIVE_WTIMO    0x00000200U
#define XSIM_NOTE_ADAPTIVE_RTIMO    0x00000400U
#define XSIM_NOTE_CONNECTED         0x00000800U
#define XSIM_NOTE_DISCONNECTED      0x00001000U
#define XSIM_NOTE_CONNINFO_UPDATED  0x00002000U
#define XSIM_NOTE_NOTIFY_ACK        0x00004000U
#define XSIM_NOTE_WAKE_PKT          0x00008000U

#define XSIM_EVFILT_SOCK_LEVEL_MASK \
    (XSIM_NOTE_READCLOSED | XSIM_NOTE_WRITECLOSED | XSIM_NOTE_SUSPEND | \
     XSIM_NOTE_RESUME | XSIM_NOTE_CONNECTED | XSIM_NOTE_DISCONNECTED)
#define XSIM_EVFILT_SOCK_ALL_MASK   0x0000FFFFU

typedef char xsim_check_vnode_size_is_64bit[
    (sizeof(((struct knote *)0)->data.vnode.size) == 8) ? 1 : -1
];

static uint64_t
sock_state_load(const struct knote *kn)
{
    return (uint64_t)kn->data.vnode.size;
}

static void
sock_state_store(struct knote *kn, uint32_t delivered, int was_connected)
{
    uint64_t val = ((was_connected ? 1ULL : 0ULL) << 32) | (uint64_t)delivered;
    kn->data.vnode.size = (off_t)val;
}

static uint32_t
evfilt_sock_epoll_events(const struct knote *kn)
{
    (void)kn;
    /* Keep EPOLLET armed across EVFILT_DROP on unconnected TCP_CLOSE; do not set EPOLLONESHOT. */
    return (uint32_t)(EPOLLOUT | XSIM_LINUX_EPOLLRDHUP | EPOLLHUP | EPOLLERR | EPOLLET);
}

int
evfilt_socket_copyout(struct kevent64_s *dst, struct knote *src, void *ptr)
{
    struct epoll_event * const ev = (struct epoll_event *) ptr;

    epoll_event_dump(ev);
    kevent_int_to_64(&src->kev, dst);
    if ((ev->events & XSIM_LINUX_EPOLLRDHUP) || (ev->events & EPOLLHUP))
        dst->flags |= EV_EOF;
    if (ev->events & EPOLLERR)
        dst->fflags = 1;

    /* On return, data contains available write buffer space (sbspace), matching XNU filt_sowrite_common. */
    int fd = (src->kdata.kn_dupfd >= 0) ? src->kdata.kn_dupfd : (int)dst->ident;
    int sndbuf = 0;
    uint32_t slen = (uint32_t)sizeof(sndbuf);
    int outq = 0;
    long sret = __linux_syscall(XSIM_LINUX_NR_GETSOCKOPT, (long)fd,
                                XSIM_LINUX_SOL_SOCKET, XSIM_LINUX_SO_SNDBUF,
                                (long)&sndbuf, (long)&slen, 0L);
    if (sret >= 0 && sndbuf > 0) {
        long iret = __linux_syscall(XSIM_LINUX_NR_IOCTL, (long)fd,
                                    XSIM_LINUX_TIOCOUTQ, (long)&outq, 0L, 0L, 0L);
        if (iret < 0)
            outq = 0;
        long avail = (long)sndbuf - (long)outq;
        dst->data = (avail > 0) ? avail : ((ev->events & EPOLLOUT) ? 1 : 0);
    } else {
        dst->data = (ev->events & EPOLLOUT) ? 4096 : 0;
    }

    return (0);
}

int
evfilt_socket_knote_create(struct filter *filt, struct knote *kn)
{
    struct epoll_event ev;

    if (linux_get_descriptor_type(kn) < 0)
        return (-1);

    if (kn->kn_flags & KNFL_REGULAR_FILE)
        return (-1);

    kn->data.events = EPOLLOUT;
    if (kn->kev.flags & EV_ONESHOT || kn->kev.flags & EV_DISPATCH)
        kn->data.events |= EPOLLONESHOT;
    if (kn->kev.flags & EV_CLEAR)
        kn->data.events |= EPOLLET;
    kn->kn_epollfd = filter_epfd(filt);

    memset(&ev, 0, sizeof(ev));
    ev.events = kn->data.events;
    ev.data.ptr = kn;

    kn->kdata.kn_dupfd = _dup_4libkqueue(kn->kev.ident);
    if (kn->kdata.kn_dupfd < 0)
        return (-1);
    fcntl(kn->kdata.kn_dupfd, F_SETFD, FD_CLOEXEC);

    if (epoll_ctl(kn->kn_epollfd, EPOLL_CTL_ADD, kn->kdata.kn_dupfd, &ev) < 0) {
        dbg_printf("epoll_ctl(2): %s", strerror(errno));
        (void) __close_for_kqueue(kn->kdata.kn_dupfd);
        kn->kdata.kn_dupfd = -1;
        return (-1);
    }
    return 0;
}

int
evfilt_socket_knote_modify(struct filter *filt, struct knote *kn,
        const struct kevent64_s *kev)
{
    struct epoll_event ev;
    (void)kev;

    kn->data.events = EPOLLOUT;
    if (kn->kev.flags & EV_ONESHOT || kn->kev.flags & EV_DISPATCH)
        kn->data.events |= EPOLLONESHOT;
    if (kn->kev.flags & EV_CLEAR)
        kn->data.events |= EPOLLET;
    kn->kn_epollfd = filter_epfd(filt);

    memset(&ev, 0, sizeof(ev));
    ev.events = kn->data.events;
    ev.data.ptr = kn;

    if (epoll_ctl(kn->kn_epollfd, EPOLL_CTL_MOD, kn->kdata.kn_dupfd, &ev) < 0) {
        if (errno == ENOENT &&
            epoll_ctl(kn->kn_epollfd, EPOLL_CTL_ADD, kn->kdata.kn_dupfd, &ev) == 0)
            return 0;
        dbg_printf("epoll_ctl(2): %s", strerror(errno));
        return (-1);
    }
    return 0;
}

int
evfilt_socket_knote_delete(struct filter *filt, struct knote *kn)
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
    (void) __close_for_kqueue(kn->kdata.kn_dupfd);
    kn->kdata.kn_dupfd = -1;
    return 0;
}

int
evfilt_socket_knote_enable(struct filter *filt, struct knote *kn)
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
        if (errno == EEXIST &&
            epoll_ctl(kn->kn_epollfd, EPOLL_CTL_MOD, kn->kdata.kn_dupfd, &ev) == 0)
            return (0);
        dbg_perror("epoll_ctl(2)");
        return (-1);
    }
    return (0);
}

int
evfilt_socket_knote_disable(struct filter *filt, struct knote *kn)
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

const struct filter evfilt_write = {
    EVFILT_WRITE,
    NULL,
    NULL,
    evfilt_socket_copyout,
    evfilt_socket_knote_create,
    evfilt_socket_knote_modify,
    evfilt_socket_knote_delete,
    evfilt_socket_knote_enable,
    evfilt_socket_knote_disable,
};

int
evfilt_sock_copyout(struct kevent64_s *dst, struct knote *src, void *ptr)
{
    struct epoll_event * const ev = (struct epoll_event *) ptr;

    kevent_int_to_64(&src->kev, dst);

    uint64_t state = sock_state_load(src);
    uint32_t delivered = (uint32_t)(state & 0xffffffffULL);
    int was_connected = (int)((state >> 32) & 1ULL);

    int fd = (src->kdata.kn_dupfd >= 0) ? src->kdata.kn_dupfd : (int)dst->ident;
    int has_err = (ev->events & EPOLLERR) ? 1 : 0;
    uint32_t pending = 0;

    /* NEVER call getsockopt(SO_ERROR): caller reads SO_ERROR itself and Linux clears it on read. */
    uint8_t tcpi[32];
    memset(tcpi, 0, sizeof(tcpi));
    uint32_t tlen = (uint32_t)sizeof(tcpi);
    long tret = __linux_syscall(XSIM_LINUX_NR_GETSOCKOPT, (long)fd,
                                XSIM_LINUX_IPPROTO_TCP, XSIM_LINUX_TCP_INFO,
                                (long)tcpi, (long)&tlen, 0L);
    if (tret >= 0 && tlen >= 1U) {
        uint8_t st = tcpi[0];
        if (st == XSIM_TCP_ESTABLISHED) {
            was_connected = 1;
            pending |= XSIM_NOTE_CONNECTED;
            if (ev->events & XSIM_LINUX_EPOLLRDHUP)
                pending |= XSIM_NOTE_READCLOSED;
        } else if (st == XSIM_TCP_CLOSE_WAIT) {
            if (!was_connected) {
                was_connected = 1;
                pending |= XSIM_NOTE_CONNECTED;
            }
            pending |= XSIM_NOTE_READCLOSED;
        } else if (st == XSIM_TCP_FIN_WAIT1 || st == XSIM_TCP_FIN_WAIT2 ||
                   st == XSIM_TCP_LAST_ACK || st == XSIM_TCP_CLOSING) {
            if (!was_connected) {
                was_connected = 1;
                pending |= XSIM_NOTE_CONNECTED;
            }
            pending |= XSIM_NOTE_WRITECLOSED;
            if (st == XSIM_TCP_LAST_ACK || st == XSIM_TCP_CLOSING ||
                (ev->events & XSIM_LINUX_EPOLLRDHUP))
                pending |= XSIM_NOTE_READCLOSED;
            if (ev->events & EPOLLHUP)
                pending |= XSIM_NOTE_DISCONNECTED;
        } else if (st == XSIM_TCP_TIME_WAIT) {
            pending |= XSIM_NOTE_READCLOSED | XSIM_NOTE_WRITECLOSED | XSIM_NOTE_DISCONNECTED;
        } else if (st == XSIM_TCP_CLOSE) {
            if (has_err || was_connected) {
                pending |= XSIM_NOTE_DISCONNECTED | XSIM_NOTE_READCLOSED | XSIM_NOTE_WRITECLOSED;
            } else {
                dst->filter = EVFILT_DROP;
                return (0);
            }
        } else if (st == XSIM_TCP_SYN_SENT || st == XSIM_TCP_SYN_RECV || st == XSIM_TCP_LISTEN) {
            if (has_err) {
                pending |= XSIM_NOTE_DISCONNECTED;
            } else {
                dst->filter = EVFILT_DROP;
                return (0);
            }
        }
    } else {
        uint8_t peer[128];
        uint32_t plen = (uint32_t)sizeof(peer);
        long pret = __linux_syscall(XSIM_LINUX_NR_GETPEERNAME, (long)fd,
                                    (long)peer, (long)&plen, 0L, 0L, 0L);
        if (pret >= 0) {
            was_connected = 1;
            pending |= XSIM_NOTE_CONNECTED;
        }
        if (ev->events & XSIM_LINUX_EPOLLRDHUP)
            pending |= XSIM_NOTE_READCLOSED;
        if (has_err || ((ev->events & EPOLLHUP) && was_connected))
            pending |= XSIM_NOTE_DISCONNECTED | XSIM_NOTE_READCLOSED | XSIM_NOTE_WRITECLOSED;
    }

    uint32_t interest = src->kev.fflags & XSIM_EVFILT_SOCK_ALL_MASK;
    uint32_t fresh = (pending & interest) & ~(delivered & XSIM_EVFILT_SOCK_LEVEL_MASK & interest);
    if (fresh == 0U && !has_err) {
        dst->filter = EVFILT_DROP;
        return (0);
    }

    delivered |= (fresh & XSIM_EVFILT_SOCK_LEVEL_MASK);
    sock_state_store(src, delivered, was_connected);
    dst->fflags = fresh;
    dst->data = 0;
    if (has_err)
        dst->flags |= EV_EOF;
    return (0);
}

int
evfilt_sock_knote_create(struct filter *filt, struct knote *kn)
{
    struct stat sb;
    struct epoll_event ev;

    if (fstat((int)kn->kev.ident, &sb) < 0) {
        return (-1);
    }
    if (!S_ISSOCK(sb.st_mode)) {
        errno = ENOTSOCK;
        return (-1);
    }

    kn->kdata.kn_dupfd = -1;
    kn->data.vnode.nlink = 0;
    kn->data.vnode.size = 0;
    kn->kn_epollfd = filter_epfd(filt);

    kn->kdata.kn_dupfd = _dup_4libkqueue((int)kn->kev.ident);
    if (kn->kdata.kn_dupfd < 0)
        return (-1);
    fcntl(kn->kdata.kn_dupfd, F_SETFD, FD_CLOEXEC);

    memset(&ev, 0, sizeof(ev));
    ev.events = evfilt_sock_epoll_events(kn);
    ev.data.ptr = kn;

    if (epoll_ctl(kn->kn_epollfd, EPOLL_CTL_ADD, kn->kdata.kn_dupfd, &ev) < 0) {
        dbg_printf("epoll_ctl(2): %s", strerror(errno));
        (void) __close_for_kqueue(kn->kdata.kn_dupfd);
        kn->kdata.kn_dupfd = -1;
        return (-1);
    }
    return (0);
}

int
evfilt_sock_knote_modify(struct filter *filt, struct knote *kn,
        const struct kevent64_s *kev)
{
    struct epoll_event ev;

    kn->kn_epollfd = filter_epfd(filt);
    if (kn->kdata.kn_dupfd < 0) {
        errno = EBADF;
        return (-1);
    }

    uint64_t state = sock_state_load(kn);
    uint32_t delivered = (uint32_t)(state & 0xffffffffULL);
    int was_connected = (int)((state >> 32) & 1ULL);
    if (kev) {
        delivered &= kev->fflags;
        kn->kev.fflags = kev->fflags;
        sock_state_store(kn, delivered, was_connected);
    }

    memset(&ev, 0, sizeof(ev));
    ev.events = evfilt_sock_epoll_events(kn);
    ev.data.ptr = kn;

    if (epoll_ctl(kn->kn_epollfd, EPOLL_CTL_MOD, kn->kdata.kn_dupfd, &ev) < 0) {
        if (errno == ENOENT &&
            epoll_ctl(kn->kn_epollfd, EPOLL_CTL_ADD, kn->kdata.kn_dupfd, &ev) == 0)
            return (0);
        dbg_printf("epoll_ctl(2): %s", strerror(errno));
        return (-1);
    }
    return (0);
}

int
evfilt_sock_knote_delete(struct filter *filt, struct knote *kn)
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
    (void) __close_for_kqueue(kn->kdata.kn_dupfd);
    kn->kdata.kn_dupfd = -1;
    return (0);
}

int
evfilt_sock_knote_enable(struct filter *filt, struct knote *kn)
{
    struct epoll_event ev;
    (void)filt;

    if (kn->kdata.kn_dupfd < 0) {
        errno = EBADF;
        return (-1);
    }

    memset(&ev, 0, sizeof(ev));
    ev.events = evfilt_sock_epoll_events(kn);
    ev.data.ptr = kn;

    if (epoll_ctl(kn->kn_epollfd, EPOLL_CTL_ADD, kn->kdata.kn_dupfd, &ev) < 0) {
        if (errno == EEXIST &&
            epoll_ctl(kn->kn_epollfd, EPOLL_CTL_MOD, kn->kdata.kn_dupfd, &ev) == 0)
            return (0);
        dbg_perror("epoll_ctl(2)");
        return (-1);
    }
    return (0);
}

int
evfilt_sock_knote_disable(struct filter *filt, struct knote *kn)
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

const struct filter evfilt_sock = {
    EVFILT_SOCK,
    NULL,
    NULL,
    evfilt_sock_copyout,
    evfilt_sock_knote_create,
    evfilt_sock_knote_modify,
    evfilt_sock_knote_delete,
    evfilt_sock_knote_enable,
    evfilt_sock_knote_disable,
};
