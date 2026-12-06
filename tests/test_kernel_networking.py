"""Offline patch-apply and host C behavior tests for Darling Layer 1 kernel networking."""
from __future__ import annotations

from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

from tools import build_v1_o2_clients as o2

REPO_ROOT = Path(__file__).resolve().parent.parent
PATCH_PATH = REPO_ROOT / "native/patches/darling-libsystem-kernel-networking.patch"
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


_HOST_HARNESS_TOP = r"""
#define _GNU_SOURCE
#include <arpa/inet.h>
#include <assert.h>
#include <errno.h>
#include <fcntl.h>
#include <poll.h>
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/socket.h>
#include <sys/syscall.h>
#include <unistd.h>

#define XSIM_HOST_TEST 1

static int errno_linux_to_bsd(int err) {
    if (err >= 0) return err;
    int e = -err;
    switch (e) {
        case 1: return -1;   /* EPERM */
        case 2: return -2;   /* ENOENT */
        case 6: return -6;   /* ENXIO */
        case 9: return -9;   /* EBADF */
        case 12: return -12; /* ENOMEM */
        case 13: return -13; /* EACCES */
        case 14: return -14; /* EFAULT */
        case 19: return -6;  /* ENODEV -> ENXIO */
        case 22: return -22; /* EINVAL */
        case 95: return -45; /* ENOTSUP */
        case 99: return -49; /* EADDRNOTAVAIL */
        default: return err;
    }
}

static long host_linux_syscall(long nr, long a1, long a2, long a3, long a4, long a5, long a6) {
    long r = syscall(nr, a1, a2, a3, a4, a5, a6);
    return (r < 0) ? -errno : r;
}

#define LINUX_SYSCALL0(nr) host_linux_syscall((nr), 0, 0, 0, 0, 0, 0)
#define LINUX_SYSCALL1(nr, a1) host_linux_syscall((nr), (long)(a1), 0, 0, 0, 0, 0)
#define LINUX_SYSCALL2(nr, a1, a2) host_linux_syscall((nr), (long)(a1), (long)(a2), 0, 0, 0, 0)
#define LINUX_SYSCALL3(nr, a1, a2, a3) host_linux_syscall((nr), (long)(a1), (long)(a2), (long)(a3), 0, 0, 0)
#define LINUX_SYSCALL4(nr, a1, a2, a3, a4) host_linux_syscall((nr), (long)(a1), (long)(a2), (long)(a3), (long)(a4), 0, 0)
#define LINUX_SYSCALL5(nr, a1, a2, a3, a4, a5) host_linux_syscall((nr), (long)(a1), (long)(a2), (long)(a3), (long)(a4), (long)(a5), 0)
#define LINUX_SYSCALL6(nr, a1, a2, a3, a4, a5, a6) host_linux_syscall((nr), (long)(a1), (long)(a2), (long)(a3), (long)(a4), (long)(a5), (long)(a6))
#define __SYSCALL_NARGS_X(a,b,c,d,e,f,g,h,n,...) n
#define __SYSCALL_NARGS(...) __SYSCALL_NARGS_X(__VA_ARGS__,7,6,5,4,3,2,1,0)
#define __SYSCALL_CONCAT_X(a,b) a##b
#define __SYSCALL_CONCAT(a,b) __SYSCALL_CONCAT_X(a,b)
#define LINUX_SYSCALL(...) __SYSCALL_CONCAT(LINUX_SYSCALL,__SYSCALL_NARGS(__VA_ARGS__))(__VA_ARGS__)

static long close_internal(int fd) {
    long r = LINUX_SYSCALL(__NR_close, fd);
    return (r < 0) ? errno_linux_to_bsd((int)r) : r;
}
"""


