/* Freestanding iOS Simulator (platform 7) Layer 1 networking verification probe. */
#include <stddef.h>
#include <stdint.h>

extern int printf(const char *, ...);
extern int fflush(void *);
extern void *memset(void *, int, size_t);
extern void *memcpy(void *, const void *, size_t);
extern int strcmp(const char *, const char *);
extern int *__error(void);

extern int getpid(void);
extern int socket(int domain, int type, int protocol);
extern int bind(int sockfd, const void *addr, uint32_t addrlen);
extern int listen(int sockfd, int backlog);
extern int getsockname(int sockfd, void *addr, uint32_t *addrlen);
extern int ioctl(int fd, unsigned long request, ...);
extern int setsockopt(int fd, int level, int optname, const void *optval, uint32_t optlen);
extern int getsockopt(int fd, int level, int optname, void *optval, uint32_t *optlen);
extern long send(int fd, const void *buf, size_t len, int flags);
extern long recv(int fd, void *buf, size_t len, int flags);
extern long write(int fd, const void *buf, size_t count);
extern long read(int fd, void *buf, size_t count);
extern int close(int fd);

extern unsigned int if_nametoindex(const char *ifname);
extern char *if_indextoname(unsigned int ifindex, char *ifname);
extern const char *inet_ntop(int af, const void *src, char *dst, uint32_t size);

struct xsim_sockaddr {
    uint8_t sa_len;
    uint8_t sa_family;
    char sa_data[14];
};

struct xsim_in_addr {
    uint32_t s_addr;
};

struct xsim_sockaddr_in {
    uint8_t sin_len;
    uint8_t sin_family;
    uint16_t sin_port;
    struct xsim_in_addr sin_addr;
    char sin_zero[8];
};

struct xsim_sockaddr_dl {
    uint8_t sdl_len;
    uint8_t sdl_family;
    uint16_t sdl_index;
    uint8_t sdl_type;
    uint8_t sdl_nlen;
    uint8_t sdl_alen;
    uint8_t sdl_slen;
    char sdl_data[16];
};

struct xsim_ifreq {
    char ifr_name[16];
    union {
        struct xsim_sockaddr ifru_addr;
        short ifru_flags;
        int ifru_mtu;
        uint32_t ifru_u32;
    } ifr_ifru;
};

struct xsim_ifaddrs {
    struct xsim_ifaddrs *ifa_next;
    char *ifa_name;
    unsigned int ifa_flags;
    struct xsim_sockaddr *ifa_addr;
    struct xsim_sockaddr *ifa_netmask;
    struct xsim_sockaddr *ifa_dstaddr;
    void *ifa_data;
};

struct xsim_rt_msghdr {
    uint16_t rtm_msglen;
    uint8_t rtm_version;
    uint8_t rtm_type;
    uint16_t rtm_index;
    uint16_t _pad;
    int32_t rtm_flags;
    int32_t rtm_addrs;
    int32_t rtm_pid;
    int32_t rtm_seq;
    int32_t rtm_errno;
    int32_t rtm_use;
    uint32_t rtm_inits;
    uint32_t rmx[14];
};

typedef struct xsim_sa_endpoints {
    unsigned int sae_srcif;
    const struct xsim_sockaddr *sae_srcaddr;
    uint32_t sae_srcaddrlen;
    const struct xsim_sockaddr *sae_dstaddr;
    uint32_t sae_dstaddrlen;
} xsim_sa_endpoints_t;

extern int getifaddrs(struct xsim_ifaddrs **ifap);
extern void freeifaddrs(struct xsim_ifaddrs *ifa);

extern void *dlopen(const char *path, int mode);
extern void *dlsym(void *handle, const char *symbol);
extern int dlclose(void *handle);

_Static_assert(sizeof(struct xsim_ifreq) == 32, "ifreq size");
_Static_assert(sizeof(struct xsim_rt_msghdr) == 92, "rt_msghdr size");
_Static_assert(sizeof(struct xsim_sockaddr_in) == 16, "sockaddr_in size");

