"""Read-only AF_UNIX peer inventory for original processes (NETLINK_SOCK_DIAG).

For each pid it maps fd -> socket inode from /proc/<pid>/fd, dumps the unix
socket table with UDIAG_SHOW_NAME|PEER|RQLEN|MEMINFO and reports, per socket
fd, the socket type, state, bound name, peer inode, the peer's bound name, the
peer's receive-queue length and both sides' socket memory (sk_meminfo:
receive allocation/buffer, send allocation/buffer, drops). A datagram sender blocked in unix_wait_for_peer
is waiting for exactly that peer's queue. Nothing is attached or signalled.
"""
import json
import os
import socket
import struct
import sys

SOCK_DIAG_BY_FAMILY = 20
UDIAG_SHOW_NAME, UDIAG_SHOW_PEER, UDIAG_SHOW_RQLEN, UDIAG_SHOW_MEMINFO = 0x1, 0x4, 0x10, 0x20
UNIX_DIAG_NAME, UNIX_DIAG_PEER, UNIX_DIAG_RQLEN, UNIX_DIAG_MEMINFO = 0, 2, 4, 5
# linux/sock_diag.h SK_MEMINFO_* order
MEMINFO = ("rmem_alloc", "rcvbuf", "wmem_alloc", "sndbuf", "fwd_alloc", "wmem_queued", "optmem", "backlog", "drops")


def dump_unix():
    sock = socket.socket(socket.AF_NETLINK, socket.SOCK_RAW, 4)  # NETLINK_SOCK_DIAG
    sock.settimeout(10)
    # struct unix_diag_req: family u8, protocol u8, pad u16, states u32, ino u32, show u32, cookie[2] u32
    request = struct.pack("=BBHIIIII", socket.AF_UNIX, 0, 0, 0xffffffff, 0,
                          UDIAG_SHOW_NAME | UDIAG_SHOW_PEER | UDIAG_SHOW_RQLEN | UDIAG_SHOW_MEMINFO, 0xffffffff, 0xffffffff)
    sock.send(struct.pack("=IHHII", 16 + len(request), SOCK_DIAG_BY_FAMILY, 0x301, 1, 0) + request)
    table = {}
    while True:
        data = sock.recv(1 << 20)
        offset = 0
        while offset + 16 <= len(data):
            length, kind = struct.unpack_from("=IH", data, offset)
            if kind == 3:  # NLMSG_DONE
                sock.close()
                return table
            if kind == 2:  # NLMSG_ERROR
                sock.close()
                raise OSError(-struct.unpack_from("=i", data, offset + 16)[0], "sock_diag error")
            _family, kind_, state, _pad, inode = struct.unpack_from("=BBBBI", data, offset + 16)
            row = dict(inode=inode, type={1: "stream", 2: "dgram", 5: "seqpacket"}.get(kind_, kind_), state=state)
            cursor = offset + 16 + 16
            while cursor + 4 <= offset + length:
                attr_len, attr = struct.unpack_from("=HH", data, cursor)
                payload = data[cursor + 4:cursor + attr_len]
                if attr == UNIX_DIAG_NAME:
                    row["name"] = payload.rstrip(b"\0").decode(errors="replace").replace("\0", "@")
                elif attr == UNIX_DIAG_PEER:
                    row["peer"] = struct.unpack("=I", payload[:4])[0]
                elif attr == UNIX_DIAG_RQLEN:
                    row["rqueue"], row["wqueue"] = struct.unpack("=II", payload[:8])
                elif attr == UNIX_DIAG_MEMINFO:
                    values = struct.unpack("=%dI" % (len(payload) // 4), payload[:len(payload) // 4 * 4])
                    row["meminfo"] = dict(zip(MEMINFO, values))
                cursor += (attr_len + 3) & ~3
            table[inode] = row
            offset += (length + 3) & ~3


def inventory(pids):
    table = dump_unix()
    result = {}
    for pid in pids:
        sockets = {}
        try:
            fds = os.listdir("/proc/%d/fd" % pid)
        except OSError as error:
            result[str(pid)] = dict(error=str(error))
            continue
        for fd in fds:
            try:
                link = os.readlink("/proc/%d/fd/%s" % (pid, fd))
            except OSError:
                continue
            if not link.startswith("socket:["):
                continue
            inode = int(link[8:-1])
            row = dict(table.get(inode, dict(inode=inode, family="not-unix")))
            peer = table.get(row.get("peer"))
            if peer:
                row["peer_name"] = peer.get("name")
                row["peer_rqueue"] = peer.get("rqueue")
                row["peer_type"] = peer.get("type")
                row["peer_meminfo"] = peer.get("meminfo")
            sockets[fd] = row
        result[str(pid)] = sockets
    return result


def main():
    print(json.dumps(inventory([int(x) for x in sys.argv[1:]])))


if __name__ == "__main__":
    main()