_HOST_HARNESS_TESTS = r"""
_Static_assert(sizeof(struct xsim_linux_ifreq) == 40, "linux_ifreq size");
_Static_assert(sizeof(struct xsim_linux_ifconf) == 16, "linux_ifconf size");
_Static_assert(sizeof(struct xsim_necp_tlv_header) == 5, "necp_tlv_header size");
_Static_assert(sizeof(struct xsim_necp_interface_details) == 116, "necp_interface_details size");
_Static_assert(offsetof(struct xsim_necp_interface_details, index) == 24, "ifdetails index off");
_Static_assert(offsetof(struct xsim_necp_interface_details, ipv4_netmask) == 92, "ifdetails netmask off");
_Static_assert(sizeof(struct xsim_necp_client_add_flow) == 36, "add_flow size");
_Static_assert(sizeof(struct xsim_necp_flow_header) == 48, "flow_header size");
_Static_assert(sizeof(struct xsim_rt_msghdr) == 92, "rt_msghdr size");
_Static_assert(offsetof(struct xsim_rt_msghdr, rtm_pid) == 16, "rtm_pid off");
_Static_assert(offsetof(struct xsim_rt_msghdr, rtm_seq) == 20, "rtm_seq off");
_Static_assert(offsetof(struct xsim_rt_msghdr, rmx) == 36, "rmx off");
_Static_assert(sizeof(struct xsim_pfroute_sockaddr_in) == 16, "sin size");
_Static_assert(sizeof(struct xsim_pfroute_sockaddr_in6) == 28, "sin6 size");

static int find_tlv(const uint8_t *buf, size_t len, uint8_t want_type,
                    uint32_t *out_len, const uint8_t **out_val) {
    size_t off = 0;
    while (off + sizeof(struct xsim_necp_tlv_header) <= len) {
        struct xsim_necp_tlv_header h;
        memcpy(&h, buf + off, sizeof(h));
        off += sizeof(h);
        if (h.length > (len - off))
            return 0;
        if (h.type == want_type) {
            if (out_len) *out_len = h.length;
            if (out_val) *out_val = buf + off;
            return 1;
        }
        off += h.length;
    }
    return 0;
}

static int poll_readable(int fd) {
    struct pollfd pfd;
    pfd.fd = fd;
    pfd.events = POLLIN;
    pfd.revents = 0;
    int r = poll(&pfd, 1, 0);
    assert(r >= 0);
    return (pfd.revents & POLLIN) ? 1 : 0;
}

int main(void) {
    /* 1. IFF flag translation including IFF_MULTICAST (0x1000 -> 0x8000) and IFF_SIMPLEX. */
    uint16_t lo_flags = xsim_iff_flags_linux_to_bsd(
        XSIM_LINUX_IFF_UP | XSIM_LINUX_IFF_LOOPBACK | XSIM_LINUX_IFF_RUNNING);
    assert((lo_flags & (XSIM_BSD_IFF_UP | XSIM_BSD_IFF_LOOPBACK | XSIM_BSD_IFF_RUNNING)) ==
           (XSIM_BSD_IFF_UP | XSIM_BSD_IFF_LOOPBACK | XSIM_BSD_IFF_RUNNING));
    assert((lo_flags & XSIM_BSD_IFF_SIMPLEX) == 0);

    uint16_t eth_flags = xsim_iff_flags_linux_to_bsd(
        XSIM_LINUX_IFF_UP | XSIM_LINUX_IFF_BROADCAST | XSIM_LINUX_IFF_RUNNING | XSIM_LINUX_IFF_MULTICAST);
    assert((eth_flags & (XSIM_BSD_IFF_UP | XSIM_BSD_IFF_BROADCAST | XSIM_BSD_IFF_RUNNING)) ==
           (XSIM_BSD_IFF_UP | XSIM_BSD_IFF_BROADCAST | XSIM_BSD_IFF_RUNNING));
    assert((eth_flags & XSIM_BSD_IFF_MULTICAST) == XSIM_BSD_IFF_MULTICAST);
    assert((eth_flags & XSIM_BSD_IFF_SIMPLEX) == XSIM_BSD_IFF_SIMPLEX);
    assert((eth_flags & 0x1000u) == 0);

    /* 2. Deterministic /proc/net/route parser + longest-prefix lookup. */
    char route_tmp[] = "/tmp/xsim_route_test_XXXXXX";
    int rfd = mkstemp(route_tmp);
    assert(rfd >= 0);
    const char *route_txt =
        "Iface\tDestination\tGateway \tFlags\tRefCnt\tUse\tMetric\tMask\t\tMTU\tWindow\tIRTT\n"
        "lo\t00000000\t010011AC\t0003\t0\t0\t100\t00000000\t0\t0\t0\n"
        "lo\t000011AC\t00000000\t0001\t0\t0\t0\t0000FFFF\t0\t0\t0\n";
    assert(write(rfd, route_txt, strlen(route_txt)) == (ssize_t)strlen(route_txt));
    close(rfd);

    struct xsim_net_iface ifaces[XSIM_NET_MAX_IFACES];
    int n_if = xsim_net_enumerate_ifaces(ifaces, XSIM_NET_MAX_IFACES);
    assert(n_if >= 1);
    const struct xsim_net_iface *lo_if = xsim_net_find_iface_by_name(ifaces, n_if, "lo");
    assert(lo_if != NULL);
    assert(lo_if->if_index >= 1);
    assert((lo_if->bsd_flags & (XSIM_BSD_IFF_UP | XSIM_BSD_IFF_RUNNING | XSIM_BSD_IFF_LOOPBACK)) ==
           (XSIM_BSD_IFF_UP | XSIM_BSD_IFF_RUNNING | XSIM_BSD_IFF_LOOPBACK));
    assert(lo_if->sdl_type == XSIM_BSD_IFT_LOOP);
    assert(lo_if->mtu >= 65536u);

    char lo_name_buf[16];
    assert(xsim_net_ifindex_to_name(lo_if->if_index, lo_name_buf) == 0);
    assert(strcmp(lo_name_buf, "lo") == 0);

    struct xsim_net_v4_route routes[XSIM_NET_MAX_ROUTES];
    int n_rt = xsim_net_read_v4_routes(route_tmp, ifaces, n_if, routes, XSIM_NET_MAX_ROUTES);
    assert(n_rt == 2);
    struct in_addr expected_gw;
    assert(inet_aton("172.17.0.1", &expected_gw) == 1);
    assert(routes[0].gateway_be32 == expected_gw.s_addr);

    struct in_addr subnet_dst, internet_dst;
    assert(inet_aton("172.17.0.5", &subnet_dst) == 1);
    assert(inet_aton("91.188.210.240", &internet_dst) == 1);
    struct xsim_net_v4_route best;
    assert(xsim_net_lookup_v4_route(routes, n_rt, subnet_dst.s_addr, 0u, &best) == 1);
    assert(best.gateway_be32 == 0u);
    assert(xsim_net_lookup_v4_route(routes, n_rt, internet_dst.s_addr, 0u, &best) == 1);
    assert(best.gateway_be32 == expected_gw.s_addr);

    /* 3. NECP eventfd2 + ADD + COPY_PARAMETERS + COPY_RESULT + COPY_INTERFACE + GET_INTERFACE_ADDRESS + ADD_FLOW. */
    assert(xsim_necp_open_impl(0x80) == -22);
    int nfd = (int)xsim_necp_open_impl(0);
    assert(nfd >= 0);
    assert(poll_readable(nfd) == 0);

    /* Build a BOUND_INTERFACE("lo") + REMOTE_ENDPOINT(127.0.0.1) parameter TLV buffer. */
    uint8_t params[128];
    uint32_t plen = 0;
    plen = xsim_necp_write_tlv(params, sizeof(params), plen, XSIM_NECP_PARAM_BOUND_INTERFACE, 3u, "lo");
    uint8_t rem_ep[28];
    memset(rem_ep, 0, sizeof(rem_ep));
    rem_ep[0] = 16;
    rem_ep[1] = XSIM_BSD_AF_INET;
    struct in_addr lo_ip;
    assert(inet_aton("127.0.0.1", &lo_ip) == 1);
    memcpy(rem_ep + 4, &lo_ip.s_addr, 4);
    plen = xsim_necp_write_tlv(params, sizeof(params), plen, XSIM_NECP_PARAM_REMOTE_ENDPOINT, sizeof(rem_ep), rem_ep);

    uint8_t cid[16];
    memset(cid, 0, sizeof(cid));
    assert(xsim_necp_client_action_with_routes(nfd, XSIM_NECP_ACTION_ADD, cid, sizeof(cid), params, plen, route_tmp) == 0);
    assert((cid[9] & 0x01u) == 0u);
    assert(poll_readable(nfd) == 1);

    uint8_t copied_params[128];
    long cplen = xsim_necp_client_action_with_routes(nfd, XSIM_NECP_ACTION_COPY_PARAMETERS, cid, sizeof(cid), copied_params, sizeof(copied_params), route_tmp);
    assert(cplen == (long)plen);
    assert(memcmp(copied_params, params, plen) == 0);

    uint8_t res[512];
    long rlen = xsim_necp_client_action_with_routes(nfd, XSIM_NECP_ACTION_COPY_RESULT, cid, sizeof(cid), res, sizeof(res), route_tmp);
    assert(rlen > 0);
    assert(poll_readable(nfd) == 0);

    uint32_t tlen = 0;
    const uint8_t *tval = NULL;
    assert(find_tlv(res, (size_t)rlen, XSIM_NECP_RESULT_FLAGS, &tlen, &tval) && tlen == 4);
    uint32_t rflags = 0;
    memcpy(&rflags, tval, 4);
    assert((rflags & (XSIM_NECP_RESULT_FLAG_SATISFIED | XSIM_NECP_RESULT_FLAG_HAS_IPV4 | XSIM_NECP_RESULT_FLAG_IS_LOCAL)) ==
           (XSIM_NECP_RESULT_FLAG_SATISFIED | XSIM_NECP_RESULT_FLAG_HAS_IPV4 | XSIM_NECP_RESULT_FLAG_IS_LOCAL));

    assert(find_tlv(res, (size_t)rlen, XSIM_NECP_RESULT_POLICY_RESULT, &tlen, &tval) && tlen == 4);
    uint32_t pres = 0;
    memcpy(&pres, tval, 4);
    assert(pres == XSIM_NECP_POLICY_RESULT_SOCKET_SCOPED);

    assert(find_tlv(res, (size_t)rlen, XSIM_NECP_RESULT_INTERFACE, &tlen, &tval) &&
           tlen == sizeof(struct xsim_necp_result_interface));
    struct xsim_necp_result_interface rif;
    memcpy(&rif, tval, sizeof(rif));
    assert(rif.generation == 1u);
    assert(rif.index == lo_if->if_index);

    /* Nothing unread -> COPY_UPDATED_RESULT returns 0. */
    assert(xsim_necp_client_action_with_routes(nfd, XSIM_NECP_ACTION_COPY_UPDATED_RESULT, cid, sizeof(cid), res, sizeof(res), route_tmp) == 0);

    /* COPY_INTERFACE with 4-byte ifindex checks name, type, and MTU. */
    struct xsim_necp_interface_details details;
    uint32_t lo_idx_u32 = lo_if->if_index;
    assert(xsim_necp_client_action_with_routes(
        nfd, XSIM_NECP_ACTION_COPY_INTERFACE, (uint8_t *)&lo_idx_u32, sizeof(lo_idx_u32),
        (uint8_t *)&details, sizeof(details), route_tmp) == 0);
    assert(strcmp(details.name, "lo") == 0);
    assert(details.index == lo_if->if_index);
    assert(details.functional_type == XSIM_IFRTYPE_FUNCTIONAL_LOOPBACK);
    assert(details.mtu == lo_if->mtu);

    /* GET_INTERFACE_ADDRESS with 4-byte ifindex returns 127.0.0.1. */
    uint8_t addr_buf[16];
    memset(addr_buf, 0, sizeof(addr_buf));
    addr_buf[0] = 16;
    addr_buf[1] = XSIM_BSD_AF_INET;
    memcpy(addr_buf + 4, &lo_ip.s_addr, 4);
    assert(xsim_necp_client_action_with_routes(
        nfd, XSIM_NECP_ACTION_GET_INTERFACE_ADDRESS, (uint8_t *)&lo_idx_u32, sizeof(lo_idx_u32),
        addr_buf, sizeof(addr_buf), route_tmp) == 0);
    assert(addr_buf[0] == 16 && addr_buf[1] == XSIM_BSD_AF_INET);
    assert(memcmp(addr_buf + 4, &lo_ip.s_addr, 4) == 0);

    /* ADD_FLOW creates flow UUID with bit0 of byte 9 set and signals eventfd. */
    struct xsim_necp_client_add_flow flow_req;
    memset(&flow_req, 0, sizeof(flow_req));
    assert(xsim_necp_client_action_with_routes(
        nfd, XSIM_NECP_ACTION_ADD_FLOW, cid, sizeof(cid),
        (uint8_t *)&flow_req, sizeof(flow_req), route_tmp) == 0);
    assert((flow_req.registration_id[9] & 0x01u) == 0x01u);
    assert(poll_readable(nfd) == 1);

    long ur_len = xsim_necp_client_action_with_routes(
        nfd, XSIM_NECP_ACTION_COPY_UPDATED_RESULT, cid, sizeof(cid),
        res, sizeof(res), route_tmp);
    assert(ur_len > rlen);
    assert(poll_readable(nfd) == 0);
    assert(find_tlv(res, (size_t)ur_len, XSIM_NECP_RESULT_FLOW, &tlen, &tval) && tlen == 43u);

    assert(xsim_necp_client_action_with_routes(
        nfd, XSIM_NECP_ACTION_REMOVE_FLOW, flow_req.registration_id, 16u, NULL, 0, route_tmp) == 0);
    assert(xsim_necp_client_action_with_routes(
        nfd, XSIM_NECP_ACTION_REMOVE, cid, 16u, NULL, 0, route_tmp) == 0);

    /* 4. Live SO_BINDTODEVICE helper (xsim_net_bind_fd_to_ifindex). */
    int udp_fd = socket(AF_INET, SOCK_DGRAM, 0);
    assert(udp_fd >= 0);
    assert(xsim_net_bind_fd_to_ifindex(udp_fd, 0u) == 0);
    assert(xsim_net_bind_fd_to_ifindex(udp_fd, lo_if->if_index) == 0);
    int unbind_r = xsim_net_bind_fd_to_ifindex(udp_fd, 0u);
    assert(unbind_r == 0 || unbind_r == -1); /* Unprivileged Linux requires CAP_NET_RAW to clear bound dev. */
    assert(xsim_net_bind_fd_to_ifindex(udp_fd, 99999u) < 0);
    close(udp_fd);

    xsim_necp_on_close_impl(nfd);
    close(nfd);

    /* 5. PF_ROUTE socketpair + RTM_GET_SILENT + RTA_IFP walk (matching Network.framework). */
    char v6_route_tmp[] = "/tmp/xsim_v6route_test_XXXXXX";
    int v6fd = mkstemp(v6_route_tmp);
    assert(v6fd >= 0);
    const char *v6_txt =
        "00000000000000000000000000000000 00 00000000000000000000000000000000 00 00000000000000000000000000000000 ffffffff 00000001 00000000 00200200 lo\n"
        "00000000000000000000000000000001 80 00000000000000000000000000000000 00 00000000000000000000000000000000 00000000 0000000e 00000000 80200001 lo\n";
    assert(write(v6fd, v6_txt, strlen(v6_txt)) == (ssize_t)strlen(v6_txt));
    close(v6fd);

    assert(xsim_pfroute_open_impl(99) == -XSIM_BSD_EPROTONOSUPPORT);
    int pfd = (int)xsim_pfroute_open_impl(XSIM_BSD_PF_ROUTE);
    assert(pfd >= 0);
    assert(xsim_pfroute_active_count == 1);

    struct {
        struct xsim_rt_msghdr hdr;
        struct xsim_pfroute_sockaddr_in dst;
        struct xsim_pfroute_sockaddr_dl ifp;
    } req4;
    struct in_addr qaddrs[3];
    assert(inet_aton("0.0.0.0", &qaddrs[0]) == 1);
    assert(inet_aton("127.0.0.1", &qaddrs[1]) == 1);
    assert(inet_aton("91.188.210.240", &qaddrs[2]) == 1);
    for (int qi = 0; qi < 3; ++qi) {
        memset(&req4, 0, sizeof(req4));
        req4.hdr.rtm_msglen = (uint16_t)sizeof(req4);
        req4.hdr.rtm_version = XSIM_RTM_VERSION;
        req4.hdr.rtm_type = XSIM_RTM_GET_SILENT;
        req4.hdr.rtm_addrs = XSIM_RTA_DST | XSIM_RTA_IFP;
        req4.hdr.rtm_pid = 4242;
        req4.hdr.rtm_seq = 100 + qi;
        req4.dst.sin_len = (uint8_t)sizeof(req4.dst);
        req4.dst.sin_family = XSIM_BSD_AF_INET;
        req4.dst.sin_addr = qaddrs[qi].s_addr;
        req4.ifp.sdl_len = 20;
        req4.ifp.sdl_family = XSIM_BSD_AF_LINK;

        long wret = 0;
        assert(xsim_pfroute_try_write_with_routes(pfd, &req4, sizeof(req4), &wret, route_tmp, v6_route_tmp) == 1);
        assert(wret == (long)sizeof(req4));

        uint8_t rbuf[320];
        ssize_t nread = read(pfd, rbuf, sizeof(rbuf));
        assert(nread >= (ssize_t)sizeof(struct xsim_rt_msghdr));
        struct xsim_rt_msghdr rh;
        memcpy(&rh, rbuf, sizeof(rh));
        assert(rh.rtm_type == XSIM_RTM_GET);
        assert(rh.rtm_pid == 4242);
        assert(rh.rtm_seq == 100 + qi);
        assert((rh.rtm_addrs & XSIM_RTA_IFP) == XSIM_RTA_IFP);

        const uint8_t *p = rbuf + sizeof(struct xsim_rt_msghdr);
        const uint8_t *end = rbuf + nread;
        for (int bit = 0; bit < 4; ++bit) {
            if (rh.rtm_addrs & (1 << bit)) {
                assert(p < end);
                uint8_t salen = p[0];
                size_t step = (salen > 0) ? (((size_t)salen + 3u) & ~(size_t)3u) : 4u;
                p += step;
            }
        }
        assert(p + 8 <= end);
        assert(p[1] == XSIM_BSD_AF_LINK);
        uint16_t sdl_idx = 0;
        memcpy(&sdl_idx, p + 2, 2);
        assert(sdl_idx == (uint16_t)lo_if->if_index);
    }

    /* Scoped query with nonexistent ifindex returns -ESRCH cleanly. */
    req4.hdr.rtm_flags = (int32_t)XSIM_RTF_IFSCOPE;
    req4.hdr.rtm_index = 999;
    req4.hdr.rtm_seq = 200;
    req4.dst.sin_addr = qaddrs[0].s_addr;
    long scoped_ret = 0;
    assert(xsim_pfroute_try_write_with_routes(pfd, &req4, sizeof(req4), &scoped_ret, route_tmp, v6_route_tmp) == 1);
    assert(scoped_ret == -XSIM_BSD_ESRCH);

    /* IPv6 :: rejects default (RTF_REJECT only) -> -ESRCH; ::1 resolves to lo. */
    struct {
        struct xsim_rt_msghdr hdr;
        struct xsim_pfroute_sockaddr_in6 dst;
    } req6;
    memset(&req6, 0, sizeof(req6));
    req6.hdr.rtm_msglen = (uint16_t)sizeof(req6);
    req6.hdr.rtm_version = XSIM_RTM_VERSION;
    req6.hdr.rtm_type = XSIM_RTM_GET_SILENT;
    req6.hdr.rtm_addrs = XSIM_RTA_DST;
    req6.hdr.rtm_pid = 4242;
    req6.hdr.rtm_seq = 201;
    req6.dst.sin6_len = (uint8_t)sizeof(req6.dst);
    req6.dst.sin6_family = XSIM_BSD_AF_INET6;
    long v6ret = 0;
    assert(xsim_pfroute_try_write_with_routes(pfd, &req6, sizeof(req6), &v6ret, route_tmp, v6_route_tmp) == 1);
    assert(v6ret == -XSIM_BSD_ESRCH);

    req6.hdr.rtm_seq = 202;
    req6.dst.sin6_addr[15] = 1;
    assert(xsim_pfroute_try_write_with_routes(pfd, &req6, sizeof(req6), &v6ret, route_tmp, v6_route_tmp) == 1);
    assert(v6ret == (long)sizeof(req6));
    uint8_t rbuf6[320];
    ssize_t nread6 = read(pfd, rbuf6, sizeof(rbuf6));
    assert(nread6 >= (ssize_t)sizeof(struct xsim_rt_msghdr));
    assert(rbuf6[3] == XSIM_RTM_GET);

    xsim_pfroute_on_close_impl(pfd);
    close(pfd);
    assert(xsim_pfroute_active_count == 0);
    unlink(v6_route_tmp);
    unlink(route_tmp);
    return 0;
}
"""