enum {
    X_AF_INET = 2,
    X_AF_LINK = 18,
    X_PF_ROUTE = 17,
    X_SOCK_STREAM = 1,
    X_SOCK_DGRAM = 2,
    X_SOCK_RAW = 3,
    X_SOL_SOCKET = 0xffff,
    X_SO_USELOOPBACK = 0x0040,
    X_SO_TRAFFIC_CLASS = 0x1086,
    X_SO_DEFUNCTOK = 0x1100,
    X_SO_ISDEFUNCT = 0x1101,
    X_SO_NECP_CLIENTUUID = 0x1111,
    X_IPPROTO_IP = 0,
    X_IP_BOUND_IF = 25,
    X_IPPROTO_TCP = 6,
    X_TCP_CONNECTIONTIMEOUT = 0x20,
    X_IFF_UP = 0x1,
    X_IFF_RUNNING = 0x40,
    X_RTM_VERSION = 5,
    X_RTM_GET = 0x04,
    X_RTM_GET_SILENT = 0x11,
    X_RTA_DST = 0x01,
    X_RTA_IFP = 0x10,
    X_RTLD_NOW = 2,
};

#define X_SIOCGIFFLAGS           0xc0206911u
#define X_SIOCGIFMTU             0xc0206933u
#define X_SIOCGIFDELEGATE        0xc020699du
#define X_SIOCGIFEXPENSIVE       0xc02069a0u
#define X_SIOCGIFFUNCTIONALTYPE  0xc02069adu
#define X_SIOCGIFCONSTRAINED     0xc02069ccu
#define X_FIONBIO                0x8004667eu

static uint16_t bswap16(uint16_t v) {
    return (uint16_t)((v << 8) | (v >> 8));
}

static uint32_t ipv4_be(uint8_t a, uint8_t b, uint8_t c, uint8_t d) {
    return ((uint32_t)a) | ((uint32_t)b << 8) | ((uint32_t)c << 16) | ((uint32_t)d << 24);
}

static void copy_ifname(char dst[16], const char *src) {
    memset(dst, 0, 16);
    for (int i = 0; i < 15 && src[i] != '\0'; ++i)
        dst[i] = src[i];
}

static void *resolve_sym(void *handle, const char *name) {
    void *p = dlsym((void *)(intptr_t)-2, name);
    if (!p && handle)
        p = dlsym(handle, name);
    return p;
}

static int check_getifaddrs(void) {
    struct xsim_ifaddrs *ifap = NULL;
    if (getifaddrs(&ifap) != 0 || !ifap) {
        printf("CHECK getifaddrs FAIL errno=%d\n", *__error());
        return 1;
    }
    int saw_lo = 0, saw_eth0 = 0;
    char lo_ip[32] = {0}, eth0_ip[32] = {0};
    for (struct xsim_ifaddrs *p = ifap; p; p = p->ifa_next) {
        if (!p->ifa_name || !p->ifa_addr)
            continue;
        if (p->ifa_addr->sa_family == X_AF_INET) {
            const struct xsim_sockaddr_in *sin = (const struct xsim_sockaddr_in *)p->ifa_addr;
            if (sin->sin_addr.s_addr == 0)
                continue;
            char buf[32] = {0};
            inet_ntop(X_AF_INET, &sin->sin_addr, buf, sizeof(buf));
            if (strcmp(p->ifa_name, "lo") == 0) {
                saw_lo = 1;
                memcpy(lo_ip, buf, sizeof(lo_ip));
            } else if (strcmp(p->ifa_name, "eth0") == 0) {
                saw_eth0 = 1;
                memcpy(eth0_ip, buf, sizeof(eth0_ip));
            }
        }
    }
    freeifaddrs(ifap);
    if (!saw_lo || !saw_eth0) {
        printf("CHECK getifaddrs FAIL lo=%d(%s) eth0=%d(%s)\n", saw_lo, lo_ip, saw_eth0, eth0_ip);
        return 1;
    }
    printf("CHECK getifaddrs PASS lo=%s eth0=%s\n", lo_ip, eth0_ip);
    return 0;
}

static int check_ioctl(void) {
    int fd = socket(X_AF_INET, X_SOCK_DGRAM, 0);
    if (fd < 0) {
        printf("CHECK ioctl FAIL socket errno=%d\n", *__error());
        return 1;
    }

    struct xsim_ifreq ifr;
    copy_ifname(ifr.ifr_name, "eth0");
    if (ioctl(fd, X_SIOCGIFFLAGS, &ifr) != 0) {
        printf("CHECK ioctl FAIL SIOCGIFFLAGS(eth0) errno=%d\n", *__error());
        close(fd);
        return 1;
    }
    unsigned int eth_flags = (unsigned short)ifr.ifr_ifru.ifru_flags;

    copy_ifname(ifr.ifr_name, "eth0");
    if (ioctl(fd, X_SIOCGIFMTU, &ifr) != 0) {
        printf("CHECK ioctl FAIL SIOCGIFMTU(eth0) errno=%d\n", *__error());
        close(fd);
        return 1;
    }
    int eth_mtu = ifr.ifr_ifru.ifru_mtu;

    copy_ifname(ifr.ifr_name, "eth0");
    if (ioctl(fd, X_SIOCGIFFUNCTIONALTYPE, &ifr) != 0) {
        printf("CHECK ioctl FAIL SIOCGIFFUNCTIONALTYPE(eth0) errno=%d\n", *__error());
        close(fd);
        return 1;
    }
    uint32_t eth_ftype = ifr.ifr_ifru.ifru_u32;

    copy_ifname(ifr.ifr_name, "eth0");
    if (ioctl(fd, X_SIOCGIFEXPENSIVE, &ifr) != 0 || ifr.ifr_ifru.ifru_u32 != 0u) {
        printf("CHECK ioctl FAIL SIOCGIFEXPENSIVE errno=%d val=%u\n", *__error(), ifr.ifr_ifru.ifru_u32);
        close(fd);
        return 1;
    }
    copy_ifname(ifr.ifr_name, "eth0");
    if (ioctl(fd, X_SIOCGIFCONSTRAINED, &ifr) != 0 || ifr.ifr_ifru.ifru_u32 != 0u) {
        printf("CHECK ioctl FAIL SIOCGIFCONSTRAINED errno=%d val=%u\n", *__error(), ifr.ifr_ifru.ifru_u32);
        close(fd);
        return 1;
    }
    copy_ifname(ifr.ifr_name, "eth0");
    if (ioctl(fd, X_SIOCGIFDELEGATE, &ifr) != 0 || ifr.ifr_ifru.ifru_u32 != 0u) {
        printf("CHECK ioctl FAIL SIOCGIFDELEGATE errno=%d val=%u\n", *__error(), ifr.ifr_ifru.ifru_u32);
        close(fd);
        return 1;
    }

    copy_ifname(ifr.ifr_name, "lo");
    if (ioctl(fd, X_SIOCGIFFUNCTIONALTYPE, &ifr) != 0) {
        printf("CHECK ioctl FAIL SIOCGIFFUNCTIONALTYPE(lo) errno=%d\n", *__error());
        close(fd);
        return 1;
    }
    uint32_t lo_ftype = ifr.ifr_ifru.ifru_u32;
    close(fd);

    int ok = ((eth_flags & (X_IFF_UP | X_IFF_RUNNING)) == (X_IFF_UP | X_IFF_RUNNING)) &&
             (eth_mtu >= 1280) && (eth_ftype == 2u) && (lo_ftype == 1u);
    printf("CHECK ioctl %s eth0_flags=0x%x eth0_mtu=%d eth0_ftype=%u lo_ftype=%u\n",
           ok ? "PASS" : "FAIL", eth_flags, eth_mtu, eth_ftype, lo_ftype);
    return ok ? 0 : 1;
}