class KernelNetworkingPatchTests(unittest.TestCase):
    def test_patch_wired_into_default_kernel_patches(self):
        self.assertIn(PATCH_PATH, o2.DEFAULT_KERNEL_PATCHES)

    def test_all_default_kernel_patches_apply_cleanly(self):
        if not DARLING_XNU.is_dir():
            self.skipTest(f"Missing Darling xnu checkout: {DARLING_XNU}")
        with tempfile.TemporaryDirectory() as tmp:
            stage = Path(tmp) / "xnu"
            o2.prepare_patched_xnu_source(
                o2.DEFAULT_DARLING_SRC,
                stage,
                o2.DEFAULT_KERNEL_PATCHES,
            )
            table = stage / "darling/src/libsystem_kernel/emulation/src/xnu_syscall/bsd/bsd_syscall_table.c"
            text = table.read_text(encoding="utf-8")
            for sym in (
                "[447] = sys_connectx,",
                "[448] = sys_disconnectx,",
                "[501] = sys_necp_open,",
                "[502] = sys_necp_client_action,",
            ):
                self.assertIn(sym, text)

    def test_host_c_net_helpers_and_necp_lifecycle(self):
        clang = shutil.which("clang") or shutil.which("clang-19") or shutil.which("gcc")
        if not clang:
            self.skipTest("No host C compiler available")
        net_block = _extract_marked_block(PATCH_PATH, "XSIM_NET_LINUX_BEGIN", "XSIM_NET_LINUX_END")
        necp_block = _extract_marked_block(PATCH_PATH, "XSIM_NECP_IMPL_BEGIN", "XSIM_NECP_IMPL_END")
        pfroute_block = _extract_marked_block(PATCH_PATH, "XSIM_PFROUTE_IMPL_BEGIN", "XSIM_PFROUTE_IMPL_END")
        src = "\n".join([_HOST_HARNESS_TOP, net_block, necp_block, pfroute_block, _HOST_HARNESS_TESTS])
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            c_path = tmp_path / "test_net.c"
            bin_path = tmp_path / "test_net"
            c_path.write_text(src, encoding="utf-8")
            res = subprocess.run(
                [clang, "-Wall", "-Wextra", "-Werror", "-O2", str(c_path), "-o", str(bin_path)],
                capture_output=True,
                text=True,
            )
            self.assertEqual(res.returncode, 0, f"clang failed:\n{res.stderr}")
            run_res = subprocess.run([str(bin_path)], capture_output=True, text=True)
            self.assertEqual(run_res.returncode, 0, f"test binary failed:\n{run_res.stderr}")