static int query_pf_route_ifindex(uint32_t dst_be32, int seq, uint16_t *out_ifindex) {
    int rfd = socket(X_PF_ROUTE, X_SOCK_RAW, X_PF_ROUTE);
    if (rfd < 0)
        return -*__error();
    int one = 1;
    if (ioctl(rfd, X_FIONBIO, &one) != 0) {
        int e = *__error();
        close(rfd);
        return -e;
    }

    struct {
        struct xsim_rt_msghdr hdr;
        struct xsim_sockaddr_in dst;
        struct xsim_sockaddr_dl ifp;
    } req;
    memset(&req, 0, sizeof(req));
    req.hdr.rtm_msglen = (uint16_t)sizeof(req);
    req.hdr.rtm_version = X_RTM_VERSION;
    req.hdr.rtm_type = X_RTM_GET_SILENT;
    req.hdr.rtm_addrs = X_RTA_DST | X_RTA_IFP;
    req.hdr.rtm_pid = getpid();
    req.hdr.rtm_seq = seq;
    req.dst.sin_len = (uint8_t)sizeof(req.dst);
    req.dst.sin_family = X_AF_INET;
    req.dst.sin_addr.s_addr = dst_be32;
    req.ifp.sdl_len = 20;
    req.ifp.sdl_family = X_AF_LINK;

    if (write(rfd, &req, sizeof(req)) != (long)sizeof(req)) {
        int e = *__error();
        close(rfd);
        return -e;
    }

    uint8_t rbuf[316];
    long n = read(rfd, rbuf, sizeof(rbuf));
    int e = *__error();
    close(rfd);
    if (n < (long)sizeof(struct xsim_rt_msghdr))
        return (e != 0) ? -e : -22;

    struct xsim_rt_msghdr rh;
    memcpy(&rh, rbuf, sizeof(rh));
    if (rh.rtm_type != X_RTM_GET || rh.rtm_pid != req.hdr.rtm_pid ||
        rh.rtm_seq != req.hdr.rtm_seq || !(rh.rtm_addrs & X_RTA_IFP))
        return -22;

    const uint8_t *p = rbuf + sizeof(struct xsim_rt_msghdr);
    const uint8_t *end = rbuf + n;
    for (int bit = 0; bit < 4; ++bit) {
        if (rh.rtm_addrs & (1 << bit)) {
            if (p >= end)
                return -22;
            uint8_t salen = p[0];
            size_t step = (salen > 0) ? (((size_t)salen + 3u) & ~(size_t)3u) : 4u;
            p += step;
        }
    }
    if (p + 4 > end || p[1] != X_AF_LINK)
        return -22;
    uint16_t idx = 0;
    memcpy(&idx, p + 2, 2);
    *out_ifindex = idx;
    return 0;
}

static int check_pf_route(void) {
    unsigned int want_eth0 = if_nametoindex("eth0");
    unsigned int want_lo = if_nametoindex("lo");
    uint16_t got_default = 0, got_lo = 0;
    int r0 = query_pf_route_ifindex(0u, 11, &got_default);
    int r1 = query_pf_route_ifindex(ipv4_be(127, 0, 0, 1), 12, &got_lo);
    int ok = (r0 == 0 && r1 == 0 && want_eth0 != 0 && want_lo != 0 &&
              got_default == (uint16_t)want_eth0 && got_lo == (uint16_t)want_lo);
    printf("CHECK pf_route %s r0=%d r1=%d default_if=%u(want=%u) lo_if=%u(want=%u)\n",
           ok ? "PASS" : "FAIL", r0, r1, (unsigned)got_default, want_eth0, (unsigned)got_lo, want_lo);
    return ok ? 0 : 1;
}

static int check_sockopt(void) {
    int fd = socket(X_AF_INET, X_SOCK_STREAM, 0);
    if (fd < 0) {
        printf("CHECK sockopt FAIL socket errno=%d\n", *__error());
        return 1;
    }
    int one = 1, zero = 0, val = -1;
    uint32_t vlen = sizeof(val);
    if (setsockopt(fd, X_SOL_SOCKET, X_SO_DEFUNCTOK, &one, sizeof(one)) != 0 ||
        getsockopt(fd, X_SOL_SOCKET, X_SO_ISDEFUNCT, &val, &vlen) != 0 || val != 0) {
        printf("CHECK sockopt FAIL defunct errno=%d isdefunct=%d\n", *__error(), val);
        close(fd);
        return 1;
    }

    uint8_t uuid_in[16] = {1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16};
    uint8_t uuid_out[16] = {0};
    uint32_t ulen = sizeof(uuid_out);
    if (setsockopt(fd, X_SOL_SOCKET, X_SO_NECP_CLIENTUUID, uuid_in, sizeof(uuid_in)) != 0 ||
        getsockopt(fd, X_SOL_SOCKET, X_SO_NECP_CLIENTUUID, uuid_out, &ulen) != 0 || ulen != 16u) {
        printf("CHECK sockopt FAIL necp_uuid errno=%d ulen=%u\n", *__error(), ulen);
        close(fd);
        return 1;
    }

    int tc = 700, tc_out = 0;
    vlen = sizeof(tc_out);
    if (setsockopt(fd, X_SOL_SOCKET, X_SO_TRAFFIC_CLASS, &tc, sizeof(tc)) != 0 ||
        getsockopt(fd, X_SOL_SOCKET, X_SO_TRAFFIC_CLASS, &tc_out, &vlen) != 0 || tc_out != 700) {
        printf("CHECK sockopt FAIL traffic_class errno=%d tc=%d\n", *__error(), tc_out);
        close(fd);
        return 1;
    }

    int ul_out = -1;
    vlen = sizeof(ul_out);
    if (setsockopt(fd, X_SOL_SOCKET, X_SO_USELOOPBACK, &zero, sizeof(zero)) != 0 ||
        getsockopt(fd, X_SOL_SOCKET, X_SO_USELOOPBACK, &ul_out, &vlen) != 0 || ul_out != 0) {
        printf("CHECK sockopt FAIL useloopback errno=%d val=%d\n", *__error(), ul_out);
        close(fd);
        return 1;
    }

    unsigned int eth0_idx = if_nametoindex("eth0");
    uint32_t bound_in = eth0_idx, bound_out = 0;
    vlen = sizeof(bound_out);
    if (setsockopt(fd, X_IPPROTO_IP, X_IP_BOUND_IF, &bound_in, sizeof(bound_in)) != 0 ||
        getsockopt(fd, X_IPPROTO_IP, X_IP_BOUND_IF, &bound_out, &vlen) != 0 || bound_out != eth0_idx) {
        printf("CHECK sockopt FAIL ip_bound_if errno=%d got=%u want=%u\n", *__error(), bound_out, eth0_idx);
        close(fd);
        return 1;
    }

    int cto = 3, cto_out = 0;
    vlen = sizeof(cto_out);
    if (setsockopt(fd, X_IPPROTO_TCP, X_TCP_CONNECTIONTIMEOUT, &cto, sizeof(cto)) != 0 ||
        getsockopt(fd, X_IPPROTO_TCP, X_TCP_CONNECTIONTIMEOUT, &cto_out, &vlen) != 0 || cto_out != 3) {
        printf("CHECK sockopt FAIL tcp_connectiontimeout errno=%d got=%d\n", *__error(), cto_out);
        close(fd);
        return 1;
    }

    close(fd);
    printf("CHECK sockopt PASS bound_if=%u tc=%d cto=%d\n", bound_out, tc_out, cto_out);
    return 0;
}

typedef int (*fn_connectx)(int, const xsim_sa_endpoints_t *, uint32_t, unsigned int,
                           const void *, unsigned int, size_t *, uint32_t *);
typedef int (*fn_disconnectx)(int, uint32_t, uint32_t);
typedef int (*fn_accept)(int, void *, uint32_t *);

static int check_connectx(void) {
    void *kh = dlopen("/usr/lib/system/libsystem_kernel.dylib", X_RTLD_NOW);
    fn_connectx p_connectx = (fn_connectx)resolve_sym(kh, "connectx");
    fn_disconnectx p_disconnectx = (fn_disconnectx)resolve_sym(kh, "disconnectx");
    fn_accept p_accept = (fn_accept)resolve_sym(kh, "accept");
    if (!p_connectx || !p_disconnectx || !p_accept) {
        printf("CHECK connectx FAIL dlsym connectx=%p disconnectx=%p accept=%p\n",
               (void *)p_connectx, (void *)p_disconnectx, (void *)p_accept);
        if (kh) dlclose(kh);
        return 1;
    }

    int lfd = socket(X_AF_INET, X_SOCK_STREAM, 0);
    if (lfd < 0) {
        printf("CHECK connectx FAIL listener_socket errno=%d\n", *__error());
        if (kh) dlclose(kh);
        return 1;
    }
    struct xsim_sockaddr_in lsin;
    memset(&lsin, 0, sizeof(lsin));
    lsin.sin_len = (uint8_t)sizeof(lsin);
    lsin.sin_family = X_AF_INET;
    lsin.sin_addr.s_addr = ipv4_be(127, 0, 0, 1);
    if (bind(lfd, &lsin, sizeof(lsin)) != 0 || listen(lfd, 4) != 0) {
        printf("CHECK connectx FAIL bind/listen errno=%d\n", *__error());
        close(lfd);
        if (kh) dlclose(kh);
        return 1;
    }
    uint32_t lslen = sizeof(lsin);
    if (getsockname(lfd, &lsin, &lslen) != 0) {
        printf("CHECK connectx FAIL getsockname errno=%d\n", *__error());
        close(lfd);
        if (kh) dlclose(kh);
        return 1;
    }

    int cfd = socket(X_AF_INET, X_SOCK_STREAM, 0);
    if (cfd < 0) {
        printf("CHECK connectx FAIL client_socket errno=%d\n", *__error());
        close(lfd);
        if (kh) dlclose(kh);
        return 1;
    }

    xsim_sa_endpoints_t ep;
    memset(&ep, 0, sizeof(ep));
    ep.sae_dstaddr = (const struct xsim_sockaddr *)&lsin;
    ep.sae_dstaddrlen = sizeof(lsin);
    if (p_connectx(cfd, &ep, 0u, 0u, NULL, 0u, NULL, NULL) != 0) {
        printf("CHECK connectx FAIL loopback connectx errno=%d\n", *__error());
        close(cfd);
        close(lfd);
        if (kh) dlclose(kh);
        return 1;
    }

    int afd = p_accept(lfd, NULL, NULL);
    if (afd < 0) {
        printf("CHECK connectx FAIL accept errno=%d\n", *__error());
        close(cfd);
        close(lfd);
        if (kh) dlclose(kh);
        return 1;
    }

    const char msg[4] = {'p', 'i', 'n', 'g'};
    char got[4] = {0};
    long sw = send(cfd, msg, 4u, 0);
    long sr = recv(afd, got, 4u, 0);
    int drc = p_disconnectx(cfd, 0u, 0u);
    int d_err = (drc != 0) ? *__error() : 0;
    close(afd);
    close(cfd);
    close(lfd);

    if (sw != 4 || sr != 4 || got[0] != 'p' || got[3] != 'g' || drc != 0) {
        printf("CHECK connectx FAIL io sw=%ld sr=%ld drc=%d derr=%d\n", sw, sr, drc, d_err);
        if (kh) dlclose(kh);
        return 1;
    }

    int ofd = socket(X_AF_INET, X_SOCK_STREAM, 0);
    int out_rc = -1, out_err = 0, out_drc = -1;
    if (ofd >= 0) {
        int cto = 3;
        setsockopt(ofd, X_IPPROTO_TCP, X_TCP_CONNECTIONTIMEOUT, &cto, sizeof(cto));
        struct xsim_sockaddr_in osin;
        memset(&osin, 0, sizeof(osin));
        osin.sin_len = (uint8_t)sizeof(osin);
        osin.sin_family = X_AF_INET;
        osin.sin_port = bswap16(443);
        osin.sin_addr.s_addr = ipv4_be(91, 188, 210, 240);
        memset(&ep, 0, sizeof(ep));
        ep.sae_dstaddr = (const struct xsim_sockaddr *)&osin;
        ep.sae_dstaddrlen = sizeof(osin);
        out_rc = p_connectx(ofd, &ep, 0u, 0u, NULL, 0u, NULL, NULL);
        out_err = (out_rc != 0) ? *__error() : 0;
        out_drc = p_disconnectx(ofd, 0u, 0u);
        close(ofd);
    }

    if (kh) dlclose(kh);
    printf("CHECK connectx PASS lo_port=%u drc=%d out_rc=%d out_err=%d out_drc=%d\n",
           (unsigned)bswap16(lsin.sin_port), drc, out_rc, out_err, out_drc);
    return 0;
}

typedef void *(*fn_nw_eval_create)(void);
typedef void *(*fn_nw_eval_copy_path)(void *);
typedef void (*fn_nw_eval_cancel)(void *);
typedef int (*fn_nw_path_status)(void *);
typedef int (*fn_nw_path_uses_type)(void *, int);
typedef void (*fn_nw_release)(void *);

static int check_nw_path(void) {
    void *nh = dlopen("/System/Library/Frameworks/Network.framework/Network", X_RTLD_NOW);
    if (!nh) {
        printf("CHECK nw_path FAIL dlopen Network\n");
        return 1;
    }
    fn_nw_eval_create p_create = (fn_nw_eval_create)dlsym(nh, "nw_path_create_default_evaluator");
    fn_nw_eval_copy_path p_copy = (fn_nw_eval_copy_path)dlsym(nh, "nw_path_evaluator_copy_path");
    fn_nw_eval_cancel p_cancel = (fn_nw_eval_cancel)dlsym(nh, "nw_path_evaluator_cancel");
    fn_nw_path_status p_status = (fn_nw_path_status)dlsym(nh, "nw_path_get_status");
    fn_nw_path_uses_type p_uses = (fn_nw_path_uses_type)dlsym(nh, "nw_path_uses_interface_type");
    fn_nw_release p_release = (fn_nw_release)dlsym(nh, "nw_release");
    if (!p_create || !p_copy || !p_cancel || !p_status || !p_uses || !p_release) {
        printf("CHECK nw_path FAIL dlsym create=%p copy=%p status=%p\n",
               (void *)p_create, (void *)p_copy, (void *)p_status);
        return 1;
    }

    void *eval = p_create();
    void *path = eval ? p_copy(eval) : NULL;
    int status = path ? p_status(path) : -1;
    int u0 = path ? p_uses(path, 0) : -1;
    int u1 = path ? p_uses(path, 1) : -1;
    int u2 = path ? p_uses(path, 2) : -1;
    int u3 = path ? p_uses(path, 3) : -1;
    int u4 = path ? p_uses(path, 4) : -1;
    if (path) p_release(path);
    if (eval) {
        p_cancel(eval);
        p_release(eval);
    }

    int ok = (eval != NULL && path != NULL && status == 1);
    printf("CHECK nw_path %s status=%d types=[other:%d,wifi:%d,cell:%d,wired:%d,loopback:%d]\n",
           ok ? "PASS" : "FAIL", status, u0, u1, u2, u3, u4);
    return ok ? 0 : 1;
}

typedef void *(*fn_sc_create_addr)(void *, const struct xsim_sockaddr *);
typedef uint8_t (*fn_sc_get_flags)(void *, uint32_t *);
typedef void (*fn_cf_release)(void *);

static void check_sc_reachability(void) {
    void *sh = dlopen("/System/Library/Frameworks/SystemConfiguration.framework/SystemConfiguration", X_RTLD_NOW);
    void *cfh = dlopen("/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation", X_RTLD_NOW);
    if (!sh) {
        printf("CHECK sc_reachability INFO dlopen_failed=1\n");
        return;
    }
    fn_sc_create_addr p_create = (fn_sc_create_addr)dlsym(sh, "SCNetworkReachabilityCreateWithAddress");
    fn_sc_get_flags p_flags = (fn_sc_get_flags)dlsym(sh, "SCNetworkReachabilityGetFlags");
    fn_cf_release p_cfrel = cfh ? (fn_cf_release)dlsym(cfh, "CFRelease") : NULL;
    if (!p_create || !p_flags) {
        printf("CHECK sc_reachability INFO dlsym_failed=1\n");
        return;
    }
    struct xsim_sockaddr_in zero_sin;
    memset(&zero_sin, 0, sizeof(zero_sin));
    zero_sin.sin_len = (uint8_t)sizeof(zero_sin);
    zero_sin.sin_family = X_AF_INET;
    void *target = p_create(NULL, (const struct xsim_sockaddr *)&zero_sin);
    uint32_t flags = 0;
    uint8_t ok = target ? p_flags(target, &flags) : 0;
    if (target && p_cfrel) p_cfrel(target);
    printf("CHECK sc_reachability INFO target=%p ok=%u flags=0x%x\n", target, (unsigned)ok, flags);
}

int main(void) {
    int fails = 0;
    fails += check_getifaddrs();
    fflush(NULL);
    fails += check_ioctl();
    fflush(NULL);
    fails += check_pf_route();
    fflush(NULL);
    fails += check_sockopt();
    fflush(NULL);
    fails += check_connectx();
    fflush(NULL);
    fails += check_nw_path();
    fflush(NULL);
    check_sc_reachability();
    fflush(NULL);
    return fails ? 1 : 0;
}
